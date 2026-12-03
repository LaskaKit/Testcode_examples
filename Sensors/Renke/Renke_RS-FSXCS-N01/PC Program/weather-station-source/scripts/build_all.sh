#!/usr/bin/env bash
# Fetches the inputs (if missing) and builds all three packages into $OUT_DIR
# (default build/out). Usage: build_all.sh [weather-station-source dir]
set -euo pipefail
[ $# -ge 1 ] && export SRC="$(cd "$1" && pwd)"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
"$HERE/fetch_inputs.sh"
"$HERE/build_linux.sh"
"$HERE/build_macos.sh"
"$HERE/build_windows.sh"
source "$HERE/config.sh"
(cd "$OUT_DIR" && sha256sum RS-FSXCS-N01_Weather_Station-"$VERSION"-* > "SHA256SUMS-$VERSION.txt")
echo "==> Done:"; ls -la "$OUT_DIR"
