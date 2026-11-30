#!/usr/bin/env bash
# Builds dist/ZH-SOIL7_Soil_Monitor-<version>-x86_64.AppImage
# Requirements: python3 (3.9+), curl, internet access on first run.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
VERSION="$(python3 -c 'import re;print(re.search(r"APP_VERSION = \"(.+?)\"", open("src/soil_monitor.py").read()).group(1))')"
ARCH="$(uname -m)"
BUILD="$ROOT/build"
APPDIR="$BUILD/AppDir"
OUT="$ROOT/dist/ZH-SOIL7_Soil_Monitor-${VERSION}-${ARCH}.AppImage"

echo "==> Building version $VERSION for $ARCH"

# 1. Isolated Python environment
if [ ! -d "$BUILD/venv" ]; then
  python3 -m venv "$BUILD/venv"
fi
# shellcheck disable=SC1091
source "$BUILD/venv/bin/activate"
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt pyinstaller

# Qt's X11 plugin needs libxcb-cursor, which many distros do not install by default,
# so bundle it when the build machine has it.
EXTRA_BIN=()
XCB_CURSOR="$(ldconfig -p 2>/dev/null | awk '/libxcb-cursor\.so\.0 / && /x86-64|aarch64/ {print $NF; exit}')"
if [ -n "$XCB_CURSOR" ]; then
  EXTRA_BIN+=(--add-binary "$XCB_CURSOR:.")
else
  echo "WARNING: libxcb-cursor.so.0 not found, X11 users will need it installed"
  echo "         (Fedora: xcb-util-cursor, Debian/Ubuntu: libxcb-cursor0)"
fi

# 2. Freeze the app (one-dir mode starts faster than one-file inside an AppImage)
pyinstaller --noconfirm --clean --windowed \
  --name soil-monitor \
  --distpath "$BUILD/pyi-dist" --workpath "$BUILD/pyi-work" --specpath "$BUILD" \
  --add-data "$ROOT/packaging/soil-monitor.png:." \
  --add-data "$ROOT/packaging/laskakit-logo.png:." \
  --exclude-module tkinter \
  "${EXTRA_BIN[@]}" \
  src/soil_monitor.py

# 3. Assemble the AppDir
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/lib" "$APPDIR/usr/share/applications" \
         "$APPDIR/usr/share/icons/hicolor/256x256/apps" "$APPDIR/usr/share/licenses/soil-monitor"
cp -a "$BUILD/pyi-dist/soil-monitor" "$APPDIR/usr/lib/"
cp packaging/soil-monitor.desktop "$APPDIR/"
cp packaging/soil-monitor.desktop "$APPDIR/usr/share/applications/"
cp packaging/soil-monitor.png "$APPDIR/"
cp packaging/soil-monitor.png "$APPDIR/usr/share/icons/hicolor/256x256/apps/"
cp LICENSE "$APPDIR/usr/share/licenses/soil-monitor/"
ln -sf soil-monitor.png "$APPDIR/.DirIcon"

cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/lib/soil-monitor/soil-monitor" "$@"
EOF
chmod +x "$APPDIR/AppRun"

# 4. Pack it
TOOL="$BUILD/appimagetool"
if [ ! -x "$TOOL" ]; then
  curl -fsSL -o "$TOOL" \
    "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-${ARCH}.AppImage"
  chmod +x "$TOOL"
fi
mkdir -p "$ROOT/dist"
# Extract-and-run avoids needing FUSE on the build machine
ARCH="$ARCH" APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" --no-appstream "$APPDIR" "$OUT"

echo "==> Done: $OUT"
