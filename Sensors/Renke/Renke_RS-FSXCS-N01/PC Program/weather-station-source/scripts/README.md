# RS-FSXCS-N01 Weather Station Tool

![LaskaKit](packaging/laskakit-logo.png)

Designed by **LaskaKit s.r.o.** ([www.laskakit.cz](https://www.laskakit.cz))

A small desktop app that reads and configures the **Renke RS-FSXCS-N01** ultrasonic integrated weather station (wind speed and direction, temperature, humidity, pressure, and depending on the model noise, PM2.5/PM10 or CO2, light, rainfall, solar radiation and compass) over a **USB to RS485 adapter** such as the common CH340-based dongles. It is an open replacement for the vendor's Windows-only "485 Parameter Configuration Tool". It runs on Linux, Windows and macOS and is distributed as a single portable file per operating system, so nothing needs to be installed.

## Features

- Automatic detection of USB to RS485 adapters (CH340, CP2102, FTDI, Prolific)
- **Find sensor**: searches every USB serial port at every baud rate (1200 to 115200) with addresses 1, 0xFF and broadcast, like the vendor tool's "test baud rate" button. Stations found are listed at the top of the port list as "Weather Station 1", "Weather Station 2" and so on, and the app connects to the first one automatically
- Sensors the station does not have are greyed out as "not detected"
- Single reads or continuous polling at a chosen interval
- Change the Modbus **address** and **baud rate**
- Calibration: wind direction 180° rotation, wind speed zeroing, rainfall reset, optical rain sensor sensitivity
- CSV logging with timestamps
- Optional raw Modbus frame view for troubleshooting wiring
- Clean handling of an adapter being unplugged

## Downloads

The ready-made files are in the `PC Program` folder, next to this source folder.

| Platform | File | Requirements |
| --- | --- | --- |
| Linux (x86_64) | `RS-FSXCS-N01_Weather_Station-<version>-x86_64.AppImage` | glibc 2.28 or newer (Fedora 29+, Ubuntu 18.10+, Debian 10+, RHEL 8+), X11 or Wayland |
| Windows (x64) | `RS-FSXCS-N01_Weather_Station-<version>-windows-x64.exe` | Windows 10 (version 1809 or newer) or Windows 11 |
| macOS | `RS-FSXCS-N01_Weather_Station-<version>-macos-universal.zip` | macOS 12 Monterey or newer, Apple Silicon or Intel |

### Linux

```bash
chmod +x RS-FSXCS-N01_Weather_Station-*-x86_64.AppImage
./RS-FSXCS-N01_Weather_Station-*-x86_64.AppImage
```

The AppImage works on both X11 and Wayland desktops. On a Wayland session it runs as a native Wayland app and falls back to XWayland if needed. To force one or the other, start it with `QT_QPA_PLATFORM=xcb` (X11) or `QT_QPA_PLATFORM=wayland`.

Your user needs access to serial ports. On Fedora-based distributions (including Ultramarine) and most others:

```bash
sudo usermod -aG dialout $USER
```

Then log out and back in. If the adapter appears for a second and then disappears, the `brltty` braille service may be claiming it; `sudo dnf remove brltty` (or the equivalent for your distribution) fixes that if you do not use a braille display.

If your system cannot mount AppImages at all (for example inside some containers), run it with `--appimage-extract-and-run`.

### Windows

Run the `.exe` directly. The first start takes a few seconds while it unpacks itself. Windows usually installs the CH340 driver automatically through Windows Update; if the adapter does not show up as a COM port in Device Manager, install the CH340 driver from the WCH website. SmartScreen may warn about an unsigned app: choose "More info" and then "Run anyway".

### macOS

Unzip and move the app to Applications. The same app runs natively on Apple Silicon and Intel Macs. macOS includes a CH340 driver; the adapter shows up as `cu.wchusbserial...` or `cu.usbserial...`.

The app is not signed by Apple, so macOS blocks the first launch. Try to open it once, then go to **System Settings > Privacy & Security**, scroll down and click **Open Anyway**. Alternatively, run this in Terminal before the first launch:

```bash
xattr -dr com.apple.quarantine "/Applications/RS-FSXCS-N01 Weather Station Tool.app"
```

## Wiring

| Sensor wire | Connect to |
| --- | --- |
| Brown | Supply + (10 to 30 V DC) |
| Black | Supply - **and** adapter GND |
| Yellow (or green) | Adapter A (sometimes labeled D+ or 485+) |
| Blue | Adapter B (sometimes labeled D- or 485-) |

The USB adapter does not power the sensor. If nothing answers, swapping A and B is the most common fix, because manufacturers label them inconsistently.

Factory settings: Modbus-RTU, **4800 baud**, 8N1, address **1**.

## Using the app

1. Plug in the adapter(s) and press **Find sensor**. The app searches every USB serial port (and the selected port, if that is not a USB one) and connects to the first weather station it finds, using the baud rate and address that station answered on. Connect only one station to each RS485 adapter while searching.
2. If it finds several stations, they move to the top of the port list as "Weather Station 1", "Weather Station 2" and so on, for example `/dev/ttyUSB0 - Weather Station 1` (`COM3 - Weather Station 1` on Windows). Pick another one and press **Connect**; its baud rate and address are filled in for you.
3. If you already know the port, baud rate and address, you can skip the search: pick the port, set the values and press **Connect**.
4. On the **Measurements** tab press **Read once** or **Start polling**. Use **Log to CSV...** to record readings to a file.
5. On the **Settings and calibration** tab you can change the address and baud rate and run the calibrations.

Searching takes about 8 seconds for each port without a station, because every baud rate has to be tried. Press **Stop search** to cancel.

Tick **Show raw Modbus frames** to see every request and reply in hex, which helps diagnose wiring or address problems.

### Sensors that are not fitted

The station has no register that tells which sensors it has. Instead, a sensor the model lacks keeps reporting an idle value: 0, or 30 dB for noise. The app greys out a sensor's card and marks it "not detected" while every reading since connecting has had that idle value, and turns it back to normal for good the first time a real value arrives. Hover over a card to see why it is greyed out.

Illuminance, solar radiation and rainfall can be 0 on a station that does have those sensors: light and radiation read 0 at night, and rainfall reads 0 until it rains (or after a rainfall reset). Those cards may start greyed out and turn normal once there is light or rain. Wind is never greyed out, because every model has it.

The PM2.5 and PM10 registers carry CO2 in ppm on the CO2 variants.

## Registers

From the Renke RS-FSXCS-N01-* user manual V1.8. Holding registers, function 0x03 (0x04 also works for 500 to 515), write with function 0x06.

| Register | Content | Scale |
| --- | --- | --- |
| 500 (0x01F4) | Wind speed | m/s × 10 |
| 501 | Wind force | Beaufort level |
| 502 | Wind direction, 8 levels | 0 = N, 2 = E ... |
| 503 | Wind direction | degrees, 0 = N, clockwise |
| 504 | Humidity | %RH × 10 |
| 505 | Temperature | °C × 10, signed |
| 506 | Noise | dB × 10 |
| 507 | PM2.5 (or CO2) | µg/m³ (ppm) |
| 508 | PM10 (or CO2) | µg/m³ (ppm) |
| 509 | Air pressure | kPa × 10 |
| 510, 511 | Illuminance, high and low word | lux |
| 512 | Illuminance | hundreds of lux |
| 513 | Rainfall | mm × 10 |
| 514 | Electronic compass angle | degrees × 100 |
| 515 | Total solar radiation | W/m² |
| 0x6000 | Wind direction offset | 0 = normal, 1 = rotated by 180° |
| 0x6001 | Wind speed zeroing | write 0xAA, wait 10 s |
| 0x6002 | Rainfall reset | write 0x5A |
| 0x6003 | Optical rain sensitivity | default 0x11, lower = more sensitive |
| 0x07D0 | Device address | 1 to 254 |
| 0x07D1 | Baud rate code | 0 = 2400, 1 = 4800, 2 = 9600, 3 = 19200, 4 = 38400, 5 = 57600, 6 = 115200, 7 = 1200 |

The address and baud rate registers (0x07D0, 0x07D1) are Renke's common settings registers. They are not listed in the V1.8 manual, so the app reads them first and only enables **Write baud rate** when the code the sensor reports matches the baud rate it is actually talking at.

## Running from source

Requires Python 3.9 or newer.

```bash
pip install -r requirements.txt
python3 src/weather_station.py
```

On Fedora-based systems you can use the distribution package instead: `sudo dnf install python3-pyside6`.

## Building the executables

The release files are built with the scripts in [`scripts/`](scripts/README.md). All three platforms are built on a single Linux x86_64 machine:

- **Linux:** a portable Python with a trimmed-down PySide6, packed into an AppImage. It deliberately uses the system's graphics and C++ libraries, so it keeps working with current graphics drivers on newer distributions.
- **Windows:** PyInstaller running under Wine, producing one self-contained `.exe`.
- **macOS:** one universal `.app` containing native Python interpreters for Apple Silicon and Intel. This needs no Mac to build, but should be tried on a real Mac after changes.

To build all three, run this from the `weather-station-source` folder:

```bash
scripts/build_all.sh
```

It downloads what it needs on the first run (Wine must be installed for the Windows build) and writes the packages to `build/out/`. [`scripts/README.md`](scripts/README.md) lists the requirements per distribution, how to build only one platform, and the test scripts. Those tests include a simulated weather station for testing the search without hardware.

The older scripts are still in `packaging/` (`build_appimage.sh` for Linux, `build.py` for Windows and macOS) together with the GitHub workflow in `.github/workflows/build.yml`. They use PyInstaller on each operating system separately. Their AppImage bundles its own C++ runtime and needs glibc 2.35 or newer, so the `scripts/` builds are the recommended ones.

## Project layout

```
src/weather_station.py          the application
scripts/                        release builds for all three platforms, and tests (see scripts/README.md)
packaging/build_appimage.sh     older Linux AppImage build
packaging/build.py              older Windows / macOS build
packaging/weather-station.*     app icon (SVG source, PNG) and desktop entry
packaging/laskakit-*.png        LaskaKit logo (About dialog) and heart (icon badge)
.github/workflows/build.yml     older CI builds for all platforms
```

## License

Copyright (C) 2026 LaskaKit s.r.o.

This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version. See [LICENSE](LICENSE) for the full text.

The LaskaKit name, logo and heart symbol are trademarks of LaskaKit s.r.o. They are not covered by the GPL and may not be used in modified versions in a way that suggests endorsement by LaskaKit s.r.o. Renke and RS-FSXCS-N01 are names of Shandong Renke Control Technology Co., Ltd.; this project is not affiliated with them.

The executables bundle Qt and PySide6, which are licensed under the LGPL v3, and the Python runtime, which is under the PSF license. These are compatible with distributing this program under the GPL v3.
