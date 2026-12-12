#!/bin/bash

STATE="/tmp/ultra_mode"
SAVED="/tmp/ultra_mode.saved"
PICOM_BIN="picom"
PICOM_ARGS=(--backend glx --config "$HOME/.config/picom/picom.conf")

running() { pgrep -x "$1" >/dev/null 2>&1; }
running_f() { pgrep -f "$1" >/dev/null 2>&1; }

notify() {
    if command -v dunstify >/dev/null 2>&1; then
        dunstify -a kill-mode -u low -t 2000 "$1" >/dev/null 2>&1
    elif command -v notify-send >/dev/null 2>&1; then
        notify-send -a kill-mode "$1" >/dev/null 2>&1
    fi
}

save_state() {
    {
        echo "saved_gov=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null)"
        echo "saved_epb=$(cat /sys/devices/system/cpu/cpu0/power/energy_perf_bias 2>/dev/null)"
        echo "saved_bluetooth=$(systemctl is-active bluetooth.service 2>/dev/null)"
        echo "had_picom=$(running picom && echo 1 || echo 0)"
        echo "had_dunst=$(running dunst && echo 1 || echo 0)"
        echo "had_redshift=$(running redshift && echo 1 || echo 0)"
        echo "had_clipmenud=$(running clipmenud && echo 1 || echo 0)"
        echo "had_polybar=$(running polybar && echo 1 || echo 0)"
        echo "had_autotiling=$(running_f autotiling && echo 1 || echo 0)"
    } >"$SAVED"
}

enter_mode() {
    notify "Kill mode ON: max performance"
    sleep 0.5
    save_state
    touch "$STATE"

    sudo bash -c 'systemctl stop tlp.service bluetooth.service >/dev/null 2>&1; cpupower frequency-set -g performance >/dev/null 2>&1; cpupower set -b 0 >/dev/null 2>&1'

    systemctl --user stop xdg-desktop-portal.service xdg-desktop-portal-gtk.service xdg-document-portal.service >/dev/null 2>&1

    pkill -x polybar
    pkill -x picom
    pkill -x dunst
    pkill -x redshift
    pkill -x clipmenud
    pkill -x xss-lock
    pkill -x feh
    pkill -x mpvpaper
    pkill -x xwinwrap
    pkill -x nm-applet
    pkill -f '/usr/lib/gvfsd'
    pkill -f '/usr/lib/xdg-desktop-portal'
    pkill -f '/usr/lib/xdg-document-portal'
    pkill -f '/usr/bin/autotiling'
    pkill -x btop
    pkill -x ranger
    pkill -x pcmanfm
    pkill -x thunar
    pkill -x nautilus

    xsetroot -solid black
}

leave_mode() {
    local saved_gov saved_epb saved_bluetooth
    local had_picom had_dunst had_redshift had_clipmenud had_polybar had_autotiling

    if [ -f "$SAVED" ]; then
        . "$SAVED"
    fi

    saved_gov="${saved_gov:-schedutil}"
    saved_epb="${saved_epb:-4}"
    saved_bluetooth="${saved_bluetooth:-inactive}"

    rm -f "$STATE"

    sudo bash -c "cpupower frequency-set -g '$saved_gov' >/dev/null 2>&1; cpupower set -b '$saved_epb' >/dev/null 2>&1; systemctl start tlp.service >/dev/null 2>&1; if [ '$saved_bluetooth' = active ]; then systemctl start bluetooth.service >/dev/null 2>&1; fi"

    systemctl --user start xdg-desktop-portal.service xdg-desktop-portal-gtk.service >/dev/null 2>&1

    [ "$had_picom" = 1 ] && setsid "$PICOM_BIN" "${PICOM_ARGS[@]}" >/dev/null 2>&1 </dev/null &
    [ "$had_dunst" = 1 ] && setsid dunst >/dev/null 2>&1 </dev/null &
    [ "$had_redshift" = 1 ] && setsid redshift >/dev/null 2>&1 </dev/null &
    [ "$had_clipmenud" = 1 ] && setsid clipmenud >/dev/null 2>&1 </dev/null &
    [ "$had_polybar" = 1 ] && setsid "$HOME/.config/polybar/launch.sh" >/dev/null 2>&1 </dev/null &
    [ "$had_autotiling" = 1 ] && setsid autotiling >/dev/null 2>&1 </dev/null &

    setsid "$HOME/.config/i3/scripts/wall_toggle.sh" default >/dev/null 2>&1 </dev/null &

    sleep 0.5
    notify "Kill mode OFF: normal services restored"
    rm -f "$SAVED"
}

if [ ! -f "$STATE" ]; then
    enter_mode
else
    leave_mode
fi
