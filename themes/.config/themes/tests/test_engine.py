"""Regression tests for the JSON-driven theme engine.

Run with:

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from engine import applier, cli, generator, loader, paths, resolver, state, validator


class PaletteTests(unittest.TestCase):
    def test_all_palettes_load_and_match_schema(self) -> None:
        themes = loader.load_all()
        self.assertEqual(len(themes), 8)
        self.assertEqual(
            sorted(themes),
            [
                "berserk",
                "catppuccin",
                "everforest",
                "gruvbox",
                "nord",
                "papercolor",
                "sakura",
                "twilight",
            ],
        )
        for name, palette in themes.items():
            self.assertEqual(palette["name"], name)
            self.assertIn("dark", palette)
            self.assertIn("light", palette)
            self.assertTrue(palette["dark"]["is_dark"])
            self.assertFalse(palette["light"]["is_dark"])

    def test_every_combination_renders_and_passes_wcag(self) -> None:
        report = validator.validate_all()
        self.assertEqual(report["summary"]["combinations"], 32)
        self.assertEqual(report["summary"]["failed"], 0, report["summary"])
        for item in report["combinations"]:
            self.assertEqual(item["status"], "PASS", item["theme"])
            self.assertEqual(item["render_errors"], [])

    def test_nested_layout_is_discovered(self) -> None:
        self.assertEqual(loader.palette_path("catppuccin").name, "palette.json")
        self.assertEqual(loader.palette_path("catppuccin").parent.name, "catppuccin")


class TemplateFormattingTests(unittest.TestCase):
    def test_nvim_palette_table_accepts_multiline_template(self) -> None:
        palette = loader.load_theme("catppuccin")
        resolved = resolver.resolve(
            {"theme": "catppuccin", "variant": "dark", "transparency": False},
            palette,
        )
        with tempfile.TemporaryDirectory() as tmp:
            template = Path(tmp) / "nvim.lua"
            template.write_text(
                'local palette = {\n}\n\n'
                'set(0, "Normal", {\n\tfg = palette.fg,\n})\n',
                encoding="utf-8",
            )
            with mock.patch.object(paths, "TEMPLATES", Path(tmp)):
                rendered = generator.nvim(resolved)
        self.assertIn('set(0, "Normal"', rendered)
        self.assertTrue(rendered.startswith('local palette = {\n\tbg = '))


class TransparencyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.palette = loader.load_theme("catppuccin")

    def test_dark_transparency_uses_black(self) -> None:
        resolved = resolver.resolve(
            {"theme": "catppuccin", "variant": "dark", "transparency": True},
            self.palette,
        )
        self.assertEqual(resolved["background"], "#000000")
        self.assertLess(resolved["opacity"], 1.0)
        self.assertLess(resolved["picom_active_opacity"], 1.0)
        self.assertGreater(resolved["dunst_transparency"], 0)

    def test_light_transparency_keeps_paper_background(self) -> None:
        resolved = resolver.resolve(
            {"theme": "catppuccin", "variant": "light", "transparency": True},
            self.palette,
        )
        self.assertEqual(resolved["background"], self.palette["light"]["background"])
        self.assertLess(resolved["opacity"], 1.0)

    def test_transparency_off_is_opaque(self) -> None:
        resolved = resolver.resolve(
            {"theme": "catppuccin", "variant": "dark", "transparency": False},
            self.palette,
        )
        self.assertEqual(resolved["opacity"], 1.0)
        self.assertEqual(resolved["picom_active_opacity"], 1.0)
        self.assertEqual(resolved["dunst_transparency"], 0)


class StateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.patch = mock.patch.multiple(
            paths,
            STATE_FILE=self.root / "state.json",
            DEFAULT_STATE=self.root / "default-state.json",
            LAST_GOOD_STATE=self.root / "last-good.json",
            LOCK_FILE=self.root / "lock",
        )
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_round_trip(self) -> None:
        state.save_state(
            {"theme": "nord", "variant": "light", "transparency": True}
        )
        self.assertEqual(
            state.load_state(),
            {"theme": "nord", "variant": "light", "transparency": True},
        )

    def test_unknown_theme_rejected(self) -> None:
        with self.assertRaises(ValueError):
            state.validate_state(
                {"theme": "not-a-theme", "variant": "dark", "transparency": False}
            )

    def test_invalid_state_recovers_from_last_good(self) -> None:
        state.save_state(
            {"theme": "gruvbox", "variant": "dark", "transparency": False}
        )
        paths.STATE_FILE.write_text("{not json", encoding="utf-8")
        self.assertEqual(state.load_state()["theme"], "gruvbox")

    def test_symlink_escape_is_rejected(self) -> None:
        with self.assertRaises(applier.ApplyError):
            applier.update_symlinks("..")


class TransactionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.runtime = self.root / "runtime"
        self.patch = mock.patch.multiple(
            paths,
            THEMES=self.root,
            RUNTIME=self.runtime,
            STATE_FILE=self.root / "state.json",
            LAST_GOOD_STATE=self.root / "last-good.json",
            DEFAULT_STATE=self.root / "default-state.json",
            LOCK_FILE=self.root / "lock",
        )
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.addCleanup(self.tmp.cleanup)
        state.save_state(
            {"theme": "catppuccin", "variant": "dark", "transparency": False}
        )

    def test_transaction_commits_files_and_state(self) -> None:
        with mock.patch.object(applier, "apply"), mock.patch.object(
            applier, "update_symlinks"
        ), mock.patch.object(applier, "reload_apps"):
            cli.transaction(
                {"theme": "gruvbox", "variant": "light", "transparency": True}
            )
        self.assertEqual(state.load_state()["theme"], "gruvbox")
        self.assertTrue((self.runtime / "kitty.conf").exists())
        self.assertTrue((self.runtime / "nvim.lua").exists())
        runtime_state = json.loads((self.runtime / "state.json").read_text())
        self.assertEqual(runtime_state["variant"], "light")
        self.assertTrue((self.runtime / "state.json").read_text().endswith("\n"))

    def test_failed_apply_rolls_back_state_and_runtime(self) -> None:
        self.runtime.mkdir(parents=True)
        (self.runtime / "sentinel").write_text("old", encoding="utf-8")
        with mock.patch.object(
            applier, "apply", side_effect=applier.ApplyError("boom")
        ), mock.patch.object(applier, "update_symlinks"), mock.patch.object(
            applier, "reload_apps"
        ):
            with self.assertRaises(applier.ApplyError):
                cli.transaction(
                    {"theme": "gruvbox", "variant": "light", "transparency": True}
                )
        self.assertEqual(state.load_state()["theme"], "catppuccin")
        self.assertEqual(
            (self.runtime / "sentinel").read_text(encoding="utf-8"), "old"
        )
        self.assertFalse((self.runtime / "kitty.conf").exists())
        self.assertFalse((self.runtime / "state.json").exists())


class CliParsingTests(unittest.TestCase):
    def test_legacy_positional_form(self) -> None:
        parsed = cli.parse_args(["gruvbox", "light"])
        self.assertEqual(parsed["theme"], "gruvbox")
        self.assertEqual(parsed["variant"], "light")

    def test_legacy_flags(self) -> None:
        parsed = cli.parse_args(["--transparency", "on", "--variant", "toggle"])
        self.assertEqual(parsed["transparency"], "on")
        self.assertEqual(parsed["variant"], "toggle")

    def test_new_subcommands(self) -> None:
        self.assertEqual(cli.parse_args(["set", "nord"])["theme"], "nord")
        self.assertEqual(cli.parse_args(["variant", "toggle"])["variant"], "toggle")
        self.assertEqual(
            cli.parse_args(["transparency", "off"])["transparency"], "off"
        )

    def test_invalid_input_rejected(self) -> None:
        with self.assertRaises(cli.CliError):
            cli.parse_variant("sepia")
        with self.assertRaises(cli.CliError):
            cli.parse_on_off("maybe")


if __name__ == "__main__":
    unittest.main()
