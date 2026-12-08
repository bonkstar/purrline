"""The terminal: how wide it is and how wide text looks in it."""
import os
import re
import unicodedata

_ESCAPE = re.compile(r"\033\[[0-9;]*m")
_UTF8 = re.compile(r"utf-?8", re.IGNORECASE)


def width(fallback):
    """Columns: COLUMNS (Claude Code sets it on every run), else the terminal, else the fallback."""
    columns = os.environ.get("COLUMNS", "")
    if columns.isdigit() and int(columns) > 0:
        return int(columns)
    try:
        fd = os.open("/dev/tty", os.O_RDONLY)
        try:
            columns = os.get_terminal_size(fd).columns
        finally:
            os.close(fd)
    except OSError:
        return fallback
    return columns if columns > 0 else fallback


def shows_color(setting, environ):
    """Whether to draw colour: the Theme's color setting, and for auto what the environment says.

    auto leaves colour out when NO_COLOR is set (to anything but nothing, as no-color.org asks) or the terminal
    is dumb. Never decided by whether stdout is a terminal: under Claude Code it never is.
    """
    if setting != "auto":
        return setting == "always"
    return not environ.get("NO_COLOR") and environ.get("TERM") != "dumb"


def shows_unicode(setting, environ):
    """Whether to draw Unicode glyphs: the Theme's unicode setting, and for auto what the locale says.

    auto reads the first of LC_ALL, LC_CTYPE and LANG that is set: Unicode when it names UTF-8, or when none is
    set at all (a terminal started from a desktop may have no locale, and still show Unicode).
    A trap: when LC_ALL isn't set, Python turns a C locale into LC_CTYPE=C.UTF-8 as it starts (PEP 538), so
    LANG=C on its own reads as UTF-8 here. A locale Python leaves alone, such as LC_ALL=C or
    LANG=en_US.ISO-8859-1, does turn auto to ASCII.
    """
    if setting != "auto":
        return setting == "always"
    for name in ("LC_ALL", "LC_CTYPE", "LANG"):
        if environ.get(name):
            return bool(_UTF8.search(environ[name]))
    return True


def truecolor(environ):
    """Whether the terminal says it shows 24-bit colour."""
    return environ.get("COLORTERM") in ("truecolor", "24bit")


# Drawn on the character before, taking no column: accents and other marks, format characters such as the
# zero-width space, control characters.
_NO_COLUMN = ("Mn", "Me", "Cf", "Cc")
_JOINER = "\N{ZERO WIDTH JOINER}"
_EMOJI_STYLE = "\N{VARIATION SELECTOR-16}"
_SKIN_TONES = range(0x1F3FB, 0x1F400)


def visible_width(text):
    """Columns the text takes, as a terminal draws it.

    Colour codes take none; wide characters (CJK, fullwidth, emoji) two; marks drawn on the character before
    none. An emoji built from several characters takes two in all: joined by a zero-width joiner, with a skin
    tone, or a narrow symbol (like ❤) turned emoji by the emoji-style selector after it.
    """
    total, last_width, joined = 0, 0, False
    for char in _ESCAPE.sub("", text):
        if joined:  # Part of the emoji before the joiner.
            joined = False
        elif char == _JOINER:
            joined = True
        elif char == _EMOJI_STYLE:
            if last_width == 1:
                total, last_width = total + 1, 2
        elif ord(char) in _SKIN_TONES and last_width == 2:
            pass
        elif unicodedata.category(char) not in _NO_COLUMN:
            last_width = 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
            total += last_width
    return total
