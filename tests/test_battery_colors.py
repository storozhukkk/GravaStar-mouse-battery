import unittest
from unittest.mock import Mock, patch

from mousebattery import tray, windows_theme
from mousebattery.gravastar import Reading


class BatteryColorTest(unittest.TestCase):
    def test_monitor_changes_the_rendered_icon_as_charge_crosses_thresholds(self):
        receiver = Mock()
        frames = []

        def make_tray(name, image, title, menu):
            icon = Mock(icon=image, title=title)

            def readings():
                for percent in (11, 10, 5, 11):
                    yield "live", Reading(percent, False)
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
        self.assertEqual(opaque_colors, [
            {(248, 248, 248)}, {(255, 213, 79)}, {(255, 117, 117)}, {(248, 248, 248)},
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
