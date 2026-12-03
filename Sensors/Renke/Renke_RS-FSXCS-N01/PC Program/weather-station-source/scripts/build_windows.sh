#!/usr/bin/env bash
# Builds a single-file portable Windows x64 .exe with PyInstaller, running the
# Windows build of CPython + PySide6 (versions in config.sh) under Wine.
#
# Usage: build_windows.sh [weather-station-source dir]   (default: the folder above scripts/)
# Needs Wine (64-bit). The first run sets up its own Wine prefix with the Windows Python,
# PySide6 and PyInstaller under $WORK_DIR/wine; later runs reuse it.
set -euo pipefail
[ $# -ge 1 ] && export SRC="$1"
source "$(dirname "${BASH_SOURCE[0]}")/config.sh"
need_inputs "$(pbs_tarball x86_64-pc-windows-msvc)" "$DL_DIR/wh-win"
TOOLS_PY="$(tools_python)"
WINE="${WINE:-wine}"
command -v "$WINE" >/dev/null || { echo "Wine is not installed (or set WINE=...)." >&2; exit 1; }

# Wine 9.0 aborts with "free(): invalid pointer" if /run/user/<uid> is missing (it ignores
# XDG_RUNTIME_DIR). Desktop logins always have it; minimal containers may not.
RUNDIR="/run/user/$(id -u)"
if [ ! -d "$RUNDIR" ]; then
  mkdir -p "$RUNDIR" 2>/dev/null && chmod 700 "$RUNDIR" || {
    echo "$RUNDIR does not exist and cannot be created; Wine needs it." >&2
    echo "Create it once with: sudo install -d -m 700 -o $(id -u) $RUNDIR" >&2
    exit 1; }
fi
export XDG_RUNTIME_DIR="$RUNDIR" WINEDEBUG=-all
export WINEPREFIX="$WORK_DIR/wine/prefix"
WINPY_DIR="$WORK_DIR/wine/python"
PYW="$WINPY_DIR/python/python.exe"

# Windows Python under Wine fails with "invalid handle" unless stdin/stdout are usable,
# hence </dev/null and the pipe through cat.
wpy() { "$WINE" "$PYW" "$@" </dev/null 2>&1 | cat; return "${PIPESTATUS[0]}"; }

# One-time setup: Wine prefix + Windows Python with PySide6 and PyInstaller
STAMP="$WORK_DIR/wine/ready-$PY_VERSION-$PYSIDE_VERSION"
if [ ! -e "$STAMP" ]; then
  echo "==> Setting up Wine prefix and Windows Python (first run only)"
  rm -rf "$WORK_DIR/wine" && mkdir -p "$WINEPREFIX" "$WINPY_DIR"
  "$WINE" wineboot -i </dev/null 2>&1 | cat >/dev/null
  tar xzf "$(pbs_tarball x86_64-pc-windows-msvc)" -C "$WINPY_DIR"
  wpy -m pip install -q --disable-pip-version-check --no-warn-script-location --no-index \
      --find-links "$(winepath -w "$DL_DIR/wh-win")" \
      "PySide6-Essentials==$PYSIDE_VERSION" "PySide6-Addons==$PYSIDE_VERSION" pyinstaller
  touch "$STAMP"
fi

WORK="$WORK_DIR/win-build"
rm -rf "$WORK" && mkdir -p "$WORK/app/src" "$WORK/app/packaging" "$OUT_DIR"

cp "$SRC/src/weather_station.py" "$WORK/app/src/"
cp "$SRC/packaging/weather-station.png" "$SRC/packaging/laskakit-logo.png" "$WORK/app/packaging/"

# Multi-resolution .ico for Explorer / taskbar
"$TOOLS_PY" -I - "$SRC/packaging/weather-station.png" "$WORK/weather-station.ico" <<'PYEOF'
import sys
from PIL import Image
Image.open(sys.argv[1]).convert("RGBA").save(
    sys.argv[2], sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
PYEOF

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
timeout 1800 "$WINE" "$PYW" -m PyInstaller --noconfirm --clean --onefile --windowed \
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

OUT="$OUT_DIR/RS-FSXCS-N01_Weather_Station-${VERSION}-windows-x64.exe"
cp "$WORK/dist/WeatherStationTool.exe" "$OUT"
ls -la "$OUT"
