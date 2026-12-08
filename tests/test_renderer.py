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


def run_purrline(args, stdin=b"", now=NOW, columns=120, env=None, config=None):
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
        [sys.executable, BIN] + args,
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
        line = visible(render(FULL, columns=40))
        self.assertIn("♪  5h", line)

    def test_without_columns_or_a_terminal_assumes_80(self):
        line = render({"context_window": {"total_input_tokens": 5}}, columns=None)
        self.assertEqual(len(visible(line)), 68)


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
