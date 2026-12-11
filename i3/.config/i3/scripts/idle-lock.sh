#!/bin/bash

IDLE_TIMEOUT="${IDLE_TIMEOUT:-300}"
LOCK_SCRIPT="${LOCK_SCRIPT:-$HOME/.config/i3/scripts/lock.sh}"
POLL_INTERVAL="${POLL_INTERVAL:-2}"
ULTRA_MODE_FILE="/tmp/ultra_mode"
LOCKFILE="${XDG_RUNTIME_DIR:-/tmp}/idle-lock-$(id -u).lock"

exec 9>"$LOCKFILE"
flock -n 9 || exit 0

start_xss_lock() {
    pgrep -xu "$EUID" xss-lock >/dev/null 2>&1 && return
    xss-lock --transfer-sleep-lock -- "$LOCK_SCRIPT" 9>&- >/dev/null 2>&1 &
}

media_playing() {
    if command -v playerctl >/dev/null 2>&1; then
        while IFS= read -r status; do
            [ "$status" = "Playing" ] && return 0
        done < <(playerctl -a status 2>/dev/null)
    fi
    if command -v mpc >/dev/null 2>&1 && mpc status 2>/dev/null | grep -q '\[playing\]'; then
        return 0
    fi
    if command -v pactl >/dev/null 2>&1 && pactl list sink-inputs 2>/dev/null | grep -q 'Corked: no'; then
        return 0
    fi
    return 1
}

xset s off
xset dpms 0 0 0
start_xss_lock

last_media=0

while :; do
    now=$(date +%s)

    if [ ! -f "$ULTRA_MODE_FILE" ] && ! pgrep -xu "$EUID" xss-lock >/dev/null 2>&1; then
        start_xss_lock
    fi

    if pgrep -xu "$EUID" i3lock >/dev/null 2>&1; then
        sleep "$POLL_INTERVAL"
        continue
    fi

    if [ -f "$ULTRA_MODE_FILE" ]; then
        sleep "$POLL_INTERVAL"
        continue
    fi

    if media_playing; then
        last_media=$now
        sleep "$POLL_INTERVAL"
        continue
    fi

    if ((now - last_media < IDLE_TIMEOUT)); then
        sleep "$POLL_INTERVAL"
        continue
    fi

    idle_ms=$(xprintidle 2>/dev/null) || idle_ms=0
    if ((idle_ms >= IDLE_TIMEOUT * 1000)); then
        "$LOCK_SCRIPT"
    fi

    sleep "$POLL_INTERVAL"
done
