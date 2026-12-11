#!/bin/bash

CONFIG="$HOME/.config/themes/current/i3lock.conf"
source "$CONFIG"

SCREEN_OFF_AFTER="${SCREEN_OFF_AFTER:-5}"
LOCKFILE="${XDG_RUNTIME_DIR:-/tmp}/i3lock-$(id -u).lock"

exec 9>"$LOCKFILE"
flock -n 9 || exit 0
pgrep -xu "$EUID" i3lock >/dev/null 2>&1 && exit 0

cleanup() {
    trap - TERM INT
    pkill -xu "$EUID" i3lock 2>/dev/null
    xset dpms force on 2>/dev/null
    exit 0
}
trap cleanup TERM INT

i3lock_args=(
    --blur 7x5
    --clock
    --indicator
    --time-str="%H:%M:%S"
    --date-str="%A, %d %B"
    --inside-color="$inside_color"
    --ring-color="$ring_color"
    --line-color="$line_color"
    --separator-color="$separator_color"
    --insidever-color="$insidever_color"
    --insidewrong-color="$insidewrong_color"
    --ringver-color="$ringver_color"
    --ringwrong-color="$ringwrong_color"
    --keyhl-color="$keyhl_color"
    --bshl-color="$bshl_color"
    --time-color="$time_color"
    --date-color="$date_color"
    --layout-color="$layout_color"
    --verif-color="$verif_color"
    --wrong-color="$wrong_color"
    --radius=90
    --ring-width=8
    --time-font="JetBrainsMono Nerd Font SemiBold"
    --date-font="JetBrainsMono Nerd Font"
    --layout-font="JetBrainsMono Nerd Font"
    --time-size=32
    --date-size=14
    --layout-size=11
)

if [[ -n "${XSS_SLEEP_LOCK_FD:-}" && -e "/dev/fd/$XSS_SLEEP_LOCK_FD" ]]; then
    /usr/bin/i3lock "${i3lock_args[@]}" {XSS_SLEEP_LOCK_FD}<&-
    exec {XSS_SLEEP_LOCK_FD}<&-
else
    /usr/bin/i3lock "${i3lock_args[@]}"
fi

lock_started=$(date +%s%3N)
blanked=0

while pgrep -xu "$EUID" i3lock >/dev/null 2>&1; do
    now=$(date +%s%3N)
    idle=$(xprintidle 2>/dev/null) || idle=0
    if (( idle < 1000 )); then
        if (( blanked )); then
            xset dpms force on 2>/dev/null
            blanked=0
        fi
    elif (( idle >= SCREEN_OFF_AFTER * 1000 && now - lock_started >= SCREEN_OFF_AFTER * 1000 )); then
        if (( ! blanked )); then
            xset dpms force off 2>/dev/null
            blanked=1
        fi
    fi
    sleep 0.5
done

xset dpms force on 2>/dev/null
exit 0
