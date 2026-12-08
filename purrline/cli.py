"""Command line: render the Status line from the JSON Claude Code sends on stdin, or preview it."""
import argparse
import json
import math
import os
import sys
import time

from purrline.clock import now
from purrline.color import Painter
from purrline.render import frame_clocks, mascot_look, reaction_look, render
from purrline.terminal import shows_color, truecolor, width
from purrline import config, state
from purrline.theme import preset_names, read_json, UNREADABLE

# Made-up numbers for preview; it never shows real usage.
SAMPLE_USED = {"five_hour": 42, "seven_day": 18}
SAMPLE_RESETS_IN = {"five_hour": 2 * 3600 + 15 * 60, "seven_day": 3 * 86400 + 4 * 3600}
SAMPLE_TOKENS = 87300

# The Minimal line, drawn when something breaks: the Default theme showing only the usage percentages, in Plain
# mode. No glyphs here: they come from the Default theme and its ASCII overlay (ADR 0003).
MINIMAL = {
    "color": "never",
    "unicode": "never",
    "layout": {"left": {"segments": []}, "right": {"segments": ["five_hour", "seven_day"]}},
    "usage": {"parts": ["percentage"]},
}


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
    parser.add_argument("--frames", action="store_true", help="one line per Frame of the Mascot's look (the Idle loop, or the Reaction shown)")
    parser.add_argument("--config", metavar="FILE", help="draw with this Config instead of your own")
    parser.add_argument("--preset", metavar="NAME", help="draw with the Preset called NAME under the Config")
    parser.add_argument("--reaction", metavar="NAME", help="show the Mascot's Reaction called NAME, whatever the numbers")
    args = parser.parse_args(argv)
    if args.preset is not None and args.preset not in preset_names():
        parser.error("argument --preset: no Preset called %r (there are: %s)" % (args.preset, ", ".join(preset_names())))
    if args.config is not None:
        # Kept apart from the file name: a file holding null is still a Config to check.
        try:
            args.given_config = read_json(args.config)
        except UNREADABLE as problem:
            parser.error("can't read the Config %s (%s)" % (args.config, problem))
    return parser, args


def _sample(args, current):
    used = {"five_hour": args.five, "seven_day": args.week}
    limits = {
        window: {"used_percentage": pct, "resets_at": current + SAMPLE_RESETS_IN[window]}
        for window, pct in used.items()
        if pct is not None
    }
    context = {} if args.tokens is None else {"total_input_tokens": int(args.tokens)}
    return {"rate_limits": limits, "context_window": context}


def _draw(data, current, theme, columns=None, every_frame=False, recorded=None):
    columns = columns or width(theme["layout"]["fallback_width"])
    clocks = [current]
    if every_frame:
        # Every Frame of the look the Mascot has now (preview has no session state): the Idle loop, or the
        # Reaction the numbers turn on.
        look, _ = mascot_look(theme["mascot"], data, {}, current)
        clocks = frame_clocks(look, current)
    ink = Painter(truecolor(os.environ), shows_color(theme["color"], os.environ))
    return [render(data, theme, clock, columns, ink, recorded) for clock in clocks]


def _showing_reaction(theme, name, parser):
    """The Theme with the named Reaction as the Mascot's only look, whatever the numbers."""
    reactions = theme["mascot"]["reactions"]
    if name not in reactions:
        parser.error("argument --reaction: no Reaction called %r (there are: %s)" % (name, ", ".join(reactions) or "none"))
    return dict(theme, mascot=dict(reaction_look(theme["mascot"], reactions[name]), reactions={}))


def preview(argv):
    parser, args = _parse_preview(argv)
    current = now()
    if args.config is None:
        theme, warnings = config.load(os.environ, forced_preset=args.preset)
    else:
        theme, warnings = config.resolve(args.given_config, os.environ, forced_preset=args.preset)
    if args.reaction is not None:
        theme = _showing_reaction(theme, args.reaction, parser)
    return _draw(_sample(args, current), current, theme, args.columns, args.frames), warnings


def _readable_usage(data):
    """Only the usage percentages that are numbers, whatever else came in."""
    limits = data.get("rate_limits") if isinstance(data, dict) else None
    used = {}
    for window, limit in limits.items() if isinstance(limits, dict) else ():
        percentage = limit.get("used_percentage") if isinstance(limit, dict) else None
        if isinstance(percentage, (int, float)) and not isinstance(percentage, bool) and math.isfinite(percentage):
            used[window] = {"used_percentage": percentage}
    return {"rate_limits": used}


def status_line():
    """The line, and nothing else: problems go to the warnings log.

    Whatever breaks, there is a line: the Minimal line, or an empty one when that breaks too (the Default
    theme can't be read). The log is written once, at the end, everything in one entry: a second write
    per run would never match the one before, and the log would grow every second.
    """
    current, data, warnings = int(time.time()), None, []
    try:
        data = json.loads(sys.stdin.buffer.read() or b"{}")
        current = now()
        theme, warnings = config.load(os.environ)
        lines = _draw(data, current, theme, recorded=state.read(os.environ, data.get("session_id")))
    except Exception:
        import traceback  # Only here: loading it takes half of a normal run's time.

        warnings = warnings + ["the line broke, so the Minimal line shows instead:\n" + traceback.format_exc().rstrip()]
        try:
            lines = _draw(_readable_usage(data), current, config.resolve(MINIMAL)[0])
        except Exception:
            import traceback

            warnings.append("the Minimal line broke too, so the line is empty:\n" + traceback.format_exc().rstrip())
            lines = [""]
    config.log_warnings(warnings, os.environ, current)
    return lines


def main(argv):
    if argv[:1] in (["setup"], ["remove"]):
        from purrline import install

        return install.main(argv, os.environ)
    lines, warnings = preview(argv[1:]) if argv[:1] == ["preview"] else (status_line(), [])
    sys.stdout.buffer.write("".join(line + "\n" for line in lines).encode("utf-8"))
    sys.stdout.flush()
    # Under the line, for someone trying a Config with preview.
    sys.stderr.write("".join("warning: %s\n" % warning for warning in warnings))
    return 0
