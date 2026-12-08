"""The terminal: how wide it is and how wide text looks in it."""
import os
import re
import unicodedata

_ESCAPE = re.compile(r"\033\[[0-9;]*m")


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


def truecolor():
    """Whether the terminal says it shows 24-bit colour."""
    return os.environ.get("COLORTERM") in ("truecolor", "24bit")


def visible_width(text):
    """Columns the text takes: colour codes take none, wide characters (emoji, CJK) take two."""
    total = 0
    for char in _ESCAPE.sub("", text):
        if unicodedata.combining(char) or char == "\N{ZERO WIDTH JOINER}":
            continue
        total += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return total
