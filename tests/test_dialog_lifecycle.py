import gc
import tkinter as tk
from tkinter import ttk
import unittest
import weakref
from unittest.mock import Mock, patch

from mousebattery import color_picker
from mousebattery import dialogs
from mousebattery import tray as app
from mousebattery.gravastar import LightingUnavailable
from mousebattery.language import LANGUAGES


class DialogLifecycleTest(unittest.TestCase):
    def test_picker_discards_draft_on_cancel_and_returns_color_on_apply(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        strings = LANGUAGES["en"]
        original = bytes.fromhex("81acad")
        for draft, action, expected in (("#123456", strings.cancel, None),
                                        ("#12", strings.cancel, None),
                                        ("#123456", strings.apply, bytes.fromhex("123456"))):
            with self.subTest(draft=draft, action=action):
                closed_by_click = []

                def present(window, on_theme):
                    def click():
                        frame, = window.winfo_children()
                        entry = next(w for w in frame.winfo_children() if isinstance(w, ttk.Entry))
                        entry.delete(0, "end")
                        entry.insert(0, draft)
                        buttons = next(w for w in frame.winfo_children() if isinstance(w, ttk.Frame))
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

                result = color_picker.choose_color(original, strings, present=present, master=root)
                self.assertEqual(closed_by_click, [True])
                self.assertEqual(result, expected)

    def test_closed_pickers_are_released(self):
        roots = []

        def open_and_cancel(title, master):
            window = dialogs.dialog_window(title, master)
            roots.append(weakref.ref(window))
            window.after(150, window.destroy)
            return window

        with patch.object(color_picker, "dialog_window", new=open_and_cancel):
            for _ in range(3):
                self.assertIsNone(color_picker.choose_color(bytes.fromhex("81acad"), LANGUAGES["en"]))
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
        receiver.light_color.return_value = bytes.fromhex("81acad")
        if offline:
            receiver.light_color.side_effect = LightingUnavailable("offline")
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
        receiver.set_light_color.assert_not_called()
