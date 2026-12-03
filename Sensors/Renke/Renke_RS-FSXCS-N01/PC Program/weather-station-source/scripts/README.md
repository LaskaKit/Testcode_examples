# Build scripts: RS-FSXCS-N01 Weather Station Tool portable packages

All three packages were built on one Linux x86_64 host (Ubuntu 24.04) from
`Sensors/Renke/Renke_RS-FSXCS-N01/PC Program/weather-station-source` without
changing the application source. Every platform uses the same stack:
CPython 3.12.16 (python-build-standalone 20261124) + PySide6 / Qt 6.9.3.

| Script | Output | Minimum OS |
| --- | --- | --- |
| `build_linux.sh <src>` | `...-x86_64.AppImage` | x86_64 Linux with glibc 2.28+ (Fedora 29+, Ubuntu 18.10+, Debian 10+, RHEL 8+), X11 or Wayland |
| `build_windows.sh <src>` | `...-windows-x64.exe` (one file) | Windows 10 1809+ / Windows 11, x64 |
| `build_macos.sh <src>` | `...-macos-universal.zip` (one .app, Apple Silicon + Intel) | macOS 12 Monterey+ |

`prune_pyside.py` strips PySide6 to QtCore/QtGui/QtWidgets/QtSerialPort plus the
platform plugins each OS needs and the dependency closure of those.
`test_x11.sh` and `test_wayland.sh` launch the AppImage under Xvfb and headless Weston.

Inputs expected in `/home/claude/dl` (paths are hard-coded at the top of each script):
python-build-standalone tarballs, PySide6 6.9.3 wheels per platform (`wh-linux`,
`wh-win` incl. PyInstaller, `wh-mac`), appimagetool, and the Ubuntu 20.04
xcb-util / xkbcommon packages extracted under `focal/x`.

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

## Wine note (Windows build)

Ubuntu's Wine 9.0 aborts with `free(): invalid pointer` if `/run/user/<uid>` does
not exist. `build_windows.sh` creates it.
