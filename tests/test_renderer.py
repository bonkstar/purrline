"""Renderer seam: status line JSON + environment in, the printed line out.

Runs purrline as a subprocess, the way Claude Code runs it, with a fixed clock.
"""
import json
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, "bin", "purrline")

PINK = "\033[38;5;218m"
BLUE = "\033[38;5;117m"
WHITE = "\033[97m"
RESET = "\033[0m"

# Mon 2026-11-30 05:20:00 UTC; divisible by 6, so the Idle loop is on its first Frame.
NOW = 1796016000
FIVE_RESET = 1796028000  # Mon 8:40 AM UTC
WEEK_RESET = 1796396700  # Fri 3:05 PM UTC


def run(args, stdin=b"", now=NOW, columns=120, env=None):
    full_env = {"PATH": os.environ.get("PATH", ""), "TZ": "UTC", "PURRLINE_NOW": str(now)}
    if columns is not None:
        full_env["COLUMNS"] = str(columns)
    full_env.update(env or {})
    result = subprocess.run(
        [sys.executable, BIN] + args,
        input=stdin,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=full_env,
        check=True,
        start_new_session=True,  # no controlling terminal, as under Claude Code
    )
    return result.stdout.decode("utf-8")


def render(data, **kwargs):
    return run([], stdin=json.dumps(data).encode("utf-8"), **kwargs)


class MascotTest(unittest.TestCase):
    def test_idle_loop_shows_one_frame_per_second_in_pink(self):
        frames = [
            "(=^･ω･^=)  ♪",
            "(=^･ω･^=) ♪ ",
            "(=^-ω-^=) ♫  ",
            "(=^･ω･^=)  ♫",
            "(=^･ｪ･^=) ♪ ",
            "(=^-ｪ-^=) z Z",
        ]
        for second, frame in enumerate(frames + frames[:1]):
            with self.subTest(second=second):
                line = render({}, now=NOW + second)
                self.assertTrue(line.startswith(PINK + frame + RESET), repr(line))


def bar(filled, empty):
    return (BLUE + "◆") * filled + (PINK + "◇") * empty + RESET


FULL = {
    "rate_limits": {
        "five_hour": {"used_percentage": 37.4, "resets_at": FIVE_RESET},
        "seven_day": {"used_percentage": 61.6, "resets_at": WEEK_RESET},
    },
    "context_window": {"total_input_tokens": 106589},
}
SEP = " " + WHITE + "│" + RESET + " "
FIVE = WHITE + "5h" + RESET + " " + bar(2, 4) + " " + WHITE + "37%" + RESET + " " + PINK + "↻ 8:40 AM" + RESET
WEEK = WHITE + "7d" + RESET + " " + bar(4, 2) + " " + WHITE + "62%" + RESET + " " + PINK + "↻ Fri 3:05 PM" + RESET
TOKENS = WHITE + "106.6k" + RESET


class UsageMeterTest(unittest.TestCase):
    def test_five_hour_meter_shows_label_bar_percentage_and_reset_time(self):
        line = render({"rate_limits": {"five_hour": {"used_percentage": 37.4, "resets_at": FIVE_RESET}}})
        self.assertTrue(line.endswith(FIVE + "\n"), repr(line))

    def test_seven_day_reset_time_has_the_weekday(self):
        line = render({"rate_limits": {"seven_day": {"used_percentage": 61.6, "resets_at": WEEK_RESET}}})
        self.assertTrue(line.endswith(WEEK + "\n"), repr(line))

    def test_no_reset_time_without_resets_at(self):
        line = render({"rate_limits": {"five_hour": {"used_percentage": 50}}})
        self.assertTrue(line.endswith(WHITE + "50%" + RESET + "\n"), repr(line))

    def test_bar_fills_by_rounding_and_stops_when_full(self):
        cases = {8: (0, 6), 9: (1, 5), 91: (5, 1), 92: (6, 0), 130: (6, 0)}
        for pct, (filled, empty) in cases.items():
            with self.subTest(pct=pct):
                line = render({"rate_limits": {"five_hour": {"used_percentage": pct}}})
                self.assertIn(" " + bar(filled, empty) + " ", line)

    def test_percentage_rounds_like_the_original(self):
        # printf's %.0f: halves go to the even neighbour.
        for pct, shown in {12.5: "12", 13.5: "14", 0.4: "0", 99.6: "100"}.items():
            with self.subTest(pct=pct):
                line = render({"rate_limits": {"five_hour": {"used_percentage": pct}}})
                self.assertIn(WHITE + shown + "%" + RESET, line)


class ContextCounterTest(unittest.TestCase):
    def counter(self, tokens):
        line = render({"context_window": {"total_input_tokens": tokens}})
        return line[line.rindex("\033[", 0, line.rindex(RESET)):]

    def test_under_a_thousand_shows_the_number_as_is(self):
        self.assertEqual(self.counter(0), BLUE + "0" + RESET + "\n")
        self.assertEqual(self.counter(999), BLUE + "999" + RESET + "\n")

    def test_thousands_show_one_decimal_rounded_half_up(self):
        for tokens, shown in {1000: "1.0k", 10649: "10.6k", 10650: "10.7k", 99999: "100.0k"}.items():
            with self.subTest(tokens=tokens):
                self.assertEqual(self.counter(tokens), BLUE + shown + RESET + "\n")

    def test_colour_turns_white_from_100k_and_pink_above_200k(self):
        cases = {99999: BLUE + "100.0k", 100000: WHITE + "100.0k", 200000: WHITE + "200.0k", 200001: PINK + "200.0k"}
        for tokens, shown in cases.items():
            with self.subTest(tokens=tokens):
                self.assertEqual(self.counter(tokens), shown + RESET + "\n")


class RightGroupTest(unittest.TestCase):
    def test_separators_go_between_segments(self):
        self.assertTrue(render(FULL).endswith(FIVE + SEP + WEEK + SEP + TOKENS + "\n"))

    def test_a_segment_without_data_is_left_out_with_its_separator(self):
        no_five = {"rate_limits": {"seven_day": FULL["rate_limits"]["seven_day"]},
                   "context_window": FULL["context_window"]}
        self.assertTrue(render(no_five).endswith("  " + WEEK + SEP + TOKENS + "\n"))
        no_week = {"rate_limits": {"five_hour": FULL["rate_limits"]["five_hour"]}}
        self.assertTrue(render(no_week).endswith("  " + FIVE + "\n"))
        nulls = {"rate_limits": {"five_hour": {"used_percentage": None}, "seven_day": None},
                 "context_window": {"total_input_tokens": None}}
        self.assertNotIn("│", render(nulls))
        self.assertEqual(render({}).rstrip(" \n"), PINK + "(=^･ω･^=)  ♪" + RESET)


FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def visible(line):
    """What the terminal shows: escape codes dropped (the Default theme's glyphs are one column each)."""
    return re.sub(r"\033\[[0-9;]*m", "", line.rstrip("\n"))


class LayoutTest(unittest.TestCase):
    def test_right_edge_sits_12_columns_from_the_edge_whatever_is_shown(self):
        for data in (FULL, {"context_window": {"total_input_tokens": 5}}, {}):
            with self.subTest(data=data):
                self.assertEqual(len(visible(render(data, columns=120))), 108)

    def test_narrow_terminal_keeps_a_two_space_gap(self):
        line = visible(render(FULL, columns=40))
        self.assertIn("♪  5h", line)

    def test_without_columns_or_a_terminal_assumes_80(self):
        line = render({"context_window": {"total_input_tokens": 5}}, columns=None)
        self.assertEqual(len(visible(line)), 68)


class OriginalLineTest(unittest.TestCase):
    """Same output as the original bash status line, byte for byte (see fixtures/README.md)."""

    CLOCK = {"full": 0, "high": 1, "low": 2, "no-reset-times": 3, "week-and-context": 4,
             "context-only": 5, "empty": 6}

    def test_matches_the_original(self):
        for name, second in self.CLOCK.items():
            with self.subTest(fixture=name):
                with open(os.path.join(FIXTURES, name + ".json"), encoding="utf-8") as f:
                    data = json.load(f)
                with open(os.path.join(FIXTURES, name + ".expected"), encoding="utf-8", newline="") as f:
                    expected = f.read()
                self.assertEqual(render(data, now=NOW + second, columns=120), expected)


class PreviewTest(unittest.TestCase):
    def test_preview_draws_every_segment_from_made_up_numbers(self):
        line = run(["preview"], columns=100)
        self.assertEqual(len(visible(line)), 88)
        self.assertEqual(line.count("│"), 2)
        self.assertIn(WHITE + "42%" + RESET + " " + PINK + "↻ 7:35 AM", line)
        self.assertIn(WHITE + "18%" + RESET + " " + PINK + "↻ Thu 9:20 AM", line)
        self.assertTrue(line.endswith(BLUE + "87.3k" + RESET + "\n"), repr(line))

    def test_preview_takes_numbers_and_can_leave_a_segment_out(self):
        line = run(["preview", "--five", "80", "--week", "off", "--tokens", "250000"])
        self.assertNotIn("7d", line)
        self.assertTrue(
            line.endswith(bar(5, 1) + " " + WHITE + "80%" + RESET + " " + PINK + "↻ 7:35 AM" + RESET
                          + SEP + PINK + "250.0k" + RESET + "\n"),
            repr(line),
        )

    def test_preview_frames_shows_the_whole_idle_loop(self):
        lines = run(["preview", "--frames"], now=NOW + 4).splitlines()
        self.assertEqual(len(lines), 6)
        self.assertTrue(lines[0].startswith(PINK + "(=^･ω･^=)  ♪" + RESET))
        self.assertTrue(lines[5].startswith(PINK + "(=^-ｪ-^=) z Z" + RESET))


if __name__ == "__main__":
    unittest.main()
