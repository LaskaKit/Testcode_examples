#!/usr/bin/env bash
# Builds a universal (Apple Silicon + Intel) macOS .app of the weather station tool,
# without needing a Mac: two portable CPython 3.12 builds (python-build-standalone,
# both already signed by their builder) share one pruned universal2 PySide6 6.9.3.
# No Mach-O file is modified, so their embedded signatures stay valid.
set -euo pipefail
SRC="$1"
DL=/home/claude/dl
SCRIPTS=/home/claude/scripts
OUTDIR=/home/claude/out
WORK=/home/claude/work/mac-build
APPNAME="RS-FSXCS-N01 Weather Station Tool"
VERSION="$(grep -oP 'APP_VERSION = "\K[^"]+' "$SRC/src/weather_station.py")"
APP="$WORK/$APPNAME.app"
C="$APP/Contents"
R="$C/Resources"

rm -rf "$WORK" && mkdir -p "$C/MacOS" "$R/site-packages" "$R/app/src" "$R/app/packaging" "$OUTDIR"

# 1. Shared universal2 PySide6 (wheels are plain zip files)
for w in "$DL"/wh-mac/*.whl; do unzip -q -o "$w" -d "$R/site-packages"; done
rm -rf "$R"/site-packages/*.dist-info/RECORD
python3 "$SCRIPTS/prune_pyside.py" "$R/site-packages" macos

# 2. One interpreter per architecture
for A in arm64:aarch64 x86_64:x86_64; do
  arch=${A%%:*}; pbs=${A##*:}
  mkdir -p "$R/python-$arch"
  tar xzf "$DL/cpython-3.12.16%2B20261124-$pbs-apple-darwin-install_only_stripped.tar.gz" -C "$R/python-$arch" --strip-components=1
  P="$R/python-$arch"
  rm -rf "$P"/bin/{2to3*,idle*,pip*,pydoc*,python3-config,python3.12-config} \
         "$P"/include "$P"/share "$P"/lib/pkgconfig "$P"/lib/tcl* "$P"/lib/tk* "$P"/lib/itcl* "$P"/lib/thread* \
         "$P"/lib/libtcl* "$P"/lib/libtk* \
         "$P"/lib/python3.12/{idlelib,tkinter,turtledemo,ensurepip,lib2to3,pydoc_data,turtle.py} \
         "$P"/lib/python3.12/config-3.12-* "$P"/lib/python3.12/site-packages/pip* \
         "$P"/lib/python3.12/lib-dynload/_tkinter* "$P"/lib/python3.12/lib-dynload/_test* \
         "$P"/lib/python3.12/lib-dynload/xx*
  find "$P" -name __pycache__ -prune -exec rm -rf {} +
  find "$P/lib/python3.12" -depth -type d \( -name test -o -name tests \) -exec rm -rf {} +
  # Paths in .pth files are relative to the site-packages directory holding them
  echo "../../../../site-packages" > "$P/lib/python3.12/site-packages/weather-station-shared.pth"
  # The (statically linked, signed) interpreter goes in Contents/MacOS so macOS treats
  # the running process as this app: correct name in the menu bar and Dock.
  mv "$P/bin/python3.12" "$C/MacOS/python-$arch"
  rm -rf "$P/bin"
done

# 3. Application files (same src/ + packaging/ layout as the repo, so resource_path() works)
cp "$SRC/src/weather_station.py" "$R/app/src/"
cp "$SRC/packaging/weather-station.png" "$SRC/packaging/laskakit-logo.png" "$R/app/packaging/"
cp "$SRC/LICENSE" "$R/LICENSE.txt"

# Precompile bytecode with an identical CPython 3.12 (bytecode is platform independent);
# unchecked-hash .pyc files stay valid whatever happens to file timestamps.
PYC=/home/claude/work/linux-build/AppDir/usr/python/bin/python3
"$PYC" -I -m compileall -q -j0 --invalidation-mode unchecked-hash \
    "$R/python-arm64/lib/python3.12" "$R/python-x86_64/lib/python3.12" "$R/site-packages" "$R/app" >/dev/null || true

# 4. Icon
python3 -I - "$SRC/packaging/weather-station.png" "$R/weather-station.icns" <<'EOF'
import sys
from PIL import Image
im = Image.open(sys.argv[1]).convert("RGBA")
if im.size != (1024, 1024):
    im = im.resize((1024, 1024), Image.LANCZOS)
im.save(sys.argv[2], sizes=[(16,16),(32,32),(64,64),(128,128),(256,256),(512,512),(1024,1024)])
EOF

# 5. Launcher (CFBundleExecutable). A script is architecture-neutral; it starts the
#    native interpreter for the Mac it runs on.
cat > "$C/MacOS/weather-station" <<'EOF'
#!/bin/bash
CONTENTS="$(cd "$(dirname "$0")/.." && pwd)"
if [ "$(/usr/sbin/sysctl -n hw.optional.arm64 2>/dev/null)" = "1" ]; then
  ARCH=arm64
else
  ARCH=x86_64
fi
# Keep any Python or Qt installed on the Mac out of the bundled one.
for v in $(env | sed -n 's/^\(PYTHON[A-Z_]*\)=.*/\1/p'); do unset "$v"; done
unset QT_PLUGIN_PATH QML2_IMPORT_PATH DYLD_LIBRARY_PATH DYLD_FRAMEWORK_PATH
export PYTHONHOME="$CONTENTS/Resources/python-$ARCH"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
exec "$CONTENTS/MacOS/python-$ARCH" -s "$CONTENTS/Resources/app/src/weather_station.py" "$@"
EOF
chmod +x "$C/MacOS/weather-station"

cat > "$C/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key><string>en</string>
  <key>CFBundleDisplayName</key><string>$APPNAME</string>
  <key>CFBundleName</key><string>Weather Station</string>
  <key>CFBundleExecutable</key><string>weather-station</string>
  <key>CFBundleIconFile</key><string>weather-station.icns</string>
  <key>CFBundleIdentifier</key><string>cz.laskakit.weatherstationtool</string>
  <key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.utilities</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSSupportsAutomaticGraphicsSwitching</key><true/>
  <key>NSHumanReadableCopyright</key><string>Copyright (C) 2026 LaskaKit s.r.o. GPL-3.0-or-later</string>
</dict>
</plist>
EOF
printf 'APPL????' > "$C/PkgInfo"

# 6. Zip (symlinks preserved with -y; there are none in the wheel frameworks, but be safe)
OUT="$OUTDIR/RS-FSXCS-N01_Weather_Station-${VERSION}-macos-universal.zip"
rm -f "$OUT"
(cd "$WORK" && zip -qry -9 "$OUT" "$APPNAME.app")
du -sh "$APP" "$OUT"
echo "==> $OUT"
