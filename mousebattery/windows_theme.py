"""Use the Windows shell theme for tray menus and the app theme for dialogs."""

import ctypes
from ctypes import wintypes
from functools import lru_cache
import sys
import winreg


class HighContrast(ctypes.Structure):
    _fields_ = [("size", wintypes.UINT), ("flags", wintypes.DWORD), ("scheme", wintypes.LPWSTR)]


def appearance(*, taskbar=False):
    contrast = HighContrast(size=ctypes.sizeof(HighContrast))
    if (ctypes.windll.user32.SystemParametersInfoW(0x42, contrast.size, ctypes.byref(contrast), 0)
            and contrast.flags & 1):
        return "contrast"
    setting = "SystemUsesLightTheme" if taskbar else "AppsUseLightTheme"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            light, _ = winreg.QueryValueEx(key, setting)
    except OSError:
        light = not taskbar
    return "light" if light else "dark"


def taskbar_ink(percent=None, *, charging=False):
    theme = appearance(taskbar=True)
    if theme == "contrast":
        color = ctypes.windll.user32.GetSysColor(8)  # COLOR_WINDOWTEXT
        return color & 255, (color >> 8) & 255, (color >> 16) & 255
    if percent is not None:
        if charging:
            return (80, 110, 87) if theme == "light" else (168, 199, 174)
        if percent <= 5:
            return (196, 43, 28) if theme == "light" else (255, 117, 117)
        if percent <= 10:
            return (128, 99, 0) if theme == "light" else (255, 213, 79)
    return (32, 32, 32) if theme == "light" else (248, 248, 248)


@lru_cache(maxsize=1)
def set_menu_theme(theme):
    # SetPreferredAppMode / FlushMenuThemes on Windows 10 1903 and later.
    # Earlier builds use a different signature for ordinal 135.
    if sys.getwindowsversion().build >= 18362:
        dll = ctypes.windll.uxtheme
        try:
            set_mode, flush = dll[135], dll[136]
        except AttributeError:
            return
        set_mode.argtypes = [ctypes.c_int]
        flush.argtypes = []
        flush.restype = None
        set_mode({"contrast": 0, "dark": 2, "light": 3}[theme])
        flush()


def theme_title_bar(hwnd, dark):
    if sys.getwindowsversion().build >= 17763:
        set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
        enabled = wintypes.BOOL(dark)
        attribute = 20 if sys.getwindowsversion().build >= 18985 else 19
        set_attribute(wintypes.HWND(hwnd), attribute, ctypes.byref(enabled), ctypes.sizeof(enabled))
