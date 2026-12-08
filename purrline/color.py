"""Colours as terminal escape codes. Which colour goes where is the Theme's business."""

_NAMED = {
    "black": 30, "red": 31, "green": 32, "yellow": 33,
    "blue": 34, "magenta": 35, "cyan": 36, "white": 37,
    "bright_black": 90, "bright_red": 91, "bright_green": 92, "bright_yellow": 93,
    "bright_blue": 94, "bright_magenta": 95, "bright_cyan": 96, "bright_white": 97,
}
_RESET = "\033[0m"


def _sgr(color):
    """A Theme colour: a 256-colour code (int) or one of the 16 standard names."""
    if isinstance(color, int):
        return "38;5;%d" % color
    return str(_NAMED[color])


def by_threshold(thresholds, number):
    """The colour of the first [{up_to, color}] entry whose up_to (inclusive) the number fits under.

    The last entry may leave up_to out, to catch everything above.
    """
    for entry in thresholds:
        if "up_to" not in entry or number <= entry["up_to"]:
            return entry["color"]
    return thresholds[-1]["color"]


def theme_text(piece):
    """Theme text: a plain string, {"text", "color"}, or a list of those drawn one after another."""
    if isinstance(piece, str):
        return piece
    if isinstance(piece, list):
        return "".join(theme_text(part) for part in piece)
    return paint([(piece["text"], piece["color"])])


def paint(spans):
    """Colour a run of (text, color) spans: each span opens with its colour, one reset closes the run."""
    return "".join("\033[%sm%s" % (_sgr(color), chunk) for chunk, color in spans) + _RESET
