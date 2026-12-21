# GravaStar-mouse-battery

See your GravaStar Mercury M1’s battery percentage in the Windows system tray. Hover over the number for the mouse name and charging status, or right-click to adjust sensitivity and lighting.

**[Download MouseBattery.exe for Windows x64](https://github.com/storozhukkk/GravaStar-mouse-battery/releases/latest/download/MouseBattery.exe)** · [Release notes](https://github.com/storozhukkk/GravaStar-mouse-battery/releases/latest)

![The Windows system tray showing 55 beside the hidden-icons arrow](docs/screenshots/tray.png)

## Getting started

1. Connect the Mercury M1 using its 2.4 GHz USB receiver. The tested receiver has USB ID `3554:F548`.
2. Save `MouseBattery.exe` in the folder where you want to keep it and double-click it. The portable EXE includes its Python runtime.
3. Move the mouse to wake it. If the icon is hidden, open the tray overflow with the arrow and drag the number onto the taskbar.

To start the widget at sign-in, right-click the number and choose **Start with Windows**. If you move the EXE later, launch it from its new folder and enable that option again.

## Mouse settings

Right-click the tray icon to open either window. Each window starts with the mouse’s current setting. **Apply** saves your edit and checks the value reported by the mouse. **Cancel** discards it.

| Mouse lighting color | Mouse sensitivity (DPI) |
| --- | --- |
| ![Lighting window with a color field, hue strip, RGB sliders and HEX input](docs/screenshots/lighting.png) | ![Sensitivity window showing stage 4 at 2400 DPI, with a numeric input and slider](docs/screenshots/dpi.png) |
| Pick a color, adjust the RGB channels or enter a HEX value. Works with the **Fixed Color** and **Single Color Breath** effects. | Drag the slider or type a value from **50 to 26,000 DPI** in steps of 50. Only the active DPI stage changes. |

## Battery readings and appearance

- The widget checks the battery every 30 seconds. Click the icon to refresh immediately.
- The tray number turns yellow at **6–10%** and red at **0–5%**. Above 10% it uses the normal taskbar text color. Windows high-contrast mode uses the system text color at every level.
- If the mouse sleeps or misses a reading, the tooltip shows the last percentage and its timestamp. The number stays on the icon for up to a minute after the last reading, then turns into a dash. Unplugging the receiver clears the reading once the widget detects it.
- The icon and its menu follow the Windows taskbar theme. The settings windows follow the Windows app theme.
- The interface follows the Windows display language. The **Language** menu also lets you choose English, Ukrainian, Russian, German or Spanish.

## Development

Use 64-bit Python 3.11 on Windows. From the repository root, run the following commands in PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\scripts\build.ps1 -Python .\.venv\Scripts\python.exe
```

The build produces `dist\MouseBattery.exe`. To run directly from source, use `.\.venv\Scripts\python.exe .\mouse_battery.py`.

The EXE includes [the third-party notices](docs/THIRD-PARTY-NOTICES.txt). Run `.\dist\MouseBattery.exe --help` from the repository root to see the command-line options. If standard output is unavailable, the widget shows the help in a window.

| Directory | Contents |
| --- | --- |
| [mousebattery/](mousebattery/) | Tray UI, settings windows and USB receiver support |
| [tests/](tests/) | Device, settings and window lifecycle tests |
| [scripts/](scripts/) | Windows build script |
| [docs/](docs/) | Screenshots and [third-party notices](docs/THIRD-PARTY-NOTICES.txt) |

## Contributing

Have an idea for improving the widget? Feel free to [open an issue](https://github.com/storozhukkk/GravaStar-mouse-battery/issues/new) or [send a pull request](https://github.com/storozhukkk/GravaStar-mouse-battery/compare).

Created by Vadym Storozhukk and GPR Astra 6.2 <3
