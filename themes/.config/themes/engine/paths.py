"""Filesystem layout for the theme system."""

from __future__ import annotations

from pathlib import Path

THEMES = Path(__file__).resolve().parent.parent
HOME = Path.home()

STATE_FILE = THEMES / "state.json"
DEFAULT_STATE = THEMES / "default-state.json"
LAST_GOOD_STATE = THEMES / ".state.last-good.json"
LOCK_FILE = THEMES / ".state.lock"
PALETTES = THEMES / "palettes"
NEUTRAL_PALETTES = THEMES / "neutral" / "palettes"
SCHEMA = THEMES / "schema" / "palette.schema.json"
TEMPLATES = THEMES / "templates"
RUNTIME = THEMES / "runtime"
REPORTS = THEMES / "reports"
CURRENT = THEMES / "current"

# Existing application integration points.
I3_CONF = HOME / ".config" / "i3" / "config"
PICOM_CONF = HOME / ".config" / "picom" / "picom.conf"
ROFI_DIR = HOME / ".config" / "rofi"
ROFI_LINK = ROFI_DIR / "rofi.rasi"
ALACRITTY_CONF = HOME / ".config" / "alacritty" / "alacritty.toml"
CAVA_LINK = HOME / ".config" / "cava" / "config"
FLAMESHOT_LINK = HOME / ".config" / "flameshot" / "flameshot.ini"
XSETTINGS_CONF = HOME / ".config" / "xsettingsd" / "xsettingsd.conf"
WALL_SCRIPT = HOME / ".config" / "i3" / "scripts" / "wall_toggle.sh"
TRANSPARENCY_WATCH = HOME / ".config" / "i3" / "scripts" / "transparency-watch"

RUNTIME_FILES = (
    "state.json",
    "colors.json",
    "theme.conf",
    "kitty.conf",
    "alacritty.toml",
    "polybar.ini",
    "dunst.conf",
    "i3.conf",
    "nvim.lua",
    "rofi.rasi",
    "cava.conf",
    "i3lock.conf",
    "picom.conf",
    "flameshot.ini",
)
