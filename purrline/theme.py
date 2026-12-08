"""Theme files. Every glyph, colour, string, timing, count and threshold lives there (ADR 0003)."""
import json
import os

PRESETS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "presets")
DEFAULT_PRESET = "kitty"


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def preset_names(presets_dir=PRESETS_DIR):
    return sorted(name[:-len(".json")] for name in os.listdir(presets_dir) if name.endswith(".json"))


def load_preset(name, presets_dir=PRESETS_DIR):
    return read_json(os.path.join(presets_dir, name + ".json"))