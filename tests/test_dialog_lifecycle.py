import ctypes
from ctypes import wintypes
import gc
import tkinter as tk
from tkinter import ttk
import unittest
import weakref
from unittest.mock import Mock, patch

from mousebattery import color_picker
from mousebattery import dialogs
from mousebattery import tray as app
from mousebattery.gravastar import Lighting, LightMode, LightingUnavailable
from mousebattery.language import LANGUAGES


class DialogLifecycleTest(unittest.TestCase):
    def test_picker_discards_draft_on_cancel_and_returns_color_on_apply(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        strings = LANGUAGES["en"]
        original = Lighting(LightMode.BREATH, bytes.fromhex("81acad"), 7)
        for draft, action, expected in (("#123456", strings.cancel, None),
                                        ("#12", strings.cancel, None),
                                        ("#123456", strings.apply, Lighting(LightMode.BREATH, bytes.fromhex("123456"), 7))):
            with self.subTest(draft=draft, action=action):
                closed_by_click = []

                def present(window, on_theme):
                    def click():
                        panel, = window.winfo_children()
                        frame, buttons = [w for w in panel.winfo_children() if isinstance(w, ttk.Frame)]
                        entry = next(w for w in frame.winfo_children() if isinstance(w, ttk.Entry))
                        entry.delete(0, "end")
                        entry.insert(0, draft)
                        button = next(w for w in buttons.winfo_children() if w["text"] == action)
                        button.event_generate("<ButtonPress-1>", x=5, y=5)
                        button.event_generate("<ButtonRelease-1>", x=5, y=5)
                        closed_by_click.append(not window.winfo_exists())

                    window.after(120, click)
                    timeout = root.after(1500, window.destroy)
                    try:
                        dialogs.show_dialog(window, on_theme)
                    finally:
                        root.after_cancel(timeout)

                result = color_picker.choose_lighting(original, strings, present=present, master=root)
                self.assertEqual(closed_by_click, [True])
                self.assertEqual(result, expected)

    def test_effect_selector_hides_rgb_and_discards_unused_hex_draft(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        strings = LANGUAGES["ru"]
        original = Lighting(LightMode.NEON, bytes.fromhex("9bb8d7"), 4)

        for save in (True, False):
            def present(window, on_theme):
                window.deiconify()
                window.update()
                panel, = window.winfo_children()
                modes = next(w for w in panel.winfo_children() if isinstance(w, ttk.Combobox))
                frame, buttons = [w for w in panel.winfo_children() if isinstance(w, ttk.Frame)]
                apply, cancel = buttons.winfo_children()
                self.assertEqual(modes.get(), "Неон")
                self.assertFalse(frame.winfo_ismapped())

                def choose(mode):
                    modes.current(mode)
                    modes.event_generate("<<ComboboxSelected>>")
                    window.update()

                choose(LightMode.FIXED)
                self.assertTrue(frame.winfo_ismapped())
                entry = next(w for w in frame.winfo_children() if isinstance(w, ttk.Entry))
                self.assertEqual(entry.get(), "#9BB8D7")
                entry.delete(0, "end")
                self.assertTrue(apply.instate(["disabled"]))
                choose(LightMode.RAINBOW)
                self.assertFalse(frame.winfo_ismapped())
                self.assertTrue(apply.instate(["!disabled"]))
                (apply if save else cancel).invoke()

            with self.subTest(save=save):
                result = color_picker.choose_lighting(original, strings, present=present, master=root)
                self.assertEqual(result, Lighting(LightMode.RAINBOW, original.rgb, 4) if save else None)

    def test_brightness_slider_applies_cancels_and_disables_when_off(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        original = Lighting(LightMode.RAINBOW, bytes.fromhex("9bb8d7"), 4)
        for action, expected in (("save", Lighting(original.mode, original.rgb, 8)),
                                 ("off", Lighting(LightMode.OFF, original.rgb, 4)),
                                 ("cancel", None)):
            def present(window, on_theme):
                window.deiconify()
                window.update()
                panel, = window.winfo_children()
                slider = next(w for w in panel.winfo_children() if isinstance(w, ttk.Scale))
                modes = next(w for w in panel.winfo_children() if isinstance(w, ttk.Combobox))
                apply, cancel = panel.winfo_children()[-1].winfo_children()
                self.assertEqual(slider.get(), 4)
                self.assertTrue(slider.instate(["!disabled"]))
                slider.set(7.8)
                self.assertEqual(slider.get(), 8)
                if action == "off":
                    modes.current(LightMode.OFF)
                    modes.event_generate("<<ComboboxSelected>>")
                    self.assertTrue(slider.instate(["disabled"]))
                (cancel if action == "cancel" else apply).invoke()

            with self.subTest(action=action):
                self.assertEqual(color_picker.choose_lighting(original, LANGUAGES["en"], present=present, master=root),
                                 expected)

    def test_off_shows_retained_brightness_and_keeps_the_draft_for_enabled_effects(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        original = Lighting(LightMode.FIXED, bytes.fromhex("9bb8d7"), 5)

        def present(window, on_theme):
            window.deiconify()
            window.update()
            panel, = window.winfo_children()
            controls = panel.winfo_children()
            slider = next(w for w in controls if isinstance(w, ttk.Scale))
            modes = next(w for w in controls if isinstance(w, ttk.Combobox))
            readout = next(w for w in controls if isinstance(w, ttk.Label) and w.cget("text") == "5 / 10")
            slider.set(8)
            for mode, expected in ((LightMode.OFF, 5), (LightMode.NEON, 8), (LightMode.OFF, 5)):
                modes.current(mode)
                modes.event_generate("<<ComboboxSelected>>")
                self.assertEqual((slider.get(), readout.cget("text")), (expected, f"{expected} / 10"))
                self.assertEqual(slider.instate(["disabled"]), mode == LightMode.OFF)
            apply, _ = controls[-1].winfo_children()
            apply.invoke()

        chosen = color_picker.choose_lighting(original, LANGUAGES["en"], present=present, master=root)
        self.assertEqual(chosen, Lighting(LightMode.OFF, original.rgb, 5))

    def test_expanding_palette_keeps_both_buttons_in_the_monitor_work_area(self):
        work = wintypes.RECT()
        self.assertTrue(ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(work), 0))
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)

        def present(window, on_theme):
            panel, = window.winfo_children()
            modes = next(w for w in panel.winfo_children() if isinstance(w, ttk.Combobox))
            buttons = panel.winfo_children()[-1].winfo_children()
            window.deiconify()
            window.update()
            # Place the compact editor just above the primary monitor's taskbar.
            window.geometry(f"+{work.left + 40}+{work.bottom - window.winfo_height() - 60}")
            window.update()
            for button in buttons:
                self.assertLessEqual(button.winfo_rooty() + button.winfo_height(), work.bottom)
            compact_x = window.winfo_rootx()
            modes.current(LightMode.FIXED)
            modes.event_generate("<<ComboboxSelected>>")
            window.update()
            self.assertEqual(window.winfo_rootx(), compact_x)
            for button in buttons:
                self.assertGreaterEqual(button.winfo_rooty(), work.top)
                self.assertLessEqual(button.winfo_rooty() + button.winfo_height(), work.bottom)
            buttons[-1].invoke()

        original = Lighting(LightMode.NEON, bytes.fromhex("9bb8d7"), 4)
        self.assertIsNone(color_picker.choose_lighting(original, LANGUAGES["en"], present=present, master=root))

    def test_closed_pickers_are_released(self):
        roots = []

        def open_and_cancel(title, master):
            window = dialogs.dialog_window(title, master)
            roots.append(weakref.ref(window))
            window.after(150, window.destroy)
            return window

        with patch.object(color_picker, "dialog_window", new=open_and_cancel):
            for _ in range(3):
                original = Lighting(LightMode.FIXED, bytes.fromhex("81acad"), 3)
                self.assertIsNone(color_picker.choose_lighting(original, LANGUAGES["en"]))
        gc.collect()
        self.assertTrue(all(root() is None for root in roots))

    def test_exit_closes_dialog_before_stopping_tray(self):
        for offline in (False, True):
            with self.subTest(offline=offline):
                self.check_exit(offline)

    def check_exit(self, offline):
        root = tk.Tk()
        root.withdraw()
        windows = []
        calls = []
        make_window = dialogs.dialog_window
        receiver = Mock()
        receiver.lighting.return_value = Lighting(LightMode.BREATH, bytes.fromhex("81acad"), 5)
        if offline:
            receiver.lighting.side_effect = LightingUnavailable("offline")
        icon = Mock()

        def open_and_exit(title, master):
            window = make_window(title, master)
            windows.append(window)
            window.after(150, lambda: icon.menu.items[-1](icon))
            timeout = window.after(900, window.destroy)  # Bound the test if Exit fails.
            window.bind("<Destroy>", lambda e: window.after_cancel(timeout) if e.widget is window else None)
            return window

        def make_icon(name, image, title, menu):
            icon.menu = menu
            icon.ui_root = root
            icon.on_ui.side_effect = lambda callback, *args: root.after(0, callback, *args)
            def run(setup):
                menu.items[1](icon)
                root.mainloop()
            icon.run.side_effect = run
            def stop():
                # destroy() clears the widget tree, even for a withdrawn window.
                calls.append(bool(windows[-1].children))
                root.after(0, root.quit)
            icon.stop.side_effect = stop
            return icon

        module = dialogs if offline else color_picker
        timeout = root.after(3000, root.quit)
        try:
            with patch.object(module, "dialog_window", new=open_and_exit), \
                 patch.object(app, "TrayIcon", new=make_icon), patch.object(app, "Receiver", return_value=receiver):
                app.run_tray()
        finally:
            root.after_cancel(timeout)
            root.destroy()
        self.assertEqual(calls, [False], "Tray stopped while a dialog still owned widgets")
        receiver.set_lighting.assert_not_called()
