#!/usr/bin/env bash
# Downloads everything the three builds need into $DL_DIR (default build/downloads).
# Files that are already there are kept, so it is safe to run again.
# Needs: curl, pip, ar (binutils), tar with xz support, sha256sum.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/config.sh"
mkdir -p "$DL_DIR"
cd "$DL_DIR"

echo "==> Portable Python $PY_VERSION (python-build-standalone $PBS_RELEASE)"
PBS_URL="https://github.com/astral-sh/python-build-standalone/releases/download/$PBS_RELEASE"
curl -fsSL -o SHA256SUMS.pbs "$PBS_URL/SHA256SUMS"
for t in x86_64-unknown-linux-gnu x86_64-pc-windows-msvc aarch64-apple-darwin x86_64-apple-darwin; do
  f="$(basename "$(pbs_tarball "$t")")"
  [ -e "$f" ] || curl -fL --progress-bar -o "$f" "$PBS_URL/$f"
  want="$(grep " ${f/\%2B/+}\$" SHA256SUMS.pbs | cut -d' ' -f1)"
  [ "$(sha256sum "$f" | cut -d' ' -f1)" = "$want" ] || { echo "Checksum mismatch: $f" >&2; exit 1; }
done

echo "==> PySide6 $PYSIDE_VERSION wheels"
P=(--disable-pip-version-check -q --only-binary=:all: --python-version 3.12 --implementation cp)
PS=("PySide6-Essentials==$PYSIDE_VERSION" "PySide6-Addons==$PYSIDE_VERSION")
pip download "${P[@]}" --platform manylinux_2_28_x86_64  -d wh-linux "${PS[@]}"
pip download "${P[@]}" --platform macosx_12_0_universal2 -d wh-mac   "${PS[@]}"
pip download "${P[@]}" --platform win_amd64             -d wh-win   "${PS[@]}" pyinstaller
# PyInstaller's Windows-only dependencies (pip skips them when downloading on Linux)
pip download --disable-pip-version-check -q --no-deps -d wh-win pefile pywin32-ctypes
# helpers for the build scripts' own private Python (see tools_python in config.sh)
pip download "${P[@]}" --platform manylinux_2_28_x86_64 -d wh-tools macholib pillow

echo "==> appimagetool"
[ -e appimagetool ] || curl -fL --progress-bar -o appimagetool \
  https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
chmod +x appimagetool

echo "==> X11 helper libraries from Ubuntu 20.04 (old glibc, for wide compatibility)"
# Ubuntu 20.04's archive is frozen, so these exact files and checksums do not change.
# Unpacked with ar + tar, so this works on any distribution (not just Debian/Ubuntu).
UBUNTU=http://archive.ubuntu.com/ubuntu/pool
DEBS="
main/x/xcb-util-wm/libxcb-icccm4_0.4.1-1.1_amd64.deb 03cf5acb68f7d6bffa378f9d30e8d519ee3e5b10340df741af8c0d8bbaf5d3d4
main/x/xcb-util-image/libxcb-image0_0.4.0-1build1_amd64.deb 4002be5159fe91fcfbc6cdb68871163dbfd5c1092341bb51f26079e25b421d92
main/x/xcb-util-keysyms/libxcb-keysyms1_0.4.0-1build1_amd64.deb 6cfbd86d2e1c66d2d8d0a6a17f27f0b825fc0d595647674714a2926a616bdae6
main/x/xcb-util-renderutil/libxcb-render-util0_0.3.9-1build1_amd64.deb 5486323b1a43b8d4d1f19986fac99a25c00676cd5596926d973e4966c8f05a84
main/x/xcb-util/libxcb-util1_0.4.0-0ubuntu3_amd64.deb 83f9a455c8c6e787fcad27a84108704c7aa7669405f2af097cd25cfeeb10d82a
main/libx/libxkbcommon/libxkbcommon-x11-0_0.10.0-1_amd64.deb 929d5e4ee88d6f5f3b09e238ffae60d667e4c9c4731a0210227b092fc578c6ac
main/libx/libxkbcommon/libxkbcommon0_0.10.0-1_amd64.deb b704ce1751dd938025b88a84c4054d4f36651661e473efeb3da8ed39aaf05868
universe/x/xcb-util-cursor/libxcb-cursor0_0.1.1-4ubuntu1_amd64.deb c9b5d1ad4af57397b1bd77e0a92750e34419def134c0282a0836ae9efc07cf64
"
mkdir -p focal/x
while read -r path sum; do
  [ -n "$path" ] || continue
  deb="focal/$(basename "$path")"
  [ -e "$deb" ] || curl -fsSL -o "$deb" "$UBUNTU/$path"
  [ "$(sha256sum "$deb" | cut -d' ' -f1)" = "$sum" ] || { echo "Checksum mismatch: $deb" >&2; exit 1; }
  tmp="$(mktemp -d)"
  (cd "$tmp" && ar x "$OLDPWD/$deb" && tar -xf data.tar.* -C "$OLDPWD/focal/x")
  rm -rf "$tmp"
done <<< "$DEBS"

echo "==> All inputs are in $DL_DIR"
