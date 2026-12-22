"""GravaStar Mercury M1 battery indicator for the Windows notification area."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import ctypes
from ctypes import wintypes
from datetime import datetime
from io import StringIO
import logging
import sys
import threading
from threading import Lock
import time
import tkinter as tk
from tkinter import TclError

import pystray

from . import startup
from .artwork import tray_image
from .battery import BatteryGauge, Reading
from .color_picker import choose_lighting
from .dialogs import DialogHost, show_message
from .gravastar import DEVICE_NAME, Receiver, SettingUnavailable
from .language import LANGUAGES, LANGUAGE_NAMES, display_language, language_preference, save_language
from .sensitivity import choose_dpi
from .windows_theme import appearance, set_menu_theme, taskbar_ink


POLL_INTERVAL = 30
RECENT_READING_SECONDS = 60


class TrayIcon(pystray.Icon):
    def run(self, setup=None):
        # Explorer's popup and the Tk windows must each service their own input queue.
        self.ui_root = tk.Tk()
        self.ui_root.withdraw()
        try:
            self.run_detached(setup=setup)
            self.ui_root.mainloop()
        finally:
            self.ui_root.destroy()

    def on_ui(self, callback, *args):
        self.ui_root.after(0, callback, *args)

    def _on_stop(self, wparam, lparam):
        self.on_ui(self.ui_root.quit)
        return super()._on_stop(wparam, lparam)

    def _on_notify(self, wparam, lparam):
        if lparam == 0x205:  # WM_RBUTTONUP, immediately before TrackPopupMenuEx
            self.update_menu()
            set_menu_theme(appearance(taskbar=True))
        return super()._on_notify(wparam, lparam)


def tooltip(strings, state, reading, measured_at):
    if state == "live":
        charge = f" · {strings.charging}" if reading.charging else ""
        return f"{DEVICE_NAME} · {reading.percent}%{charge}"
    text = f"{DEVICE_NAME} · {getattr(strings, state)}"
    if reading is not None:
        text += f"\n{strings.last}: {reading.percent}% ({measured_at:%d.%m %H:%M})"
    return text


def run_tray():
    selected_language = language_preference()
    strings = LANGUAGES[selected_language or display_language()]
    stopped = threading.Event()
    refresh = threading.Event()
    device_lock = Lock()
    settings_io = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mouse-settings")
    monitor_receiver = Receiver()
    settings_receiver = Receiver()
    title_lock = Lock()
    status = ("searching", None, None)
    open_setting = None
    dialogs = DialogHost()

    def message(title, text):
        if stopped.is_set():
            return
        try:
            show_message(title, text, present=dialogs.show, master=icon.ui_root)
        except TclError:
            icon.notify(text, title)

    def update_title(icon):
        title = tooltip(strings, *status)
        if title != icon.title:
            icon.title = title
            logging.info("Tray: %s", title.replace("\n", " / "))

    def language_item(code):
        def select(icon):
            nonlocal selected_language, strings
            try:
                save_language(code)
            except OSError:
                icon.on_ui(message, strings.language, strings.language_error)
                return
            with title_lock:
                selected_language = code
                strings = LANGUAGES[code or display_language()]
                update_title(icon)
            icon.menu = tray_menu()

        label = LANGUAGE_NAMES[code] if code else strings.system_language
        return pystray.MenuItem(label, select, checked=lambda item: selected_language == code, radio=True)

    def edit_setting(setting):
        nonlocal open_setting
        if stopped.is_set():
            return
        if open_setting is not None:
            dialogs.activate_current()
            return
        open_setting = setting
        is_dpi = setting == "dpi"
        title = strings.sensitivity if is_dpi else strings.lighting
        choose = choose_dpi if is_dpi else choose_lighting
        def finish(error=None):
            nonlocal open_setting
            # Ordered before the next edit on the same single worker.
            settings_io.submit(settings_receiver.close)
            try:
                if isinstance(error, SettingUnavailable):
                    message(title, getattr(strings, error.args[0]))
                elif error is not None:
                    logging.debug("%s: %s", setting, error)
                    message(title, strings.dpi_error if is_dpi else strings.light_error)
            finally:
                open_setting = None

        def run_usb(operation, on_success):
            def locked_operation():
                with device_lock:
                    if not stopped.is_set():
                        return operation()

            future = settings_io.submit(locked_operation)

            def deliver():
                if stopped.is_set():
                    return
                if not future.done():
                    icon.ui_root.after(25, deliver)
                    return
                try:
                    on_success(future.result())
                except (SettingUnavailable, OSError, ValueError, RuntimeError, TclError) as exc:
                    finish(exc)

            icon.ui_root.after(0, deliver)

        def read():
            settings_receiver.bind_settings(monitor_receiver)
            return settings_receiver.dpi_stage() if is_dpi else settings_receiver.lighting()

        def show_editor(current):
            chosen = choose(current, strings, present=dialogs.show, master=icon.ui_root)
            if stopped.is_set() or chosen is None or chosen == (current.dpi if is_dpi else current):
                finish()
                return

            def write():
                if is_dpi:
                    settings_receiver.set_dpi(current, chosen)
                else:
                    settings_receiver.set_lighting(current, chosen)

            run_usb(write, lambda _: finish())

        run_usb(read, show_editor)

    def update_now():
        refresh.set()
        icon.on_ui(dialogs.activate_current)

    def startup_checked(item):
        try:
            return startup.is_enabled()
        except OSError:
            return False

    def toggle_startup(icon):
        try:
            startup.set_enabled(not startup.is_enabled())
        except startup.StartupPathTooLong:
            icon.on_ui(message, strings.startup_error, strings.path_too_long)
        except OSError as exc:
            icon.on_ui(message, strings.startup_error, str(exc))

    def exit_app(icon):
        if stopped.is_set():
            return
        stopped.set()
        refresh.set()
        icon.on_ui(dialogs.close_then, lambda: settings_io.submit(icon.stop))

    def monitor(icon):
        nonlocal status
        receiver = monitor_receiver
        gauge = BatteryGauge()
        last_reading = last_time = None
        recent_until = 0
        displayed = None
        state = "searching"
        next_poll = 0
        icon.visible = True
        try:
            while not stopped.is_set():
                if refresh.is_set() or time.monotonic() >= next_poll:
                    refresh.clear()
                    try:
                        with device_lock:
                            if stopped.is_set():
                                break
                            state, reading = receiver.poll()
                    except (OSError, ValueError, RuntimeError) as exc:
                        logging.debug("Receiver unavailable: %s", exc)
                        receiver.close()
                        state, reading = "unavailable", None
                    if stopped.is_set():
                        break
                    now = time.monotonic()
                    if reading is not None:
                        if now >= recent_until:
                            gauge.pause()
                        gauge.observe(reading, receiver.mouse_address or receiver.path, now)
                        last_time = datetime.now()
                        recent_until = now + RECENT_READING_SECONDS
                    else:
                        gauge.pause()
                        if state in ("missing", "unsupported"):
                            last_reading = last_time = None
                            recent_until = 0
                        elif receiver.cable_removed and last_reading is not None:
                            last_reading = Reading(last_reading.percent, False)
                    if reading is not None:
                        next_poll = now + POLL_INTERVAL
                    elif now < recent_until:
                        next_poll = min(now + 2, recent_until)
                    else:
                        next_poll = now + 7
                now = time.monotonic()
                if state == "live":
                    last_reading = Reading(gauge.percent_at(now), gauge.charging)
                number = last_reading.percent if last_reading is not None and now < recent_until else None
                with title_lock:
                    status = state, last_reading, last_time
                    update_title(icon)
                ink = taskbar_ink(number, charging=last_reading is not None and last_reading.charging)
                if (number, ink) != displayed:
                    icon.icon = tray_image(number, ink)
                    displayed = number, ink
                refresh.wait(min(2, max(0, next_poll - time.monotonic())))
        finally:
            receiver.close()

    def tray_menu():
        return pystray.Menu(
            pystray.MenuItem(strings.refresh, update_now, default=True),
            pystray.MenuItem(strings.lighting + "…", lambda: icon.on_ui(edit_setting, "color"),
                             enabled=lambda item: open_setting != "dpi"),
            pystray.MenuItem(strings.sensitivity + "…", lambda: icon.on_ui(edit_setting, "dpi"),
                             enabled=lambda item: open_setting != "color"),
            pystray.MenuItem(strings.language, pystray.Menu(language_item(None), *map(language_item, LANGUAGE_NAMES))),
            pystray.MenuItem(strings.startup, toggle_startup, checked=startup_checked),
            pystray.MenuItem(strings.quit, exit_app))

    icon = TrayIcon("MouseBattery", tray_image(None, taskbar_ink()), tooltip(strings, *status), tray_menu())
    try:
        icon.run(setup=monitor)
    finally:
        stopped.set()
        refresh.set()
        settings_io.submit(settings_receiver.close)
        settings_io.shutdown(wait=True)


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log-file", metavar="FILE", help="Write diagnostic status changes to this file")
    # The windowed EXE may inherit a pipe, or have no output stream at all.
    dialog_text = StringIO()
    try:
        with redirect_stdout(sys.stdout if sys.stdout is not None else dialog_text), \
             redirect_stderr(sys.stderr if sys.stderr is not None else dialog_text):
            return parser.parse_args()
    except SystemExit:
        if text := dialog_text.getvalue().strip():
            show_message("MouseBattery", text)
        raise


def main():
    args = parse_args()
    if args.log_file:
        logging.basicConfig(filename=args.log_file, level=logging.DEBUG, encoding="utf-8",
                            format="%(asctime)s %(levelname)s %(message)s")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    mutex = kernel.CreateMutexW(None, False, r"Local\MouseBattery.MercuryM1.91E38CF4")
    if not mutex:
        raise ctypes.WinError(ctypes.get_last_error())
    exists = ctypes.get_last_error() == 183
    try:
        if not exists:
            run_tray()
    finally:
        kernel.CloseHandle(mutex)
