"""Theme files. Every glyph, colour, string, timing, count and threshold lives there (ADR 0003)."""
import json
import os

PRESETS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "presets")
DEFAULT_PRESET = "kitty"


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_preset(name):
    return read_json(os.path.join(PRESETS_DIR, name + ".json"))


def merge(base, override):
    """override laid over base: objects merge key by key, anything else (lists too) replaces."""
    if not (isinstance(base, dict) and isinstance(override, dict)):
        return override
    merged = dict(base)
    for key, value in override.items():
        merged[key] = merge(base[key], value) if key in base else value
    return merged


def load_theme(config=None):
    """The Default theme with the Config (already read from its file), if any, laid over it."""
    theme = load_preset(DEFAULT_PRESET)
    return theme if config is None else merge(theme, config)
