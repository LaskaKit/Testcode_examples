#!/usr/bin/env bash
# test_x11.sh <AppImage> <screenshot.png> [extra env...]
APP="$1"; SHOT="$2"; shift 2
pgrep -x Xvfb >/dev/null || { Xvfb :42 -screen 0 1280x900x24 >/dev/null 2>&1 & sleep 2; }
LOG=$(mktemp)
env -i HOME=/root PATH=/usr/bin:/bin DISPLAY=:42 XDG_SESSION_TYPE=x11 APPIMAGE_EXTRACT_AND_RUN=1 "$@" \
    setsid "$APP" >"$LOG" 2>&1 &
sleep 15
PID=$(pgrep -f 'usr/app/src/weather_station.py' | head -1)
if [ -z "$PID" ]; then echo "FAIL: app not running"; cat "$LOG"; exit 1; fi
echo "Running as PID $PID"
grep -oE '/[^ ]*(platforms/libq[a-z-]+\.so|xcb-cursor[^ ]*|xkbcommon[^ ]*|libstdc\+\+[^ ]*|libGL[^ ]*)' /proc/$PID/maps | sort -u
DISPLAY=:42 xdotool search --name "Weather" getwindowname
DISPLAY=:42 import -window root "$SHOT"
kill "$PID"; sleep 1
echo "--- log:"; cat "$LOG"
