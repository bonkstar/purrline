"""Theme files. Every glyph, colour, string, timing, count and threshold lives there (ADR 0003)."""
import json
import os

PRESETS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "presets")
DEFAULT_PRESET = "kitty"


def load_preset(name):
    with open(os.path.join(PRESETS_DIR, name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def load_default_theme():
    return load_preset(DEFAULT_PRESET)
