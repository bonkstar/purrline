"""The Plugin settings: purrline's main switches, picked in Claude Code's own plugin settings screen (ADR 0005).

Claude Code hands them to hooks only, so the SessionStart hook keeps them in a file the line reads. Imported by the
hooks too, so it stays tiny.
"""
import json
import os

from purrline.files import write_whole
from purrline.paths import folder
from purrline.theme import DEFAULT_PRESET

# Each option in plugin.json's userConfig, and the Config setting it fills in.
OPTIONS = {
    "preset": ("preset",),
    "color": ("color",),
    "unicode": ("unicode",),
    "model": ("model", "show"),
    "branch": ("branch", "show"),
    "cost": ("cost", "show"),
}
VARIABLE = "CLAUDE_PLUGIN_OPTION_%s"  # How Claude Code hands a hook an option: its key, uppercased.
# The pickers' own default: leave it to the Preset and the Config. Claude Code wants a default for every picker, and
# one copying the Default theme's (auto, never) would beat a Preset that sets it otherwise (ADR 0005).
NOT_SET = "default"
# The Preset picker starts at kitty instead, which draws the same as none: with every picker left alone, no file.
STARTS_AT = {"preset": DEFAULT_PRESET}


def path(environ):
    return os.path.join(folder(environ), "plugin-settings.json")


def given(environ):
    """The options set in /plugin, from a hook's environment. Missing, empty or left where the picker starts: not set."""
    values = {option: environ.get(VARIABLE % option.upper()) for option in OPTIONS}
    return {option: value for option, value in values.items() if value and value != STARTS_AT.get(option, NOT_SET)}


def save(environ):
    """Keep the Plugin settings this hook was given where the line reads them; with none set, no file.

    Only when they changed: sessions start side by side, and every line reads the file each second. Whole at once.
    """
    target, settings = path(environ), given(environ)
    content = json.dumps(settings, indent=2).encode("utf-8") if settings else None
    try:
        with open(target, "rb") as f:
            kept = f.read()
    except FileNotFoundError:
        kept = None
    if kept == content:
        return
    if content is None:
        try:
            os.remove(target)
        except FileNotFoundError:  # Another session starting removed it first.
            pass
        return
    os.makedirs(os.path.dirname(target), exist_ok=True)
    write_whole(target, content)
