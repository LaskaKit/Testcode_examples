#!/usr/bin/env bash
# Builds a single-file portable Windows x64 .exe with PyInstaller, running the
# Windows build of CPython 3.12 + PySide6 6.9.3 under Wine.
set -euo pipefail
SRC="$1"
export XDG_RUNTIME_DIR=/run/user/0 WINEPREFIX=/home/claude/work/wineprefix WINEDEBUG=-all
mkdir -p "$XDG_RUNTIME_DIR"; chmod 700 "$XDG_RUNTIME_DIR"
PYW=/home/claude/work/win/python/python.exe
WORK=/home/claude/work/win-build
OUTDIR=/home/claude/out
VERSION="$(grep -oP 'APP_VERSION = "\K[^"]+' "$SRC/src/weather_station.py")"
rm -rf "$WORK" && mkdir -p "$WORK/app/src" "$WORK/app/packaging" "$OUTDIR"

cp "$SRC/src/weather_station.py" "$WORK/app/src/"
cp "$SRC/packaging/weather-station.png" "$SRC/packaging/laskakit-logo.png" "$WORK/app/packaging/"

# Multi-resolution .ico for Explorer / taskbar
convert "$SRC/packaging/weather-station.png" -background none \
  \( -clone 0 -resize 16x16 \) \( -clone 0 -resize 24x24 \) \( -clone 0 -resize 32x32 \) \
  \( -clone 0 -resize 48x48 \) \( -clone 0 -resize 64x64 \) \( -clone 0 -resize 128x128 \) \
  \( -clone 0 -resize 256x256 \) -delete 0 "$WORK/weather-station.ico"

# Windows version resource (shown in file Properties > Details)
IFS=. read -r V1 V2 V3 <<<"$VERSION"
cat > "$WORK/version.txt" <<EOF
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($V1, $V2, ${V3:-0}, 0), prodvers=($V1, $V2, ${V3:-0}, 0),
    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'LaskaKit s.r.o.'),
      StringStruct('FileDescription', 'RS-FSXCS-N01 Weather Station Tool'),
      StringStruct('FileVersion', '$VERSION'),
      StringStruct('InternalName', 'WeatherStationTool'),
      StringStruct('LegalCopyright', 'Copyright (C) 2026 LaskaKit s.r.o. GPL-3.0-or-later'),
      StringStruct('OriginalFilename', 'WeatherStationTool.exe'),
      StringStruct('ProductName', 'RS-FSXCS-N01 Weather Station Tool'),
      StringStruct('ProductVersion', '$VERSION')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
EOF

W() { winepath -w "$1"; }
cd "$WORK"
timeout 1800 wine "$PYW" -m PyInstaller --noconfirm --clean --onefile --windowed \
  --name WeatherStationTool \
  --icon "$(W "$WORK/weather-station.ico")" \
  --version-file "$(W "$WORK/version.txt")" \
  --add-data "$(W "$WORK/app/packaging/weather-station.png");." \
  --add-data "$(W "$WORK/app/packaging/laskakit-logo.png");." \
  --exclude-module tkinter --exclude-module unittest --exclude-module pydoc \
  --exclude-module PySide6.QtNetwork --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick \
  --distpath "$(W "$WORK/dist")" --workpath "$(W "$WORK/build")" --specpath "$(W "$WORK")" \
  "$(W "$WORK/app/src/weather_station.py")" </dev/null 2>&1 | cat >"$WORK/pyinstaller.log"
[ "${PIPESTATUS[0]}" = 0 ] || { tail -40 "$WORK/pyinstaller.log"; exit 1; }

OUT="$OUTDIR/RS-FSXCS-N01_Weather_Station-${VERSION}-windows-x64.exe"
cp "$WORK/dist/WeatherStationTool.exe" "$OUT"
ls -la "$OUT"
