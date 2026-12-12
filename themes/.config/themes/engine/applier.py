"""Apply generated files to the live desktop without restarting the session."""

from __future__ import annotations

import configparser
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

from . import paths

APPEARANCE_CONF = paths.THEMES / "appearance.conf"


class ApplyError(RuntimeError):
    pass


def _run(command: list[str], *, check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        text=True,
        capture_output=True,
        check=False if not check else True,
    )


def _atomic_symlink(link: Path, target: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    tmp = link.with_name(f".{link.name}.tmp-{os.getpid()}")
    tmp.unlink(missing_ok=True)
    tmp.symlink_to(target)
    os.replace(tmp, link)


def update_symlinks(theme: str) -> None:
    target = paths.THEMES / theme
    if not target.is_dir() or target.is_symlink():
        raise ApplyError(f"invalid theme asset directory: {target}")
    resolved_target = target.resolve()
    resolved_root = paths.THEMES.resolve()
    if resolved_root not in resolved_target.parents:
        raise ApplyError(f"theme escapes themes directory: {resolved_target}")

    current_ok = (
        paths.CURRENT.is_symlink()
        and paths.CURRENT.resolve() == resolved_target
    )
    if not current_ok:
        _atomic_symlink(paths.CURRENT, target)

    _atomic_symlink(paths.ROFI_LINK, paths.RUNTIME / "rofi.rasi")
    _atomic_symlink(paths.CAVA_LINK, paths.RUNTIME / "cava.conf")
    _atomic_symlink(paths.FLAMESHOT_LINK, paths.RUNTIME / "flameshot.ini")


# ---------------------------------------------------------------------------
# Freedesktop / GTK appearance
# ---------------------------------------------------------------------------

def _conf_get(path: Path, key: str, section: str = "") -> str:
    if not path.exists():
        return ""
    current = ""
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1].strip()
            continue
        if section and current != section:
            continue
        if "=" not in line:
            continue
        left, right = line.split("=", 1)
        if left.strip() == key:
            return right.strip().strip('"').strip("'")
    return ""


def _ini_set(path: Path, section: str, key: str, value: str) -> None:
    parser = configparser.ConfigParser()
    parser.optionxform = str  # type: ignore[assignment]
    if path.exists():
        try:
            parser.read(path)
        except configparser.Error:
            parser = configparser.ConfigParser()
            parser.optionxform = str  # type: ignore[assignment]
    if not parser.has_section(section):
        parser.add_section(section)
    parser.set(section, key, value)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        parser.write(handle)


def _xsettings_set(key: str, value: str) -> None:
    if not paths.XSETTINGS_CONF.exists():
        return
    lines = paths.XSETTINGS_CONF.read_text(encoding="utf-8").splitlines()
    found = False
    out = []
    for line in lines:
        if line.split(maxsplit=1)[0:1] == [key]:
            out.append(f"{key} {value}")
            found = True
        else:
            out.append(line)
    if not found:
        out.append(f"{key} {value}")
    paths.XSETTINGS_CONF.write_text("\n".join(out) + "\n", encoding="utf-8")


def _restart_dolphin() -> None:
    if not shutil.which("pgrep"):
        return
    if _run(["pgrep", "-x", "dolphin"]).returncode != 0:
        return
    if shutil.which("kquitapp6"):
        _run(["kquitapp6", "dolphin"])
    else:
        _run(["pkill", "-x", "dolphin"])
    for _ in range(20):
        if _run(["pgrep", "-x", "dolphin"]).returncode != 0:
            break
        time.sleep(0.1)
    if _run(["pgrep", "-x", "dolphin"]).returncode == 0:
        _run(["pkill", "-9", "-x", "dolphin"])
        time.sleep(0.2)
    subprocess.Popen(
        ["setsid", "dolphin"],
        env=os.environ.copy(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def set_system_appearance(variant: str) -> None:
    color_scheme = _conf_get(APPEARANCE_CONF, "COLOR_SCHEME", variant)
    gtk_theme = _conf_get(APPEARANCE_CONF, "GTK_THEME", variant)
    prefer_dark = _conf_get(APPEARANCE_CONF, "GTK_PREFER_DARK", variant)
    icon_theme = _conf_get(APPEARANCE_CONF, "GTK_ICON_THEME", variant)

    if variant == "light":
        color_scheme = color_scheme or "prefer-light"
        gtk_theme = gtk_theme or "Adwaita"
        prefer_dark = prefer_dark or "0"
    else:
        color_scheme = color_scheme or "prefer-dark"
        gtk_theme = gtk_theme or "Adwaita-dark"
        prefer_dark = prefer_dark or "1"

    qt_theme = os.environ.get("QT_QPA_PLATFORMTHEME") or "xdgdesktopportal"
    sal_plugin = os.environ.get("SAL_USE_VCLPLUGIN") or "qt6"
    os.environ.setdefault("QT_QPA_PLATFORMTHEME", qt_theme)
    os.environ.setdefault("SAL_USE_VCLPLUGIN", sal_plugin)
    if shutil.which("dbus-update-activation-environment"):
        _run(
            [
                "dbus-update-activation-environment",
                "--systemd",
                f"QT_QPA_PLATFORMTHEME={qt_theme}",
                f"SAL_USE_VCLPLUGIN={sal_plugin}",
            ]
        )

    if shutil.which("gsettings"):
        for key, value in (
            ("color-scheme", color_scheme),
            ("gtk-theme", gtk_theme),
            ("icon-theme", icon_theme),
        ):
            if value:
                _run(["gsettings", "set", "org.gnome.desktop.interface", key, value])

    for settings in (paths.HOME / ".config/gtk-3.0/settings.ini", paths.HOME / ".config/gtk-4.0/settings.ini"):
        if not settings.exists():
            continue
        try:
            if gtk_theme:
                _ini_set(settings, "Settings", "gtk-theme-name", gtk_theme)
            _ini_set(settings, "Settings", "gtk-application-prefer-dark-theme", prefer_dark)
            if icon_theme:
                _ini_set(settings, "Settings", "gtk-icon-theme-name", icon_theme)
        except OSError:
            pass

    if paths.XSETTINGS_CONF.exists():
        try:
            if gtk_theme:
                _xsettings_set("Net/ThemeName", f'"{gtk_theme}"')
            if icon_theme:
                _xsettings_set("Net/IconThemeName", f'"{icon_theme}"')
        except OSError:
            pass

    if shutil.which("xsettingsd"):
        if _run(["pgrep", "-x", "xsettingsd"]).returncode == 0:
            _run(["pkill", "-HUP", "-x", "xsettingsd"])
        elif os.environ.get("DISPLAY"):
            subprocess.Popen(
                ["setsid", "xsettingsd", "--config", str(paths.XSETTINGS_CONF)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )

    _restart_dolphin()


# ---------------------------------------------------------------------------
# Live application reloads
# ---------------------------------------------------------------------------

def _is_running(name: str) -> bool:
    return shutil.which("pgrep") is not None and _run(["pgrep", "-x", name]).returncode == 0


def reload_kitty(resolved: dict) -> None:
    if not shutil.which("kitten"):
        return
    live = Path("/tmp/theme-engine-kitty-colors.conf")
    live.write_text(
        "\n".join(
            line
            for line in (paths.RUNTIME / "kitty.conf").read_text(encoding="utf-8").splitlines()
            if not line.startswith("background_opacity")
        )
        + "\n",
        encoding="utf-8",
    )
    sockets = sorted(Path("/tmp").glob("kitty-theme.sock*"))
    for sock in sockets:
        _run(["kitten", "@", "--to", f"unix:{sock}", "set-colors", "--all", "--configured", str(live)])
        if _is_running("kitty"):
            _run(
                [
                    "kitten",
                    "@",
                    "--to",
                    f"unix:{sock}",
                    "set-background-opacity",
                    "--all",
                    str(resolved["opacity"]),
                ]
            )


def _stop_legacy_watcher() -> None:
    """Picom owns transparency now; the old xprop watcher would conflict."""
    if not shutil.which("pkill"):
        return
    _run(["pkill", "-f", "transparency-watch --daemon"])


def reload_apps(resolved: dict) -> None:
    _stop_legacy_watcher()

    if shutil.which("dunstctl") and _is_running("dunst"):
        result = _run(["dunstctl", "reload"])
        if result.returncode != 0:
            raise ApplyError(f"dunstctl reload failed: {result.stderr.strip()}")

    if shutil.which("polybar-msg") and _is_running("polybar"):
        result = _run(["polybar-msg", "cmd", "restart"])
        if result.returncode != 0:
            raise ApplyError(f"polybar-msg failed: {result.stderr.strip()}")

    if shutil.which("i3-msg") and os.environ.get("DISPLAY"):
        result = _run(["i3-msg", "reload"])
        if result.returncode != 0 or "success" not in result.stdout.lower():
            raise ApplyError(f"i3 reload failed: {result.stderr.strip() or result.stdout.strip()}")

    if shutil.which("pgrep"):
        for pid in _run(["pgrep", "-x", "cava"]).stdout.split():
            try:
                os.kill(int(pid), signal.SIGUSR2)
            except (ProcessLookupError, ValueError):
                pass
        if _is_running("alacritty") and paths.ALACRITTY_CONF.exists():
            try:
                paths.ALACRITTY_CONF.touch()
            except OSError:
                pass

    reload_kitty(resolved)

    if _is_running("picom") and shutil.which("pkill"):
        result = _run(["pkill", "-USR1", "-x", "picom"])
        if result.returncode != 0:
            raise ApplyError(f"picom reload failed: {result.stderr.strip()}")


def apply(theme: str, resolved: dict, previous_theme: str | None = None) -> None:
    update_symlinks(theme)
    set_system_appearance(resolved["variant"])
    if previous_theme and previous_theme != theme and paths.WALL_SCRIPT.exists():
        _run([str(paths.WALL_SCRIPT), "default"])
    reload_apps(resolved)
