"""Turn a validated palette plus state into one resolved colour set.

Every generator consumes this object.  Transparency is resolved here once; no
application is allowed to make its own decisions about it.
"""

from __future__ import annotations

from .colors import BLACK, mix

TERMINAL_OPACITY = 0.86
PICOM_ACTIVE_OPACITY = 0.92
PICOM_INACTIVE_OPACITY = 0.84
ROFI_ALPHA = 0.90
POLYBAR_ALPHA = 0xCC
DUNST_TRANSPARENCY = 20


def effective_background(palette: dict, transparency: bool) -> str:
    """Return the background an application should render.

    Dark variants use true black behind a translucent surface when
    transparency is enabled.  Light variants keep their native light paper and
    use alpha instead: forcing black would make their dark foreground and
    syntax colours unreadable, which section 7 explicitly forbids.
    """
    if transparency and palette["is_dark"]:
        return BLACK
    return palette["background"]


def resolve(state: dict, palette: dict) -> dict:
    variant = state["variant"]
    transparency = bool(state["transparency"])
    raw = palette[variant]
    colors = raw["colors"]

    background = effective_background(raw, transparency)
    foreground = raw["foreground"]
    opacity = TERMINAL_OPACITY if transparency else 1.0

    # Surfaces are part of the palette identity.  Keep them unless a themed
    # black background would make them invisible.
    surface = raw["surface"]
    elevated = raw["surface_elevated"]
    if background == BLACK and raw["background"] != BLACK:
        if abs(_luminance_delta(surface, background)) < 0.015:
            surface = mix(background, foreground, 0.08)
        if abs(_luminance_delta(elevated, background)) < 0.025:
            elevated = mix(background, foreground, 0.14)

    resolved = {
        "theme": palette["name"],
        "variant": variant,
        "is_dark": raw["is_dark"],
        "transparency": transparency,
        "background": background,
        "foreground": foreground,
        "foreground_secondary": raw["foreground_secondary"],
        "foreground_muted": raw["foreground_muted"],
        "border": raw["border"],
        "surface": surface,
        "surface_elevated": elevated,
        "selection_background": raw["selection_background"],
        "selection_foreground": raw["selection_foreground"],
        "cursor": raw["cursor"],
        "cursor_text_color": raw["cursor_text_color"],
        "accent": raw["accent"],
        "accent_alt": raw["accent_alt"],
        "accent_soft": raw["accent_soft"],
        "error": raw["error"],
        "warning": raw["warning"],
        "success": raw["success"],
        "info": raw["info"],
        "urgent": raw["urgent"],
        "colors": dict(colors),
        "opacity": opacity,
        "picom_active_opacity": PICOM_ACTIVE_OPACITY if transparency else 1.0,
        "picom_inactive_opacity": PICOM_INACTIVE_OPACITY if transparency else 1.0,
        "rofi_alpha": ROFI_ALPHA if transparency else 1.0,
        "polybar_alpha": POLYBAR_ALPHA if transparency else 0xFF,
        "dunst_transparency": DUNST_TRANSPARENCY if transparency else 0,
    }
    resolved["syntax"] = _syntax(resolved)
    return resolved


def _luminance_delta(a: str, b: str) -> float:
    from .colors import luminance

    return luminance(a) - luminance(b)


def _syntax(r: dict) -> dict:
    bg = r["background"]
    fg = r["foreground"]
    colors = r["colors"]
    return {
        "bg": bg,
        "bg1": mix(bg, fg, 0.07),
        "bg2": mix(bg, fg, 0.13),
        "bg3": mix(bg, fg, 0.20),
        "bg4": mix(bg, fg, 0.28),
        "fg": fg,
        "fg1": r["foreground_secondary"],
        "fg2": r["foreground_muted"],
        "muted": r["foreground_muted"],
        "dim": colors["color8"],
        "faint": mix(bg, fg, 0.38),
        "border": r["border"],
        "border2": mix(bg, fg, 0.30),
        "cursor": r["cursor"],
        "cursor_normal": r["accent"],
        "cursor_insert": colors["color10"],
        "cursor_visual": colors["color13"],
        "cursor_replace": r["error"],
        "cursor_command": colors["color12"],
        "accent": r["accent"],
        "accent1": r["accent_alt"],
        "accent2": r["accent_soft"],
        "keyword": r["accent"],
        "type": r["accent_alt"],
        "func": r["info"],
        "variable": fg,
        "parameter": r["foreground_secondary"],
        "property": r["foreground_muted"],
        "constant": colors["color13"],
        "string": r["success"],
        "number": colors["color11"],
        "boolean": colors["color11"],
        "operator": colors["color12"],
        "punctuation": r["foreground_muted"],
        "special": colors["color14"],
        "error": r["error"],
        "warning": r["warning"],
        "info": r["info"],
        "hint": colors["color10"],
        "git_add": r["success"],
        "git_change": r["warning"],
        "git_delete": r["error"],
    }
