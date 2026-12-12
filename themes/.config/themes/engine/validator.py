"""WCAG 2.2 contrast validation, palette repair and report generation."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from . import generator, loader, paths, resolver
from .colors import (
    BLACK,
    WHITE,
    adjust_contrast,
    contrast,
    distance,
    luminance,
    mix,
    shift_hue,
    wcag_grade,
)
from .state import atomic_write

TEXT_MIN = 4.5
UI_MIN = 3.0
ANSI_BLACK_MIN = 1.35
ANSI_TEXT_MIN = 4.5
GROUP_DISTANCE_MIN = 25.0
BRIGHT_PAIR_DISTANCE_MIN = 10.0

PALETTE_TEXT_ROLES = (
    "foreground",
    "foreground_secondary",
    "foreground_muted",
    "accent",
    "accent_alt",
    "accent_soft",
    "error",
    "warning",
    "success",
    "info",
    "urgent",
)
PALETTE_UI_ROLES = ("border", "cursor")


def _check(name: str, fg: str, bg: str, minimum: float, *, kind: str = "text") -> dict:
    ratio = contrast(fg, bg)
    return {
        "check": name,
        "foreground": fg,
        "background": bg,
        "ratio": round(ratio, 2),
        "minimum": minimum,
        "wcag": wcag_grade(ratio, large=(kind != "text")),
        "passed": ratio + 1e-9 >= minimum,
    }


def check_resolved(resolved: dict) -> list[dict]:
    checks: list[dict] = []
    bg = resolved["background"]

    for role in (
        "foreground",
        "foreground_secondary",
        "foreground_muted",
        "error",
        "warning",
        "success",
        "info",
    ):
        checks.append(_check(f"{role}/background", resolved[role], bg, TEXT_MIN))

    for role in ("accent", "accent_alt", "accent_soft", "urgent"):
        checks.append(_check(f"{role}/background", resolved[role], bg, UI_MIN, kind="ui"))

    checks.append(
        _check(
            "selection_foreground/selection_background",
            resolved["selection_foreground"],
            resolved["selection_background"],
            TEXT_MIN,
        )
    )
    checks.append(
        _check(
            "cursor_text/cursor",
            resolved["cursor_text_color"],
            resolved["cursor"],
            TEXT_MIN,
        )
    )
    checks.append(_check("cursor/background", resolved["cursor"], bg, UI_MIN, kind="ui"))
    checks.append(_check("border/background", resolved["border"], bg, UI_MIN, kind="ui"))

    for surface in ("surface", "surface_elevated"):
        checks.append(
            _check(f"foreground/{surface}", resolved["foreground"], resolved[surface], TEXT_MIN)
        )

    for index in range(16):
        key = f"color{index}"
        minimum = ANSI_BLACK_MIN if index in (0, 8) else ANSI_TEXT_MIN
        checks.append(
            _check(
                f"{key}/background",
                resolved["colors"][key],
                bg,
                minimum,
                kind="ansi",
            )
        )

    # Syntax roles are the ones Neovim actually paints text with.
    for role in (
        "fg",
        "fg1",
        "fg2",
        "accent",
        "accent1",
        "accent2",
        "keyword",
        "type",
        "func",
        "variable",
        "parameter",
        "property",
        "constant",
        "string",
        "number",
        "boolean",
        "operator",
        "punctuation",
        "special",
        "error",
        "warning",
        "info",
        "hint",
        "git_add",
        "git_change",
        "git_delete",
    ):
        checks.append(_check(f"nvim.{role}/background", resolved["syntax"][role], bg, TEXT_MIN))

    return checks


def check_ansi_distinctness(palette: dict) -> list[dict]:
    colors = palette["colors"]
    results: list[dict] = []
    groups = (range(0, 8), range(8, 16))
    for group in groups:
        items = list(group)
        for position, left in enumerate(items):
            for right in items[position + 1:]:
                a = colors[f"color{left}"]
                b = colors[f"color{right}"]
                value = distance(a, b)
                results.append(
                    {
                        "check": f"color{left}~color{right}",
                        "distance": round(value, 2),
                        "minimum": GROUP_DISTANCE_MIN,
                        "passed": value + 1e-9 >= GROUP_DISTANCE_MIN,
                    }
                )
    for index in range(8):
        a = colors[f"color{index}"]
        b = colors[f"color{index + 8}"]
        value = distance(a, b)
        results.append(
            {
                "check": f"color{index}~color{index + 8}",
                "distance": round(value, 2),
                "minimum": BRIGHT_PAIR_DISTANCE_MIN,
                "passed": value + 1e-9 >= BRIGHT_PAIR_DISTANCE_MIN,
            }
        )
    return results


def validate_rendered(directory: Path, resolved: dict) -> list[str]:
    """Check that generated files exist, parse, and contain the resolved values."""
    errors: list[str] = []
    required = set(generator.generate(resolved))
    for name in sorted(required):
        path = directory / name
        if not path.exists() or path.stat().st_size == 0:
            errors.append(f"generated file missing or empty: {name}")
            continue
        text = path.read_text(encoding="utf-8")
        if name == "colors.json":
            try:
                data = json.loads(text)
            except ValueError as exc:
                errors.append(f"colors.json is invalid JSON: {exc}")
            else:
                for key in ("background", "foreground", "accent", "colors", "syntax"):
                    if key not in data:
                        errors.append(f"colors.json missing {key}")
        elif name == "alacritty.toml":
            try:
                tomllib.loads(text)
            except Exception as exc:  # noqa: BLE001 - report parser text
                errors.append(f"alacritty.toml is invalid TOML: {exc}")
            if f'background = "{resolved["background"]}"' not in text:
                errors.append("alacritty background does not match resolved palette")
        elif name == "kitty.conf":
            if f"background {resolved['background']}\n" not in text:
                errors.append("kitty background does not match resolved palette")
            if f"foreground {resolved['foreground']}\n" not in text:
                errors.append("kitty foreground does not match resolved palette")
            for key in generator.ANSI_KEYS:
                if f"{key} {resolved['colors'][key]}\n" not in text:
                    errors.append(f"kitty {key} missing")
        elif name == "polybar.ini":
            for key, value in (
                ("base", resolved["background"]),
                ("text", resolved["foreground"]),
                ("accent", resolved["accent"]),
                ("blood", resolved["urgent"]),
            ):
                if f"{key} = {value}" not in text:
                    errors.append(f"polybar {key} does not match resolved palette")
        elif name == "i3.conf":
            if f"set $bg         {resolved['background']}" not in text:
                errors.append("i3 background does not match resolved palette")
            if f"set $white      {resolved['foreground']}" not in text:
                errors.append("i3 foreground does not match resolved palette")
            if "client.focused" not in text:
                errors.append("i3 focused client colours missing")
        elif name == "dunst.conf":
            if f'transparency = {resolved["dunst_transparency"]}' not in text:
                errors.append("dunst transparency does not match state")
            if f'background = "{resolved["background"]}"' not in text:
                errors.append("dunst background does not match resolved palette")
        elif name == "rofi.rasi":
            expected = resolved["background"] if not resolved["transparency"] else None
            if expected and f"background: {expected};" not in text:
                errors.append("rofi background does not match resolved palette")
            if f"selected-normal-background: {resolved['selection_background']};" not in text:
                errors.append("rofi selection background missing")
            if text.count("{") != text.count("}"):
                errors.append("rofi braces are unbalanced")
        elif name == "cava.conf":
            if "[color]" not in text:
                errors.append("cava has no [color] section")
            if f"background = '{resolved['background']}'" not in text:
                errors.append("cava background does not match resolved palette")
        elif name == "i3lock.conf":
            if "inside_color=" not in text or "ring_color=" not in text:
                errors.append("i3lock colours missing")
        elif name == "picom.conf":
            if f"active-opacity = {resolved['picom_active_opacity']};" not in text:
                errors.append("picom active-opacity does not match state")
            if f"inactive-opacity = {resolved['picom_inactive_opacity']};" not in text:
                errors.append("picom inactive-opacity does not match state")
        elif name == "flameshot.ini":
            if f"uiColor={resolved['info']}" not in text:
                errors.append("flameshot uiColor does not match resolved palette")
        elif name == "nvim.lua":
            if 'local palette = {' not in text or "set(0, \"Normal\"" not in text:
                errors.append("nvim theme is incomplete")
            if shutil.which("luac"):
                result = subprocess.run(
                    ["luac", "-p", str(path)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if result.returncode != 0:
                    errors.append(f"nvim.lua syntax error: {result.stderr.strip()}")
    return errors


def validate_render(resolved: dict) -> list[str]:
    with tempfile.TemporaryDirectory(prefix="theme-render-") as tmp:
        directory = Path(tmp)
        for name, text in generator.generate(resolved).items():
            (directory / name).write_text(text, encoding="utf-8")
        return validate_rendered(directory, resolved)


def validate_combination(theme: dict, variant: str, transparency: bool) -> dict:
    state = {
        "theme": theme["name"],
        "variant": variant,
        "transparency": transparency,
    }
    resolved = resolver.resolve(state, theme)
    checks = check_resolved(resolved)
    distinct = check_ansi_distinctness(theme[variant])
    render_errors = validate_render(resolved)
    failures = [item for item in checks if not item["passed"]]
    failures += [item for item in distinct if not item["passed"]]
    failures += [{"check": "render", "detail": error} for error in render_errors]
    return {
        "theme": theme["name"],
        "variant": variant,
        "transparency": transparency,
        "background": resolved["background"],
        "checks": checks,
        "distinctness": distinct,
        "render_errors": render_errors,
        "failures": failures,
        "status": "PASS" if not failures else "FAIL",
    }


def validate_theme(theme: dict) -> list[dict]:
    return [
        validate_combination(theme, variant, transparency)
        for variant in ("dark", "light")
        for transparency in (False, True)
    ]


def validate_all() -> dict:
    themes = loader.load_all()
    combinations: list[dict] = []
    for name in sorted(themes):
        combinations.extend(validate_theme(themes[name]))
    failures = sum(len(item["failures"]) for item in combinations)
    return {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "themes": sorted(themes),
        "combinations": combinations,
        "summary": {
            "combinations": len(combinations),
            "passed": sum(1 for item in combinations if item["status"] == "PASS"),
            "failed": sum(1 for item in combinations if item["status"] == "FAIL"),
            "failed_checks": failures,
        },
    }


def _repair_role(palette: dict, role: str, bg: str, minimum: float, corrections: list[dict]) -> None:
    before = palette[role]
    after = adjust_contrast(before, bg, minimum)
    if after != before:
        palette[role] = after
        corrections.append(
            {
                "role": role,
                "before": before,
                "after": after,
                "against": bg,
                "before_ratio": round(contrast(before, bg), 2),
                "after_ratio": round(contrast(after, bg), 2),
                "minimum": minimum,
            }
        )


def _repair_surface(palette: dict, role: str, fg: str, corrections: list[dict]) -> None:
    before = palette[role]
    after = adjust_contrast(before, fg, TEXT_MIN)
    if after != before:
        palette[role] = after
        corrections.append(
            {
                "role": role,
                "before": before,
                "after": after,
                "against": fg,
                "before_ratio": round(contrast(before, fg), 2),
                "after_ratio": round(contrast(after, fg), 2),
                "minimum": TEXT_MIN,
            }
        )


def _make_distinct(
    value: str,
    others: list[str],
    background: str,
    minimum_contrast: float,
    minimum_distance: float,
) -> str:
    if all(distance(value, other) >= minimum_distance for other in others):
        return value
    for hue in (0, 8, -8, 16, -16, 24, -24, 32, -32, 45, -45):
        for light in (0.0, 0.04, -0.04, 0.08, -0.08, 0.12, -0.12):
            candidate = adjust_contrast(shift_hue(value, hue, light), background, minimum_contrast)
            if all(distance(candidate, other) >= minimum_distance for other in others):
                return candidate
    target = WHITE if luminance(background) < 0.5 else BLACK
    for amount in (0.15, 0.30, 0.45, 0.60):
        candidate = adjust_contrast(mix(value, target, amount), background, minimum_contrast)
        if all(distance(candidate, other) >= minimum_distance for other in others):
            return candidate
    return value


def _repair_distinctness(palette: dict, corrections: list[dict]) -> None:
    colors = palette["colors"]
    bg = palette["background"]
    for _ in range(3):
        for group_start in (0, 8):
            for left_offset in range(7):
                left = group_start + left_offset
                for right in range(left + 1, group_start + 8):
                    left_key = f"color{left}"
                    right_key = f"color{right}"
                    minimum = ANSI_BLACK_MIN if right in (0, 8) else ANSI_TEXT_MIN
                    before = colors[right_key]
                    after = _make_distinct(
                        before,
                        [colors[f"color{i}"] for i in range(group_start, group_start + 8) if i != right],
                        bg,
                        minimum,
                        GROUP_DISTANCE_MIN,
                    )
                    if after != before:
                        colors[right_key] = after
                        corrections.append(
                            {
                                "role": right_key,
                                "before": before,
                                "after": after,
                                "against": bg,
                                "reason": "ansi-distinctness",
                            }
                        )
        for index in range(8):
            normal_key = f"color{index}"
            bright_key = f"color{index + 8}"
            before = colors[bright_key]
            after = _make_distinct(
                before,
                [colors[normal_key]],
                bg,
                ANSI_BLACK_MIN if index == 0 else ANSI_TEXT_MIN,
                BRIGHT_PAIR_DISTANCE_MIN,
            )
            if after != before:
                colors[bright_key] = after
                corrections.append(
                    {
                        "role": bright_key,
                        "before": before,
                        "after": after,
                        "against": bg,
                        "reason": "ansi-bright-distinctness",
                    }
                )


def repair_theme(theme: dict) -> list[dict]:
    corrections: list[dict] = []
    for variant in ("dark", "light"):
        variant_start = len(corrections)
        palette = theme[variant]
        bg = palette["background"]

        for role in PALETTE_TEXT_ROLES:
            _repair_role(palette, role, bg, TEXT_MIN, corrections)
        for role in PALETTE_UI_ROLES:
            _repair_role(palette, role, bg, UI_MIN, corrections)

        # Selection and cursor pairs use their own background.
        before = palette["selection_foreground"]
        after = adjust_contrast(before, palette["selection_background"], TEXT_MIN)
        if after != before:
            palette["selection_foreground"] = after
            corrections.append(
                {
                    "role": "selection_foreground",
                    "before": before,
                    "after": after,
                    "against": palette["selection_background"],
                    "before_ratio": round(contrast(before, palette["selection_background"]), 2),
                    "after_ratio": round(contrast(after, palette["selection_background"]), 2),
                    "minimum": TEXT_MIN,
                }
            )

        before = palette["cursor_text_color"]
        after = adjust_contrast(before, palette["cursor"], TEXT_MIN)
        if after != before:
            palette["cursor_text_color"] = after
            corrections.append(
                {
                    "role": "cursor_text_color",
                    "before": before,
                    "after": after,
                    "against": palette["cursor"],
                    "before_ratio": round(contrast(before, palette["cursor"]), 2),
                    "after_ratio": round(contrast(after, palette["cursor"]), 2),
                    "minimum": TEXT_MIN,
                }
            )

        _repair_surface(palette, "surface", palette["foreground"], corrections)
        _repair_surface(palette, "surface_elevated", palette["foreground"], corrections)

        for index in range(16):
            key = f"color{index}"
            minimum = ANSI_BLACK_MIN if index in (0, 8) else ANSI_TEXT_MIN
            before = palette["colors"][key]
            after = adjust_contrast(before, bg, minimum)
            if after != before:
                palette["colors"][key] = after
                corrections.append(
                    {
                        "role": key,
                        "before": before,
                        "after": after,
                        "against": bg,
                        "before_ratio": round(contrast(before, bg), 2),
                        "after_ratio": round(contrast(after, bg), 2),
                        "minimum": minimum,
                    }
                )

        _repair_distinctness(palette, corrections)
        for change in corrections[variant_start:]:
            change["variant"] = variant

    return corrections


def repair_all() -> dict:
    themes = loader.load_all()
    all_corrections: dict[str, dict[str, list[dict]]] = {}
    for name in sorted(themes):
        changes = repair_theme(themes[name])
        if changes:
            loader.save_theme(themes[name])
            all_corrections[name] = {}
            for change in changes:
                all_corrections[name].setdefault(change.get("role", "?"), []).append(change)
    report = validate_all()
    report["corrections"] = all_corrections
    return report


def render_markdown(report: dict) -> str:
    summary = report["summary"]
    lines = [
        "# Theme validation report",
        "",
        f"Generated: {report['generated']}",
        "",
        f"- Combinations: {summary['combinations']}",
        f"- Passing: {summary['passed']}",
        f"- Failing: {summary['failed']}",
        f"- Failed checks: {summary['failed_checks']}",
        "",
        "## Per-combination results",
        "",
        "| Theme | Variant | Transparency | Status | Failed checks |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in report["combinations"]:
        failures = item["failures"]
        detail = ", ".join(check["check"] for check in failures[:4])
        if len(failures) > 4:
            detail += f", +{len(failures) - 4} more"
        lines.append(
            f"| {item['theme']} | {item['variant']} | "
            f"{'on' if item['transparency'] else 'off'} | {item['status']} | {detail or '-'} |"
        )

    corrections = report.get("corrections", {})
    if corrections:
        lines += ["", "## Automatically corrected colours", ""]
        for theme, roles in sorted(corrections.items()):
            lines.append(f"### {theme}")
            lines.append("")
            lines.append("| Role | Before | After | Against | Ratio |")
            lines.append("| --- | --- | --- | --- | --- |")
            for role, changes in sorted(roles.items()):
                for change in changes:
                    before_ratio = change.get("before_ratio", "-")
                    after_ratio = change.get("after_ratio", "-")
                    lines.append(
                        f"| {role} | {change['before']} | {change['after']} | "
                        f"{change.get('against', '-')} | {before_ratio} -> {after_ratio} |"
                    )
            lines.append("")

    return "\n".join(lines) + "\n"


def write_reports(report: dict) -> tuple[Path, Path]:
    paths.REPORTS.mkdir(parents=True, exist_ok=True)
    json_path = paths.REPORTS / "validation.json"
    md_path = paths.REPORTS / "validation.md"
    atomic_write(json_path, json.dumps(report, indent=2) + "\n")
    atomic_write(md_path, render_markdown(report))
    return json_path, md_path
