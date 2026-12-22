from dataclasses import replace
import threading
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from mousebattery import tray as app
from mousebattery import winhid
from mousebattery.gravastar import DpiStage, LightMode, Reading, Receiver, SettingUnavailable, request


WIRED_PATH = r"\\?\HID#VID_3554&PID_F549&MI_03#mouse"


class HidDevices:
    """Independent devices and file handles; removing a device invalidates its handles."""

    def __init__(self):
        self.devices = {"A": "live", "B": "live"}
        self.batteries = {WIRED_PATH: (70, 1)}
        self.addresses = {}
        self.handles = {}
        self.replies = {}
        self.writes = []
        self.next_handle = 100

    def info(self, path):
        if self.devices[path] == "busy":
            raise OSError("Interface busy")
        return dict(path=path, usage_page="FF02", usage="0002", input_length=17, output_length=17)

    def open(self, path, *args):
        self.next_handle += 1
        self.handles[self.next_handle] = path
        return self.next_handle

    def transfer(self, handle, *, data=None, length=0, timeout_ms):
        if data is None:
            return self.replies.pop(handle)
        path = self.handles[handle]
        if path not in self.devices:
            raise OSError("USB receiver unplugged")
        state = self.devices[path]
        cmd = data[1]
        addr = int.from_bytes(data[3:5], "big")
        if cmd == 1:
            payload = bytes([0, 0, 0, 0, 18, int(state != "unsupported")])
        elif cmd == 3:
            payload = bytes([state in ("live", "battery_timeout")]) + self.addresses.get(path, b"")
        elif cmd == 4:
            if state == "battery_timeout":
                raise TimeoutError("No battery report")
            payload = bytes(self.batteries.get(path, (70, 0)))
        elif cmd == 8:
            payload = {2: bytes.fromhex("06 4f 03 52"), 24: bytes.fromhex("2f 2f 00 f7"),
                       160: bytes.fromhex("02 e6 71 ad 02 04 49 01 54")}[addr]
        elif cmd == 7:
            self.writes.append((path, addr))
            payload = data[6:6+data[5]]
        else:
            raise AssertionError(cmd)
        self.replies[handle] = request(cmd, payload, address=addr)
        return len(data)


class ReceiverSessionTest(unittest.TestCase):
    def setUp(self):
        self.hid = HidDevices()
        for name, callback in (
                ("target_paths", lambda: list(self.hid.devices)), ("device_info", self.hid.info),
                ("open_file", self.hid.open), ("close", self.hid.handles.pop),
                ("flush", lambda handle: True), ("transfer", self.hid.transfer)):
            self.enterContext(patch.object(winhid, name, side_effect=callback))

    def test_two_mice_cable_to_radio_keeps_history_identity_and_tray_color(self):
        # The other receiver enumerates first and stays awake throughout.
        self.hid.devices = {"B": "live", "A": "offline", WIRED_PATH: "live"}
        self.hid.addresses = {"B": b"m02", "A": b"m01", WIRED_PATH: b"m01"}
        self.hid.batteries = {"B": (10, 0, 0x0d, 0x98), "A": (80, 0, 0x0f, 0xba),
                              WIRED_PATH: (95, 1, 0x10, 0x22)}
        stopped, refresh = threading.Event(), Mock(wraps=threading.Event())
        clock = [0]
        icon = Mock()
        icon.run.side_effect = lambda setup: setup(icon)
        levels = {0: (99, True), 30: (99, True), 32: (99, False), 34: (99, False),
                  44: (98, False), 64: (96, False)}
        seen = []

        def wait(seconds):
            now = clock[0]
            if now in levels:
                level, charging = levels[now]
                with self.subTest(seconds=now):
                    ink = (168, 199, 174) if charging else (248, 248, 248)
                    self.assertEqual(icon.icon.tobytes(), app.tray_image(level, ink).tobytes())
                    if now in (30, 32):
                        self.assertIn("Mouse asleep", icon.title)
                        self.assertIn("Last reading: 99%", icon.title)
                    else:
                        suffix = " · Charging" if charging else ""
                        self.assertEqual(icon.title, f"GravaStar Mercury M1 · {level}%{suffix}")
                seen.append(now)
            if now >= 64:
                stopped.set()
            clock[0] += seconds
            if clock[0] == 30:
                self.hid.devices[WIRED_PATH] = "battery_timeout"
            if clock[0] == 32:
                del self.hid.devices[WIRED_PATH]
            if clock[0] == 34:
                self.hid.devices["A"] = "live"

        refresh.wait.side_effect = wait
        with (patch.object(app, "TrayIcon", return_value=icon),
              patch.object(app, "threading") as threads,
              patch.object(app.time, "monotonic", side_effect=lambda: clock[0]),
              patch.object(app, "language_preference", return_value="en"),
              patch("mousebattery.windows_theme.appearance", return_value="dark")):
            threads.Event.side_effect = [stopped, refresh]
            app.run_tray()
        self.assertEqual(seen, list(levels))
        self.assertEqual(self.hid.handles, {})

    def test_settings_follow_the_displayed_mouse_and_recheck_before_apply(self):
        self.hid.devices = {"B": "live", "A": "live", WIRED_PATH: "live"}
        self.hid.addresses = {"B": b"bbb", "A": b"aaa", WIRED_PATH: b"aaa"}
        monitor, editor = Receiver(), Receiver()
        self.addCleanup(monitor.close)
        monitor.poll()
        for setting in ("color", "dpi"):
            with self.subTest(setting=setting):
                errors, opened = [], []
                self.hid.addresses["A"] = b"aaa"
                def swap(*args, **kwargs):
                    opened.append(editor.path)
                    self.hid.addresses["A"] = b"bbb"
                    return 2450 if setting == "dpi" else replace(args[0], mode=LightMode.NEON)
                with (patch.object(app, "Receiver", side_effect=[monitor, editor]),
                      patch.object(app, "choose_dpi" if setting == "dpi" else "choose_lighting", swap),
                      patch.object(app, "show_message", side_effect=lambda *a, **kw: errors.append(a))):
                    run_editor(setting, finished=lambda: bool(errors or self.hid.writes))
                self.assertEqual(opened, ["A"])
                self.assertTrue(errors)
                self.assertEqual(self.hid.writes, [])

    def test_only_a_different_or_unidentifiable_receiver_is_available_for_settings(self):
        self.hid.devices = {WIRED_PATH: "live", "B": "live"}
        self.hid.addresses["B"] = b"bbb"
        for wired_address in (b"aaa", bytes(3)):
            with self.subTest(wired_address=wired_address):
                self.hid.addresses[WIRED_PATH] = wired_address
                monitor, editor = Receiver(), Receiver()
                self.addCleanup(monitor.close)
                self.addCleanup(editor.close)
                editor.bind_settings(monitor)
                with self.assertRaises(SettingUnavailable):
                    editor.dpi_stage()
                self.assertIsNone(editor.handle)
        self.assertEqual(self.hid.writes, [])

    def test_poll_switches_from_live_receiver_to_cable_and_back(self):
        self.hid.devices = {"A": "live"}
        monitor = Receiver()
        self.addCleanup(monitor.close)
        self.assertEqual(monitor.poll(), ("live", Reading(70, False)))

        self.hid.devices[WIRED_PATH] = "live"
        self.assertEqual(monitor.poll(), ("live", Reading(70, True)))
        self.assertEqual(list(self.hid.handles.values()), [WIRED_PATH])

        del self.hid.devices[WIRED_PATH]
        self.assertEqual(monitor.poll(), ("live", Reading(70, False)))
        self.assertEqual(list(self.hid.handles.values()), ["A"])

    def test_wired_battery_without_receiver_and_fallback_on_failed_read(self):
        self.hid.devices = {WIRED_PATH: "live"}
        monitor = Receiver()
        self.addCleanup(monitor.close)
        self.assertEqual(monitor.poll(), ("live", Reading(70, True)))
        self.assertEqual(Receiver().connection_state(), "missing")

        self.hid.batteries[WIRED_PATH] = (100, 0)
        self.assertEqual(monitor.poll(), ("live", Reading(100, False)))
        self.hid.devices.update({WIRED_PATH: "battery_timeout", "A": "live"})
        self.assertEqual(monitor.poll(), ("live", Reading(70, False)))
        self.assertEqual(list(self.hid.handles.values()), ["A"])

    def test_skips_inactive_unsupported_and_unavailable_receivers(self):
        for state in ("offline", "unsupported", "busy", "battery_timeout"):
            with self.subTest(state=state):
                self.hid.devices["A"] = state
                receiver = Receiver()
                self.assertEqual(receiver.poll(), ("live", Reading(70, False)))
                self.assertEqual(list(self.hid.handles.values()), ["B"])
                receiver.close()

    def test_removed_mouse_can_be_replaced_despite_an_unrelated_receiver(self):
        for unrelated in ("unsupported", "busy"):
            with self.subTest(unrelated=unrelated):
                self.hid.devices = {"A": "live"}
                self.hid.addresses = {"A": b"aaa", "B": b"bbb"}
                self.hid.batteries["B"] = (24, 0)
                monitor, editor = Receiver(), Receiver()
                self.addCleanup(monitor.close)
                self.addCleanup(editor.close)
                self.assertEqual(monitor.poll(), ("live", Reading(70, False)))
                editor.bind_settings(monitor)
                self.hid.devices = {"C": unrelated, "B": "live"}
                self.assertEqual(monitor.poll(), ("live", Reading(24, False)))
                self.assertEqual((monitor.path, monitor.mouse_address), ("B", b"bbb"))
                with self.assertRaises(SettingUnavailable):
                    editor.lighting()
                self.assertEqual(self.hid.writes, [])

    def test_report_failure_from_selected_mouse_keeps_its_identity(self):
        monitor = Receiver()
        self.addCleanup(monitor.close)
        self.hid.devices = {"A": "live"}
        self.hid.addresses = {"A": b"aaa", "B": b"bbb", WIRED_PATH: b"aaa"}
        monitor.poll()
        self.hid.devices = {"B": "live", WIRED_PATH: "battery_timeout"}
        self.assertEqual(monitor.poll(), ("unavailable", None))
        self.assertEqual(monitor.mouse_address, b"aaa")
        self.hid.devices[WIRED_PATH] = "live"
        self.assertEqual(monitor.poll(), ("live", Reading(70, True)))
        self.assertEqual(monitor.path, WIRED_PATH)

    def test_empty_and_unavailable_receivers_release_all_handles(self):
        for devices, expected in (({}, "missing"), ({"A": "unsupported"}, "unsupported"),
                                  ({"A": "unsupported", "B": "busy"}, "unavailable"),
                                  ({"A": "busy", "B": "offline"}, "offline")):
            with self.subTest(devices=devices):
                self.hid.devices = devices
                self.assertEqual(Receiver().poll(), (expected, None))
                self.assertEqual(self.hid.handles, {})

    def test_monitor_switches_but_editor_stays_bound(self):
        monitor, editor = Receiver(), Receiver()
        monitor.poll()
        initial = editor.dpi_stage()
        self.hid.devices["A"] = "offline"
        self.assertEqual(monitor.poll(), ("live", Reading(70, False)))
        self.assertEqual(monitor.path, "B")
        del self.hid.devices["A"]
        with self.assertRaises(OSError):
            editor.set_dpi(initial, 2450)
        self.assertEqual(self.hid.writes, [])
        monitor.close()
        editor.close()
        self.assertEqual(self.hid.handles, {})

    def test_unplug_while_either_editor_is_open_cannot_write_to_replacement(self):
        for setting in ("dpi", "color"):
            with self.subTest(setting=setting):
                self.hid.devices = {"A": "live"}
                shown, errors = [], []
                def swap(current, *args, **kwargs):
                    shown.append(current)
                    self.hid.devices = {"B": "live"}
                    return 2450 if setting == "dpi" else replace(current, mode=LightMode.FIXED)
                with patch.object(app, "choose_dpi" if setting == "dpi" else "choose_lighting", swap), \
                     patch.object(app, "show_message", side_effect=lambda title, msg, **kw: errors.append(msg)):
                    run_editor(setting, finished=lambda: bool(errors or self.hid.writes))
                self.assertEqual(len(shown), 1)
                self.assertEqual(len(errors), 1)
                self.assertEqual(self.hid.writes, [])
                self.assertEqual(self.hid.handles, {})


def run_editor(setting, finished, tick=lambda icon: None):
    """Drive real Tk timers and tray menu callbacks without a system tray or hardware."""
    root = tk.Tcl()
    icon = Mock(ui_root=root)
    icon.on_ui.side_effect = lambda fn, *args: root.after(0, fn, *args)
    def make_icon(name, image, title, menu):
        icon.menu = menu
        def run(setup):
            menu.items[2 if setting == "dpi" else 1](icon)
            def pump():
                nonlocal pending
                tick(icon)
                other_item = menu.items[1 if setting == "dpi" else 2]
                if finished() and (other_item.enabled or icon.stop.called):
                    root.setvar("editor_done", "yes")
                else:
                    pending = root.after(10, pump)
            pending = root.after(10, pump)
            timeout = root.after(3000, lambda: root.setvar("editor_done", "timeout"))
            root.eval("vwait editor_done")
            root.after_cancel(pending)
            root.after_cancel(timeout)
            if root.getvar("editor_done") == "timeout":
                raise AssertionError("Settings editor timed out")
        icon.run.side_effect = run
        return icon
    with patch.object(app, "TrayIcon", make_icon):
        app.run_tray()


class SettingsWorkerTest(unittest.TestCase):
    def test_ui_can_dispatch_events_during_read_and_write(self):
        device = Mock()
        read, write = threading.Event(), threading.Event()
        allow_read, allow_write = threading.Event(), threading.Event()
        saved = threading.Event()
        threads, chosen_on = [], []
        def read_setting():
            threads.append(threading.get_ident())
            read.set()
            if not allow_read.wait(1):
                raise AssertionError("UI stalled during read")
            return DpiStage(3, 2400)
        def write_setting(current, dpi):
            threads.append(threading.get_ident())
            write.set()
            if not allow_write.wait(1):
                raise AssertionError("UI stalled during write")
            saved.set()
        def choose(*args, **kwargs):
            chosen_on.append(threading.get_ident())
            return 2450
        def tick(icon):
            if read.is_set():
                allow_read.set()
            if write.is_set():
                allow_write.set()
        device.dpi_stage.side_effect = read_setting
        device.set_dpi.side_effect = write_setting
        with patch.object(app, "Receiver", return_value=device), patch.object(app, "choose_dpi", choose):
            run_editor("dpi", saved.is_set, tick)
        self.assertEqual(chosen_on, [threading.get_ident()])
        self.assertEqual(len(threads), 2)
        self.assertNotIn(threading.get_ident(), threads)
        device.set_dpi.assert_called_once_with(DpiStage(3, 2400), 2450)

    def test_exit_during_read_discards_late_result(self):
        entered, release, exited = threading.Event(), threading.Event(), threading.Event()
        device = Mock()
        def read():
            entered.set()
            if not release.wait(1):
                raise AssertionError("Exit could not be handled")
            return DpiStage(3, 2400)
        def tick(icon):
            if entered.is_set() and not release.is_set():
                icon.stop.side_effect = exited.set
                icon.menu.items[-1](icon)
                release.set()
        device.dpi_stage.side_effect = read
        with patch.object(app, "Receiver", return_value=device), patch.object(app, "choose_dpi") as choose:
            run_editor("dpi", exited.is_set, tick)
        choose.assert_not_called()
        device.set_dpi.assert_not_called()
        device.close.assert_called()
