import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import Mock, patch

from mousebattery import tray as app
from mousebattery import sensitivity
from mousebattery.dialogs import dialog_window
from mousebattery.gravastar import DpiStage, Receiver, SettingUnavailable
from mousebattery.language import LANGUAGES


class DpiReportTest(unittest.TestCase):
    def setUp(self):
        self.receiver = Receiver()
        self.active = DpiStage(3, 2400)
        # Count, index and the active stage captured from the user's Mercury M1.
        self.blocks = {2: bytes.fromhex("06 4f 03 52"), 24: bytes.fromhex("2f 2f 00 f7")}
        self.writes = []
        self.accept = True
        self.online = patch.object(self.receiver, "connection_state", return_value="live").start()
        patch("mousebattery.winhid.flush", return_value=True).start()
        patch("mousebattery.winhid.transfer", side_effect=self.transfer).start()
        self.addCleanup(patch.stopall)

    def transfer(self, handle, *, data=None, length=0, timeout_ms):
        if data is None:
            return self.reply
        address = int.from_bytes(data[3:5], "big")
        self.assertEqual(data[5], 4)
        self.assertEqual(sum(data) & 255, 0x55)
        response = bytearray(data)
        if data[1] == 7:
            self.assertEqual(address, 24)
            self.writes.append(data[6:10])
            if self.accept:
                self.blocks[address] = data[6:10]
        else:
            self.assertEqual(data[1], 8)
            response[6:10] = self.blocks[address]
            response[-1] = (0x55 - sum(response[:-1])) & 255
        self.reply = bytes(response)
        return len(data)

    def test_applies_only_active_stage_and_reads_it_back(self):
        for dpi, expected in ((50, "00000055"), (12850, "00004411"), (26000, "070788bf")):
            previous = self.receiver.dpi_stage()
            self.receiver.set_dpi(previous, dpi)
            self.assertEqual(self.writes[-1].hex(), expected)
            self.assertEqual(self.receiver.dpi_stage(), DpiStage(3, dpi))
        self.assertEqual(self.blocks[2].hex(), "064f0352")

    def test_rejects_stale_or_invalid_settings_without_writing(self):
        self.receiver.set_dpi(self.active, 2400)
        for value in (0, 51, 26050, 50.5):
            with self.assertRaises(ValueError):
                self.receiver.set_dpi(self.active, value)
        with self.assertRaises(SettingUnavailable):
            self.receiver.set_dpi(DpiStage(2, 2400), 2450)
        with self.assertRaises(SettingUnavailable):
            self.receiver.set_dpi(DpiStage(3, 2450), 2500)
        self.blocks[24] = bytes.fromhex("2f 2f 00 00")
        with self.assertRaises(ValueError):
            self.receiver.set_dpi(self.active, 2450)
        self.online.return_value = "offline"
        with self.assertRaises(SettingUnavailable):
            self.receiver.set_dpi(self.active, 2450)
        self.assertEqual(self.writes, [])

    def test_echo_does_not_confirm_write(self):
        self.accept = False
        with self.assertRaises(ValueError):
            self.receiver.set_dpi(self.active, 2450)


class DpiMenuTest(unittest.TestCase):
    def test_manual_input_validation_and_slider_sync(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)

        def present(window):
            window.deiconify()
            window.update()
            frame, = window.winfo_children()
            row, = (w for w in frame.winfo_children() if isinstance(w, ttk.Frame))
            entry = next(w for w in row.winfo_children() if isinstance(w, ttk.Entry))
            slider = next(w for w in frame.winfo_children() if isinstance(w, ttk.Scale))
            apply = next(w for w in frame.winfo_children() if isinstance(w, ttk.Button) and w["text"] == "Apply")
            self.assertEqual(entry.get(), "2400")
            entry.focus_force()
            window.update()
            for text in ("", "49", "75", "26050", "12.5", "abc", "9" * 5000):
                with self.subTest(text=text[:10]):
                    entry.delete(0, tk.END)
                    entry.insert(0, text)
                    entry.event_generate("<Return>")
                    self.assertTrue(window.winfo_exists())
                    self.assertTrue(apply.instate(["disabled"]))
                    self.assertEqual(entry.get(), text)
            for dpi in (50, 26000, 1600):
                entry.delete(0, tk.END)
                entry.insert(0, str(dpi))
                self.assertTrue(apply.instate(["!disabled"]))
                self.assertEqual(slider.get() * 50, dpi)
            entry.insert(tk.END, "x")
            slider.event_generate("<<NextChar>>")
            self.assertEqual(entry.get(), "1650")
            entry.event_generate("<Return>")
            self.assertFalse(window.winfo_exists())

        self.assertEqual(sensitivity.choose_dpi(DpiStage(3, 2400), LANGUAGES["en"],
                                                present=present, master=root), 1650)

    def test_edit_and_cancel_or_apply_from_tray(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        for apply in (False, True):
            with self.subTest(apply=apply):
                receiver, icon = Mock(), Mock()
                receiver.dpi_stage.return_value = DpiStage(3, 2400)
                observed = []

                def make_window(title, master):
                    window = dialog_window(title, master)
                    def move_slider():
                        frame, = window.winfo_children()
                        widgets = frame.winfo_children()
                        slider = next(w for w in widgets if isinstance(w, ttk.Scale))
                        observed.append(slider.get())
                        row = next(w for w in widgets if isinstance(w, ttk.Frame))
                        entry = next(w for w in row.winfo_children() if isinstance(w, ttk.Entry))
                        entry.delete(0, tk.END)
                        entry.insert(0, "1850")
                        label = LANGUAGES["en"].apply if apply else LANGUAGES["en"].cancel
                        next(w for w in widgets if isinstance(w, ttk.Button) and w["text"] == label).invoke()
                    window.after(150, move_slider)
                    return window

                def run_icon(name, image, title, menu):
                    icon.ui_root = root
                    icon.on_ui.side_effect = lambda callback, *args: root.after(0, callback, *args)
                    item = next(item for item in menu.items if item.text == "Mouse sensitivity (DPI)…")
                    def run(setup):
                        item(icon)
                        def check_finished():
                            if observed and menu.items[1].enabled:
                                root.quit()
                            else:
                                root.after(20, check_finished)
                        root.after(20, check_finished)
                        root.mainloop()
                    icon.run.side_effect = run
                    return icon

                timeout = root.after(2500, root.quit)
                try:
                    with patch.object(app, "Receiver", return_value=receiver), \
                         patch.object(app, "TrayIcon", run_icon), patch.object(app, "language_preference", return_value="en"), \
                         patch.object(sensitivity, "dialog_window", make_window):
                        app.run_tray()
                finally:
                    root.after_cancel(timeout)
                self.assertEqual(observed, [48])
                if apply:
                    receiver.set_dpi.assert_called_once_with(DpiStage(3, 2400), 1850)
                else:
                    receiver.set_dpi.assert_not_called()
