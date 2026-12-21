import io
import sys
import unittest
from unittest.mock import patch

from mousebattery import tray


class CommandLineTest(unittest.TestCase):
    def invoke(self, option, code, *, stdout=None, stderr=None):
        with (
            patch.multiple(sys, argv=["MouseBattery.exe", option], stdout=stdout, stderr=stderr),
            patch.object(tray, "show_message") as dialog,
            self.assertRaises(SystemExit) as result,
        ):
            tray.main()
        self.assertEqual(result.exception.code, code)
        return dialog

    def test_windowed_help_and_errors_show_one_dialog_and_exit(self):
        for option, code, expected in (("--help", 0, "Write diagnostic status changes"),
                                       ("--unknown", 2, "--unknown")):
            with self.subTest(option=option):
                dialog = self.invoke(option, code)
                dialog.assert_called_once()
                message = dialog.call_args.args[1]
                self.assertIn("usage: MouseBattery.exe", message)
                self.assertIn(expected, message)

    def test_redirected_stream_receives_output_even_if_other_stream_is_missing(self):
        for option, stream, code in (("-h", "stdout", 0), ("--unknown", "stderr", 2)):
            with self.subTest(option=option):
                output = io.StringIO()
                dialog = self.invoke(option, code, **{stream: output})
                self.assertIn("usage: MouseBattery.exe", output.getvalue())
                dialog.assert_not_called()
