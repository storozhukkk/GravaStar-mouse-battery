"""Start MouseBattery at sign-in for the current Windows user."""

from pathlib import Path
import sys
import winreg


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "GravaStar.MouseBattery"

class StartupPathTooLong(ValueError):
    pass


def startup_command():
    executable = Path(sys.executable)
    if getattr(sys, "frozen", False):
        # PyInstaller extracts support files elsewhere. Register the portable exe.
        return f'"{executable}"'
    pythonw = executable.with_name("pythonw.exe")
    script = Path(__file__).resolve().parents[1] / "mouse_battery.py"
    return f'"{pythonw}" "{script}"'


def is_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, kind = winreg.QueryValueEx(key, VALUE_NAME)
    except FileNotFoundError:
        return False
    return kind == winreg.REG_SZ and value.casefold() == startup_command().casefold()


def set_enabled(enabled):
    if enabled:
        command = startup_command()
        if len(command.encode("utf-16-le")) // 2 > 260:
            raise StartupPathTooLong()
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, access=winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, command)
    else:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, access=winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, VALUE_NAME)
        except FileNotFoundError:
            pass
