"""``theme`` command line interface.

Public commands:
  theme apply
  theme set <theme>
  theme variant <dark|light|toggle>
  theme transparency <on|off|toggle>
  theme validate [--fix] [--json]
  theme status
  theme list [--json]
  theme preview [theme] [dark|light]
  theme reset
  theme menu
  theme test

Legacy theme-switch forms are still accepted so the existing i3 keybinding and
Rofi menu keep working unchanged.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import applier, generator, loader, paths, resolver, state as state_mod, validator
from .colors import contrast

COMMANDS = {
    "apply",
    "set",
    "variant",
    "transparency",
    "toggle-transparency",
    "toggle-variant",
    "validate",
    "check",
    "status",
    "list",
    "preview",
    "reset",
    "menu",
    "test",
    "help",
}

USAGE = """Usage:
  theme apply
  theme set <theme>
  theme variant <dark|light|toggle>
  theme transparency <on|off|toggle>
  theme toggle-transparency | toggle-variant
  theme validate [--fix] [--json]
  theme status
  theme list [--json]
  theme preview [theme] [dark|light] [--transparency on|off]
  theme reset
  theme menu
  theme test

Legacy (theme-switch):
  theme-switch <theme> [dark|light]
  theme-switch --transparency on|off|toggle
  theme-switch --variant dark|light|toggle
  theme-switch --status | --list | --preview | --reset | --apply | --test | --menu
"""


def notify(title: str, message: str, urgency: str = "normal") -> None:
    if shutil.which("notify-send") and os.environ.get("DISPLAY"):
        subprocess.run(
            ["notify-send", "-u", urgency, "-t", "2500", title, message],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


class CliError(RuntimeError):
    pass


def parse_on_off(value: str, current: bool | None = None) -> bool:
    lowered = value.lower()
    if lowered in ("on", "true", "1", "yes"):
        return True
    if lowered in ("off", "false", "0", "no"):
        return False
    if lowered == "toggle":
        return not bool(current)
    raise CliError("expected on, off or toggle")


def parse_variant(value: str, current: str | None = None) -> str:
    if value == "toggle":
        return "light" if current == "dark" else "dark"
    if value in ("dark", "light"):
        return value
    raise CliError("variant must be dark, light or toggle")


def parse_args(argv: list[str]) -> dict:
    parsed = {
        "action": None,
        "theme": None,
        "variant": None,
        "transparency": None,
        "fix": False,
        "json": False,
        "positionals": [],
    }
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg in ("-h", "--help"):
            parsed["action"] = "help"
        elif arg in COMMANDS:
            if parsed["action"] is not None:
                raise CliError(f"multiple commands: {parsed['action']} and {arg}")
            parsed["action"] = arg
        elif arg in ("--status", "--list", "--preview", "--reset", "--apply", "--test", "--menu"):
            if parsed["action"] is not None:
                raise CliError(f"multiple commands: {parsed['action']} and {arg}")
            parsed["action"] = arg[2:]
        elif arg == "--validate":
            parsed["action"] = "validate"
        elif arg == "--fix":
            parsed["fix"] = True
        elif arg == "--json":
            parsed["json"] = True
        elif arg == "--transparency":
            index += 1
            if index >= len(argv):
                raise CliError("--transparency needs on, off or toggle")
            parsed["transparency"] = argv[index]
        elif arg.startswith("--transparency="):
            parsed["transparency"] = arg.split("=", 1)[1]
        elif arg == "--variant":
            index += 1
            if index >= len(argv):
                raise CliError("--variant needs dark, light or toggle")
            parsed["variant"] = argv[index]
        elif arg.startswith("--variant="):
            parsed["variant"] = arg.split("=", 1)[1]
        elif arg.startswith("-"):
            raise CliError(f"unknown option: {arg}")
        else:
            parsed["positionals"].append(arg)
        index += 1

    action = parsed["action"]
    positionals = parsed["positionals"]

    if action is None:
        # Legacy positional form: theme [variant]
        if len(positionals) > 2:
            raise CliError("too many positional arguments")
        if positionals:
            parsed["theme"] = positionals[0]
        if len(positionals) == 2:
            parsed["variant"] = positionals[1]
    elif action == "set":
        if len(positionals) > 1:
            raise CliError("theme set takes exactly one theme")
        if positionals:
            parsed["theme"] = positionals[0]
    elif action == "variant":
        if len(positionals) > 1:
            raise CliError("theme variant takes exactly one value")
        if positionals:
            parsed["variant"] = positionals[0]
    elif action == "transparency":
        if len(positionals) > 1:
            raise CliError("theme transparency takes exactly one value")
        if positionals:
            parsed["transparency"] = positionals[0]
    elif action in ("preview",):
        if len(positionals) > 2:
            raise CliError("too many positional arguments")
        if positionals:
            parsed["theme"] = positionals[0]
        if len(positionals) == 2:
            parsed["variant"] = positionals[1]
    elif positionals:
        raise CliError(f"unexpected argument: {positionals[0]}")

    return parsed


def _resolved(state: dict) -> dict:
    palette = loader.load_theme(state["theme"])
    return resolver.resolve(state, palette)


def _snapshot_runtime() -> dict[str, bytes]:
    snapshot: dict[str, bytes] = {}
    if not paths.RUNTIME.exists():
        return snapshot
    for path in paths.RUNTIME.iterdir():
        if path.is_file():
            snapshot[path.name] = path.read_bytes()
    return snapshot


def _restore_runtime(snapshot: dict[str, bytes]) -> None:
    paths.RUNTIME.mkdir(parents=True, exist_ok=True)
    for name, data in snapshot.items():
        state_mod.atomic_write_bytes(paths.RUNTIME / name, data)
    for path in paths.RUNTIME.iterdir():
        if path.is_file() and path.name not in snapshot:
            path.unlink(missing_ok=True)


def _commit(staging: Path, resolved: dict, state: dict) -> None:
    paths.RUNTIME.mkdir(parents=True, exist_ok=True)
    (staging / "state.json").write_text(
        json.dumps(state, indent=2) + "\n", encoding="utf-8"
    )
    (staging / "colors.json").write_text(generator.colors_json(resolved), encoding="utf-8")
    for source in staging.iterdir():
        if source.is_file():
            os.replace(source, paths.RUNTIME / source.name)


def _transaction_locked(candidate: dict, previous: dict) -> dict:
    """Transaction body; the caller must already hold the state lock."""
    candidate = state_mod.normalize(candidate)
    state_mod.validate_state(candidate)

    previous_resolved = _resolved(previous)
    snapshot = _snapshot_runtime()
    staging = Path(tempfile.mkdtemp(prefix=".theme-staging-", dir=paths.THEMES))
    try:
        resolved = _resolved(candidate)
        failed_contrast = [
            check for check in validator.check_resolved(resolved) if not check["passed"]
        ]
        failed_distinct = [
            check
            for check in validator.check_ansi_distinctness(
                loader.load_theme(candidate["theme"])[candidate["variant"]]
            )
            if not check["passed"]
        ]
        if failed_contrast or failed_distinct:
            details = [
                f"{check['check']} ({check.get('ratio', check.get('distance'))} < "
                f"{check['minimum']})"
                for check in (failed_contrast + failed_distinct)[:12]
            ]
            raise CliError(
                "palette contrast validation failed; run `theme validate --fix`:\n  "
                + "\n  ".join(details)
            )

        generator.write_staging(resolved, staging)
        errors = validator.validate_rendered(staging, resolved)
        if errors:
            raise CliError("generated configuration validation failed:\n  " + "\n  ".join(errors))

        _commit(staging, resolved, candidate)
        state_mod.save_state(candidate)
        applier.apply(candidate["theme"], resolved, previous["theme"])
        return candidate
    except Exception:
        # Put the previous state, files and symlinks back before returning.
        _restore_runtime(snapshot)
        try:
            state_mod.save_state(previous)
        except Exception:
            pass
        try:
            applier.update_symlinks(previous["theme"])
            applier.reload_apps(previous_resolved)
        except Exception:
            pass
        raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def transaction(candidate: dict, previous: dict | None = None) -> dict:
    """Validate, render, commit and apply a state as one rollback-safe unit."""
    with state_mod.locked():
        previous = previous or state_mod.load_state()
        return _transaction_locked(candidate, previous)


def apply_mutation(mutator) -> dict:
    """Read current state, apply a mutator, and commit under one lock."""
    with state_mod.locked():
        previous = state_mod.load_state()
        return _transaction_locked(mutator(previous), previous)


def describe(state: dict) -> str:
    return (
        f"{state['theme']} / {state['variant']} / "
        f"transparency {'ON' if state['transparency'] else 'OFF'}"
    )


def cmd_status(args: dict) -> int:
    state = state_mod.load_state()
    resolved = _resolved(state)
    print(f"Theme        : {state['theme']}")
    print(f"Variant      : {state['variant']}")
    print(f"Transparency : {'ON' if state['transparency'] else 'OFF'}")
    print(f"Background   : {resolved['background']}")
    print(f"Foreground   : {resolved['foreground']}")
    print(f"Contrast     : {contrast(resolved['background'], resolved['foreground']):.2f}:1")
    print(f"State file   : {paths.STATE_FILE}")
    print(f"Runtime      : {paths.RUNTIME}")
    print(f"Current      : {paths.CURRENT.resolve()}")
    return 0


def cmd_list(args: dict) -> int:
    state = state_mod.load_state()
    themes = loader.available_themes()
    if args["json"]:
        print(json.dumps({"active": state, "themes": themes}, indent=2))
        return 0
    for name in themes:
        marker = "*" if name == state["theme"] else " "
        print(f"{marker} {name}")
    print(f"\nactive: {describe(state)}")
    return 0


def cmd_preview(args: dict) -> int:
    current = state_mod.load_state()
    state = dict(current)
    if args["theme"]:
        state["theme"] = args["theme"]
    if args["variant"]:
        state["variant"] = parse_variant(args["variant"], current["variant"])
    if args["transparency"] is not None:
        state["transparency"] = parse_on_off(args["transparency"], current["transparency"])
    state_mod.validate_state(state)
    resolved = _resolved(state)
    failures = [
        check for check in validator.check_resolved(resolved) if not check["passed"]
    ]
    print(describe(state))
    print(f"background   {resolved['background']}")
    print(f"foreground   {resolved['foreground']}")
    print(f"contrast     {contrast(resolved['background'], resolved['foreground']):.2f}:1")
    print(f"selection    {resolved['selection_background']} / {resolved['selection_foreground']}")
    print(f"accent       {resolved['accent']}")
    print(f"checks       {'PASS' if not failures else f'FAIL ({len(failures)})'}")
    for check in failures[:10]:
        print(
            f"  - {check['check']}: {check['ratio']} < {check['minimum']}"
        )
    if args["json"]:
        print(json.dumps(resolved, indent=2))
    return 0


def cmd_validate(args: dict) -> int:
    with state_mod.locked():
        if args["fix"]:
            report = validator.repair_all()
        else:
            report = validator.validate_all()
        json_path, md_path = validator.write_reports(report)
    summary = report["summary"]
    if args["json"]:
        print(json.dumps(summary, indent=2))
    else:
        print(
            f"{summary['combinations']} combinations: "
            f"{summary['passed']} passed, {summary['failed']} failed, "
            f"{summary['failed_checks']} failed checks"
        )
        for item in report["combinations"]:
            if item["status"] == "FAIL":
                names = ", ".join(check.get("check", "?") for check in item["failures"][:6])
                print(
                    f"  FAIL {item['theme']}/{item['variant']}/"
                    f"{'on' if item['transparency'] else 'off'}: {names}"
                )
        print(f"report: {md_path}")
        print(f"json  : {json_path}")
    return 0 if summary["failed"] == 0 else 1


def cmd_apply(args: dict) -> int:
    current = apply_mutation(lambda previous: dict(previous))
    print(f"applied {describe(current)}")
    return 0


def cmd_reset(args: dict) -> int:
    def reset(previous: dict) -> dict:
        candidate = state_mod.default_state()
        candidate["transparency"] = False
        return candidate

    candidate = apply_mutation(reset)
    notify("Theme Reset", describe(candidate))
    print(describe(candidate))
    return 0


def cmd_test(args: dict) -> int:
    report = validator.validate_all()
    json_path, md_path = validator.write_reports(report)
    summary = report["summary"]
    print(
        f"Tested {summary['combinations']} theme/variant/transparency combinations."
    )
    if summary["failed"]:
        print(
            f"FAILED: {summary['failed']} combinations, "
            f"{summary['failed_checks']} checks"
        )
        for item in report["combinations"]:
            if item["status"] == "FAIL":
                names = ", ".join(check.get("check", "?") for check in item["failures"][:8])
                print(
                    f"  {item['theme']}/{item['variant']}/"
                    f"{'on' if item['transparency'] else 'off'}: {names}"
                )
        print(f"report: {md_path}")
        return 1
    print(
        f"PASS: {summary['passed']} combinations rendered and validated; "
        f"all checks meet WCAG targets."
    )
    print(f"report: {md_path}")
    return 0


def cmd_menu(args: dict) -> int:
    menu = paths.HOME / ".config" / "rofi" / "theme-menu"
    if not menu.exists():
        raise CliError(f"theme menu not found: {menu}")
    return subprocess.run([str(menu)]).returncode


def _apply_change(args: dict) -> int:
    def mutate(previous: dict) -> dict:
        candidate = dict(previous)
        if args["theme"] is not None:
            candidate["theme"] = args["theme"]
        if args["variant"] is not None:
            candidate["variant"] = parse_variant(args["variant"], previous["variant"])
        if args["transparency"] is not None:
            candidate["transparency"] = parse_on_off(
                args["transparency"], previous["transparency"]
            )
        return candidate

    candidate = apply_mutation(mutate)
    notify("Theme Changed", describe(candidate))
    print(f"theme        : {candidate['theme']}")
    print(f"variant      : {candidate['variant']}")
    print(f"transparency : {'ON' if candidate['transparency'] else 'OFF'}")
    print(f"runtime      : {paths.RUNTIME}")
    return 0


def run(argv: list[str]) -> int:
    args = parse_args(argv)
    action = args["action"]

    if action in (None, "help"):
        if action is None and not (
            args["theme"] or args["variant"] or args["transparency"] is not None
        ):
            print(USAGE)
            return 0
        if action == "help":
            print(USAGE)
            return 0
        return _apply_change(args)

    if action == "menu":
        return cmd_menu(args)
    if action == "status":
        return cmd_status(args)
    if action == "list":
        return cmd_list(args)
    if action == "preview":
        return cmd_preview(args)
    if action in ("validate", "check"):
        return cmd_validate(args)
    if action == "test":
        return cmd_test(args)
    if action == "apply":
        return cmd_apply(args)
    if action == "reset":
        return cmd_reset(args)
    if action == "toggle-transparency":
        args["transparency"] = "toggle"
        return _apply_change(args)
    if action == "toggle-variant":
        args["variant"] = "toggle"
        return _apply_change(args)
    if action in ("set", "variant", "transparency"):
        return _apply_change(args)

    print(USAGE)
    return 1


def main() -> None:
    try:
        raise SystemExit(run(sys.argv[1:]))
    except (CliError, loader.PaletteError, applier.ApplyError, ValueError) as exc:
        notify("Theme Error", str(exc), "critical")
        print(f"Theme Error: {exc}", file=sys.stderr)
        raise SystemExit(1)
    except KeyboardInterrupt:
        raise SystemExit(130)


if __name__ == "__main__":
    main()
