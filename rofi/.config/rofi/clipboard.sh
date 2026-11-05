#!/usr/bin/env bash

set -e

ROFI_DIR="$HOME/.config/rofi"

CONFIG="$ROFI_DIR/rofi.conf"
STYLE="$ROFI_DIR/style-6.rasi"

# ============================================================================
# Validate
# ============================================================================

if [[ ! -f "$CONFIG" ]]; then
    echo "Error: $CONFIG not found"
    exit 1
fi

if [[ ! -f "$STYLE" ]]; then
    echo "Error: $STYLE not found"
    exit 1
fi

# ============================================================================
# Clipboard
# ============================================================================

clipboard() {

    CM_LAUNCHER=rofi \
        clipmenu \
        -config "$CONFIG" \
        -theme "$STYLE"

}

# ============================================================================
# Main
# ============================================================================

clipboard
