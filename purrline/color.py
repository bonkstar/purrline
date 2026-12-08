"""Colours as terminal escape codes. Which colour goes where is the Theme's business."""
import re

_NAMED = {
    "black": 30, "red": 31, "green": 32, "yellow": 33,
    "blue": 34, "magenta": 35, "cyan": 36, "white": 37,
    "bright_black": 90, "bright_red": 91, "bright_green": 92, "bright_yellow": 93,
    "bright_blue": 94, "bright_magenta": 95, "bright_cyan": 96, "bright_white": 97,
}
_STYLES = {"bold": "1", "dim": "2", "italic": "3"}
_RESET = "\033[0m"
_HEX = re.compile(r"#[0-9a-fA-F]{6}")
_WITH_STYLES = "plus bold, dim or italic if wanted"
HELP = "use a name like bright_white, #rrggbb or a code 0-255, " + _WITH_STYLES
_STYLE_WORD = "(?:%s)" % "|".join(_STYLES)
_COLOR_WORD = "(?:%s|#[0-9a-fA-F]{6}|25[0-5]|2[0-4][0-9]|1?[0-9]?[0-9])" % "|".join(_NAMED)
# The colour words parse() takes, as a regular expression for the JSON Schema: styles, at most one colour.
PATTERN = r"^\s*(?:{s}\s+)*(?:(?:{c}|{s})(?:\s+{s})*)?\s*$".format(s=_STYLE_WORD, c=_COLOR_WORD)
# xterm's 256 colours: a 6x6x6 cube from code 16 on these levels, then 24 greys from code 232.
_CUBE_LEVELS = (0, 95, 135, 175, 215, 255)


def _nearest_256(rgb):
    """The 256-colour code closest to an RGB colour, from the cube or the greys (codes 0-15 vary by terminal)."""
    cube = [min(range(6), key=lambda i: abs(_CUBE_LEVELS[i] - v)) for v in rgb]
    candidates = [(16 + 36 * cube[0] + 6 * cube[1] + cube[2], [_CUBE_LEVELS[i] for i in cube])]
    candidates += [(232 + i, [8 + 10 * i] * 3) for i in range(24)]
    return min(candidates, key=lambda c: sum((a - b) ** 2 for a, b in zip(c[1], rgb)))[0]


def _code_256(number):
    if not 0 <= number <= 255:
        raise ValueError(HELP)
    return "38;5;%d" % number


def _word(word):
    """One colour word as an escape code, or as (r, g, b) for #rrggbb, whose code depends on the terminal."""
    if word in _NAMED:
        return str(_NAMED[word])
    if word.isascii() and word.isdigit():
        return _code_256(int(word))
    if _HEX.fullmatch(word):
        return tuple(int(word[i:i + 2], 16) for i in (1, 3, 5))
    raise ValueError(HELP)


def parse(color):
    """A Theme colour as (style codes, colour), the colour an escape code, (r, g, b), or None.

    A colour is a 256-colour code (a number), or words: at most one colour word (one of the 16 standard
    names, #rrggbb, or a 256-colour code) plus bold, dim, italic. No colour word (an empty string, or
    styles alone) leaves the terminal's own colour. Anything else raises ValueError, in plain words.
    """
    if isinstance(color, int) and not isinstance(color, bool):
        return [], _code_256(color)
    if not isinstance(color, str):
        raise ValueError(HELP)
    words = color.split()
    styles = [code for name, code in _STYLES.items() if name in words]
    colors = [_word(word) for word in words if word not in _STYLES]
    if len(colors) > 1:
        raise ValueError("one colour at a time, " + _WITH_STYLES)
    return styles, (colors[0] if colors else None)


def pick(color, number):
    """A colour tied to a number: one colour, or a threshold list [{up_to, color}, ...].

    In a list, the first entry whose up_to (inclusive) the number fits under wins;
    the last entry may leave up_to out, to catch everything above.
    """
    if not isinstance(color, list):
        return color
    for entry in color:
        if "up_to" not in entry or number <= entry["up_to"]:
            return entry["color"]
    return color[-1]["color"]


class Painter:
    """Draws Theme colours as escape codes this terminal understands, or none at all (Plain mode)."""

    def __init__(self, truecolor, color):
        self.truecolor, self.color = truecolor, color

    def _escape(self, color):
        """A parsed colour's escape code; #rrggbb drops to the nearest 256 colour without truecolour."""
        if color is None or isinstance(color, str):
            return color
        if self.truecolor:
            return "38;2;%d;%d;%d" % color
        return "38;5;%d" % _nearest_256(color)

    def paint(self, spans):
        """Colour a run of (text, color) spans: each span opens with its colour, one reset closes the run.

        A span starts with a reset when what the last one switched on would carry over into it.
        """
        if not self.color:
            return "".join(chunk for chunk, _ in spans)
        out, open_styles, open_color = [], [], None
        for chunk, theme_color in spans:
            styles, color = parse(theme_color)
            code = self._escape(color)
            codes = styles + ([code] if code else [])
            if open_styles or (open_color and not code):
                codes.insert(0, "0")
            if codes:
                out.append("\033[%sm" % ";".join(codes))
            open_styles, open_color = styles, code
            out.append(chunk)
        if open_styles or open_color:
            out.append(_RESET)
        return "".join(out)

    def text(self, piece):
        """Theme text: a plain string, {"text", "color"}, or a list of those drawn one after another."""
        if isinstance(piece, str):
            return piece
        if isinstance(piece, list):
            return "".join(self.text(part) for part in piece)
        return self.paint([(piece["text"], piece.get("color", ""))])
