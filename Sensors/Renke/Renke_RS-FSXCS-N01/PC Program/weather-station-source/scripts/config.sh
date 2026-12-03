# Shared settings for the build scripts. Sourced, not run.
#
# All folders are worked out from where this file lives, so the scripts work from any
# checkout. Defaults (inside weather-station-source/, ignored by git):
#   build/downloads   inputs fetched by fetch_inputs.sh
#   build/work        scratch space, recreated by each build
#   build/out         finished packages
# Override any of them with the environment variables BUILD_DIR, DL_DIR, WORK_DIR, OUT_DIR.

SCRIPTS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$(cd "${SRC:-$SCRIPTS/..}" && pwd)"            # weather-station-source
BUILD_DIR="${BUILD_DIR:-$SRC/build}"
DL_DIR="${DL_DIR:-$BUILD_DIR/downloads}"
WORK_DIR="${WORK_DIR:-$BUILD_DIR/work}"
OUT_DIR="${OUT_DIR:-$BUILD_DIR/out}"

# Pinned versions. PySide6 6.9.3 is the newest with wheels for glibc 2.28 and macOS 12.
PY_VERSION=3.12.16
PBS_RELEASE=20261124                 # python-build-standalone release tag
PYSIDE_VERSION=6.9.3

VERSION="$(grep -oP 'APP_VERSION = "\K[^"]+' "$SRC/src/weather_station.py")"

# Path of a python-build-standalone tarball for a target triple, as downloaded
pbs_tarball() {
  echo "$DL_DIR/cpython-${PY_VERSION}%2B${PBS_RELEASE}-$1-install_only_stripped.tar.gz"
}

# A private Python (the portable Linux one) with macholib and Pillow, used by the build
# scripts for their helper steps, so nothing has to be installed on the build machine.
# Created on first use under $WORK_DIR/tools-python. Prints the interpreter path.
tools_python() {
  local dir="$WORK_DIR/tools-python"
  if [ ! -x "$dir/python/bin/python3" ] || [ ! -e "$dir/.ready" ]; then
    need_inputs "$(pbs_tarball x86_64-unknown-linux-gnu)" "$DL_DIR/wh-tools"
    rm -rf "$dir" && mkdir -p "$dir"
    tar xzf "$(pbs_tarball x86_64-unknown-linux-gnu)" -C "$dir"
    "$dir/python/bin/python3" -m pip install -q --disable-pip-version-check --root-user-action=ignore \
        --no-index --find-links "$DL_DIR/wh-tools" macholib pillow >&2
    touch "$dir/.ready"
  fi
  echo "$dir/python/bin/python3"
}

need_inputs() {
  local f
  for f in "$@"; do
    if [ ! -e "$f" ]; then
      echo "Missing build input: $f" >&2
      echo "Run scripts/fetch_inputs.sh first." >&2
      exit 1
    fi
  done
}
