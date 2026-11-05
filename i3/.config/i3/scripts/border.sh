#!/bin/bash

STATE="$HOME/.cache/i3-border-state"
CONFIG="$HOME/.config/i3/config"

mkdir -p "$(dirname "$STATE")"

if [[ "$(cat "$STATE" 2>/dev/null)" == "2" ]]; then
    sed -i \
        -e 's/^default_border pixel 2$/default_border pixel 0/' \
        -e 's/^default_floating_border pixel 2$/default_floating_border pixel 0/' \
        "$CONFIG"

    i3-msg reload
    i3-msg '[all] border pixel 0'
    echo "0" >"$STATE"
else
    sed -i \
        -e 's/^default_border pixel 0$/default_border pixel 2/' \
        -e 's/^default_floating_border pixel 0$/default_floating_border pixel 2/' \
        "$CONFIG"

    i3-msg reload
    i3-msg '[all] border pixel 2'
    echo "2" >"$STATE"
fi
