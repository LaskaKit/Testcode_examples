# ZH-SOIL7 Soil Monitor

![LaskaKit](packaging/laskakit-logo.png)

Designed by **LaskaKit s.r.o.** ([www.laskakit.cz](https://www.laskakit.cz))

A small desktop app that reads the **ZH-SOIL7** 7-in-1 soil sensor (temperature, moisture, conductivity, pH, plus estimated salinity and N/P/K) over a **USB to RS485 adapter** such as the common CH340-based dongles. It runs on Linux, Windows and macOS and is distributed as a single portable executable, so nothing needs to be installed.

## Features

- Automatic detection of USB to RS485 adapters (CH340, CP2102, FTDI, Prolific)
- "Find sensor" button that tries address 0x02 (datasheet default), 0x01 and broadcast 0x00
- Single reads or continuous polling at a chosen interval
- Works with all three sensor working modes, including the low-power mode 2 that needs a wake-up request
- CSV logging with timestamps
- Optional raw Modbus frame view for troubleshooting wiring
- Clean handling of an adapter being unplugged

Salinity and nitrogen/phosphorus/potassium are not measured directly by the sensor. It estimates them from conductivity, so the app marks them as "est." and they should be treated as rough guidance only.

## Downloads

| Platform | File |
| --- | --- |
| Linux (x86_64) | `ZH-SOIL7_Soil_Monitor-<version>-x86_64.AppImage` |
| Windows (x64) | `ZH-SOIL7_Soil_Monitor-<version>-windows-x64.exe` |
| macOS | `ZH-SOIL7_Soil_Monitor-<version>-macos-<arch>.zip` |

### Linux

```bash
chmod +x ZH-SOIL7_Soil_Monitor-*-x86_64.AppImage
./ZH-SOIL7_Soil_Monitor-*-x86_64.AppImage
```

Your user needs access to serial ports. On Fedora-based distributions (including Ultramarine) and most others:

```bash
sudo usermod -aG dialout $USER
```

Then log out and back in. If the adapter appears for a second and then disappears, the `brltty` braille service may be claiming it; `sudo dnf remove brltty` (or the equivalent for your distribution) fixes that if you do not use a braille display.

If the AppImage refuses to start with a FUSE error, either install FUSE 2 (`sudo dnf install fuse fuse-libs`) or run it with `--appimage-extract-and-run`.

The AppImage is built against a fairly recent glibc. The version built by the included GitHub Actions workflow (Ubuntu 22.04 base) runs on most distributions from 2022 onward.

### Windows

Run the `.exe` directly. Windows usually installs the CH340 driver automatically through Windows Update; if the adapter does not show up as a COM port in Device Manager, install the CH340 driver from the WCH website. SmartScreen may warn about an unsigned app: choose "More info" and then "Run anyway".

### macOS

Unzip and move the app to Applications. macOS 11 and newer include a CH340 driver; the adapter shows up as `cu.wchusbserial...` or `cu.usbserial...`. Because the app is not signed, the first launch needs right-click, then "Open", or:

```bash
xattr -dr com.apple.quarantine "/Applications/ZH-SOIL7 Soil Monitor.app"
```

## Wiring

| Sensor wire | Connect to |
| --- | --- |
| Red | Supply + (3.3 to 24 V DC) |
| Black | Supply - **and** adapter GND |
| Yellow | Adapter A (sometimes labeled D+ or 485+) |
| Green | Adapter B (sometimes labeled D- or 485-) |
| Brown, White | Not used (analog outputs on analog variants) |

The USB adapter does not power the sensor. If nothing answers, swapping A and B is the most common fix, because manufacturers label them inconsistently.

Default communication settings: Modbus-RTU, 9600 baud, 8N1, address 0x02.

## Using the app

1. Plug in the adapter, pick its port (it is usually selected automatically) and press **Connect**.
2. Press **Find sensor** if you are unsure of the address.
3. Press **Read once** or **Start polling**.
4. Use **Log to CSV...** to record readings to a file.

Tick **Show raw Modbus frames** to see every request and reply in hex, which helps diagnose wiring or address problems.

## Running from source

Requires Python 3.9 or newer.

```bash
pip install -r requirements.txt
python3 src/soil_monitor.py
```

On Fedora-based systems you can use the distribution package instead: `sudo dnf install python3-pyside6`.

## Building the executables

PyInstaller cannot cross-compile, so each executable has to be built on its own operating system.

**Linux AppImage** (needs `python3`, `curl` and internet access on first run):

```bash
./packaging/build_appimage.sh
```

For X11 support to be self-contained, have `libxcb-cursor` installed on the build machine (Fedora: `xcb-util-cursor`, Debian/Ubuntu: `libxcb-cursor0`); the script bundles it.

**Windows and macOS:**

```bash
pip install -r requirements.txt pyinstaller pillow
python packaging/build.py
```

Results land in `dist/`.

**All three at once:** push the project to GitHub. The workflow in `.github/workflows/build.yml` builds every platform on each push and attaches the executables to a release when you push a tag such as `v1.0.0`.

## Project layout

```
src/soil_monitor.py          the application
packaging/build_appimage.sh  Linux AppImage build
packaging/build.py           Windows / macOS build
packaging/soil-monitor.*     app icon (SVG source, PNG) and desktop entry
packaging/laskakit-*.png     LaskaKit logo (About dialog) and heart (icon badge)
.github/workflows/build.yml  CI builds for all platforms
```

## License

Copyright (C) 2026 LaskaKit s.r.o.

This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version. See [LICENSE](LICENSE) for the full text.

The LaskaKit name, logo and heart symbol are trademarks of LaskaKit s.r.o. They are not covered by the GPL and may not be used in modified versions in a way that suggests endorsement by LaskaKit s.r.o.

The executables bundle Qt and PySide6, which are licensed under the LGPL v3, and the Python runtime, which is under the PSF license. These are compatible with distributing this program under the GPL v3.
