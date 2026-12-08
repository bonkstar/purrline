"""Command line: render the Status line from the JSON Claude Code sends on stdin, or preview it."""
import argparse
import json
import sys

from purrline.clock import now
from purrline.render import idle_loop_clocks, render
from purrline.terminal import width
from purrline.theme import load_default_theme

# Made-up numbers for preview; it never shows real usage.
SAMPLE_USED = {"five_hour": 42, "seven_day": 18}
SAMPLE_RESETS_IN = {"five_hour": 2 * 3600 + 15 * 60, "seven_day": 3 * 86400 + 4 * 3600}
SAMPLE_TOKENS = 87300


def _amount(text):
    return None if text == "off" else float(text)


def _parse_preview(argv):
    parser = argparse.ArgumentParser(
        prog="purrline preview",
        description="Draw the status line with made-up numbers. Give 'off' to leave a Segment out.",
    )
    parser.add_argument("--five", type=_amount, default=SAMPLE_USED["five_hour"], metavar="PCT",
                        help="5-hour usage, 0-100")
    parser.add_argument("--week", type=_amount, default=SAMPLE_USED["seven_day"], metavar="PCT",
                        help="7-day usage, 0-100")
    parser.add_argument("--tokens", type=_amount, default=SAMPLE_TOKENS, metavar="N", help="tokens in context")
    parser.add_argument("--columns", type=int, metavar="N", help="terminal width (default: this terminal's)")
    parser.add_argument("--frames", action="store_true", help="one line per Frame of the Idle loop")
    return parser.parse_args(argv)


def _sample(args, current):
    used = {"five_hour": args.five, "seven_day": args.week}
    limits = {
        window: {"used_percentage": pct, "resets_at": current + SAMPLE_RESETS_IN[window]}
        for window, pct in used.items()
        if pct is not None
    }
    context = {} if args.tokens is None else {"total_input_tokens": int(args.tokens)}
    return {"rate_limits": limits, "context_window": context}


def _draw(data, current, columns=None, every_frame=False):
    theme = load_default_theme()
    columns = columns or width(theme["layout"]["fallback_width"])
    clocks = idle_loop_clocks(theme["mascot"], current) if every_frame else [current]
    return [render(data, theme, clock, columns) for clock in clocks]


def preview(argv):
    args = _parse_preview(argv)
    current = now()
    return _draw(_sample(args, current), current, args.columns, args.frames)


def status_line():
    return _draw(json.loads(sys.stdin.buffer.read() or b"{}"), now())


def main(argv):
    lines = preview(argv[1:]) if argv[:1] == ["preview"] else status_line()
    sys.stdout.buffer.write("".join(line + "\n" for line in lines).encode("utf-8"))
    return 0
