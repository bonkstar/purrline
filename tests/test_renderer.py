"""Renderer seam: status line JSON + environment in, the printed line out.

Runs purrline as a subprocess, the way Claude Code runs it, with a fixed clock.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, "scripts", "purrline")

PINK = "\033[38;5;218m"
BLUE = "\033[38;5;117m"
WHITE = "\033[97m"
RESET = "\033[0m"

# Mon 2026-11-30 05:20:00 UTC; divisible by 6, so the Idle loop is on its first Frame.
NOW = 1796016000
FIVE_RESET = 1796028000  # Mon 8:40 AM UTC
WEEK_RESET = 1796396700  # Fri 3:05 PM UTC
HALF = chr(0xD800)  # Half of a character (a lone surrogate, "\ud800" in JSON): it can't be written out as UTF-8.


def config_file(config):
    """A Config file holding the given JSON, removed when the tests end."""
    f = tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False)
    with f:
        json.dump(config, f)
    unittest.addModuleCleanup(os.remove, f.name)
    return f.name


# An empty home for every run, so no test reads or writes the real ~/.claude.
EMPTY_HOME = tempfile.mkdtemp()
unittest.addModuleCleanup(shutil.rmtree, EMPTY_HOME)


def run_purrline(args, stdin=b"", now=NOW, columns=120, env=None, config=None, program=BIN):
    full_env = {
        "PATH": os.environ.get("PATH", ""), "TZ": "UTC", "PURRLINE_NOW": str(now),
        "HOME": EMPTY_HOME, "CLAUDE_CONFIG_DIR": os.path.join(EMPTY_HOME, ".claude"),
    }
    if columns is not None:
        full_env["COLUMNS"] = str(columns)
    if config is not None:
        full_env["PURRLINE_CONFIG"] = config_file(config)
    full_env.update(env or {})
    full_env = {name: value for name, value in full_env.items() if value is not None}
    return subprocess.run(
        [sys.executable, program] + args,
        input=stdin,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=full_env,
        start_new_session=True,  # no controlling terminal, as under Claude Code
    )


def run(args, **kwargs):
    result = run_purrline(args, **kwargs)
    if result.returncode != 0:
        raise AssertionError(result.stderr.decode("utf-8"))
    return result.stdout.decode("utf-8")


def render(data, **kwargs):
    return run([], stdin=json.dumps(data).encode("utf-8"), **kwargs)


def right_group(line):
    """The right Group of a line whose right Group has no double space in it."""
    return line.rstrip("\n").split("  ")[-1].lstrip(" ")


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


class MascotConfigTest(unittest.TestCase):
    def frames_over(self, seconds, mascot):
        config = {"mascot": dict({"color": "", "extra_color": ""}, **mascot)}
        return [render({}, now=NOW + s, config=config).rstrip(" \n") for s in range(seconds)]

    def test_any_number_of_frames_of_any_text(self):
        mascot = {"interval": 1, "frames": [{"text": "ᓚᘏᗢ"}, {"text": "B"}, {"text": "[o_o]"}]}
        self.assertEqual(self.frames_over(4, mascot), ["ᓚᘏᗢ", "B", "[o_o]", "ᓚᘏᗢ"])

    def test_the_interval_sets_how_long_each_frame_stays(self):
        mascot = {"interval": 2, "frames": [{"text": "A"}, {"text": "B"}]}
        self.assertEqual(self.frames_over(5, mascot), ["A", "A", "B", "B", "A"])

    def test_a_frame_can_stay_for_its_own_time(self):
        mascot = {"interval": 1, "frames": [{"text": "A", "duration": 3}, {"text": "B"}]}
        self.assertEqual(self.frames_over(5, mascot), ["A", "A", "A", "B", "A"])

    def test_times_round_to_whole_seconds_and_last_at_least_one(self):
        mascot = {"interval": 1.5, "frames": [{"text": "A", "duration": 2.5}, {"text": "B", "duration": 0.2},
                                              {"text": "C"}]}
        self.assertEqual(self.frames_over(7, mascot), ["A", "A", "A", "B", "C", "C", "A"])

    def test_the_mascot_colour_covers_the_extra_unless_it_has_its_own(self):
        config = {"mascot": {"color": "green", "frames": [{"text": "A", "extra": " ♪"}]}}
        self.assertTrue(render({}, config=config).startswith(GREEN + "A ♪" + RESET + " "))

    def test_an_extra_takes_its_own_colour(self):
        config = {"mascot": {"color": "green", "extra_color": "red", "frames": [{"text": "A", "extra": " ♪"}]}}
        self.assertTrue(render({}, config=config).startswith(GREEN + "A" + RED + " ♪" + RESET + " "))

    def test_preview_frames_shows_each_frame_once_whatever_its_time(self):
        config = {"mascot": {"interval": 1, "frames": [{"text": "A", "duration": 3}, {"text": "B"}]}}
        lines = run(["preview", "--frames"], now=NOW + 2, config=config).splitlines()
        self.assertEqual([line[:len(PINK) + 1] for line in lines], [PINK + "A", PINK + "B"])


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


class ConfigTest(unittest.TestCase):
    def test_a_partial_config_changes_only_what_it_names(self):
        config = {"usage": {"windows": {"five_hour": {"label": "five"}}}}
        line = render(FULL, config=config)
        five = FIVE.replace("5h", "five")
        self.assertTrue(line.endswith(five + SEP + WEEK + SEP + TOKENS + "\n"), repr(line))

    def write_config(self, folder, config):
        os.makedirs(os.path.join(folder, "purrline"))
        with open(os.path.join(folder, "purrline", "config.json"), "w", encoding="utf-8") as f:
            json.dump(config, f)

    def test_the_config_lives_in_the_claude_config_dir(self):
        with tempfile.TemporaryDirectory() as folder:
            self.write_config(folder, {"usage": {"windows": {"five_hour": {"label": "five"}}}})
            line = render(FULL, env={"CLAUDE_CONFIG_DIR": folder})
        self.assertIn(FIVE.replace("5h", "five"), line)

    def test_without_a_claude_config_dir_the_config_lives_in_home_dot_claude(self):
        with tempfile.TemporaryDirectory() as home:
            self.write_config(os.path.join(home, ".claude"), {"usage": {"windows": {"five_hour": {"label": "five"}}}})
            line = render(FULL, env={"HOME": home, "CLAUDE_CONFIG_DIR": None})
        self.assertIn(FIVE.replace("5h", "five"), line)

    def test_purrline_config_names_another_file(self):
        with tempfile.TemporaryDirectory() as folder:
            self.write_config(folder, {"usage": {"windows": {"five_hour": {"label": "five"}}}})
            line = render(FULL, env={"CLAUDE_CONFIG_DIR": folder}, config={"usage": {"windows": {"five_hour": {"label": "V"}}}})
        self.assertIn(FIVE.replace("5h", "V"), line)

    def test_a_bad_value_draws_its_default_and_nothing_else(self):
        self.assertEqual(render(FULL, config={"usage": {"label_color": "#fff"}, "mascot": {"frames": "x"}}), render(FULL))

    def log_after(self, folder, *configs):
        """The warnings log after drawing the line once per Config, each written to the usual place in turn."""
        os.makedirs(os.path.join(folder, "purrline"), exist_ok=True)
        for second, config in enumerate(configs):
            with open(os.path.join(folder, "purrline", "config.json"), "w", encoding="utf-8") as f:
                json.dump(config, f)
            result = run_purrline([], stdin=json.dumps(FULL).encode("utf-8"), now=NOW + second, env={"CLAUDE_CONFIG_DIR": folder})
            self.assertEqual((result.returncode, result.stderr), (0, b""))
        try:
            with open(os.path.join(folder, "purrline", "warnings.log"), encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            return None

    def test_problems_go_to_the_warnings_log_once_per_config_change(self):
        bad = {"usage": {"label_color": "#fff"}}
        worse = {"usage": {"label_color": "#fff"}, "mascot": {"interval": "fast"}}
        with tempfile.TemporaryDirectory() as folder:
            log = self.log_after(folder, bad, bad, bad, worse, worse, bad)
        self.assertEqual(log.count("usage.label_color"), 3, log)
        self.assertEqual(log.count("mascot.interval"), 1, log)
        self.assertIn("2026-11-30 05:20:00", log)

    def test_a_good_config_writes_no_log(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertIsNone(self.log_after(folder, {"mascot": {"color": "red"}}))

    def test_preview_shows_the_problems_under_the_line_and_logs_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            result = run_purrline(["preview", "--config", config_file({"usage": {"label_color": "#fff"}})],
                                  env={"CLAUDE_CONFIG_DIR": folder})
            self.assertEqual(os.listdir(folder), [])
        self.assertEqual(result.returncode, 0)
        self.assertIn("5h", result.stdout.decode("utf-8"))
        self.assertIn("usage.label_color", result.stderr.decode("utf-8"))

    def test_preview_with_a_config_holding_null_warns_and_leaves_your_own_config_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            self.write_config(folder, {"usage": {"label_color": "red"}})
            result = run_purrline(["preview", "--config", config_file(None)], env={"CLAUDE_CONFIG_DIR": folder})
        self.assertEqual(result.returncode, 0)
        self.assertNotIn("\033[31m5h", result.stdout.decode("utf-8"))
        self.assertIn("null", result.stderr.decode("utf-8"))

    def test_a_list_in_the_config_replaces_the_whole_list(self):
        config = {"mascot": {"frames": [{"text": "cat"}]}}
        for second in range(3):
            with self.subTest(second=second):
                self.assertTrue(render({}, now=NOW + second, config=config).startswith(PINK + "cat" + RESET))


class ColourTest(unittest.TestCase):
    def label(self, color, env=None):
        line = render({"rate_limits": {"five_hour": {"used_percentage": 50}}},
                      config={"usage": {"label_color": color}}, env=env)
        return right_group(line).partition(" ")[0]

    def test_a_standard_name_or_a_256_code(self):
        self.assertEqual(self.label("green"), "\033[32m5h" + RESET)
        self.assertEqual(self.label("bright_cyan"), "\033[96m5h" + RESET)
        self.assertEqual(self.label(33), "\033[38;5;33m5h" + RESET)

    def test_hex_in_truecolour_when_the_terminal_says_so(self):
        for colorterm in ("truecolor", "24bit"):
            with self.subTest(colorterm=colorterm):
                self.assertEqual(self.label("#ff8800", env={"COLORTERM": colorterm}),
                                 "\033[38;2;255;136;0m5h" + RESET)

    def test_hex_becomes_the_nearest_256_colour_otherwise(self):
        # xterm's 208 is #ff8700 and 244 is #808080.
        self.assertEqual(self.label("#ff8800"), "\033[38;5;208m5h" + RESET)
        self.assertEqual(self.label("#808080", env={"COLORTERM": "yes"}), "\033[38;5;244m5h" + RESET)

    def test_bold_dim_and_italic_go_with_any_colour_or_none(self):
        self.assertEqual(self.label("bold bright_white"), "\033[1;97m5h" + RESET)
        self.assertEqual(self.label("italic bold #ff8800"), "\033[1;3;38;5;208m5h" + RESET)
        self.assertEqual(self.label("dim 218"), "\033[2;38;5;218m5h" + RESET)
        self.assertEqual(self.label("italic"), "\033[3m5h" + RESET)

    def test_an_empty_colour_leaves_the_text_plain(self):
        self.assertEqual(self.label(""), "5h")

    def test_a_style_or_colour_does_not_spill_into_the_next_glyph(self):
        bars = {
            ("bold blue", "red"): "\033[1;34m◆\033[0;31m◇\033[31m◇" + RESET,
            ("blue", ""): "\033[34m◆\033[0m◇◇",
        }
        for (filled, empty), drawn in bars.items():
            with self.subTest(filled=filled, empty=empty):
                config = {"usage": {"bar": {"length": 3, "filled_color": filled, "empty_color": empty}}}
                line = render({"rate_limits": {"five_hour": {"used_percentage": 40}}}, config=config)
                self.assertIn(" " + drawn + " ", line)

    def test_separator_colours_take_the_same_values(self):
        config = {"layout": {"right": {"separator": [" ", {"text": "│", "color": "bold #808080"}, " "]}}}
        line = render(FULL, config=config)
        self.assertIn(RESET + " \033[1;38;5;244m│" + RESET + " ", line)


GREEN = "\033[32m"
RED = "\033[31m"
GREEN_TILL_74 = [{"up_to": 74, "color": "green"}, {"color": "red"}]


class UsageMeterConfigTest(unittest.TestCase):
    def test_every_colour_can_follow_the_shown_percentage(self):
        colors = {"label_color": GREEN_TILL_74, "percent_color": GREEN_TILL_74, "reset_color": GREEN_TILL_74,
                  "bar": {"filled_color": GREEN_TILL_74, "empty_color": GREEN_TILL_74}}
        # 74.5 shows as 74 (printf rounding), 74.6 as 75.
        for used, c, shown, filled in ((74.5, GREEN, "74", 4), (74.6, RED, "75", 5)):
            with self.subTest(used=used):
                data = {"rate_limits": {"five_hour": {"used_percentage": used, "resets_at": FIVE_RESET}}}
                line = render(data, config={"usage": colors})
                meter = (c + "5h" + RESET + " " + (c + "◆") * filled + (c + "◇") * (6 - filled) + RESET
                         + " " + c + shown + "%" + RESET + " " + c + "↻ 8:40 AM" + RESET)
                self.assertTrue(line.endswith(meter + "\n"), repr(line))

    def test_parts_show_in_the_order_given_and_the_others_hide(self):
        config = {"usage": {"parts": ["percentage", "bar"]}}
        line = render({"rate_limits": FULL["rate_limits"]}, config=config)
        self.assertTrue(line.endswith(WHITE + "37%" + RESET + " " + bar(2, 4) + SEP
                                      + WHITE + "62%" + RESET + " " + bar(4, 2) + "\n"), repr(line))

    def test_label_reset_time_format_icon_and_spacing(self):
        config = {"usage": {"between_parts": "  ", "percent_suffix": " pct", "reset_icon": "⟳",
                            "windows": {"seven_day": {"label": "week", "reset_format": "%A %H:%M"}}}}
        line = render({"rate_limits": {"seven_day": FULL["rate_limits"]["seven_day"]}}, config=config)
        self.assertTrue(line.endswith(WHITE + "week" + RESET + "  " + bar(4, 2) + "  " + WHITE + "62 pct" + RESET
                                      + "  " + PINK + "⟳Friday 15:05" + RESET + "\n"), repr(line))


class BarConfigTest(unittest.TestCase):
    def bar_at(self, pct, bar_config):
        config = {"usage": {"parts": ["bar"], "bar": dict({"filled_color": "", "empty_color": ""}, **bar_config)}}
        return right_group(render({"rate_limits": {"five_hour": {"used_percentage": pct}}}, config=config))

    def test_length_and_glyphs(self):
        glyphs = {"length": 10, "filled": "█", "empty": "░"}
        self.assertEqual(self.bar_at(37, glyphs), "████░░░░░░")
        self.assertEqual(self.bar_at(50, {"length": 4, "filled": "==", "empty": "-."}), "====-.-.")

    def test_partial_glyphs_fill_the_last_cell_by_eighths(self):
        eighths = {"filled": "█", "empty": "_", "partial": ["▏", "▎", "▍", "▌", "▋", "▊", "▉"]}
        # 6 cells of 8 levels: 37% of 48 levels is 17.76, so 18 levels: 2 full cells and 2/8 of the third.
        cases = {37: "██▎___", 1: "______", 2: "▏_____", 98: "█████▉", 99: "██████", 130: "██████"}
        for pct, drawn in cases.items():
            with self.subTest(pct=pct):
                self.assertEqual(self.bar_at(pct, eighths), drawn)

    def test_a_last_partial_glyph_equal_to_the_filled_one_is_skipped(self):
        eighths = {"filled": "█", "empty": "_", "partial": ["▏", "▎", "▍", "▌", "▋", "▊", "▉", "█"]}
        cases = {37: "██▎___", 98: "█████▉", 99: "██████"}
        for pct, drawn in cases.items():
            with self.subTest(pct=pct):
                self.assertEqual(self.bar_at(pct, eighths), drawn)

    def test_text_before_and_after_the_bar(self):
        ends = {"length": 8, "filled": "#", "empty": "-", "start": "[", "end": {"text": "]", "color": "green"}}
        self.assertEqual(self.bar_at(50, ends), "[####----" + GREEN + "]" + RESET)

    def test_a_partial_glyph_takes_the_filled_colour(self):
        bar_config = {"length": 2, "filled": "█", "empty": "_", "partial": ["▌"],
                      "filled_color": "green", "empty_color": "red"}
        self.assertEqual(self.bar_at(75, bar_config), GREEN + "█" + GREEN + "▌" + RESET)
        self.assertEqual(self.bar_at(25, bar_config), GREEN + "▌" + RED + "_" + RESET)


class ContextCounterConfigTest(unittest.TestCase):
    def counter(self, tokens, context):
        return right_group(render({"context_window": {"total_input_tokens": tokens}}, config={"context": context}))

    def test_one_colour_or_a_threshold_list(self):
        self.assertEqual(self.counter(250000, {"color": "bold green"}), "\033[1;32m250.0k" + RESET)
        thresholds = [{"up_to": 1000, "color": "green"}, {"color": "red"}]
        self.assertEqual(self.counter(1000, {"color": thresholds}), GREEN + "1.0k" + RESET)
        self.assertEqual(self.counter(1001, {"color": thresholds}), RED + "1.0k" + RESET)

    def test_number_format(self):
        cases = [
            ({"from": 10000, "decimals": 0, "suffix": " K"}, {9999: "9999", 106589: "107 K"}),
            ({"point": ","}, {106589: "106,6k"}),
            ({"from": 1000000, "divide_by": 1000000, "decimals": 2, "suffix": "M"}, {1234567: "1.23M", 1235000: "1.24M"}),
            ({"divide_by": 1024, "decimals": 1, "suffix": "Ki"}, {1536: "1.5Ki", 2047: "2.0Ki"}),
        ]
        for number, shown in cases:
            for tokens, text in shown.items():
                with self.subTest(number=number, tokens=tokens):
                    self.assertEqual(self.counter(tokens, {"number": number, "color": ""}), text)


def with_cost(usd, data=None):
    """Status line data with this Session cost (dollars at API prices) added."""
    return dict(data or {}, cost={"total_cost_usd": usd})


COST_ALWAYS = {"cost": {"show": "always"}}


class SessionCostTest(unittest.TestCase):
    """What the session would cost at API prices, in dollars, as Claude Code estimates it."""

    def shown(self, usd, config=COST_ALWAYS, data=None):
        return right_group(visible(render(with_cost(usd, data), config=config)))

    def test_shows_the_dollars_with_two_decimals(self):
        for usd, shown in {1.2345: "$1.23", 0: "$0.00", 0.996: "$1.00", 12: "$12.00", "1.5": "$1.50"}.items():
            with self.subTest(usd=usd):
                self.assertEqual(self.shown(usd), shown)
        self.assertEqual(self.shown(-0.0), "$0.00")  # Not a key above: -0.0 == 0.

    def test_its_look_comes_from_the_theme(self):
        config = {"cost": {"show": "always", "prefix": "US$ ", "decimals": 3, "point": ","}}
        self.assertEqual(self.shown(1.5, config), "US$ 1,500")
        config["cost"]["decimals"] = 0
        self.assertEqual(self.shown(1.4, config), "US$ 1")

    def test_colour_follows_the_shown_amount_white_above_5_dollars_and_pink_above_20(self):
        cases = {5: BLUE + "$5.00", 5.004: BLUE + "$5.00", 5.01: WHITE + "$5.01", 20: WHITE + "$20.00",
                 20.01: PINK + "$20.01"}
        for usd, shown in cases.items():
            with self.subTest(usd=usd):
                self.assertTrue(render(with_cost(usd), config=COST_ALWAYS).endswith("  " + shown + RESET + "\n"))

    def test_one_colour_or_a_threshold_list(self):
        for color, ink in (("green", GREEN), ([{"up_to": 1, "color": "red"}, {"color": "green"}], GREEN)):
            with self.subTest(color=color):
                config = {"cost": {"show": "always", "color": color}}
                self.assertTrue(render(with_cost(1.01), config=config).endswith("  " + ink + "$1.01" + RESET + "\n"))

    def test_by_default_it_shows_only_without_usage_meter_data_as_for_api_users(self):
        api = {"context_window": {"total_input_tokens": 106589}}
        line = render(with_cost(1.2345, api))
        self.assertTrue(line.endswith("  " + BLUE + "$1.23" + RESET + SEP + TOKENS + "\n"), repr(line))
        no_numbers = dict(api, rate_limits={"five_hour": {"used_percentage": None}})
        self.assertIn("$1.23", visible(render(with_cost(1.2345, no_numbers))))

    def test_by_default_a_subscriber_s_line_stays_as_it_is(self):
        one_meter = {"rate_limits": {"seven_day": FULL["rate_limits"]["seven_day"]}}
        for data in (FULL, one_meter):
            with self.subTest(data=data):
                self.assertEqual(render(with_cost(1.2345, data)), render(data))

    def test_by_default_nothing_shows_below_one_cent(self):
        # A subscriber has no rate_limits before the first reply either, nor after /clear (which resets the cost).
        for usd in (0, 0.004):
            with self.subTest(usd=usd):
                self.assertNotIn("$", visible(render(with_cost(usd))))

    def test_never_hides_it(self):
        self.assertNotIn("$", visible(render(with_cost(1.2345), config={"cost": {"show": "never"}})))

    def test_no_amount_or_one_below_zero_is_left_out(self):
        for usd in (None, "lots", [1], True, float("nan"), -1):
            with self.subTest(usd=usd):
                self.assertNotIn("$", visible(render(with_cost(usd), config=COST_ALWAYS)))
        for data in ({}, {"cost": None}, {"cost": "lots"}):
            with self.subTest(data=data):
                self.assertNotIn("$", visible(render(data, config=COST_ALWAYS)))


def with_model(name, data=None):
    """Status line data with this model display name added."""
    return dict(data or {}, model={"id": "claude-opus-5-5", "display_name": name})


MODEL_ON = {"model": {"show": "always"}}
CAT = PINK + "(=^･ω･^=)  ♪" + RESET


class ModelNameTest(unittest.TestCase):
    """The model Claude Code is using, by its display name: off unless the Config turns it on."""

    def test_off_by_default(self):
        self.assertEqual(render(with_model("Opus", FULL)), render(FULL))

    def test_always_shows_the_name_after_the_mascot_in_white(self):
        line = render(with_model("Opus", FULL), config=MODEL_ON)
        self.assertTrue(line.startswith(CAT + SEP + WHITE + "Opus" + RESET + "  "), repr(line))
        self.assertTrue(line.endswith(TOKENS + "\n"), repr(line))

    def test_its_colour_comes_from_the_theme(self):
        line = render(with_model("Opus"), config={"model": {"show": "always", "name_color": "green"}})
        self.assertTrue(line.startswith(CAT + SEP + GREEN + "Opus" + RESET + "  "), repr(line))

    def test_never_hides_it(self):
        self.assertEqual(render(with_model("Opus"), config={"model": {"show": "never"}}), render({}))

    def test_no_name_is_left_out(self):
        for model in (None, "Opus", [], {}, {"display_name": ""}, {"display_name": "  "}, {"display_name": None},
                      {"display_name": 4}, {"display_name": "Op\033[31mus"}, {"display_name": "Opus\n"},
                      {"display_name": "Op" + HALF + "us"},
                      {"display_name": "Opus\u202e"}):  # turns the text after it around
            with self.subTest(model=model):
                self.assertEqual(render({"model": model}, config=MODEL_ON), render({}, config=MODEL_ON))


BOTH_ON = {"model": {"show": "always"}, "branch": {"show": "always"}}


def with_effort(level, data=None):
    """Status line data with this effort level added."""
    return dict(data or {}, effort={"level": level})


OPUS_HIGH = with_effort("high", with_model("Opus"))


class EffortLevelTest(unittest.TestCase):
    """The effort level, beside the Model name when Claude Code sends one: a Part that can be hidden on its own."""

    def test_shows_beside_the_name_in_pink(self):
        line = render(with_effort("xhigh", with_model("Opus", FULL)), config=MODEL_ON)
        self.assertTrue(line.startswith(CAT + SEP + WHITE + "Opus" + RESET + " " + PINK + "xhigh" + RESET + "  "), repr(line))

    def test_its_look_comes_from_the_theme(self):
        config = {"model": {"show": "always", "between_parts": " · ", "effort_color": "green"}}
        line = render(OPUS_HIGH, config=config)
        self.assertTrue(line.startswith(CAT + SEP + WHITE + "Opus" + RESET + " · " + GREEN + "high" + RESET + "  "), repr(line))

    def test_parts_show_in_the_order_given_and_the_others_hide(self):
        for parts, shown in ((["effort", "name"], "high Opus"), (["name"], "Opus"), (["effort"], "high")):
            with self.subTest(parts=parts):
                line = visible(render(OPUS_HIGH, config={"model": {"show": "always", "parts": parts}}))
                self.assertTrue(line.startswith(MASCOT + " │ " + shown + "  "), repr(line))

    def test_without_a_level_the_name_stays(self):
        for effort in (None, "high", {}, {"level": None}, {"level": ""}, {"level": 3}, {"level": "hi\033[0m"},
                       {"level": "hi\udc80gh"}, {"level": "\u2067high"}):
            with self.subTest(effort=effort):
                data = dict(with_model("Opus"), effort=effort)
                self.assertEqual(render(data, config=MODEL_ON), render(with_model("Opus"), config=MODEL_ON))

    def test_without_a_name_the_level_does_not_show_alone(self):
        self.assertEqual(render(with_effort("high"), config=MODEL_ON), render({}, config=MODEL_ON))

    def test_the_drop_order_can_take_it_away_and_leave_the_name(self):
        config = {"model": {"show": "always"}, "layout": {"drop_order": ["effort"]}}
        self.assertTrue(visible(render(OPUS_HIGH, columns=38, config=config)).startswith(MASCOT + " │ Opus high  "))
        self.assertTrue(visible(render(OPUS_HIGH, columns=37, config=config)).startswith(MASCOT + " │ Opus  "))


BRANCH_ON = {"branch": {"show": "always"}}
COMMIT = "0123456789abcdef0123456789abcdef01234567"


def folder_with(files):
    """A new folder holding these files (path inside it: text, or bytes), removed when the tests end."""
    top = tempfile.mkdtemp()
    unittest.addModuleCleanup(shutil.rmtree, top)
    for path, content in files.items():
        os.makedirs(os.path.dirname(os.path.join(top, path)), exist_ok=True)
        with open(os.path.join(top, path), "wb") as f:
            f.write(content.encode("utf-8") if isinstance(content, str) else content)
    return top


def in_folder(folder, data=None):
    """Status line data saying Claude Code is in this folder."""
    return dict(data or {}, workspace={"current_dir": folder, "project_dir": folder}, cwd=folder)


def on_branch(head="ref: refs/heads/main\n", data=None):
    """Status line data in a folder deep inside a repo whose HEAD holds this text."""
    top = folder_with({".git/HEAD": head, "src/app/README": ""})
    return in_folder(os.path.join(top, "src", "app"), data)


class GitBranchTest(unittest.TestCase):
    """The git branch of the folder Claude Code is in, found the way git finds it: off unless the Config turns it on."""

    def test_off_by_default(self):
        self.assertEqual(render(on_branch(data=FULL)), render(FULL))

    def test_always_shows_the_branch_after_the_mascot_in_light_blue(self):
        line = render(on_branch(data=FULL), config=BRANCH_ON)
        self.assertTrue(line.startswith(CAT + SEP + BLUE + "⎇ main" + RESET + "  "), repr(line))

    def test_after_the_model_name(self):
        data = on_branch("ref: refs/heads/feature/cats\n", OPUS_HIGH)
        line = visible(render(data, config={"model": {"show": "always"}, "branch": {"show": "always"}}))
        self.assertTrue(line.startswith(MASCOT + " │ Opus high │ ⎇ feature/cats  "), repr(line))

    def test_its_look_comes_from_the_theme(self):
        line = render(on_branch(), config={"branch": {"show": "always", "icon": "git:", "color": "green"}})
        self.assertTrue(line.startswith(CAT + SEP + GREEN + "git:main" + RESET + "  "), repr(line))

    def test_without_a_current_dir_it_looks_in_cwd(self):
        data = on_branch()
        self.assertEqual(render({"cwd": data["cwd"]}, config=BRANCH_ON), render(data, config=BRANCH_ON))
        data["workspace"]["current_dir"] = None
        self.assertEqual(render(data, config=BRANCH_ON), render(on_branch(), config=BRANCH_ON))

    def test_a_git_file_points_to_a_worktree_s_or_a_submodule_s_git_folder(self):
        for gitdir in ("../.git/modules/sub", "{top}/.git/modules/sub"):
            with self.subTest(gitdir=gitdir):
                top = folder_with({".git/modules/sub/HEAD": "ref: refs/heads/side\n"})
                os.makedirs(os.path.join(top, "sub", "deep"))
                with open(os.path.join(top, "sub", ".git"), "w") as f:
                    f.write("gitdir: " + gitdir.format(top=top) + "\n")
                line = visible(render(in_folder(os.path.join(top, "sub", "deep")), config=BRANCH_ON))
                self.assertTrue(line.startswith(MASCOT + " │ ⎇ side  "), repr(line))

    def test_a_detached_head_shows_the_start_of_the_commit_id(self):
        for length, shown in ((None, " │ ⎇ 0123456  "), (12, " │ ⎇ 0123456789ab  "), (0, "  ")):
            with self.subTest(length=length):
                config = {"branch": {"show": "always"}}
                if length is not None:
                    config["branch"]["commit_length"] = length
                line = visible(render(on_branch(COMMIT + "\n"), config=config))
                self.assertTrue(line.startswith(MASCOT + shown), repr(line))

    def test_nothing_to_show_leaves_it_out_and_never_breaks_the_line(self):
        heads = ("", "\n", "garbage\n", "ref: refs/heads/\n", "ref: refs/tags/v1\n", COMMIT[:39] + "\n",
                 "ref: refs/heads/.invalid\n",  # a reftable repository: the branch is kept elsewhere
                 "ref: refs/heads/a\033[31mb\n", b"ref: refs/heads/\xff\n", "ref: refs/heads/a\u202eb\n")
        for head in heads:
            with self.subTest(head=head):
                self.assertEqual(render(on_branch(head), config=BRANCH_ON), render({}, config=BRANCH_ON))

    def test_no_repo_or_an_unreadable_one_leaves_it_out(self):
        no_head = folder_with({".git/config": ""})
        head_is_a_folder = folder_with({".git/HEAD/x": ""})
        nowhere = folder_with({".git": "gitdir: missing\n"})
        not_a_link = folder_with({".git": "nothing here\n"})
        for folder in (folder_with({"a": ""}), no_head, head_is_a_folder, nowhere, not_a_link, "/no/such/folder",
                       "relative/nowhere", "", "bad\0name", 5, None, ["/"]):
            with self.subTest(folder=folder):
                self.assertEqual(render(in_folder(folder), config=BRANCH_ON), render({}, config=BRANCH_ON))

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_matches_what_git_itself_says_in_a_repo_and_a_worktree(self):
        top = folder_with({})
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t",
                   GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")

        def git(*args):
            subprocess.run(["git", "-C", top] + list(args), env=env, check=True, capture_output=True)

        git("init", "-q", "-b", "trunk", "repo")
        top_repo = os.path.join(top, "repo")
        git("-C", top_repo, "commit", "-q", "--allow-empty", "-m", "first")
        git("-C", top_repo, "worktree", "add", "-q", "-b", "feature", os.path.join(top, "wt"))
        for folder, shown in (("repo", "trunk"), ("wt", "feature")):
            with self.subTest(folder=folder):
                line = visible(render(in_folder(os.path.join(top, folder)), config=BRANCH_ON))
                self.assertTrue(line.startswith(MASCOT + " │ ⎇ " + shown + "  "), repr(line))


class LayoutConfigTest(unittest.TestCase):
    def test_each_group_has_its_segments_in_order_and_its_own_separator(self):
        config = {"layout": {"left": {"segments": ["mascot", "context"], "separator": " · "},
                             "right": {"segments": ["seven_day", "five_hour"], "separator": " | "}}}
        line = render(FULL, config=config)
        self.assertTrue(line.startswith(PINK + "(=^･ω･^=)  ♪" + RESET + " · " + TOKENS + "  "), repr(line))
        self.assertTrue(line.endswith(WEEK + " | " + FIVE + "\n"), repr(line))

    def test_custom_text_segments(self):
        config = {"layout": {"left": {"segments": [{"text": "✦"}, "mascot"]},
                             "right": {"segments": ["context", {"text": "my repo", "color": "green"}]}}}
        line = render({}, config=config)
        self.assertTrue(line.startswith("✦" + SEP + PINK + "(=^･ω･^=)  ♪" + RESET + "  "), repr(line))
        self.assertTrue(line.endswith("  " + GREEN + "my repo" + RESET + "\n"), repr(line))
        self.assertEqual(len(visible(line)), 108)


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
        line = visible(render(FULL, columns=40, config={"layout": {"drop_order": []}}))
        self.assertIn("♪  5h", line)

    def test_without_columns_or_a_terminal_assumes_80(self):
        line = render({"context_window": {"total_input_tokens": 5}}, columns=None)
        self.assertEqual(len(visible(line)), 68)


MASCOT = "(=^･ω･^=)  ♪"


class DropOrderTest(unittest.TestCase):
    """Too narrow a terminal: Parts and Segments go, in the Drop order, until the line fits."""

    def test_the_default_drops_reset_times_bars_mascot_context_labels_then_percentages(self):
        lines = {
            88: MASCOT + "  " + "5h ◆◆◇◇◇◇ 37% ↻ 8:40 AM │ 7d ◆◆◆◆◇◇ 62% ↻ Fri 3:05 PM │ 106.6k",
            87: MASCOT + " " * 25 + "5h ◆◆◇◇◇◇ 37% │ 7d ◆◆◆◆◇◇ 62% │ 106.6k",
            63: MASCOT + " " * 15 + "5h 37% │ 7d 62% │ 106.6k",
            49: " " * 13 + "5h 37% │ 7d 62% │ 106.6k",
            37: " " * 10 + "5h 37% │ 7d 62%",
            28: " " * 7 + "37% │ 62%",
            22: " " * 10,
        }
        for columns, line in lines.items():
            with self.subTest(columns=columns):
                self.assertEqual(visible(render(FULL, columns=columns)), line)

    def test_an_api_user_s_line_drops_the_mascot_the_context_counter_then_the_cost(self):
        api = with_cost(1.2345, {"context_window": FULL["context_window"]})
        lines = {
            40: MASCOT + "  " + "$1.23 │ 106.6k",
            39: " " * 13 + "$1.23 │ 106.6k",
            27: " " * 10 + "$1.23",
            18: " " * 6,
        }
        for columns, line in lines.items():
            with self.subTest(columns=columns):
                self.assertEqual(visible(render(api, columns=columns)), line)

    def test_with_the_model_name_and_git_branch_on_they_go_after_the_bars_effort_first_before_the_mascot(self):
        data = on_branch(data=with_effort("high", with_model("Opus", FULL)))
        left = MASCOT + " │ Opus high │ ⎇ main"
        lines = {
            109: left + "  " + "5h ◆◆◇◇◇◇ 37% ↻ 8:40 AM │ 7d ◆◆◆◆◇◇ 62% ↻ Fri 3:05 PM │ 106.6k",
            108: left + " " * 25 + "5h ◆◆◇◇◇◇ 37% │ 7d ◆◆◆◆◇◇ 62% │ 106.6k",
            84: left + " " * 15 + "5h 37% │ 7d 62% │ 106.6k",
            70: MASCOT + " │ Opus │ ⎇ main" + " " * 6 + "5h 37% │ 7d 62% │ 106.6k",
            65: MASCOT + " │ Opus" + " " * 10 + "5h 37% │ 7d 62% │ 106.6k",
            56: MASCOT + " " * 8 + "5h 37% │ 7d 62% │ 106.6k",
        }
        for columns, line in lines.items():
            with self.subTest(columns=columns):
                self.assertEqual(visible(render(data, columns=columns, config=BOTH_ON)), line)

    def test_the_drop_order_is_configurable_and_what_it_leaves_out_stays(self):
        config = {"layout": {"drop_order": ["seven_day"]}}
        lines = {
            60: MASCOT + " " * 4 + "5h ◆◆◇◇◇◇ 37% ↻ 8:40 AM │ 106.6k",
            40: MASCOT + "  " + "5h ◆◆◇◇◇◇ 37% ↻ 8:40 AM │ 106.6k",
        }
        for columns, line in lines.items():
            with self.subTest(columns=columns):
                self.assertEqual(visible(render(FULL, columns=columns, config=config)), line)

    def test_custom_text_drops_as_text(self):
        config = {"layout": {"left": {"segments": ["mascot", {"text": "hi"}]}, "drop_order": ["text"]}}
        self.assertEqual(visible(render({}, columns=30, config=config)), MASCOT + " " * 6)
        self.assertEqual(visible(render({}, columns=40, config=config)), MASCOT + " │ hi" + " " * 11)


class ColorSwitchTest(unittest.TestCase):
    """color: auto leaves colour out when NO_COLOR is set or the terminal is dumb; always and never decide alone."""

    def drawn(self, env, config=None):
        return render(FULL, env=env, config=config)

    def test_auto_draws_no_colour_codes_with_no_color_or_a_dumb_terminal(self):
        for env in ({"NO_COLOR": "1"}, {"NO_COLOR": "yes"}, {"TERM": "dumb"}):
            with self.subTest(env=env):
                line = self.drawn(env)
                self.assertNotIn("\033", line)
                self.assertTrue(line.startswith(MASCOT + "  "), repr(line))

    def test_auto_draws_colour_otherwise(self):
        for env in ({}, {"NO_COLOR": ""}, {"TERM": "xterm-256color"}):
            with self.subTest(env=env):
                self.assertTrue(self.drawn(env).startswith(PINK + MASCOT + RESET), env)

    def test_always_and_never_ignore_the_environment(self):
        self.assertTrue(self.drawn({"NO_COLOR": "1", "TERM": "dumb"}, {"color": "always"}).startswith(PINK + MASCOT))
        self.assertNotIn("\033", self.drawn({}, {"color": "never"}))


class UnicodeSwitchTest(unittest.TestCase):
    """unicode: auto draws the ASCII overlay when the locale isn't UTF-8; always and never decide alone."""

    UNICODE = MASCOT + "  " + "5h ◆◆◇◇◇◇ 37% ↻ 8:40 AM │ 7d ◆◆◆◆◇◇ 62% ↻ Fri 3:05 PM │ 106.6k"
    ASCII = "(=^.w.^=)  ~" + "  " + "5h ##---- 37% @ 8:40 AM | 7d ####-- 62% @ Fri 3:05 PM | 106.6k"

    def drawn(self, env, config=None):
        return visible(render(FULL, columns=88, env=env, config=config))

    def test_auto_draws_ascii_when_the_locale_is_not_utf8(self):
        for env in ({"LC_ALL": "C"}, {"LC_ALL": "POSIX"}, {"LC_ALL": "en_US.ISO-8859-1"}, {"LC_ALL": "C", "LANG": "en_US.UTF-8"}):
            with self.subTest(env=env):
                self.assertEqual(self.drawn(env), self.ASCII)

    def test_auto_keeps_unicode_with_a_utf8_locale_or_none(self):
        for env in ({}, {"LC_ALL": "en_US.UTF-8"}, {"LC_ALL": "C.utf8", "LANG": "C"}, {"LC_CTYPE": "de_DE.UTF-8"}):
            with self.subTest(env=env):
                self.assertEqual(self.drawn(env), self.UNICODE)

    def test_always_and_never_ignore_the_locale(self):
        self.assertEqual(self.drawn({"LC_ALL": "C"}, {"unicode": "always"}), self.UNICODE)
        self.assertEqual(self.drawn({"LC_ALL": "en_US.UTF-8"}, {"unicode": "never"}), self.ASCII)
        shown = run(["preview", "--config", config_file({"unicode": "never"}), "--reaction", "grumpy"])
        self.assertTrue(visible(shown).startswith("(=^>_<^=)"), shown)
        self.assertTrue(shown.isascii(), shown)


class NeverCrashTest(unittest.TestCase):
    """Whatever breaks, a line and exit 0: the Minimal line (only the usage percentages, else the Session cost, in
    Plain mode), or an empty line when even the theme files can't be read. Why goes to the warnings log, once."""

    def drawn(self, stdin, program=BIN, env=None, config=None):
        """The line from the first of two runs a second apart, and the warnings log after both."""
        with tempfile.TemporaryDirectory() as folder:
            results = [
                run_purrline([], stdin=stdin, now=NOW + second, env=dict(env or {}, CLAUDE_CONFIG_DIR=folder),
                             config=config, program=program)
                for second in range(2)
            ]
            try:
                with open(os.path.join(folder, "purrline", "warnings.log"), encoding="utf-8") as f:
                    log = f.read()
            except FileNotFoundError:
                log = ""
        for result in results:
            self.assertEqual((result.returncode, result.stderr), (0, b""))
        return results[0].stdout.decode("utf-8"), log

    def test_a_custom_text_segment_with_half_a_character_is_left_out(self):
        config = {"layout": {"left": {"segments": ["mascot", {"text": "a" + HALF + "b"}]}}}
        line, _ = self.drawn(json.dumps(FULL).encode("utf-8"), config=config)
        self.assertEqual(line, render(FULL))

    def test_a_warning_quoting_half_a_character_still_reaches_the_log(self):
        cases = [
            ({"layout": {"left": {"segments": ["mascot", {"text": HALF}]}}}, "layout.left.segments[1]"),
            ({"color": HALF}, r'color: "\ud800" is not one of'),
            ({"mascot": {HALF: 1}}, "not a setting purrline knows"),
        ]
        for config, warning in cases:
            with self.subTest(warning=warning):
                line, log = self.drawn(json.dumps(FULL).encode("utf-8"), config=config)
                self.assertEqual(line, render(FULL))
                self.assertIn(warning, log)

    def test_a_failure_draws_the_minimal_line_with_the_percentages_it_can_read(self):
        # A context_window that isn't a JSON object breaks the line; a percentage that isn't a number is left out.
        cases = [
            ({"five_hour": {"used_percentage": "abc"}}, " " * 105 + "62%"),
            ({"seven_day": {"used_percentage": [1]}}, " " * 105 + "37%"),
            ({}, " " * 99 + "37% | 62%"),
        ]
        for change, line in cases:
            with self.subTest(change=change):
                data = json.loads(json.dumps(FULL))
                data["context_window"] = "lots"
                data["rate_limits"].update(change)
                self.assertEqual(self.drawn(json.dumps(data).encode("utf-8"))[0], line + "\n")

    def test_without_percentages_the_minimal_line_shows_the_session_cost(self):
        broken = {"context_window": "lots"}
        cases = [
            (with_cost(1.2345, broken), " " * 103 + "$1.23"),
            (with_cost(1.2345, dict(FULL, **broken)), " " * 99 + "37% | 62%"),
            (with_cost("lots", broken), " " * 108),
            (dict(broken, cost="lots"), " " * 108),
            # Numbers sent as text read as on the normal line.
            (with_cost("1.5", broken), " " * 103 + "$1.50"),
            (with_cost(2, dict(broken, rate_limits={"five_hour": {"used_percentage": "42"}})), " " * 105 + "42%"),
        ]
        for data, line in cases:
            with self.subTest(data=data):
                self.assertEqual(self.drawn(json.dumps(data).encode("utf-8"))[0], line + "\n")

    def test_numbers_that_are_not_numbers_leave_their_segment_out(self):
        cases = [
            ({"five_hour": {"used_percentage": "abc"}}, "five_hour"),
            ({"seven_day": {"used_percentage": float("nan")}}, "seven_day"),
            ({"context": "lots"}, "context"),
        ]
        for change, gone in cases:
            with self.subTest(change=change):
                data = json.loads(json.dumps(FULL))
                for key, value in change.items():
                    if key == "context":
                        data["context_window"]["total_input_tokens"] = value
                    else:
                        data["rate_limits"][key] = value
                line, log = self.drawn(json.dumps(data).encode("utf-8"))
                self.assertTrue(line.startswith(PINK + MASCOT), line)  # Not the Minimal line.
                self.assertEqual(log, "")

    def test_the_log_gets_the_failure_and_the_config_s_problems_in_one_entry_once(self):
        data = json.loads(json.dumps(FULL))
        data["context_window"] = "lots"
        _, log = self.drawn(json.dumps(data).encode("utf-8"), config={"usage": {"label_color": "#fff"}})
        self.assertEqual((log.count("Traceback"), log.count("usage.label_color")), (1, 1), log)
        # Every line after the entry's time is indented, so the log's size cap keeps entries whole.
        lines = log.splitlines()
        self.assertTrue(all(line.startswith("  ") for line in lines[1:]), log)

    def test_data_that_is_not_a_json_object_draws_an_empty_line(self):
        for stdin in (b"not json", b"\xff\xfe", b"null", b"[1, 2]", b'{"rate_limits": "none"}'):
            with self.subTest(stdin=stdin):
                line, log = self.drawn(stdin)
                self.assertEqual(line.strip(" "), "\n")
                self.assertIn("Traceback", log)

    def test_without_its_theme_files_it_draws_an_empty_line(self):
        with tempfile.TemporaryDirectory() as copy:
            for part in ("scripts", "purrline"):
                shutil.copytree(os.path.join(ROOT, part), os.path.join(copy, part), ignore=shutil.ignore_patterns("__pycache__"))
            line, log = self.drawn(json.dumps(FULL).encode("utf-8"), program=os.path.join(copy, "scripts", "purrline"))
        self.assertEqual(line, "\n")
        self.assertIn("kitty.json", log)

    def test_a_config_nested_too_deep_to_read_gives_the_default_theme(self):
        with tempfile.TemporaryDirectory() as folder:
            deep = os.path.join(folder, "deep.json")
            with open(deep, "w", encoding="utf-8") as f:
                f.write("[" * 100000 + "]" * 100000)
            line, log = self.drawn(json.dumps(FULL).encode("utf-8"), env={"PURRLINE_CONFIG": deep})
        self.assertTrue(line.startswith(PINK + MASCOT), line)
        self.assertIn("can't be read", log)

    def test_a_clock_it_cant_read_still_draws_the_minimal_line(self):
        # PURRLINE_NOW is only for tests and preview, but even a bad one mustn't stop the line.
        line, log = self.drawn(json.dumps(FULL).encode("utf-8"), env={"PURRLINE_NOW": "soon"})
        self.assertEqual(line, " " * 99 + "37% | 62%\n")
        self.assertIn("Traceback", log)


class SpeedTest(unittest.TestCase):
    """The line reruns every second: a render, start to finish, takes well under 50 ms."""

    def test_a_render_takes_under_50_ms(self):
        stdin = json.dumps(FULL).encode("utf-8")
        times = []
        for _ in range(5):  # The best of five, so a busy moment on the machine doesn't count.
            start = time.perf_counter()
            run_purrline([], stdin=stdin)
            times.append(time.perf_counter() - start)
        self.assertLess(min(times), 0.05, times)


class DisplayWidthTest(unittest.TestCase):
    """Padding counts the columns the terminal draws: wide characters and emoji two, marks on a character none."""

    def line_with(self, text):
        layout = {"left": {"segments": [{"text": text}]}, "right": {"segments": [{"text": "|"}]}, "margin": 0, "min_gap": 1}
        return render({}, columns=10, config={"layout": layout}).rstrip("\n")

    def test_each_text_takes_the_columns_a_terminal_gives_it(self):
        columns = {
            "abc": 3,
            "日本": 4,  # East Asian wide
            "Ａ": 2,  # fullwidth
            "ｱ": 1,  # halfwidth
            "e\u0301": 1,  # e + combining accent
            "a\u200bb": 2,  # zero-width space
            "😀": 2,
            "\u2764\ufe0f": 2,  # a symbol drawn as an emoji
            "😀\ufe0f": 2,
            "👍🏽": 2,  # skin tone
            "👨\u200d👩\u200d👧": 2,  # joined into one emoji
            "1\ufe0f\u20e3": 2,  # keycap
        }
        for text, width in columns.items():
            with self.subTest(text=text):
                self.assertEqual(self.line_with(text), text + " " * (9 - width) + "|")


class OriginalLineTest(unittest.TestCase):
    """Same output as the original bash status line, byte for byte (see fixtures/README.md).

    The original had no Reactions, so they are turned off here (high and context-only would make the cat react).
    """

    NO_REACTIONS = {"mascot": {"reactions": {name: False for name in ("grumpy", "sleepy", "sweaty", "nervous")}}}

    CLOCK = {"full": 0, "high": 1, "low": 2, "no-reset-times": 3, "week-and-context": 4,
             "context-only": 5, "empty": 6}

    def test_matches_the_original(self):
        for name, second in self.CLOCK.items():
            with self.subTest(fixture=name):
                with open(os.path.join(FIXTURES, name + ".json"), encoding="utf-8") as f:
                    data = json.load(f)
                with open(os.path.join(FIXTURES, name + ".expected"), encoding="utf-8", newline="") as f:
                    expected = f.read()
                self.assertEqual(render(data, now=NOW + second, columns=120, config=self.NO_REACTIONS), expected)


class PresetTest(unittest.TestCase):
    """One preset field switches the whole look; with Unicode off, minimal's ASCII overlay swaps · for |."""

    def drawn(self, preset, env=None, config=None):
        return render(FULL, columns=120, env=env, config=dict(config or {}, preset=preset))

    def test_minimal_shows_labels_percentages_and_tokens_in_no_colour(self):
        # The right edge where the kitty Preset's is: 12 columns from the terminal's edge.
        self.assertEqual(self.drawn("minimal", config={"color": "always"}), " " * 84 + "5h 37% · 7d 62% · 106.6k\n")
        self.assertEqual(self.drawn("minimal", env={"LC_ALL": "C"}), " " * 84 + "5h 37% | 7d 62% | 106.6k\n")

    def test_what_minimal_leaves_out_comes_back_in_no_colour(self):
        shown = {"color": "always", "layout": {"left": {"segments": ["mascot"]}},
                 "usage": {"parts": ["label", "bar", "percentage", "reset_time"]}}
        line = self.drawn("minimal", config=shown)
        self.assertEqual(line, MASCOT + " " * 34 + "5h ◆◆◇◇◇◇ 37% ↻ 8:40 AM · 7d ◆◆◆◆◇◇ 62% ↻ Fri 3:05 PM · 106.6k\n")


class PresetModelAndBranchTest(unittest.TestCase):
    """The Model name and Git branch in every Preset: off unless the Config turns them on, then on the left."""

    def setUp(self):
        # Made per test: module cleanups (which remove the repo folder) run after every test module, not just this one.
        self.data = on_branch(data=with_effort("high", with_model("Opus", FULL)))

    def test_off_by_default_so_a_subscriber_s_and_an_api_user_s_line_stay_as_they_are(self):
        api = with_cost(1.2345, {"context_window": FULL["context_window"]})
        for preset in ("kitty", "minimal", "classic"):
            for name, data in (("a subscriber's", FULL), ("an API user's", api)):
                with self.subTest(preset=preset, line=name):
                    config = {"preset": preset}
                    shown = on_branch(data=with_effort("high", with_model("Opus", data)))
                    self.assertEqual(render(shown, columns=120, config=config), render(data, columns=120, config=config))

    def test_minimal_shows_them_where_the_mascot_would_be_in_no_colour(self):
        line = render(self.data, columns=120, config=dict(BOTH_ON, preset="minimal", color="always"))
        self.assertEqual(line, "Opus high · ⎇ main" + " " * 66 + "5h 37% · 7d 62% · 106.6k\n")
        line = render(self.data, columns=120, env={"LC_ALL": "C"}, config=dict(BOTH_ON, preset="minimal"))
        self.assertEqual(line, "Opus high | git:main" + " " * 64 + "5h 37% | 7d 62% | 106.6k\n")

    def test_classic_shows_them_in_ascii_with_unicode_on_or_off(self):
        for env in ({}, {"LC_ALL": "C"}):
            with self.subTest(env=env):
                line = render(self.data, columns=120, env=env, config=dict(BOTH_ON, preset="classic"))
                start = (PINK + "=^.^=" + RESET + ClassicPresetTest.SEP + WHITE + "Opus" + RESET + " " + PINK + "high" + RESET
                         + ClassicPresetTest.SEP + BLUE + "git:main" + RESET + "  ")
                self.assertTrue(line.startswith(start), repr(line))
                self.assertTrue(line.isascii(), line)


class PresetCostTest(unittest.TestCase):
    """An API user's line in every Preset: the Session cost where the Usage meters would be."""

    API = with_cost(1.2345, {"context_window": FULL["context_window"]})

    def test_minimal_shows_it_in_no_colour(self):
        line = render(self.API, columns=120, config={"preset": "minimal", "color": "always"})
        self.assertEqual(line, " " * 94 + "$1.23 · 106.6k\n")

    def test_classic_shows_it_in_the_kitty_preset_s_colours(self):
        line = render(self.API, columns=120, config={"preset": "classic"})
        self.assertTrue(line.endswith("  " + BLUE + "$1.23" + RESET + ClassicPresetTest.SEP + TOKENS + "\n"), repr(line))

    def test_with_unicode_off_every_preset_shows_it_in_ascii(self):
        for preset in ("kitty", "minimal", "classic"):
            with self.subTest(preset=preset):
                line = render(self.API, columns=120, config={"preset": preset, "unicode": "never"})
                self.assertIn("$1.23 | 106.6k", visible(line))
                self.assertTrue(line.isascii(), line)


def classic_bar(filled, empty):
    return WHITE + "[" + RESET + (BLUE + "#") * filled + (PINK + "-") * empty + RESET + WHITE + "]" + RESET


class ClassicPresetTest(unittest.TestCase):
    """classic: an ASCII cat, [####----] Bars, the kitty Preset's colours; ASCII through and through."""

    SEP = " " + WHITE + "|" + RESET + " "
    LINE = (PINK + "=^.^=" + RESET + " " * 33
            + WHITE + "5h" + RESET + " " + classic_bar(3, 5) + " " + WHITE + "37%" + RESET + " " + PINK + "@ 8:40 AM" + RESET
            + SEP + WHITE + "7d" + RESET + " " + classic_bar(5, 3) + " " + WHITE + "62%" + RESET + " " + PINK + "@ Fri 3:05 PM"
            + RESET + SEP + TOKENS + "\n")

    def test_classic_draws_the_same_with_unicode_on_or_off(self):
        for env in ({}, {"LC_ALL": "C"}):
            with self.subTest(env=env):
                self.assertEqual(render(FULL, columns=120, env=env, config={"preset": "classic"}), self.LINE)

    def test_classic_has_its_own_ascii_cat_and_reactions(self):
        classic = config_file({"preset": "classic", "color": "never"})
        idle = run(["preview", "--config", classic, "--frames"]).splitlines()
        self.assertEqual([line.split("  ")[0] for line in idle], ["=^.^=", "=^-^=", "=^.^= ~"])
        faces = {"grumpy": "=>.<=", "sleepy": "=-.-=", "sweaty": "=;.;=", "nervous": "=O.O="}
        for reaction, face in faces.items():
            with self.subTest(reaction=reaction):
                shown = run(["preview", "--config", classic, "--reaction", reaction])
                self.assertEqual(shown.split("  ")[0], face)


class EveryPresetTest(unittest.TestCase):
    def test_with_unicode_off_every_preset_draws_only_ascii(self):
        presets = [name[:-len(".json")] for name in os.listdir(os.path.join(ROOT, "presets")) if name.endswith(".json")]
        self.assertGreaterEqual(len(presets), 3)
        for preset in sorted(presets):
            for reaction in (None, "grumpy", "sleepy", "sweaty", "nervous"):
                with self.subTest(preset=preset, reaction=reaction):
                    args = ["preview", "--frames", "--config", config_file({"preset": preset, "unicode": "never"})]
                    shown = run(args + (["--reaction", reaction] if reaction else []))
                    self.assertTrue(shown.isascii(), shown)
            with self.subTest(preset=preset, line="an API user's"):
                args = ["preview", "--five", "off", "--week", "off", "--config", config_file({"preset": preset, "unicode": "never"})]
                shown = run(args)
                self.assertIn("$1.23", shown)
                self.assertTrue(shown.isascii(), shown)
            with self.subTest(preset=preset, line="with the Model name and Git branch on"):
                args = ["preview", "--config", config_file(dict(BOTH_ON, preset=preset, unicode="never"))]
                shown = run(args)
                self.assertIn("Opus high | git:main", visible(shown))
                self.assertTrue(shown.isascii(), shown)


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

    def test_preview_shows_an_api_user_s_line_with_both_usage_meters_off(self):
        line = run(["preview", "--five", "off", "--week", "off", "--cost", "4.5"], columns=100)
        self.assertTrue(line.endswith("  " + BLUE + "$4.50" + RESET + SEP + BLUE + "87.3k" + RESET + "\n"), repr(line))
        self.assertIn("$1.23", run(["preview", "--five", "off", "--week", "off"]))

    def test_preview_s_cost_follows_the_auto_rule_and_can_be_left_out(self):
        self.assertNotIn("$", run(["preview", "--cost", "4.5"]))
        self.assertIn("$4.50", run(["preview", "--cost", "4.5"], config=COST_ALWAYS))
        self.assertNotIn("$", run(["preview", "--cost", "off"], config=COST_ALWAYS))

    def test_preview_shows_a_made_up_model_name_and_git_branch_when_the_config_turns_them_on(self):
        line = visible(run(["preview"], config=BOTH_ON))
        self.assertTrue(line.startswith(MASCOT + " │ Opus high │ ⎇ main  "), repr(line))
        line = visible(run(["preview", "--model", "Sonnet", "--effort", "max", "--branch", "feature/cats"], config=BOTH_ON))
        self.assertTrue(line.startswith(MASCOT + " │ Sonnet max │ ⎇ feature/cats  "), repr(line))

    def test_preview_s_model_name_effort_level_and_branch_can_be_left_out(self):
        for args, shown in ((["--effort", "off"], " │ Opus │ ⎇ main  "), (["--branch", "off"], " │ Opus high  "),
                            (["--model", "off"], " │ ⎇ main  "), (["--model", "off", "--branch", "off"], "  ")):
            with self.subTest(args=args):
                line = visible(run(["preview"] + args, config=BOTH_ON))
                self.assertTrue(line.startswith(MASCOT + shown), repr(line))

    def test_preview_s_model_name_and_branch_stay_off_unless_the_config_turns_them_on(self):
        self.assertEqual(run(["preview", "--model", "Sonnet", "--branch", "dev"]), run(["preview"]))

    def test_preview_says_a_bad_number_in_plain_words(self):
        result = run_purrline(["preview", "--five", "lots"])
        self.assertEqual(result.returncode, 2)
        message = result.stderr.decode("utf-8")
        self.assertIn("--five: 'lots' is not a number (give a number, or off to leave it out)", message)
        self.assertNotIn("_amount", message)

    def test_preview_says_nan_or_infinity_is_not_a_number(self):
        for flag, value in (("--five", "nan"), ("--tokens", "inf"), ("--week", "infinity")):
            with self.subTest(flag=flag):
                result = run_purrline(["preview", flag, value])
                self.assertEqual(result.returncode, 2)
                self.assertIn("%s: '%s' is not a number" % (flag, value), result.stderr.decode("utf-8"))

    def test_preview_says_a_bad_width_in_plain_words(self):
        for value in ("wide", "0", "-5"):
            with self.subTest(value=value):
                result = run_purrline(["preview", "--columns", value])
                self.assertEqual(result.returncode, 2)
                self.assertIn("--columns: '%s' is not a whole number above 0" % value, result.stderr.decode("utf-8"))

    def test_preview_renders_with_a_given_config(self):
        path = config_file({"usage": {"windows": {"five_hour": {"label": "five"}}}})
        line = run(["preview", "--config", path, "--week", "off", "--tokens", "off"])
        self.assertIn(WHITE + "five" + RESET + " " + bar(3, 3) + " " + WHITE + "42%" + RESET, line)

    def test_preview_draws_a_preset_under_your_config(self):
        own = {"preset": "classic", "usage": {"parts": ["percentage"]}}
        line = run(["preview", "--preset", "minimal", "--columns", "100"], config=own)
        self.assertEqual(line, " " * 71 + "42% · 18% · 87.3k\n")
        given = config_file({"color": "never"})
        self.assertTrue(run(["preview", "--preset", "classic", "--config", given]).startswith("=^.^=  "))

    def test_preview_says_when_there_is_no_such_preset(self):
        result = run_purrline(["preview", "--preset", "emoji"])
        self.assertEqual(result.returncode, 2)
        message = result.stderr.decode("utf-8")
        self.assertIn("--preset: no Preset called 'emoji' (there are: classic, kitty, minimal)", message)

    def test_preview_says_when_it_cannot_read_the_config(self):
        result = run_purrline(["preview", "--config", "/nonexistent/purrline.json"])
        self.assertEqual(result.returncode, 2)
        self.assertIn("can't read the Config /nonexistent/purrline.json", result.stderr.decode("utf-8"))

    def test_preview_frames_shows_the_whole_idle_loop(self):
        lines = run(["preview", "--frames"], now=NOW + 4).splitlines()
        self.assertEqual(len(lines), 6)
        self.assertTrue(lines[0].startswith(PINK + "(=^･ω･^=)  ♪" + RESET))
        self.assertTrue(lines[5].startswith(PINK + "(=^-ｪ-^=) z Z" + RESET))


if __name__ == "__main__":
    unittest.main()
