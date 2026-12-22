import threading
import unittest
from unittest.mock import Mock, patch

from mousebattery import tray, windows_theme
from mousebattery.gravastar import Reading, battery_level


class BatteryColorTest(unittest.TestCase):
    def test_unplug_keeps_displayed_level_but_changes_color_and_tooltip(self):
        # Fresh reports captured on the same M1, before and after unplugging.
        wired = battery_level(bytes.fromhex("08 04 00 00 00 02 5f 01 10 22 00 00 00 00 00 00 b5"))
        wireless = battery_level(bytes.fromhex("08 04 00 00 00 02 50 00 0f ba 00 00 00 00 00 00 2e"))
        clock = [0]
        stopped, refresh = threading.Event(), Mock(wraps=threading.Event())
        receiver, icon = Mock(), Mock()
        receiver.poll.side_effect = [("live", wired), ("live", wireless), ("live", wireless)]
        frames = []

        def wait(seconds):
            if clock[0] in (0, 30, 40, 60):
                frames.append((icon.title, icon.icon.tobytes()))
            if clock[0] >= 60:
                stopped.set()
            clock[0] += seconds

        icon.run.side_effect = lambda setup: setup(icon)
        refresh.wait.side_effect = wait
        with (patch.object(tray, "TrayIcon", return_value=icon),
              patch.object(tray, "Receiver", return_value=receiver),
              patch.object(tray, "threading") as threads,
              patch.object(tray.time, "monotonic", side_effect=lambda: clock[0]),
              patch.object(tray, "language_preference", return_value="en"),
              patch.object(windows_theme, "appearance", return_value="dark")):
            threads.Event.side_effect = [stopped, refresh]
            tray.run_tray()
        expected = [(99, True), (99, False), (98, False), (96, False)]
        self.assertEqual(receiver.poll.call_count, 3)
        for (title, pixels), (level, charging) in zip(frames, expected, strict=True):
            with self.subTest(level=level, charging=charging):
                self.assertEqual(title, f"GravaStar Mercury M1 · {level}%" + (" · Charging" if charging else ""))
                ink = (168, 199, 174) if charging else (248, 248, 248)
                self.assertEqual(pixels, tray.tray_image(level, ink).tobytes())

    def assert_rendered_inks(self, steps):
        receiver = Mock()
        frames = []

        def make_tray(name, image, title, menu):
            icon = Mock(icon=image, title=title)

            def readings():
                for reading, _ in steps:
                    yield "live", reading
                    # The monitor has published this reading's image before polling again.
                    frames.append(icon.icon.copy())
                menu.items[-1](icon)  # Exit the monitor after the last frame.
                yield "missing", None

            receiver.poll.side_effect = readings()
            icon.run.side_effect = lambda setup: setup(icon)
            return icon

        with (
            patch.object(tray, "TrayIcon", side_effect=make_tray),
            patch.object(tray, "Receiver", return_value=receiver),
            patch.object(tray, "POLL_INTERVAL", 0),
            patch.object(windows_theme, "appearance", return_value="dark"),
        ):
            tray.run_tray()

        opaque_colors = [
            {rgba[:3] for _, rgba in frame.getcolors(frame.width * frame.height) if rgba[3] == 255}
            for frame in frames
        ]
        self.assertEqual(opaque_colors, [{ink} for _, ink in steps])

    def test_monitor_changes_the_rendered_icon_as_charge_crosses_thresholds(self):
        self.assert_rendered_inks([
            (Reading(11, False), (248, 248, 248)),
            (Reading(10, False), (255, 213, 79)),
            (Reading(5, False), (255, 117, 117)),
            (Reading(11, False), (248, 248, 248)),
        ])

    def test_monitor_recolors_the_same_number_when_charging_changes(self):
        green = (168, 199, 174)
        self.assert_rendered_inks([
            (Reading(5, False), (255, 117, 117)),
            (Reading(5, True), green),
            (Reading(5, False), (255, 117, 117)),
            (Reading(10, True), green),
            (Reading(10, False), (255, 213, 79)),
            (Reading(50, True), green),
            (Reading(50, False), (248, 248, 248)),
        ])

    def test_thresholds_on_light_and_dark_taskbars(self):
        for theme, normal, yellow, red in (
            ("light", (32, 32, 32), (128, 99, 0), (196, 43, 28)),
            ("dark", (248, 248, 248), (255, 213, 79), (255, 117, 117)),
        ):
            with self.subTest(theme=theme), patch.object(windows_theme, "appearance", return_value=theme):
                levels = (None, 100, 11, 10, 6, 5, 0, 5, 6, 10, 11, None)
                self.assertEqual(
                    [windows_theme.taskbar_ink(level) for level in levels],
                    [normal, normal, normal, yellow, yellow, red, red, red, yellow, yellow, normal, normal],
                )

    def test_high_contrast_respects_the_system_text_color(self):
        with (
            patch.object(windows_theme, "appearance", return_value="contrast"),
            patch.object(windows_theme.ctypes.windll.user32, "GetSysColor", return_value=0x563412),
        ):
            for level in (None, 0, 5, 10, 11):
                self.assertEqual(windows_theme.taskbar_ink(level), (0x12, 0x34, 0x56))
                self.assertEqual(windows_theme.taskbar_ink(level, charging=True), (0x12, 0x34, 0x56))

    def test_charging_ink_on_both_taskbars_requires_a_visible_percentage(self):
        for theme, green, neutral in (
            ("light", (80, 110, 87), (32, 32, 32)),
            ("dark", (168, 199, 174), (248, 248, 248)),
        ):
            with self.subTest(theme=theme), patch.object(windows_theme, "appearance", return_value=theme):
                for level in (0, 5, 10, 50, 100):
                    self.assertEqual(windows_theme.taskbar_ink(level, charging=True), green)
                self.assertEqual(windows_theme.taskbar_ink(None, charging=True), neutral)
