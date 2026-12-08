"""Theme files. Every glyph, colour, string, timing, count and threshold lives there (ADR 0003)."""
import json
import os

PRESETS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "presets")
DEFAULT_PRESET = "kitty"


# What read_json raises for a file it can't read: missing or locked (OSError), not JSON or not UTF-8 (ValueError),
# nested too deep (RecursionError).
UNREADABLE = (OSError, ValueError, RecursionError)


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def preset_names(presets_dir=PRESETS_DIR):
    return sorted(name[:-len(".json")] for name in os.listdir(presets_dir) if name.endswith(".json"))


def load_preset(name, presets_dir=PRESETS_DIR):
    return read_json(os.path.join(presets_dir, name + ".json"))