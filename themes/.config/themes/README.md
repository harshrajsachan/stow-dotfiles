# Theme system

One JSON palette per theme drives every application on the desktop.  All
generated configuration lives in `runtime/`; nothing in an application config
should carry theme colors directly.

```
state.json                 authoritative theme/variant/transparency
default-state.json         reset target
palettes/<theme>/palette.json
schema/palette.schema.json
templates/                 static base files (cava, nvim)
engine/                    modular Python engine
runtime/                   generated application snippets
reports/                   validation report (JSON + Markdown)
current -> <theme>         legacy asset pointer used by wallpapers
```

## First run

`runtime/` is generated and intentionally untracked.  On a fresh clone run
`theme apply` once before restarting i3 so `runtime/i3.conf` exists for the i3
include.  The i3 autostart also invokes `theme-switch --apply` on normal login.

## Commands

```sh
theme set catppuccin
theme variant dark|light|toggle
theme transparency on|off|toggle
theme toggle-variant
theme toggle-transparency
theme apply                 re-render the current state
theme reset                 papercolor/light, transparency off
theme status
theme list [--json]
theme preview [theme] [dark|light] [--transparency on|off]
theme validate [--fix] [--json]
theme test                  validate all 32 combinations
theme menu                  open the existing Rofi menu
```

`theme-switch` is a compatibility wrapper.  With no arguments it opens the Rofi
menu; `--variant`, `--transparency`, `--apply`, `--test`, `--reset`, `--list`,
`--status` and the legacy `<theme> [dark|light]` form all still work.

The old destructive git-branch switcher is preserved as `theme-branch-switch`.

## Palettes

Every palette has `dark` and `light` variants.  A variant contains:

- three foreground levels: `foreground`, `foreground_secondary`, `foreground_muted`
- surfaces: `background`, `surface`, `surface_elevated`
- UI roles: `border`, `cursor`, `cursor_text_color`
- semantic roles: `accent`, `accent_alt`, `accent_soft`, `error`, `warning`,
  `success`, `info`, `urgent`
- selection roles and all 16 ANSI colors (`color0` … `color15`)

`theme validate --fix` makes the smallest hue-preserving lightness changes
needed to pass WCAG checks and ANSI separation, then writes
`reports/validation.{json,md}`.  Schemas are validated before every load.  If
the fix touches the active palette, run `theme apply` afterwards to refresh
`runtime/`; ordinary switches validate and render the active palette
automatically.

Thresholds: normal text 4.5:1, UI 3.0:1, ANSI black 1.35:1, ANSI text 4.5:1,
ANSI group distance 25, bright/normal pair distance 10.

## Transparency

Transparency is resolved once in `engine/resolver.py`:

- dark variants use a true black background when transparency is on;
- light variants keep their native light background and use alpha only, so
  foreground and syntax colors stay readable;
- picom is authoritative for window opacity and reloads with `SIGUSR1`;
- the old `transparency-watch` daemon is no longer started.

Generated values include terminal opacity, picom active/inactive opacity, Rofi
alpha, Polybar bar alpha and Dunst transparency.

## Integrations

| Application | Integration |
| --- | --- |
| i3 | `include ~/.config/themes/runtime/i3.conf` |
| Picom | `@include "/home/harsh/.config/themes/runtime/picom.conf"` |
| Polybar | `include-file = ~/.config/themes/runtime/polybar.ini` |
| Kitty | `include runtime/kitty.conf`, remote control socket |
| Alacritty | `import = ["runtime/alacritty.toml"]` |
| Dunst | `include` of `runtime/dunst.conf` |
| Rofi | `~/.config/rofi/rofi.rasi -> runtime/rofi.rasi` |
| Cava | `~/.config/cava/config -> runtime/cava.conf` |
| Flameshot | `~/.config/flameshot/flameshot.ini -> runtime/flameshot.ini` |
| Neovim | `runtime/nvim.lua` loaded and watched by `lua/core/theme.lua` |
| i3lock | `engine/generator.py` emits matching colors |

A switch is transactional: render to staging directory, validate contrast and
generated syntax, atomically replace runtime files, save state, update
symlinks and reload running apps.  Any failure restores both the previous state
and the previous runtime files.

## Tests

```sh
python3 -m unittest discover -s tests -v
theme test
```

The test suite covers schema validation, all 8 themes × 2 variants × 2
transparency states, rendered config syntax, dark/light transparency rules,
state recovery, CLI parsing, and successful/failed transaction rollback.
