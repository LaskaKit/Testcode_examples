#!/usr/bin/env bash
# Builds a self-contained x86_64 AppImage of the RS-FSXCS-N01 Weather Station Tool.
# Layout: portable CPython (python-build-standalone) + pruned PySide6 (versions in config.sh) +
# X11 helper libs from Ubuntu 20.04. glibc, libstdc++, GL/EGL, libX11/libxcb,
# Wayland client libs, fontconfig and freetype come from the host system
# (they are always present on a graphical desktop and must match its drivers).
set -euo pipefail

# Usage: build_linux.sh [weather-station-source dir]   (default: the folder above scripts/)
[ $# -ge 1 ] && export SRC="$1"
source "$(dirname "${BASH_SOURCE[0]}")/config.sh"
need_inputs "$(pbs_tarball x86_64-unknown-linux-gnu)" "$DL_DIR/wh-linux" "$DL_DIR/appimagetool" \
            "$DL_DIR/focal/x/usr/lib/x86_64-linux-gnu/libxcb-cursor.so.0"
TOOLS_PY="$(tools_python)"
WORK="$WORK_DIR/linux-build"
APPDIR="$WORK/AppDir"

rm -rf "$WORK" && mkdir -p "$APPDIR/usr" "$OUT_DIR"

# 1. Python + PySide6
tar xzf "$(pbs_tarball x86_64-unknown-linux-gnu)" -C "$APPDIR/usr"
PY="$APPDIR/usr/python/bin/python3"
"$PY" -m pip install -q --disable-pip-version-check --root-user-action=ignore --no-index \
    --find-links "$DL_DIR/wh-linux" "PySide6-Essentials==$PYSIDE_VERSION" "PySide6-Addons==$PYSIDE_VERSION"
SITE="$APPDIR/usr/python/lib/python3.12/site-packages"
"$TOOLS_PY" -I "$SCRIPTS/prune_pyside.py" "$SITE" linux

# 2. Trim the interpreter: no pip, tkinter, tests, headers, docs
P="$APPDIR/usr/python"
rm -rf "$SITE"/pip* "$P"/bin/pip* "$P"/bin/idle* "$P"/bin/pydoc* "$P"/bin/*-config \
       "$P"/include "$P"/share "$P"/lib/pkgconfig "$P"/lib/tcl* "$P"/lib/tk* "$P"/lib/itcl* \
       "$P"/lib/thread* "$P"/lib/libtcl* "$P"/lib/libtk* \
       "$P"/lib/python3.12/{idlelib,tkinter,turtledemo,ensurepip,lib2to3,pydoc_data,turtle.py} \
       "$P"/lib/python3.12/config-3.12-* \
       "$P"/lib/python3.12/lib-dynload/_tkinter* "$P"/lib/python3.12/lib-dynload/_test* \
       "$P"/lib/python3.12/lib-dynload/xx*
find "$P" -name __pycache__ -prune -exec rm -rf {} +
find "$P/lib/python3.12" -depth -type d \( -name test -o -name tests \) -exec rm -rf {} +

# 3. X11 helper libraries Qt's xcb plugin needs and many distros lack (built for old glibc)
cp -a "$DL_DIR"/focal/x/usr/lib/x86_64-linux-gnu/lib{xcb-cursor,xcb-icccm,xcb-image,xcb-keysyms,xcb-render-util,xcb-util}.so.* \
      "$SITE/PySide6/Qt/lib/"
# libxkbcommon-x11 reaches into libxkbcommon's internals, so the two must always be
# the same build. The system pair is used when present (any Qt or KDE desktop has it);
# this matched pair is only put on the library path by AppRun when it is missing.
mkdir -p "$APPDIR/usr/fallback-libs"
cp -a "$DL_DIR"/focal/x/usr/lib/x86_64-linux-gnu/lib{xkbcommon,xkbcommon-x11}.so.* "$APPDIR/usr/fallback-libs/"
rm -f "$APPDIR"/usr/fallback-libs/*.so   # dev symlinks only

# 4. The application (keeps the repo's src/ + packaging/ layout so resource_path() works)
mkdir -p "$APPDIR/usr/app/src" "$APPDIR/usr/app/packaging"
cp "$SRC/src/weather_station.py" "$APPDIR/usr/app/src/"
cp "$SRC/packaging/weather-station.png" "$SRC/packaging/laskakit-logo.png" "$APPDIR/usr/app/packaging/"

# Precompile bytecode (the AppImage is read-only at runtime)
"$PY" -m compileall -q -j0 "$P/lib/python3.12" "$APPDIR/usr/app" >/dev/null || true

# 5. Desktop integration
mkdir -p "$APPDIR/usr/share/applications" "$APPDIR/usr/share/icons/hicolor/256x256/apps" \
         "$APPDIR/usr/share/icons/hicolor/scalable/apps" "$APPDIR/usr/share/licenses/weather-station"
cp "$SRC/packaging/weather-station.desktop" "$APPDIR/weather-station.desktop"
cp "$SRC/packaging/weather-station.desktop" "$APPDIR/usr/share/applications/"
cp "$SRC/packaging/weather-station.png" "$APPDIR/weather-station.png"
cp "$SRC/packaging/weather-station.png" "$APPDIR/usr/share/icons/hicolor/256x256/apps/"
cp "$SRC/packaging/weather-station.svg" "$APPDIR/usr/share/icons/hicolor/scalable/apps/"
cp "$SRC/LICENSE" "$APPDIR/usr/share/licenses/weather-station/"
ln -sf weather-station.png "$APPDIR/.DirIcon"

cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
# Launcher for the RS-FSXCS-N01 Weather Station Tool AppImage.
HERE="$(dirname "$(readlink -f "$0")")"

# Pick the display backend: native Wayland when a Wayland session is running
# (falls back to X11/XWayland if that fails), X11 otherwise. A user-set
# QT_QPA_PLATFORM always wins.
if [ -z "${QT_QPA_PLATFORM:-}" ]; then
  if [ -n "${WAYLAND_DISPLAY:-}" ] || [ "${XDG_SESSION_TYPE:-}" = "wayland" ]; then
    export QT_QPA_PLATFORM="wayland;xcb"
  else
    export QT_QPA_PLATFORM="xcb"
  fi
fi

# libxkbcommon + libxkbcommon-x11: use the system pair if the X11 half exists,
# otherwise the bundled matched pair (they must never be mixed).
has_sys_lib() {
  for d in /usr/lib64 /lib64 /usr/lib/x86_64-linux-gnu /lib/x86_64-linux-gnu /usr/lib /lib /usr/local/lib64 /usr/local/lib; do
    [ -e "$d/$1" ] && return 0
  done
  { /sbin/ldconfig -p || /usr/sbin/ldconfig -p || ldconfig -p; } 2>/dev/null | grep -q "^[[:space:]]*$1 .*x86-64"
}
if [ -n "${WEATHER_STATION_FORCE_BUNDLED_XKB:-}" ] || ! has_sys_lib libxkbcommon-x11.so.0; then
  export LD_LIBRARY_PATH="$HERE/usr/fallback-libs${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi

# Do not let a system-wide Qt or Python installation leak into the bundled one.
unset QT_PLUGIN_PATH QML2_IMPORT_PATH PYTHONHOME PYTHONPATH
# The KDE/GNOME Qt themes on the host are built for a different Qt version and
# would fail to load; use the bundled xdg-desktop-portal theme (native file dialogs).
if [ -z "${QT_QPA_PLATFORMTHEME:-}" ] || [ "${QT_QPA_PLATFORMTHEME}" = "kde" ] || [ "${QT_QPA_PLATFORMTHEME}" = "qt5ct" ] || [ "${QT_QPA_PLATFORMTHEME}" = "qt6ct" ]; then
  export QT_QPA_PLATFORMTHEME=xdgdesktopportal
fi

exec "$HERE/usr/python/bin/python3" -I -B "$HERE/usr/app/src/weather_station.py" "$@"
EOF
chmod +x "$APPDIR/AppRun"

# 6. Pack
OUT="$OUT_DIR/RS-FSXCS-N01_Weather_Station-${VERSION}-x86_64.AppImage"
# Unpack appimagetool into the work folder and run it from there: needs no FUSE, and
# avoids APPIMAGE_EXTRACT_AND_RUN's shared /tmp folder (which breaks between users).
cp "$DL_DIR/appimagetool" "$WORK/appimagetool.AppImage" && chmod +x "$WORK/appimagetool.AppImage"
(cd "$WORK" && ./appimagetool.AppImage --appimage-extract >/dev/null && mv squashfs-root appimagetool)
ARCH=x86_64 "$WORK/appimagetool/AppRun" --no-appstream --comp zstd "$APPDIR" "$OUT" >"$WORK/appimagetool.log" 2>&1 \
  || { cat "$WORK/appimagetool.log"; exit 1; }
du -sh "$APPDIR" "$OUT"
echo "==> $OUT"
