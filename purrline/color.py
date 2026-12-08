"""Colours as terminal escape codes. Which colour goes where is the Theme's business."""

_NAMED = {
    "black": 30, "red": 31, "green": 32, "yellow": 33,
    "blue": 34, "magenta": 35, "cyan": 36, "white": 37,
    "bright_black": 90, "bright_red": 91, "bright_green": 92, "bright_yellow": 93,
    "bright_blue": 94, "bright_magenta": 95, "bright_cyan": 96, "bright_white": 97,
}
_STYLES = {"bold": "1", "dim": "2", "italic": "3"}
_RESET = "\033[0m"
# xterm's 256 colours: a 6x6x6 cube from code 16 on these levels, then 24 greys from code 232.
_CUBE_LEVELS = (0, 95, 135, 175, 215, 255)


def _nearest_256(rgb):
    """The 256-colour code closest to an RGB colour, from the cube or the greys (codes 0-15 vary by terminal)."""
    cube = [min(range(6), key=lambda i: abs(_CUBE_LEVELS[i] - v)) for v in rgb]
    candidates = [(16 + 36 * cube[0] + 6 * cube[1] + cube[2], [_CUBE_LEVELS[i] for i in cube])]
    candidates += [(232 + i, [8 + 10 * i] * 3) for i in range(24)]
    return min(candidates, key=lambda c: sum((a - b) ** 2 for a, b in zip(c[1], rgb)))[0]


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
    """Draws Theme colours as escape codes this terminal understands."""

    def __init__(self, truecolor):
        self.truecolor = truecolor

    def _color_code(self, word):
        """The escape code for a colour word: one of the 16 standard names, a 256-colour code, or #rrggbb."""
        if word.isdigit():
            return "38;5;" + word
        if word.startswith("#"):
            rgb = [int(word[i:i + 2], 16) for i in (1, 3, 5)]
            if self.truecolor:
                return "38;2;%d;%d;%d" % tuple(rgb)
            return "38;5;%d" % _nearest_256(rgb)
        return str(_NAMED[word])

    def _parse(self, color):
        """A Theme colour as (style codes, colour code or None).

        A colour is a 256-colour code (a number), or words: at most one colour word plus bold, dim, italic.
        No colour word (an empty string, or styles alone) leaves the terminal's own colour.
        """
        if isinstance(color, int):
            return [], "38;5;%d" % color
        words = color.split()
        styles = [code for name, code in _STYLES.items() if name in words]
        colors = [self._color_code(word) for word in words if word not in _STYLES]
        return styles, (colors[-1] if colors else None)

    def paint(self, spans):
        """Colour a run of (text, color) spans: each span opens with its colour, one reset closes the run.

        A span starts with a reset when what the last one switched on would carry over into it.
        """
        out, open_styles, open_color = [], [], None
        for chunk, color in spans:
            styles, code = self._parse(color)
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
