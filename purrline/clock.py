"""Time: the wall clock and Reset time formatting."""
import os
import re
import time

# "%-I" (no padding) is a glibc/BSD extension that Windows lacks, so purrline expands it itself.
# "%%" (a literal "%") is matched too, to be left alone: in "%%-d" there is no "%-d".
_NO_PAD = re.compile(r"%%|%-([a-zA-Z])")


def now():
    """Wall clock in whole seconds; PURRLINE_NOW fixes it (tests, preview)."""
    fixed = os.environ.get("PURRLINE_NOW")
    return int(fixed) if fixed else int(time.time())


def format_time(fmt, epoch):
    """Local time with strftime codes, plus "%-X" for X without leading zeros."""
    t = time.localtime(epoch)
    fmt = _NO_PAD.sub(lambda m: m.group(0) if m.group(1) is None else time.strftime("%" + m.group(1), t).lstrip("0") or "0", fmt)
    return time.strftime(fmt, t)
