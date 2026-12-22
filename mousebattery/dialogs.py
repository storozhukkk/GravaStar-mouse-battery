"""Shared Windows appearance and lifecycle for the widget's dialogs."""

from contextlib import suppress
import ctypes
from ctypes import wintypes
import tkinter as tk
from tkinter import ttk

from PIL import ImageTk
import sv_ttk

from .artwork import app_image
from .windows_theme import appearance, theme_title_bar


def dialog_window(title, master=None):
    window = tk.Tk() if master is None else tk.Toplevel(master)
    window.withdraw()
    window.title(title)
    window.resizable(False, False)
    window.iconphoto(False, ImageTk.PhotoImage(app_image(), master=window))
    return window


class DialogHost:
    """Own the dialog stack on the Tk thread."""

    def __init__(self):
        self._windows = []
        self._after_close = None

    def activate_current(self):
        if self._windows and self._after_close is None:
            activate_dialog(self._windows[-1])

    def show(self, window, on_theme=None):
        self._windows.append(window)
        try:
            show_dialog(window, on_theme)
        finally:
            self._windows.pop()
            if not self._windows and self._after_close is not None:
                callback, self._after_close = self._after_close, None
                callback()

    def close_then(self, callback):
        if not self._windows:
            callback()
            return
        # Finish nested wait_window calls before quitting the main loop.
        self._after_close = callback
        for window in reversed(self._windows):
            window.destroy()


def activate_dialog(window):
    window.deiconify()
    window.lift()
    hwnd = wintypes.HWND(int(window.wm_frame(), 16))
    ctypes.windll.user32.SetForegroundWindow(hwnd)
    (window.focus_lastfor() or window).focus_set()


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT),
                ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


def fit_expanded_dialog(window):
    """Keep the expanded window inside its current monitor's work area."""
    user32 = ctypes.windll.user32
    hwnd = wintypes.HWND(int(window.wm_frame(), 16))
    user32.MonitorFromWindow.restype = wintypes.HANDLE
    monitor = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
    info = _MonitorInfo(size=ctypes.sizeof(_MonitorInfo))
    if not user32.GetMonitorInfoW(wintypes.HANDLE(monitor), ctypes.byref(info)):
        return

    window.update_idletasks()  # Let Tk resize before measuring the decorated window.
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return
    work = info.work
    x = max(work.left, min(rect.left, work.right - (rect.right - rect.left)))
    y = max(work.top, min(rect.top, work.bottom - (rect.bottom - rect.top)))
    if (x, y) != (rect.left, rect.top):
        # SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE. Win32 accepts negative
        # desktop coordinates for monitors to the left or above the primary one.
        user32.SetWindowPos(hwnd, None, x, y, 0, 0, 0x15)


def show_dialog(window, on_theme=None):
    style = ttk.Style(window)
    current = timer = None

    def apply_theme():
        nonlocal current, timer
        mode = appearance()
        if current != mode:
            if mode == "contrast":
                style.theme_use("vista")
                window.tk_setPalette(background="SystemWindow", foreground="SystemWindowText")
            else:
                root = window.master or window
                sv_ttk.set_theme(mode, root=root)
            window.update_idletasks()
            # A withdrawn root needs its native window before it can receive this event.
            if mode != "contrast" and window.master is not None:
                window.master.event_generate("<<ThemeChanged>>")
            background = "SystemWindow" if mode == "contrast" else style.lookup("TFrame", "background")
            window.configure(background=background)
            if on_theme:
                on_theme(background)
            theme_title_bar(int(window.wm_frame(), 16), mode == "dark")
            current = mode
        timer = window.after(750, apply_theme)

    def stop_watching(event):
        if event.widget is window and timer is not None:
            window.after_cancel(timer)

    try:
        window.bind("<Destroy>", stop_watching, add="+")
        window.bind("<Escape>", lambda event: window.destroy())
        apply_theme()
        window.update_idletasks()
        x = max(0, (window.winfo_screenwidth() - window.winfo_reqwidth()) // 2)
        y = max(0, (window.winfo_screenheight() - window.winfo_reqheight()) // 2)
        window.geometry(f"+{x}+{y}")
        activate_dialog(window)
        window.wait_window()
    except tk.TclError:
        with suppress(tk.TclError):  # The window may already have been closed.
            window.destroy()
        raise
    finally:
        # Break the timer closure's reference to itself on the Tk thread.
        del apply_theme


def show_message(title, text, *, present=show_dialog, master=None):
    window = dialog_window(title, master)
    frame = ttk.Frame(window, padding=20)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=text, wraplength=340, justify="left").pack(anchor="w")
    ttk.Button(frame, text="OK", style="Accent.TButton", command=window.destroy).pack(anchor="e", pady=(20, 0))
    window.bind("<Return>", lambda event: window.destroy())
    present(window)
