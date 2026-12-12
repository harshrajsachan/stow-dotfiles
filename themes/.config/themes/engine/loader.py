"""Palette discovery and schema validation."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from . import paths
from .schema import validate as validate_schema
from .state import atomic_write_json


class PaletteError(ValueError):
    pass


@lru_cache(maxsize=1)
def load_schema() -> dict:
    return json.loads(paths.SCHEMA.read_text(encoding="utf-8"))


def available_themes() -> list[str]:
    # Directories, not JSON files, are the selectable themes because they also
    # carry wallpapers and legacy assets used by wall_toggle.sh.
    themes = [
        path.parent.name
        for path in sorted(paths.PALETTES.glob("*/palette.json"))
        if path.is_file()
    ]
    if themes:
        return themes

    # Backwards compatibility for the flat palettes/<name>.json layout.
    return sorted(path.stem for path in paths.PALETTES.glob("*.json") if path.is_file())


def palette_path(name: str) -> Path:
    nested = paths.PALETTES / name / "palette.json"
    if nested.exists():
        return nested
    flat = paths.PALETTES / f"{name}.json"
    if flat.exists():
        return flat
    raise PaletteError(f"palette not found for theme {name!r}")


def validate_palette(data: dict, *, source: str = "<palette>") -> None:
    errors = validate_schema(data, load_schema(), load_schema())
    if errors:
        raise PaletteError(f"{source}: invalid palette:\n  " + "\n  ".join(errors))
    name = data.get("name")
    if not name:
        raise PaletteError(f"{source}: palette has no name")
    for variant in ("dark", "light"):
        expected_dark = variant == "dark"
        if data[variant]["is_dark"] is not expected_dark:
            raise PaletteError(
                f"{source}: {variant}.is_dark must be {str(expected_dark).lower()}"
            )


def load_theme(name: str) -> dict:
    path = palette_path(name)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PaletteError(f"{path}: {exc}") from exc
    validate_palette(data, source=str(path))
    if data["name"] != name:
        raise PaletteError(f"{path}: name field {data['name']!r} does not match {name!r}")
    return data


def load_all() -> dict[str, dict]:
    result: dict[str, dict] = {}
    for name in available_themes():
        result[name] = load_theme(name)
    return result


def save_theme(data: dict) -> None:
    name = data["name"]
    validate_palette(data, source=f"palette {name}")
    atomic_write_json(palette_path(name), data)


def theme_directory(name: str) -> Path:
    directory = paths.THEMES / name
    if not directory.is_dir() or directory.is_symlink():
        raise PaletteError(f"missing theme asset directory: {directory}")
    return directory
