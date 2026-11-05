#!/bin/bash

STATE_FILE="/tmp/i3_outer_gap_state"

# Default state = 4
[ ! -f "$STATE_FILE" ] && echo "4" >"$STATE_FILE"

STATE=$(cat "$STATE_FILE")

if [ "$STATE" = "4" ]; then
    i3-msg "gaps outer current set 0"
    echo "0" >"$STATE_FILE"
else
    i3-msg "gaps outer current set 4"
    echo "4" >"$STATE_FILE"
fi

# Keep inner gaps fixed at 4
i3-msg "gaps inner current set 4"
