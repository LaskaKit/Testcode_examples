#!/usr/bin/env bash
# Starts the AppImage on its own headless Weston compositor (no X server reachable, so it
# cannot fall back to X11), reports which Qt platform plugin it loaded, and saves a
# screenshot into the given folder.
#
# Usage: test_wayland.sh <AppImage> <screenshot-dir>
# Needs: weston (with its headless backend and weston-screenshooter).
set -u
APP="$(realpath "$1")"; SHOTDIR="$(realpath -m "$2")"
mkdir -p "$SHOTDIR"
TMP="$(mktemp -d)"; chmod 700 "$TMP"
trap 'kill "${PID:-}" "${WESTON:-}" 2>/dev/null; rm -rf "$TMP"' EXIT

# Own compositor, with its own runtime dir and socket, so a running desktop is untouched
export XDG_RUNTIME_DIR="$TMP" WAYLAND_DISPLAY=wl-test
( cd "$SHOTDIR" && exec weston --backend=headless-backend.so --socket="$WAYLAND_DISPLAY" \
    --width=1280 --height=900 --debug --renderer=pixman >"$TMP/weston.log" 2>&1 ) &
WESTON=$!
sleep 3

env -i HOME="$HOME" PATH="$PATH" XDG_RUNTIME_DIR="$XDG_RUNTIME_DIR" WAYLAND_DISPLAY="$WAYLAND_DISPLAY" \
    XDG_SESSION_TYPE=wayland APPIMAGE_EXTRACT_AND_RUN=1 setsid "$APP" >"$TMP/app.log" 2>&1 &
sleep 15
PID=$(pgrep -f -n "usr/app/src/weather_station.py")
if [ -z "$PID" ]; then echo "FAIL: app not running"; cat "$TMP/app.log"; exit 1; fi
echo "Running as PID $PID"
grep -oE '/[^ ]*(platforms/libq[a-z-]+\.so|wayland-shell-integration/[^ ]*|wayland-decoration-client/[^ ]*|libwayland-client[^ ]*|libxcb\.so[^ ]*)' \
    "/proc/$PID/maps" | sort -u
# weston writes the screenshot into its working directory, SHOTDIR
( cd "$SHOTDIR" && timeout 20 weston-screenshooter ) 2>&1 || echo "(screenshot step failed or timed out)"
ls "$SHOTDIR"
echo "--- app log:"; cat "$TMP/app.log"
