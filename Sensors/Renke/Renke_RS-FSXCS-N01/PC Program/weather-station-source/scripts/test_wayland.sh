#!/usr/bin/env bash
# test_wayland.sh <AppImage> <screenshot-dir>
APP="$1"; SHOTDIR="$2"
export XDG_RUNTIME_DIR=/tmp/xdg-rt; mkdir -p "$XDG_RUNTIME_DIR" "$SHOTDIR"; chmod 700 "$XDG_RUNTIME_DIR"
pkill -x weston; sleep 1
( cd "$SHOTDIR" && weston --backend=headless-backend.so --socket=wl-test --width=1280 --height=900 \
    --debug --renderer=pixman >/tmp/weston.log 2>&1 & )
sleep 3
LOG=$(mktemp)
env -i HOME=/root PATH=/usr/bin:/bin XDG_RUNTIME_DIR="$XDG_RUNTIME_DIR" WAYLAND_DISPLAY=wl-test \
    XDG_SESSION_TYPE=wayland APPIMAGE_EXTRACT_AND_RUN=1 setsid "$APP" >"$LOG" 2>&1 &
sleep 15
PID=$(pgrep -f 'usr/app/src/weather_station.py' | head -1)
if [ -z "$PID" ]; then echo "FAIL: app not running"; cat "$LOG"; exit 1; fi
echo "Running as PID $PID"
grep -oE '/[^ ]*(platforms/libq[a-z-]+\.so|wayland-shell-integration/[^ ]*|wayland-decoration-client/[^ ]*|libwayland-client[^ ]*|libxcb\.so[^ ]*)' /proc/$PID/maps | sort -u
( cd "$SHOTDIR" && XDG_RUNTIME_DIR="$XDG_RUNTIME_DIR" WAYLAND_DISPLAY=wl-test weston-screenshooter ) 2>&1
ls "$SHOTDIR"
kill "$PID"; sleep 1
echo "--- log:"; cat "$LOG"
