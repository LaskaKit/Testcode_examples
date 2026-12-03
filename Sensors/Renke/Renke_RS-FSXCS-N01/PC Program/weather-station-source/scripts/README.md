# Build scripts: RS-FSXCS-N01 Weather Station Tool portable packages

These scripts build the release files for all three platforms on one Linux x86_64
machine (version 1.1.0 was built on Ubuntu 24.04). Every platform uses the same stack:
CPython 3.12.16 (python-build-standalone release 20261124) + PySide6 / Qt 6.9.3.

| Script | Output | Minimum OS |
| --- | --- | --- |
| `build_linux.sh <src>` | `...-x86_64.AppImage` | x86_64 Linux with glibc 2.28+ (Fedora 29+, Ubuntu 18.10+, Debian 10+, RHEL 8+), X11 or Wayland |
| `build_windows.sh <src>` | `...-windows-x64.exe` (one file) | Windows 10 1809+ / Windows 11, x64 |
| `build_macos.sh <src>` | `...-macos-universal.zip` (one .app, Apple Silicon + Intel) | macOS 12 Monterey+ |

`<src>` is the `weather-station-source` folder. The version in the file names is taken
from `APP_VERSION` in `src/weather_station.py`.

`prune_pyside.py` strips PySide6 down to QtCore, QtGui, QtWidgets and QtSerialPort, the
platform plugins each OS needs, and the libraries those depend on. It is used by the
Linux and macOS builds; PyInstaller does the same job for Windows.

## Before you build

### Paths and versions

The scripts still contain the folders of the machine 1.1.0 was built on. Set them
at the top of each script before running elsewhere:

| Variable | Used in | Meaning |
| --- | --- | --- |
| `DL` | linux, macos | downloaded inputs (see below), was `/home/claude/dl` |
| `SCRIPTS` | linux, macos | this `scripts` folder (for `prune_pyside.py`) |
| `WORK` | all | scratch folder, deleted and recreated on every build |
| `OUTDIR` | all | where the finished files are written |
| `WINEPREFIX`, `PYW` | windows | Wine prefix and the Windows Python inside it (see below) |
| `PYC` | macos (further down) | the Python inside the Linux build, used to precompile bytecode |

The Python and PySide6 versions are written into the file names and `pip` commands in
the scripts. Change them there if you upgrade.

**Order:** run `build_linux.sh` before `build_macos.sh`, because the macOS build borrows
the Linux build's Python to precompile bytecode.

### Host packages (Ubuntu/Debian names)

```bash
sudo apt install python3 python3-pip binutils zip unzip imagemagick wine64 wine
pip install pillow macholib
# for the tests only:
sudo apt install xvfb weston xdotool x11-utils
```

### Downloads (into `$DL`)

```bash
cd "$DL"

# Portable Python for each platform
for t in x86_64-unknown-linux-gnu x86_64-pc-windows-msvc aarch64-apple-darwin x86_64-apple-darwin; do
  curl -fLO "https://github.com/astral-sh/python-build-standalone/releases/download/20261124/cpython-3.12.16%2B20261124-$t-install_only_stripped.tar.gz"
done

# PySide6 wheels per platform (and PyInstaller for Windows)
P="--only-binary=:all: --python-version 3.12 --implementation cp"
pip download $P --platform manylinux_2_28_x86_64  -d wh-linux PySide6-Essentials==6.9.3 PySide6-Addons==6.9.3
pip download $P --platform macosx_12_0_universal2 -d wh-mac   PySide6-Essentials==6.9.3 PySide6-Addons==6.9.3
pip download $P --platform win_amd64             -d wh-win   PySide6-Essentials==6.9.3 PySide6-Addons==6.9.3 pyinstaller
pip download --no-deps -d wh-win pefile pywin32-ctypes      # Windows-only PyInstaller dependencies

# AppImage packer
curl -fL -o appimagetool https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage

# X11 helper libraries from Ubuntu 20.04 (old glibc, for wide compatibility), extracted to focal/x
mkdir -p focal/etc focal/state/lists/partial focal/cache/archives/partial && cd focal
echo "deb [trusted=yes] http://archive.ubuntu.com/ubuntu focal main universe" > etc/sources.list
touch state/status
O="-o Dir::Etc::sourcelist=$PWD/etc/sources.list -o Dir::Etc::sourceparts=- -o Dir::State=$PWD/state \
   -o Dir::State::status=$PWD/state/status -o Dir::Cache=$PWD/cache -o APT::Architecture=amd64 \
   -o APT::Architectures=amd64 -o Dir::Etc::preferencesparts=- -o Dir::Etc::preferences=/dev/null"
apt-get $O update
apt-get $O download libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
    libxcb-render-util0 libxcb-util1 libxkbcommon0 libxkbcommon-x11-0
for d in *.deb; do dpkg-deb -x "$d" x; done
```

Keep the `%2B` in the Python file names as downloaded; the scripts expect it.

### One-time Windows setup (Wine)

`build_windows.sh` runs PyInstaller inside a Windows Python under Wine, which has to be
prepared once:

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u) WINEPREFIX=/home/claude/work/wineprefix WINEDEBUG=-all
mkdir -p "$XDG_RUNTIME_DIR" && chmod 700 "$XDG_RUNTIME_DIR"   # Wine 9.0 crashes without it
wineboot -i
mkdir -p /home/claude/work/win
tar xzf "$DL/cpython-3.12.16%2B20261124-x86_64-pc-windows-msvc-install_only_stripped.tar.gz" -C /home/claude/work/win
wine /home/claude/work/win/python/python.exe -m pip install --no-index --find-links "Z:$DL/wh-win" \
    PySide6-Essentials==6.9.3 PySide6-Addons==6.9.3 pyinstaller </dev/null | cat
```

Ubuntu's Wine 9.0 aborts with `free(): invalid pointer` if `/run/user/<uid>` does not
exist; `build_windows.sh` creates it. Windows Python under Wine also fails with
"invalid handle" errors if run without usable stdin/stdout, hence the `</dev/null | cat`.

## Building

```bash
SRC=".../PC Program/weather-station-source"
./build_linux.sh   "$SRC"
./build_macos.sh   "$SRC"
./build_windows.sh "$SRC"
```

## Testing

| Script | What it does |
| --- | --- |
| `test_x11.sh <AppImage> <screenshot.png>` | Starts the AppImage on a virtual X11 display (Xvfb), lists which Qt platform plugin and libraries it loaded, takes a screenshot |
| `test_wayland.sh <AppImage> <screenshot-dir>` | Same on a headless Weston compositor with no X server, proving native Wayland works |
| `test/sim_stations.py <path>:<baud>:<address>:<basic\|full> ... <path>:none` | Simulated weather stations on pseudo-terminals, speaking the station's Modbus protocol. A station only answers at its own baud rate, like the real one. `basic` has wind, temperature/humidity and pressure only; `full` has every sensor; `none` is a port with nothing on it |
| `test/run_app_test.py <src> <outdir> <port>...` | Runs the app against the simulated ports, presses **Find sensor**, then switches to Weather Station 2; saves screenshots and prints the port list, the greyed-out sensors and the log |
| `test/edge_test.py <src> <port>...` | Checks that a greyed-out sensor turns normal once it reports a value, and that cancelling a search restores the window |

Example of a full search test (the Python must have PySide6, for example the one inside
the Linux build):

```bash
python3 test/sim_stations.py /tmp/ttyUSB0:9600:3:basic /tmp/ttyUSB1:none /tmp/ttyUSB2:4800:1:full &
PY=/home/claude/work/linux-build/AppDir/usr/python/bin/python3
QT_QPA_PLATFORM=offscreen $PY test/run_app_test.py "$SRC" /tmp/apptest /tmp/ttyUSB0 /tmp/ttyUSB1 /tmp/ttyUSB2
```

Expected: Weather Station 1 on ttyUSB0 (9600 baud, address 3) with noise, PM, light,
rain, radiation and compass greyed out; Weather Station 2 on ttyUSB2 (4800 baud,
address 1) with nothing greyed out.

The Windows `.exe` can be smoke-tested with Wine on the Xvfb display. Start it through
`script -qfc "wine <exe>" /dev/null`, because with stdin redirected to `/dev/null`, Wine
makes the bootloader fail with "Failed to start embedded python interpreter", which does
not happen on real Windows. The macOS app cannot be run on Linux and should be tried on
a real Mac after changes.

## Linux design notes

- Does **not** bundle glibc, libstdc++, libgcc_s, GL/EGL, libX11/libxcb, Wayland
  client libs, fontconfig or freetype. These must come from the host so they match
  its graphics drivers (bundling libstdc++ is a classic cause of AppImage crashes on
  newer distros).
- Bundles the xcb-util helpers Qt's X11 plugin needs and many distros lack
  (libxcb-cursor, -icccm, -image, -keysyms, -render-util, -util), taken from
  Ubuntu 20.04 so they require nothing newer than glibc 2.17.
- libxkbcommon + libxkbcommon-x11 must be the same build. The system pair is used
  when present; a bundled matched pair is used only when the system lacks it.
- AppRun selects `wayland;xcb` on Wayland sessions (native Wayland, XWayland as
  fallback) and `xcb` elsewhere. `QT_QPA_PLATFORM` set by the user always wins.
- Includes the Wayland client-side decoration plugins, so windows get title bars
  on GNOME too (KDE draws its own).

## macOS design notes

- Both interpreters are statically linked and already signed by their builder. They
  sit in `Contents/MacOS`, so macOS shows the app's own name in the menu bar and Dock.
- A small launcher script (the bundle's executable) starts the native interpreter for
  the Mac it runs on. Both share one universal2 PySide6 in `Contents/Resources`.
- No Mach-O file is modified, so their embedded signatures stay valid. The bundle as a
  whole is unsigned, which is why users have to allow it once under Privacy & Security.
