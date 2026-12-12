"""Atomic, locked, self-healing state handling.

``state.json`` is the only writable source of truth for theme, variant and
transparency.  Mutating commands take an exclusive lock so two simultaneous
switches can never interleave.
"""

from __future__ import annotations

import fcntl
import json
import os
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from . import paths

STATE_KEYS = ("theme", "variant", "transparency")
VARIANTS = ("dark", "light")


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        try:
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        except OSError:
            pass
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def atomic_write_json(path: Path, data: dict) -> None:
    atomic_write(path, json.dumps(data, indent=2, sort_keys=False) + "\n")


@contextmanager
def locked() -> Iterator[None]:
    paths.LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    with paths.LOCK_FILE.open("w", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _detect_current() -> dict:
    theme = "catppuccin"
    variant = "dark"
    try:
        target = paths.CURRENT.resolve()
        if target.is_dir():
            theme = target.name
            conf = target / "theme.conf"
            if conf.exists():
                text = conf.read_text(encoding="utf-8")
                if 'APPEARANCE="light"' in text:
                    variant = "light"
                elif 'APPEARANCE="dark"' in text:
                    variant = "dark"
    except OSError:
        pass
    return {"theme": theme, "variant": variant, "transparency": False}


def default_state() -> dict:
    if paths.DEFAULT_STATE.exists():
        try:
            data = _read_json(paths.DEFAULT_STATE)
            return normalize(data)
        except (OSError, ValueError, TypeError):
            pass
    return _detect_current()


def normalize(data: dict) -> dict:
    state = {
        "theme": str(data.get("theme", "catppuccin")),
        "variant": str(data.get("variant", "dark")),
        "transparency": bool(data.get("transparency", False)),
    }
    return state


def validate_state(state: dict, themes: list[str] | None = None) -> None:
    from . import loader

    if not isinstance(state, dict):
        raise ValueError("state must be a JSON object")
    for key in STATE_KEYS:
        if key not in state:
            raise ValueError(f"state is missing {key!r}")
    if not isinstance(state["theme"], str) or not state["theme"]:
        raise ValueError("state.theme must be a non-empty string")
    if state["variant"] not in VARIANTS:
        raise ValueError(f"state.variant must be dark or light, got {state['variant']!r}")
    if not isinstance(state["transparency"], bool):
        raise ValueError("state.transparency must be true or false")
    known = themes if themes is not None else loader.available_themes()
    if state["theme"] not in known:
        raise ValueError(f"unknown theme: {state['theme']}. Available: {', '.join(known)}")


def _quarantine_invalid(reason: str) -> None:
    if not paths.STATE_FILE.exists():
        return
    stamp = time.strftime("%Y%m%d-%H%M%S")
    try:
        bad = paths.STATE_FILE.with_name(f"state.invalid-{stamp}.json")
        paths.STATE_FILE.replace(bad)
        print(f"warning: invalid state ({reason}); moved to {bad}", file=sys.stderr)
    except OSError:
        pass


def load_state(*, recover: bool = True) -> dict:
    """Read the authoritative state.

    If ``state.json`` is corrupt or references an unknown theme/variant, fall
    back to the last known-good copy (or the default state) and repair the file
    atomically.  This guarantees callers never receive an unvalidated state.
    """
    from . import loader

    themes = loader.available_themes()
    if paths.STATE_FILE.exists():
        try:
            state = normalize(_read_json(paths.STATE_FILE))
            validate_state(state, themes)
            return state
        except (OSError, ValueError, TypeError) as exc:
            if not recover:
                raise
            _quarantine_invalid(str(exc))

    if paths.LAST_GOOD_STATE.exists():
        try:
            state = normalize(_read_json(paths.LAST_GOOD_STATE))
            validate_state(state, themes)
            atomic_write_json(paths.STATE_FILE, state)
            return state
        except (OSError, ValueError, TypeError):
            pass

    state = default_state()
    validate_state(state, themes)
    atomic_write_json(paths.STATE_FILE, state)
    atomic_write_json(paths.LAST_GOOD_STATE, state)
    return state


def save_state(state: dict) -> dict:
    """Validate then atomically persist a state object."""
    from . import loader

    state = normalize(state)
    validate_state(state)
    atomic_write_json(paths.STATE_FILE, state)
    atomic_write_json(paths.LAST_GOOD_STATE, state)
    return state
