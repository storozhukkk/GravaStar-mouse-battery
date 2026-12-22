# GravaStar-mouse-battery

See your GravaStar Mercury M1’s battery percentage above a small battery gauge in the Windows system tray. The gauge fills from left to right as the charge rises. Hover over the icon for the mouse name and charging status, or right-click to adjust sensitivity and lighting.

**[Download MouseBattery.exe for Windows x64](https://github.com/storozhukkk/GravaStar-mouse-battery/releases/latest/download/MouseBattery.exe)** · [Release notes](https://github.com/storozhukkk/GravaStar-mouse-battery/releases/latest)

![Battery icons on dark and light taskbars showing 55%, 10%, 5%, 70% while charging, 100%, and a dash for an unavailable reading](docs/screenshots/tray-percentages.png)

## Getting started

1. Connect the Mercury M1 using its 2.4 GHz receiver (`3554:F548`) or a USB data cable (`3554:F549`).
2. Save `MouseBattery.exe` in the folder where you want to keep it and double-click it. The portable EXE includes its Python runtime.
3. Move the mouse to wake it. If the icon is hidden, open the tray overflow with the arrow and drag the number onto the taskbar. [See the icon’s location in the Windows tray](docs/screenshots/tray.png).

To start the widget at sign-in, right-click the number and choose **Start with Windows**. If you move the EXE later, launch it from its new folder and enable that option again.

## Mouse settings

With the mouse connected through its receiver, right-click the tray icon to open either window. The editor uses the receiver for the mouse shown in the tray. Each window starts with the mouse’s current setting. **Apply** saves your edit and checks the value reported by the mouse. **Cancel** discards it.

| Mouse lighting | Mouse sensitivity (DPI) |
| --- | --- |
| ![Mouse lighting with Single Color Breath selected, a brightness slider and RGB and HEX controls](docs/screenshots/lighting.png) | ![Sensitivity window showing stage 4 at 2400 DPI, with a numeric input and slider](docs/screenshots/dpi.png) |
| Choose an effect and set **Brightness** from **1 to 10**, or turn the lights off. **Single Color Breath** and **Fixed Color** also let you pick a color or enter a HEX value. | Drag the slider or type a value from **50 to 26,000 DPI** in steps of 50. Only the active DPI stage changes. |

The other effects are **Rainbow**, **Neon**, **Rainbow Breath** and **Fixed Rainbow**. Switching effects preserves the configured speed and brightness. Turning the lights off also preserves the stored effect and color.

## Battery readings and appearance

- The widget checks the battery every 30 seconds. It reads directly from the mouse when a USB data cable is connected and switches back to the receiver on the next check after you unplug the cable. Click the icon to refresh immediately.
- The tray and tooltip estimate charge from the mouse’s voltage using the GravaStar Control Hub curve. After unplugging, the estimate adjusts by one percentage point every 10 seconds. If the mouse charged between readings, higher wireless readings spanning 30 seconds let the estimate rise again. Low-battery warnings update on the next reading. Reports without usable voltage use the percentage supplied by the mouse.
- The number and gauge turn a soft sage green while the mouse reports charging, at any battery level. When the mouse is on battery, they are yellow at **6–10%**, red at **0–5%**, and the normal taskbar text color above 10%. Windows high-contrast mode uses the system text color at every level.
- If the mouse sleeps or misses a reading, the tooltip shows the last percentage and its timestamp. The number stays on the icon for up to a minute after the last reading, then turns into a dash. When Windows detects that the charging cable was unplugged, the cached number loses its green tint. Disconnecting both the cable and the receiver clears the reading on the next check.
- The icon and its menu follow the Windows taskbar theme. The settings windows follow the Windows app theme.
- The interface follows the Windows display language. The **Language** menu also lets you choose English, Ukrainian, Russian, German or Spanish.

## Development

GitHub Actions runs the test suite and builds the Windows EXE on pull requests and pushes to `main`. [View CI runs](https://github.com/storozhukkk/GravaStar-mouse-battery/actions/workflows/ci.yml).

Open a pull request for each change, review the diff, and merge after the Windows checks pass.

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

## Releases

To publish a version, tag the merged commit on `main` and push that tag. This example publishes `v1.3.0`.

```powershell
git fetch origin main
git tag v1.3.0 origin/main
git push origin refs/tags/v1.3.0
```

Every `vMAJOR.MINOR.PATCH` tag, including a patch release such as `v1.3.1`, runs the Windows tests and build. Once both pass, GitHub publishes a release with generated notes and `MouseBattery.exe` attached. Use unprefixed tags such as `0.0.1` and `0.0.2` to mark fixes without publishing a release.

## Contributing

Have an idea for improving the widget? Feel free to [open an issue](https://github.com/storozhukkk/GravaStar-mouse-battery/issues/new) or [send a pull request](https://github.com/storozhukkk/GravaStar-mouse-battery/compare).

Created by Vadym Storozhuk and GPT Astra 6.2 <3
