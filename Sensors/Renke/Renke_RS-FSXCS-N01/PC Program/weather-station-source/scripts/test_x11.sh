#!/usr/bin/env bash
# Starts the AppImage on its own virtual X11 display (Xvfb), reports which Qt platform
# plugin and libraries it loaded, and saves a screenshot.
#
# Usage: test_x11.sh <AppImage> <screenshot.png> [VAR=value ...]
# Extra VAR=value arguments are passed to the app's environment
# (for example WEATHER_STATION_FORCE_BUNDLED_XKB=1 to test the bundled xkbcommon pair).
# Needs: Xvfb, xdotool, ImageMagick (import).
set -u
APP="$(realpath "$1")"; SHOT="$(realpath -m "$2")"; shift 2
TMP="$(mktemp -d)"
trap 'kill "${PID:-}" "${XVFB:-}" 2>/dev/null; rm -rf "$TMP"' EXIT

# Own X server on a free display number
Xvfb -displayfd 3 -screen 0 1280x900x24 3>"$TMP/display" >/dev/null 2>&1 &
XVFB=$!
for _ in $(seq 50); do [ -s "$TMP/display" ] && break; sleep 0.1; done
export DISPLAY=":$(cat "$TMP/display")"

env -i HOME="$HOME" PATH="$PATH" DISPLAY="$DISPLAY" XDG_SESSION_TYPE=x11 \
    APPIMAGE_EXTRACT_AND_RUN=1 "$@" setsid "$APP" >"$TMP/app.log" 2>&1 &
sleep 15
PID=$(pgrep -f -n "usr/app/src/weather_station.py")
if [ -z "$PID" ]; then echo "FAIL: app not running"; cat "$TMP/app.log"; exit 1; fi
echo "Running as PID $PID on display $DISPLAY"
grep -oE '/[^ ]*(platforms/libq[a-z-]+\.so|xcb-cursor[^ ]*|xkbcommon[^ ]*|libstdc\+\+[^ ]*|libGL[^ ]*)' \
    "/proc/$PID/maps" | sort -u
xdotool search --name "Weather" getwindowname
import -window root "$SHOT" && echo "Screenshot: $SHOT"
echo "--- app log:"; cat "$TMP/app.log"
