"""Small, dependency-free colour helpers used by the whole theme engine.

Everything here works on ``#RRGGBB`` strings.  The functions are deliberately
kept pure so the validator and generators can share exactly the same maths.
"""

from __future__ import annotations

import colorsys
import math
import re

HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
WHITE = "#FFFFFF"
BLACK = "#000000"


def is_hex(value: object) -> bool:
    return isinstance(value, str) and HEX_RE.fullmatch(value) is not None


def rgb(value: str) -> tuple[int, int, int]:
    if not is_hex(value):
        raise ValueError(f"invalid colour: {value!r}")
    raw = value.lstrip("#")
    return tuple(int(raw[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def hexc(r: float, g: float, b: float) -> str:
    return "#{:02X}{:02X}{:02X}".format(
        max(0, min(255, round(r))),
        max(0, min(255, round(g))),
        max(0, min(255, round(b))),
    )


def hex_tuple(values: tuple[float, float, float]) -> str:
    return hexc(*values)


def hash_for_alpha(value: str, alpha: int) -> str:
    """Return an ``#AARRGGBB`` colour used by Polybar/X11 style configs."""
    return f"#{alpha:02X}{value.lstrip('#').upper()}"


def rgba(value: str, alpha: float) -> str:
    r, g, b = rgb(value)
    return f"rgba({r}, {g}, {b}, {alpha:.2f})"


def mix(a: str, b: str, amount: float) -> str:
    amount = max(0.0, min(1.0, amount))
    ar, ag, ab = rgb(a)
    br, bg, bb = rgb(b)
    return hexc(
        ar + (br - ar) * amount,
        ag + (bg - ag) * amount,
        ab + (bb - ab) * amount,
    )


def luminance(value: str) -> float:
    channels = []
    for channel in rgb(value):
        channel = channel / 255.0
        channels.append(
            channel / 12.92
            if channel <= 0.04045
            else ((channel + 0.055) / 1.055) ** 2.4
        )
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast(a: str, b: str) -> float:
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def wcag_grade(ratio: float, large: bool = False) -> str:
    if ratio >= (4.5 if large else 7.0):
        return "AAA" if not large else "AA"
    if ratio >= 4.5:
        return "AA"
    if large and ratio >= 3.0:
        return "AA-large"
    return "FAIL"


def distance(a: str, b: str) -> float:
    """Plain sRGB Euclidean distance, good enough for ANSI separation checks."""
    ar, ag, ab = rgb(a)
    br, bg, bb = rgb(b)
    return math.sqrt((ar - br) ** 2 + (ag - bg) ** 2 + (ab - bb) ** 2)


def _hls(value: str) -> tuple[float, float, float]:
    r, g, b = (channel / 255.0 for channel in rgb(value))
    return colorsys.rgb_to_hls(r, g, b)


def _from_hls(h: float, l: float, s: float) -> str:
    r, g, b = colorsys.hls_to_rgb(h % 1.0, max(0.0, min(1.0, l)), max(0.0, min(1.0, s)))
    return hexc(r * 255.0, g * 255.0, b * 255.0)


def adjust_contrast(value: str, background: str, target: float) -> str:
    """Minimally move a colour along lightness until it reaches ``target``.

    Hue and saturation are preserved so each theme keeps its identity.  If the
    requested ratio is impossible, the extreme (white or black) is returned.
    """
    if contrast(value, background) >= target:
        return value.upper()

    h, l, s = _hls(value)
    direction = 1.0 if luminance(background) < 0.5 else -1.0

    # Prefer the side of the background that can actually reach the target.
    if contrast(WHITE, background) < target and contrast(BLACK, background) >= target:
        direction = -1.0
    elif contrast(BLACK, background) < target and contrast(WHITE, background) >= target:
        direction = 1.0

    steps = 200
    for step in range(1, steps + 1):
        candidate = _from_hls(h, l + direction * step / steps, s)
        if contrast(candidate, background) >= target:
            return candidate

    fallback = WHITE if contrast(WHITE, background) >= contrast(BLACK, background) else BLACK
    return fallback


def shift_hue(value: str, degrees: float, lightness_delta: float = 0.0) -> str:
    h, l, s = _hls(value)
    return _from_hls(h + degrees / 360.0, l + lightness_delta, s)


def best_text_on(background: str, candidates: list[str]) -> str:
    return max(candidates, key=lambda candidate: contrast(background, candidate))


def readable_on(background: str, palette: dict) -> str:
    candidates = [
        palette["foreground"],
        palette["background"],
        palette["colors"]["color0"],
        palette["colors"]["color15"],
        WHITE,
        BLACK,
    ]
    return best_text_on(background, candidates)
