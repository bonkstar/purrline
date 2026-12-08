"""Command line: render the Status line from the JSON Claude Code sends on stdin, or preview it."""
import argparse
import json
import math
import os
import sys

from purrline.clock import now
from purrline.color import Painter
from purrline.render import idle_loop_clocks, render
from purrline.terminal import truecolor, width
from purrline import config
from purrline.theme import read_json

# Made-up numbers for preview; it never shows real usage.
SAMPLE_USED = {"five_hour": 42, "seven_day": 18}
SAMPLE_RESETS_IN = {"five_hour": 2 * 3600 + 15 * 60, "seven_day": 3 * 86400 + 4 * 3600}
SAMPLE_TOKENS = 87300


def amount(text):
    if text == "off":
        return None
    try:
        number = float(text)
    except ValueError:
        number = math.nan
    if not math.isfinite(number):
        raise argparse.ArgumentTypeError("%r is not a number (give a number, or off to leave it out)" % text)
    return number


def columns(text):
    if not (text.isdigit() and int(text) > 0):
        raise argparse.ArgumentTypeError("%r is not a whole number above 0" % text)
    return int(text)


def _parse_preview(argv):
    parser = argparse.ArgumentParser(
        prog="purrline preview",
        description="Draw the status line with made-up numbers. Give 'off' to leave a Segment out.",
    )
    parser.add_argument("--five", type=amount, default=SAMPLE_USED["five_hour"], metavar="PCT",
                        help="5-hour usage, 0-100")
    parser.add_argument("--week", type=amount, default=SAMPLE_USED["seven_day"], metavar="PCT",
                        help="7-day usage, 0-100")
    parser.add_argument("--tokens", type=amount, default=SAMPLE_TOKENS, metavar="N", help="tokens in context")
    parser.add_argument("--columns", type=columns, metavar="N", help="terminal width (default: this terminal's)")
    parser.add_argument("--frames", action="store_true", help="one line per Frame of the Idle loop")
    parser.add_argument("--config", metavar="FILE", help="draw with this Config instead of your own")
    args = parser.parse_args(argv)
    if args.config is not None:
        # Kept apart from the file name: a file holding null is still a Config to check.
        try:
            args.given_config = read_json(args.config)
        except (OSError, ValueError) as problem:
            parser.error("can't read the Config %s (%s)" % (args.config, problem))
    return args


def _sample(args, current):
    used = {"five_hour": args.five, "seven_day": args.week}
    limits = {
        window: {"used_percentage": pct, "resets_at": current + SAMPLE_RESETS_IN[window]}
        for window, pct in used.items()
        if pct is not None
    }
    context = {} if args.tokens is None else {"total_input_tokens": int(args.tokens)}
    return {"rate_limits": limits, "context_window": context}


def _draw(data, current, theme, columns=None, every_frame=False):
    columns = columns or width(theme["layout"]["fallback_width"])
    clocks = idle_loop_clocks(theme["mascot"], current) if every_frame else [current]
    ink = Painter(truecolor())
    return [render(data, theme, clock, columns, ink) for clock in clocks]


def preview(argv):
    args = _parse_preview(argv)
    current = now()
    theme, warnings = config.load(os.environ) if args.config is None else config.resolve(args.given_config)
    return _draw(_sample(args, current), current, theme, args.columns, args.frames), warnings


def status_line():
    """The line, and nothing else: Config problems go to the warnings log."""
    theme, warnings = config.load(os.environ)
    current = now()
    config.log_warnings(warnings, os.environ, current)
    return _draw(json.loads(sys.stdin.buffer.read() or b"{}"), current, theme), []


def main(argv):
    lines, warnings = preview(argv[1:]) if argv[:1] == ["preview"] else status_line()
    sys.stdout.buffer.write("".join(line + "\n" for line in lines).encode("utf-8"))
    sys.stdout.flush()
    # Under the line, for someone trying a Config with preview.
    sys.stderr.write("".join("warning: %s\n" % warning for warning in warnings))
    return 0
