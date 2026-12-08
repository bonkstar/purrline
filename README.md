# purrline

An animated text cat and your usage meters, in Claude Code's status line. Every glyph, colour, timing and threshold comes from a Theme you can change.

![purrline's cat going through its Reactions](docs/demo.gif)

```
(=^･ω･^=) ♪               5h ◆◆◆◇◇◇ 42% ↻ 4:30 PM │ 7d ◆◇◇◇◇◇ 18% ↻ Thu 11:20 PM │ 87.3k
```

## What it does

- **The Mascot**, on the left: a cat that hums, blinks and dozes, one Frame a second.
- **Usage meters**, on the right: how much of your 5-hour and 7-day limits is used, as a Bar, a percentage and the Reset time. Claude Code sends these only to Pro, Max and Ultra subscribers (or behind a gateway with spend limits), after the first reply; until then they stay off.
- **The Context counter**: tokens in the context window right now. It turns pink past 200k.
- **The Session cost**: what this session would cost at API prices, like `$1.23`, as Claude Code estimates it. By itself it shows only when neither Usage meter has data, as for API-credits users, and once it is above $0.00, so a subscriber's line stays as it is. Pick `always` or `never` in the [Plugin settings](#plugin-settings), or put `"cost": {"show": "always"}` (or `"never"`) in your Config, to choose yourself. It turns white past $5 and pink past $20.
- **The Model name and the Git branch**, off unless you turn them on: the model Claude Code is using, with its Effort level when it has one (`Opus high`), and the git branch of the folder you're in (`⎇ main`). They sit after the cat:

  ```
  (=^･ω･^=) ♪ │ Opus high │ ⎇ main        5h ◆◆◆◇◇◇ 42% ↻ 4:30 PM │ 7d ◆◇◇◇◇◇ 18% ↻ Thu 11:20 PM │ 87.3k
  ```

  To turn them on, pick `always` for them in the [Plugin settings](#plugin-settings), or put this in your Config (either line works alone):

  ```json
  { "model": { "show": "always" }, "branch": { "show": "always" } }
  ```

  The branch is read from the repo's files; git itself never runs. With no branch checked out, it shows the start of the commit id.
- **Reactions**: the cat's face follows what happens.

  | Reaction | Face | Shows while |
  |---|---|---|
  | grumpy | `(=^ò_ó^=)` | a tool call failed, or a turn ended on an API error (for 2 seconds) |
  | sleepy | `(=^-ω-^=) z Z` | Claude waits for you: its turn ended, or a permission prompt is open |
  | sweaty | `(=^;ω;^=)` | the context window holds 200 000 tokens or more |
  | nervous | `(=^°ω°^=)` | 5-hour usage is at 75 % or more |

  When several are on, the one higher in the table shows, so sweaty and nervous show while Claude works.
- **Narrow terminals**: Parts of the line go in a set order, the Drop order (Reset times first, percentages last), so it never wraps.
- **Plain mode**: no colour when `NO_COLOR` is set, plain ASCII when the locale isn't UTF-8.
- **It never breaks your prompt**: if anything goes wrong, the line shows only the percentages (without them, the Session cost), and says why in a log.

It needs Python 3 (nothing else to install). Linux and macOS are tested; Windows may work. On macOS, `python3` must be a real Python (from Apple's Command Line Tools, `xcode-select --install`, or from Homebrew or python.org): the stand-in a fresh Mac has only offers to install them.

## Install

In Claude Code:

```
/plugin marketplace add bonkstar/purrline
/plugin install purrline@purrline
/purrline:setup
```

Setup says what it will change and asks first. It saves the status line you have now, so `/purrline:remove` can put it back. If the install asks you to run `/reload-plugins`, do that before `/purrline:setup`.

### Without spending tokens

`/purrline:setup` has Claude run one small script: a few tokens, once. To spend none, do it by hand. In your shell:

```sh
claude plugin marketplace add bonkstar/purrline
claude plugin install purrline@purrline
```

Start Claude Code once, so purrline writes its Launcher, `~/.claude/purrline/statusline`. Then run setup's script yourself, the same one `/purrline:setup` runs. Without `--yes` it only says what it would change:

```sh
~/.claude/purrline/statusline setup
~/.claude/purrline/statusline setup --yes
```

The Launcher is there because the plugin's folder moves on every update: it always runs the current one ([ADR 0004](docs/adr/0004-status-line-through-a-launcher.md)). If you set `CLAUDE_CONFIG_DIR`, read that folder for `~/.claude` here and below.

### Uninstall

Run `/purrline:remove` first: it puts back the status line you had before setup. Then `/plugin uninstall purrline@purrline`. Without tokens, in your shell: `~/.claude/purrline/statusline remove --yes`, then `claude plugin uninstall purrline@purrline`.

Uninstalled first? The line goes blank, because the Launcher finds no plugin. Your old status line is still saved in `~/.claude/purrline/statusline-before-purrline.json`, as `{"statusLine": {…}}`: copy that `statusLine` entry over purrline's in `~/.claude/settings.json`. If the file holds only `{}`, you had none: delete purrline's `statusLine` entry. Then the `~/.claude/purrline` folder can go.

## Plugin settings

The main switches are in Claude Code's own settings for purrline, no file needed: `/plugin`, the Installed tab, purrline. Or straight there: `/plugin configure purrline@purrline`.

| Setting | Picks |
|---|---|
| Preset | `kitty` (the default), `minimal` or `classic` |
| Colours | `auto`, `always` or `never` |
| Unicode glyphs | `auto`, `always` or `never` |
| Model name | `always` or `never` |
| Git branch | `always` or `never` |
| Session cost | `auto`, `always` or `never` |

`default` leaves a switch as the Preset has it. A change shows **from the next session**: Claude Code hands these settings only to purrline's hooks, and the one that runs as a session starts keeps them for the line ([ADR 0005](docs/adr/0005-plugin-settings-through-a-hook-written-file.md)). If they differ between projects, the session started (or resumed) last decides for all.

**Your Config wins**: anything it sets, its `preset` too, the Plugin settings don't change. Everything else about the look is in the Config.

## Try a look: preview

```sh
~/.claude/purrline/statusline preview
```

draws the line with made-up numbers (never your real usage), with your Config and Plugin settings. Warnings about the Config print under it.

| Option | Does |
|---|---|
| `--preset NAME` | uses that Preset, whatever your Config or Plugin settings pick |
| `--config FILE` | uses that Config instead of yours (your Plugin settings stay under it) |
| `--reaction NAME` | shows that Reaction, whatever the numbers |
| `--frames` | one line per Frame of the Mascot |
| `--five PCT`, `--week PCT`, `--tokens N`, `--cost USD` | the made-up numbers (`off` leaves that Segment out); the cost shows by itself only with `--five off --week off` |
| `--model NAME`, `--effort LEVEL`, `--branch NAME` | the made-up Model name, Effort level and Git branch (`off` leaves one out); they show only when your Config or Plugin settings turn them on |
| `--columns N` | the terminal width |

## Theming

The words:

- **Theme**: the whole look: glyphs, colours, strings, timings, counts, thresholds and layout.
- **Preset**: a named Theme that comes with purrline: `kitty` (the Default theme), `minimal` and `classic`.
- **Plugin settings**: the main switches, picked in Claude Code's own [settings screen](#plugin-settings).
- **Config**: your own file, `~/.claude/purrline/config.json`. It picks a Preset and changes any part of it.

They stack: **Default theme ← the Preset (your Config's, else the Plugin settings') ← your Plugin settings ← your Config.** Each layer changes only what it names, so a Config can be one line. For example, classic with longer, thinner Bars:

```json
{
  "$schema": "https://raw.githubusercontent.com/bonkstar/purrline/main/config.schema.json",
  "preset": "classic",
  "usage": { "bar": { "filled": "=", "length": 10 } }
}
```

The `$schema` line lets your editor complete and check the file as you type. A setting given a bad value falls back to its default, and the rest still works; the warning goes to `~/.claude/purrline/warnings.log`, once per change to the Config, and never to the status line.

A few things to know:

- **Colours**: the 16 terminal colour names (`"red"`, `"bright_white"`, …), hex like `"#ff8800"` (drawn as the nearest of 256 colours unless the terminal says it has more), or a 256-colour code like `218`; any of them with `bold`, `dim` or `italic`, as in `"bold red"`. Colours tied to a number (usage, the Context counter) can be a list that follows it: `[{"up_to": 50, "color": "green"}, {"color": "red"}]`.
- **The Mascot** is any text. Its Idle loop is `mascot.frames`; each Frame can have an Extra (a symbol beside it, like `♪`) and its own duration in seconds. Claude Code redraws once a second, so a Frame lasts at least that.
- **Lists** replace the whole list below them. A Config with its own `layout.right.segments` or `layout.drop_order` shows no Session cost until it names `"cost"` there too; one with its own `layout.left.segments` shows no Model name or Git branch until it names `"model"` and `"branch"`.
- **Reactions** are named: change one setting of one (`"mascot": {"reactions": {"sleepy": {"delay": 30}}}`), add your own under a new name, or turn one off with `false`.
- **Plain mode**: `"color"` and `"unicode"` take `"auto"`, `"always"` or `"never"`. `auto` leaves colour out when `NO_COLOR` is set; if you set `NO_COLOR` for other programs but want purrline's colours, use `"color": "always"`. With Unicode off, each Theme's `ascii` overlay swaps its glyphs for plain ones.

## Presets

**kitty**, the Default theme:

```
(=^･ω･^=) ♪               5h ◆◆◆◇◇◇ 42% ↻ 4:30 PM │ 7d ◆◇◇◇◇◇ 18% ↻ Thu 11:20 PM │ 87.3k
```

**minimal**: only the numbers, no colour.

```
                                                                 5h 42% · 7d 18% · 87.3k
```

**classic**: an older-style cat, square-bracket Bars, ASCII glyphs, in colour.

```
=^.^=             5h [###-----] 42% @ 4:30 PM | 7d [#-------] 18% @ Thu 11:20 PM | 87.3k
```

Try one with `~/.claude/purrline/statusline preview --preset classic`, then put `"preset": "classic"` in your Config.

## Config reference

Every setting: what it takes, its default (the kitty Preset's) and what it does. A dotted name is a place in the Config: `usage.bar.length` is `{"usage": {"bar": {"length": 6}}}`. `[]` means each item of a list, and `<name>` a Reaction's name. The `ascii` overlay takes the same settings as the look itself. This reference is made from the checks purrline runs on your Config, so it always matches them.

<!-- Config reference: made from purrline/schema.py by python3 -m purrline.schema --readme -->

### Top level

| Setting | Takes | Default | What it does |
|---|---|---|---|
| `$schema` | text in quotes |  | Where editors find the JSON Schema for this file, for autocomplete. purrline ignores it. |
| `version` | a whole number of 1 or more | `1` | The Config's schema version. Left out: the current one. |
| `preset` | one of "classic", "kitty", "minimal" | `"kitty"` | The Preset under this Config. One field switches the whole look; the Config changes what it names. |
| `color` | one of "auto", "always", "never" | `"auto"` | Draw colours: always, never, or auto (not when NO_COLOR is set or TERM is dumb). |
| `unicode` | one of "auto", "always", "never" | `"auto"` | Draw Unicode glyphs: always, never (the ascii overlays instead), or auto (not when the locale, the first of LC_ALL, LC_CTYPE and LANG that is set, isn't UTF-8). |
| `ascii` | a set of settings in { } | see [kitty.json](presets/kitty.json) | ASCII stand-ins for this file's glyphs, in the same shape as the look, laid over it right after it when Unicode is off (see unicode). What it doesn't name stays. |

### `layout`

Where the Segments go.

| Setting | Takes | Default | What it does |
|---|---|---|---|
| `layout.left` | a set of settings in { } |  | The left Group. |
| `layout.left.segments` | a list in [ ] | `["mascot", "model", "branch"]` | The Segments on the left, in order: mascot, model, branch, five_hour, seven_day, cost, context, or custom text {"text": ..., "color": ...}. |
| `layout.left.separator` | text in quotes or a set of settings in { } or a list in [ ] | `[" ", {"text": "│", "color": "bright_white"}, " "]` | Drawn between two Segments: text, {"text", "color"}, or a list of those. |
| `layout.right` | a set of settings in { } |  | The right Group. |
| `layout.right.segments` | a list in [ ] | `["five_hour", "seven_day", "cost", "context"]` | The Segments on the right, in order: mascot, model, branch, five_hour, seven_day, cost, context, or custom text {"text": ..., "color": ...}. |
| `layout.right.separator` | text in quotes or a set of settings in { } or a list in [ ] | `[" ", {"text": "│", "color": "bright_white"}, " "]` | Drawn between two Segments: text, {"text", "color"}, or a list of those. |
| `layout.min_gap` | a whole number from 0 to 1000 | `2` | Fewest spaces between the left and right Groups. |
| `layout.margin` | a whole number from 0 to 1000 | `12` | Columns kept free after the right Group, at the terminal's right edge. |
| `layout.fallback_width` | a whole number from 1 to 1000 | `80` | Terminal width to assume when it can't be found out. |
| `layout.drop_order` | a list in [ ] | see [kitty.json](presets/kitty.json) | What goes, first to last, when the terminal is too narrow, until the line fits: Usage meter Parts (reset_time, bar, label, percentage, in both meters), the Model name's effort, Segments (mascot, model, branch, five_hour, seven_day, cost, context), or text (every custom-text Segment). What isn't listed always stays. |

### `mascot`

The animated text character.

| Setting | Takes | Default | What it does |
|---|---|---|---|
| `mascot.color` | a colour | `218` | The Mascot's colour, and its Extras' unless extra_color is set. |
| `mascot.extra_color` | a colour |  | The Extras' own colour. Left out: the Mascot's colour. |
| `mascot.interval` | a number of 0 or more | `1` | Seconds each Frame stays unless it has its own duration. Rounded to whole seconds: Claude Code redraws once a second. |
| `mascot.frames` | a list in [ ] | see [kitty.json](presets/kitty.json) | The Idle loop: its Frames, in order. |
| `mascot.frames[].text` | text in quotes |  | The Mascot in this Frame. |
| `mascot.frames[].extra` | text in quotes |  | A symbol drawn after it, like ♪. |
| `mascot.frames[].duration` | a number of 0 or more |  | Seconds this Frame stays, instead of the interval. |
| `mascot.reactions` | a set of named settings in { } | see [kitty.json](presets/kitty.json) | The Mascot's Reactions, by name: Frames shown instead of the Idle loop while their Trigger is on. Add one under a new name; set one to false to turn it off. |
| `mascot.reactions.<name>.priority` | a number |  | When several Reactions are on at once, the highest priority shows. |
| `mascot.reactions.<name>.trigger` | one of "error", "waiting", "high_context", "high_usage" |  | What turns it on: error (a tool call failed, or a turn ended on an API error), waiting (Claude needs you: its turn ended or a permission prompt is open), high_context, high_usage. |
| `mascot.reactions.<name>.frames` | a list in [ ] |  | Its Frames, in order, shown in turn like the Idle loop's. |
| `mascot.reactions.<name>.frames[].text` | text in quotes |  | The Mascot in this Frame. |
| `mascot.reactions.<name>.frames[].extra` | text in quotes |  | A symbol drawn after it, like ♪. |
| `mascot.reactions.<name>.frames[].duration` | a number of 0 or more |  | Seconds this Frame stays, instead of the interval. |
| `mascot.reactions.<name>.color` | a colour |  | Its colour, and its Extras'. Left out: the Mascot's. |
| `mascot.reactions.<name>.extra_color` | a colour |  | Its Extras' own colour. |
| `mascot.reactions.<name>.duration` | a number of 0 or more |  | error: seconds it shows after the Error. |
| `mascot.reactions.<name>.delay` | a number of 0 or more |  | waiting: seconds Claude must have waited before it shows. Left out: none. |
| `mascot.reactions.<name>.threshold` | a number of 0 or more or a percentage from "0%" to "100%" |  | On at or above this. high_context: tokens in the context window, or a percentage like "80%" of what Claude Code allows before it compacts. high_usage: the Usage meter's percentage. |
| `mascot.reactions.<name>.window` | one of "five_hour", "seven_day" |  | high_usage: the Usage meter it watches. |

### `usage`

The Usage meters: how much of the 5-hour and 7-day limits is used.

| Setting | Takes | Default | What it does |
|---|---|---|---|
| `usage.parts` | a list in [ ] | `["label", "bar", "percentage", "reset_time"]` | The Parts each Usage meter shows, in order: label, bar, percentage, reset_time. |
| `usage.between_parts` | text in quotes | `" "` | Drawn between two Parts. |
| `usage.label_color` | a colour or a list in [ ] | `"bright_white"` | The label's colour. One colour, or a list [{"up_to": n, "color": c}, ...] to follow the number: the first entry whose up_to (inclusive) the number fits under wins; the last may leave up_to out. |
| `usage.percent_suffix` | text in quotes | `"%"` | Drawn after the percentage. |
| `usage.percent_color` | a colour or a list in [ ] | `"bright_white"` | The percentage's colour. One colour, or a list [{"up_to": n, "color": c}, ...] to follow the number: the first entry whose up_to (inclusive) the number fits under wins; the last may leave up_to out. |
| `usage.bar` | a set of settings in { } |  | The Bar, which fills with the percentage. |
| `usage.bar.length` | a whole number from 1 to 100 | `6` | Cells in the Bar. |
| `usage.bar.filled` | text in quotes | `"◆"` | A full cell. |
| `usage.bar.empty` | text in quotes | `"◇"` | An empty cell. |
| `usage.bar.partial` | a list in [ ] | `[]` | Glyphs for a part-filled cell, least filled first, like ▏▎▍▌▋▊▉. Empty: cells are full or empty. |
| `usage.bar.filled_color` | a colour or a list in [ ] | `117` | Full and part-filled cells' colour. One colour, or a list [{"up_to": n, "color": c}, ...] to follow the number: the first entry whose up_to (inclusive) the number fits under wins; the last may leave up_to out. |
| `usage.bar.empty_color` | a colour or a list in [ ] | `218` | Empty cells' colour. One colour, or a list [{"up_to": n, "color": c}, ...] to follow the number: the first entry whose up_to (inclusive) the number fits under wins; the last may leave up_to out. |
| `usage.bar.start` | text in quotes or a set of settings in { } or a list in [ ] | `""` | Drawn before the first cell, like [: text, {"text", "color"}, or a list of those. |
| `usage.bar.end` | text in quotes or a set of settings in { } or a list in [ ] | `""` | Drawn after the last cell, like ]: text, {"text", "color"}, or a list of those. |
| `usage.reset_icon` | text in quotes | `"↻ "` | Drawn before the Reset time. |
| `usage.reset_color` | a colour or a list in [ ] | `218` | The Reset time's colour. One colour, or a list [{"up_to": n, "color": c}, ...] to follow the number: the first entry whose up_to (inclusive) the number fits under wins; the last may leave up_to out. |
| `usage.windows` | a set of settings in { } |  | What differs between the two Usage meters. |
| `usage.windows.five_hour` | a set of settings in { } |  | The 5-hour Usage meter. |
| `usage.windows.five_hour.label` | text in quotes | `"5h"` | The 5-hour meter's label. |
| `usage.windows.five_hour.reset_format` | text in quotes | `"%-I:%M %p"` | How the 5-hour Reset time is written: strftime codes like %a %I:%M %p; %-I and the like drop the leading zero. |
| `usage.windows.seven_day` | a set of settings in { } |  | The 7-day Usage meter. |
| `usage.windows.seven_day.label` | text in quotes | `"7d"` | The 7-day meter's label. |
| `usage.windows.seven_day.reset_format` | text in quotes | `"%a %-I:%M %p"` | How the 7-day Reset time is written: strftime codes like %a %I:%M %p; %-I and the like drop the leading zero. |

### `context`

The Context counter: tokens in the context window right now.

| Setting | Takes | Default | What it does |
|---|---|---|---|
| `context.number` | a set of settings in { } |  | How the count is written, such as 106.6k. |
| `context.number.from` | a whole number of 0 or more | `1000` | Counts from this on are shortened. |
| `context.number.divide_by` | a whole number of 1 or more | `1000` | A shortened count is divided by this. |
| `context.number.decimals` | a whole number from 0 to 6 | `1` | Decimals in a shortened count. |
| `context.number.point` | text in quotes | `"."` | The decimal point. |
| `context.number.suffix` | text in quotes | `"k"` | Drawn after a shortened count, like k. |
| `context.color` | a colour or a list in [ ] | see [kitty.json](presets/kitty.json) | The count's colour. One colour, or a list [{"up_to": n, "color": c}, ...] to follow the number: the first entry whose up_to (inclusive) the number fits under wins; the last may leave up_to out. |

### `cost`

The Session cost: what this session would cost at API prices, in US dollars, as Claude Code estimates it. Real money only for API-credits users.

| Setting | Takes | Default | What it does |
|---|---|---|---|
| `cost.show` | one of "auto", "always", "never" | `"auto"` | When it shows: always, never, or auto (only when neither Usage meter has data, as for API-credits users, and the amount is above zero). |
| `cost.prefix` | text in quotes | `"$"` | Drawn before the amount, like $. |
| `cost.decimals` | a whole number from 0 to 6 | `2` | Decimals in the amount. |
| `cost.point` | text in quotes | `"."` | The decimal point. |
| `cost.color` | a colour or a list in [ ] | see [kitty.json](presets/kitty.json) | The amount's colour. One colour, or a list [{"up_to": n, "color": c}, ...] to follow the number: the first entry whose up_to (inclusive) the number fits under wins; the last may leave up_to out. |

### `model`

The Model name: the model Claude Code is using, as Claude Code names it, like Opus. Off unless show is always.

| Setting | Takes | Default | What it does |
|---|---|---|---|
| `model.show` | one of "always", "never" | `"never"` | When it shows: always, or never. |
| `model.parts` | a list in [ ] | `["name", "effort"]` | The Parts it shows, in order: name, effort (the Effort level, like high, when Claude Code sends one). |
| `model.between_parts` | text in quotes | `" "` | Drawn between two Parts. |
| `model.name_color` | a colour | `"bright_white"` | The name's colour. |
| `model.effort_color` | a colour | `218` | The Effort level's colour. |

### `branch`

The Git branch of the folder Claude Code is in, read from the repo's files (git itself never runs). Off unless show is always.

| Setting | Takes | Default | What it does |
|---|---|---|---|
| `branch.show` | one of "always", "never" | `"never"` | When it shows: always, or never. |
| `branch.icon` | text in quotes | `"⎇ "` | Drawn before the branch, like ⎇. |
| `branch.color` | a colour | `117` | Its colour, the icon's too. |
| `branch.commit_length` | a whole number from 0 to 64 | `7` | With no branch checked out (a detached HEAD): how many characters of the commit id show. 0 leaves it out. |

<!-- End of the Config reference -->

## Files

All in `~/.claude/purrline/` (inside `CLAUDE_CONFIG_DIR` when it is set):

| File | Holds |
|---|---|
| `config.json` | your Config |
| `warnings.log` | what was wrong with the Config, or what broke (kept small) |
| `warnings.seen` | a fingerprint of the last warnings logged, so each goes in the log once |
| `statusline` | the Launcher, Claude Code's status line command |
| `plugin-settings.json` | your [Plugin settings](#plugin-settings), kept for the line (none set: no file) |
| `sessions/` | what the hooks saw in each session, for the Reactions |
| `statusline-before-purrline.json` | your status line from before setup |

The hooks print nothing and cost no tokens. As a session starts they keep the Launcher and your Plugin settings up to date; after that they only note when a tool fails and when Claude waits for you ([ADR 0001](docs/adr/0001-reactions-from-hooks-not-statusline-data.md)).

## Making the demo GIF

`docs/demo.sh` plays `preview` through the Idle loop and every Reaction, with made-up numbers. To record it, from this folder:

- With [vhs](https://github.com/charmbracelet/vhs): `vhs docs/demo.tape` writes `docs/demo.gif`.
- With [asciinema](https://asciinema.org): `asciinema rec --cols 90 --rows 7 -c "bash docs/demo.sh" demo.cast`, then `asciinema play demo.cast` to watch it, or [agg](https://github.com/asciinema/agg) `demo.cast docs/demo.gif` for a GIF.

## Working on purrline

Python 3, standard library only ([ADR 0002](docs/adr/0002-python-stdlib-renderer.md)); no glyph or colour is written in the code, they all come from the theme files ([ADR 0003](docs/adr/0003-no-visual-literals-in-code.md)). The words used here are in [GLOSSARY.md](GLOSSARY.md).

- Tests: `python3 -m unittest discover -s tests`
- After changing a setting in `purrline/schema.py`: `python3 -m purrline.schema > config.schema.json` and `python3 -m purrline.schema --readme` (a test checks both).
- From a clone, `python3 scripts/purrline preview` works without installing.

## License

MIT: see [LICENSE](LICENSE).
