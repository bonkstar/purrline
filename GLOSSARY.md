# purrline

A Claude Code status line: an animated text mascot plus usage meters, whose whole look comes from a theme.

## Language

### Look

**Theme**:
The complete set of look settings: glyphs, colours, strings, timings, counts, thresholds and layout.
_Avoid_: skin, style

**Preset**:
A named Theme shipped with purrline. The kitty Preset is the Default theme.
_Avoid_: built-in theme, template

**Default theme**:
The look you get with no Config at all: the original kitty status line.
_Avoid_: base theme

**Config**:
The user's own file. It picks a Preset and overrides any part of it, the Plugin settings too.
_Avoid_: settings (that is Claude Code's own file), options

**Plugin settings**:
purrline's main switches (the Preset, colour, Unicode, and whether the Model name, Git branch and Session cost show) as picked in Claude Code's own plugin settings screen, `/plugin`. They fill in what the Config doesn't set, from the next session (ADR 0005).
_Avoid_: userConfig, options, plugin config

**Plain mode**:
Drawing the line with no colour, ASCII only, or both, because the terminal can't show them or the user asked for it.
_Avoid_: fallback mode, safe mode

**ASCII overlay**:
The part of a Theme that swaps its glyphs for ASCII ones when Unicode is off. Each layer's overlay (Default theme, Preset, Config) goes on right after that layer. It is written like the rest of a Theme, so it can change more than glyphs, but glyphs are what it is for.
_Avoid_: ASCII theme, fallback glyphs

**Minimal line**:
What purrline shows when something breaks: only the usage percentages (without them, the Session cost), in Plain mode.
_Avoid_: emergency line, crash line

### Line

**Status line**:
The single row Claude Code shows under the prompt, which purrline fills.
_Avoid_: status bar, footer

**Segment**:
One block of the Status line: the Mascot, a Usage meter, the Context counter, the Session cost, the Model name, the Git branch, or custom text.
_Avoid_: widget, module, component, element

**Part**:
A piece of a Segment that can be hidden on its own, such as a Usage meter's label, Bar, percentage or Reset time, or the Model name's Effort level.
_Avoid_: sub-segment, field

**Separator**:
The text drawn between two Segments.
_Avoid_: divider, delimiter

**Group**:
The left or the right side of the Status line: the Segments drawn there, in order, with Separators between them.
_Avoid_: side, column

**Usage meter**:
A Segment showing how much of a rate-limit window (5 hours or 7 days) is used.
_Avoid_: usage segment, limit bar

**Bar**:
The row of glyphs inside a Usage meter that fills up with the percentage.
_Avoid_: progress bar, gauge

**Reset time**:
When a rate-limit window starts over.
_Avoid_: refresh time, renewal

**Context counter**:
A Segment showing how many tokens are in the current context window right now.
_Avoid_: token counter (sounds like a running total)

**Session cost**:
A Segment showing the estimated dollars this session would cost at API prices.
_Avoid_: spend, bill, price

**Model name**:
A Segment showing the model Claude Code is using, as Claude Code names it (like Opus). Its Parts: the name, and the Effort level. Off unless the Config or the Plugin settings turn it on.
_Avoid_: model ID (that is the long technical name, like claude-opus-5-5)

**Effort level**:
How hard the model is set to think (low, medium, high, xhigh or max), shown beside the Model name when Claude Code sends one.
_Avoid_: thinking level, reasoning

**Git branch**:
A Segment showing the git branch of the folder Claude Code is in, read from the repo's files; with no branch checked out, the start of the commit id. Off unless the Config or the Plugin settings turn it on.
_Avoid_: repo, ref

**Drop order**:
The order in which Segments and Parts disappear when the terminal is too narrow.
_Avoid_: priority (that word belongs to Reactions)

### Mascot

**Mascot**:
The animated text character on the Status line. A cat by default, but any text.
_Avoid_: kitty (only the default Mascot), avatar, pet

**Frame**:
One picture of the Mascot: its text, an optional Extra, and an optional duration.
_Avoid_: sprite, step

**Extra**:
An optional symbol drawn beside a Frame, like ♫.
_Avoid_: decoration, suffix, note

**Idle loop**:
The Frames the Mascot cycles through when no Reaction is active.
_Avoid_: default animation, idle state

**Reaction**:
A set of Frames the Mascot shows instead of the Idle loop while its Trigger is active. Reactions are ranked by priority; the highest active one wins.
_Avoid_: mood, emotion, state

**Trigger**:
The condition that turns a Reaction on. Either an event that lasts a set time (Error) or a condition that lasts while it is true (Waiting, High context, High usage).
_Avoid_: state, condition

**Error**:
A tool call that failed, or a turn that ended on an API error. An interruption by the user is not an Error.
_Avoid_: failure, crash

**Waiting**:
Claude's turn has ended or a permission prompt is open, so Claude needs the user.
_Avoid_: idle, asleep

**High context**:
The Context counter is above the context warning threshold.
_Avoid_: context full

**Session state**:
What the hooks recorded about one Claude Code session, for its Error and Waiting Reactions: when the last Error happened, and since when it has been Waiting.
_Avoid_: state on its own (a Trigger is not a state)

**High usage**:
A Usage meter is above its warning threshold.
_Avoid_: rate limited

### Plugin

**Launcher**:
The tiny script in purrline's folder that Claude Code runs as its status line command. It runs the plugin from wherever the plugin is now (ADR 0004).
_Avoid_: wrapper, shim
