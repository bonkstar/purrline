"""Config loading seam: Config and Preset files in, the resolved Theme and its warnings out."""
import copy
import json
import os
import shutil
import tempfile
import unittest

from purrline import config
from purrline.clock import format_time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KITTY_FILE = os.path.join(ROOT, "presets", "kitty.json")
with open(KITTY_FILE, encoding="utf-8") as f:
    SHIPPED = json.load(f)
# The Default theme as drawn with Unicode on: the kitty Preset, its ASCII overlay set aside.
KITTY = {key: value for key, value in SHIPPED.items() if key != "ascii"}


def kitty_with(change):
    """The Default theme with change(theme) applied to a copy."""
    theme = copy.deepcopy(KITTY)
    change(theme)
    return theme


class StackTest(unittest.TestCase):
    def test_an_empty_config_gives_the_default_theme(self):
        self.assertEqual(config.resolve({}), (KITTY, []))

    def test_a_preset_sits_between_the_default_theme_and_the_config(self):
        with tempfile.TemporaryDirectory() as presets:
            shutil.copy(KITTY_FILE, presets)
            with open(os.path.join(presets, "plain.json"), "w", encoding="utf-8") as f:
                json.dump({"mascot": {"color": "green", "interval": 2}}, f)
            theme, warnings = config.resolve({"preset": "plain", "mascot": {"color": "red"}}, presets_dir=presets)
        self.assertEqual(warnings, [])
        self.assertEqual(theme["mascot"]["color"], "red")
        self.assertEqual(theme["mascot"]["interval"], 2)
        self.assertEqual(theme["mascot"]["frames"], KITTY["mascot"]["frames"])

    def test_naming_the_kitty_preset_is_the_default_theme(self):
        self.assertEqual(config.resolve({"preset": "kitty"}), (KITTY, []))


class AsciiOverlayTest(unittest.TestCase):
    """Unicode off: each layer's ASCII overlay goes on right after that layer, never over a later layer's look."""

    def resolve(self, given, unicode):
        environ = {"LC_ALL": "en_US.UTF-8"} if unicode else {"LC_ALL": "C"}
        with tempfile.TemporaryDirectory() as presets:
            shutil.copy(KITTY_FILE, presets)
            with open(os.path.join(presets, "plain.json"), "w", encoding="utf-8") as f:
                json.dump({"mascot": {"frames": [{"text": "P"}]}, "ascii": {"mascot": {"frames": [{"text": "p"}]}}}, f)
            return config.resolve(given, environ, presets_dir=presets)

    def test_the_default_theme_has_an_ascii_stand_in_for_every_glyph(self):
        self.assertEqual(self.resolve({}, unicode=True), (KITTY, []))
        theme, warnings = self.resolve({}, unicode=False)
        self.assertEqual(warnings, [])
        self.assertTrue(json.dumps(theme, ensure_ascii=False).isascii(), theme)
        self.assertEqual(theme["mascot"]["frames"][0], {"text": "(=^.w.^=)", "extra": "  ~"})

    def test_each_layer_s_overlay_goes_on_right_after_it(self):
        own_frames = {"mascot": {"frames": [{"text": "C"}]}}
        cases = [
            ({"preset": "plain"}, "P", "p"),
            # An overlay is for its own layer's Frames, not the Config's.
            (own_frames, "C", "C"),
            (dict(own_frames, preset="plain"), "C", "C"),
            (dict(own_frames, ascii={"mascot": {"frames": [{"text": "c"}]}}), "C", "c"),
        ]
        for given, in_unicode, in_ascii in cases:
            for unicode, text in ((True, in_unicode), (False, in_ascii)):
                with self.subTest(given=given, unicode=unicode):
                    theme, warnings = self.resolve(given, unicode)
                    self.assertEqual((theme["mascot"]["frames"], warnings), ([{"text": text}], []))
                    # The Default theme's overlay still covers the Bar, which no layer above changed.
                    self.assertEqual(theme["usage"]["bar"]["filled"], "◆" if unicode else "#")

    def test_an_overlay_is_checked_whether_or_not_it_is_used(self):
        given = {"unicode": "sometimes", "ascii": {"mascot": {"interval": "fast"}, "color": "never"}}
        for unicode in (True, False):
            with self.subTest(unicode=unicode):
                theme, warnings = self.resolve(given, unicode)
                self.assertEqual((theme["unicode"], theme["mascot"]["interval"]), ("auto", 1))
                self.assertEqual(len(warnings), 3, warnings)
                for name, warning in zip(("unicode", "ascii.mascot.interval", "ascii.color"), warnings):
                    self.assertIn(name, warning)


class ValidationTest(unittest.TestCase):
    def assertFallsBack(self, given, expected, *named):
        """given resolves to expected, with one warning per name in named, each naming its field."""
        theme, warnings = config.resolve(given)
        self.assertEqual(theme, expected)
        self.assertEqual(len(warnings), len(named), warnings)
        for name, warning in zip(named, warnings):
            self.assertIn(name, warning)

    def test_the_default_theme_passes_its_own_checks(self):
        self.assertEqual(config.resolve(SHIPPED), (KITTY, []))

    def test_a_bad_value_falls_back_to_its_default_and_the_rest_is_kept(self):
        self.assertFallsBack(
            {"mascot": {"interval": "fast", "color": "red"}},
            kitty_with(lambda t: t["mascot"].update(color="red")),
            "mascot.interval",
        )

    def test_an_unknown_setting_is_left_out(self):
        self.assertFallsBack({"mascot": {"colour": "red"}}, KITTY, "mascot.colour")

    def test_numbers_are_checked_for_kind_and_range(self):
        for bad in ["6", True, -1, 2.5, None]:
            with self.subTest(bad=bad):
                self.assertFallsBack({"usage": {"bar": {"length": bad}}}, KITTY, "usage.bar.length")

    def test_text_with_a_control_character_falls_back(self):
        for bad in ["%\x1b]0;a title\x07", "%\n"]:
            with self.subTest(bad=bad):
                self.assertFallsBack({"usage": {"percent_suffix": bad}}, KITTY, "usage.percent_suffix")

    def test_text_with_half_a_character_falls_back(self):
        # Half of a character (a lone surrogate): it can't be written out. A whole emoji is fine.
        self.assertFallsBack({"usage": {"percent_suffix": "%" + chr(0xD800)}}, KITTY, "usage.percent_suffix")
        self.assertEqual(config.resolve({"usage": {"percent_suffix": "% 🐱"}})[1], [])

    def test_a_percentage_with_a_line_break_after_it_is_not_one(self):
        from purrline import schema

        self.assertIsNotNone(schema.Percentage().problem("80%\n"))
        self.assertIsNone(schema.Percentage().problem("80%"))

    def test_every_colour_shape_is_checked(self):
        for bad in ["#fff", "#gggggg", "pinkish", "red blue", "300", 256, -1, 1.5, True, [], {}]:
            with self.subTest(bad=bad):
                self.assertFallsBack({"usage": {"label_color": bad}}, KITTY, "usage.label_color")
        for good in ["#FF8800", "bold", "", 7, "7", "dim italic red", "bright_black bold"]:
            with self.subTest(good=good):
                self.assertFallsBack(
                    {"usage": {"label_color": good}}, kitty_with(lambda t: t["usage"].update(label_color=good))
                )

    def test_a_threshold_list_drops_its_bad_entries(self):
        given = [{"up_to": 10, "color": "red"}, {"up_to": "x", "color": "blue"}, {"up_to": 20}, {"color": "green"}]
        theme, warnings = config.resolve({"context": {"color": given}})
        self.assertEqual(theme["context"]["color"], [{"up_to": 10, "color": "red"}, {"color": "green"}])
        self.assertEqual(len(warnings), 2, warnings)
        self.assertIn("context.color[1]", warnings[0])
        self.assertIn("context.color[2]", warnings[1])

    def test_only_the_last_threshold_may_leave_up_to_out(self):
        theme, warnings = config.resolve({"context": {"color": [{"color": "red"}, {"color": "green"}]}})
        self.assertEqual(theme["context"]["color"], [{"color": "green"}])
        self.assertIn("context.color[0]", warnings[0])

    def test_a_bad_list_item_is_left_out_and_the_others_kept(self):
        given = [{"text": "a"}, {"text": "b", "duration": "long"}, "c", {"txt": "d"}]
        theme, warnings = config.resolve({"mascot": {"frames": given}})
        self.assertEqual(theme["mascot"]["frames"], [{"text": "a"}, {"text": "b"}])
        self.assertEqual(len(warnings), 4, warnings)  # duration; "c"; txt unknown; text missing
        for warning, index in zip(warnings, [1, 2, 3, 3]):
            self.assertIn("mascot.frames[%d]" % index, warning)

    def test_a_list_left_too_short_falls_back_to_its_default(self):
        self.assertFallsBack({"mascot": {"frames": []}}, KITTY, "mascot.frames")

    def test_layout_segments_and_separators_are_checked(self):
        layout = {"right": {"segments": ["context", "clock", {"text": "hi", "color": "blu"}], "separator": [" ", 5]}}
        theme, warnings = config.resolve({"layout": layout})
        self.assertEqual(theme["layout"]["right"]["segments"], ["context", {"text": "hi"}])
        self.assertEqual(theme["layout"]["right"]["separator"], [" "])
        self.assertEqual(len(warnings), 3, warnings)

    def test_a_number_too_big_to_compute_with_falls_back(self):
        self.assertFallsBack({"mascot": {"interval": 10 ** 400}}, KITTY, "mascot.interval")

    def test_layout_numbers_have_a_ceiling(self):
        # Spaces are drawn by the count: a huge gap or width would fill the memory, not the line.
        for key in ("min_gap", "margin", "fallback_width"):
            with self.subTest(key=key):
                self.assertFallsBack({"layout": {key: 10 ** 11}}, KITTY, "layout." + key)

    def test_an_unknown_preset_gives_the_default_theme(self):
        self.assertFallsBack({"preset": "nope"}, KITTY, "preset")

    def test_a_config_that_is_not_an_object_gives_the_default_theme(self):
        self.assertFallsBack([1, 2], KITTY, "Config")


def reactions_with(given):
    """The Reactions a Config with these mascot.reactions resolves to, and the warnings."""
    theme, warnings = config.resolve({"mascot": {"reactions": given}})
    return theme["mascot"]["reactions"], warnings


KITTY_REACTIONS = KITTY["mascot"]["reactions"]


class ReactionsTest(unittest.TestCase):
    def test_a_config_changes_one_setting_of_a_reaction_and_keeps_the_rest(self):
        reactions, warnings = reactions_with({"sweaty": {"threshold": "80%"}})
        self.assertEqual(warnings, [])
        self.assertEqual(reactions["sweaty"], dict(KITTY_REACTIONS["sweaty"], threshold="80%"))
        self.assertEqual(reactions["grumpy"], KITTY_REACTIONS["grumpy"])

    def test_a_config_adds_a_reaction_and_turns_one_off_with_false(self):
        happy = {"priority": 5, "trigger": "high_usage", "threshold": "10%", "window": "seven_day",
                 "frames": [{"text": "^_^"}], "color": "green"}
        reactions, warnings = reactions_with({"happy": happy, "nervous": False})
        self.assertEqual(warnings, [])
        self.assertEqual(sorted(reactions), ["grumpy", "happy", "sleepy", "sweaty"])
        self.assertEqual(reactions["happy"], happy)

    def test_a_new_reaction_needs_a_priority_a_trigger_and_frames(self):
        reactions, warnings = reactions_with({"happy": {"trigger": "waiting", "frames": [{"text": "^_^"}]}})
        self.assertNotIn("happy", reactions)
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn("mascot.reactions.happy", warnings[0])
        self.assertIn("priority", warnings[0])

    def test_each_trigger_needs_its_own_settings(self):
        for trigger, given, needed in (
            ("error", {}, "duration"),
            ("high_context", {}, "threshold"),
            ("high_usage", {"threshold": 50}, "window"),
        ):
            with self.subTest(trigger=trigger):
                reaction = dict(given, priority=1, trigger=trigger, frames=[{"text": "x"}])
                reactions, warnings = reactions_with({"new": reaction})
                self.assertNotIn("new", reactions)
                self.assertEqual(len(warnings), 1, warnings)
                self.assertIn(needed, warnings[0])
        reactions, warnings = reactions_with({"new": {"priority": 1, "trigger": "waiting", "frames": [{"text": "x"}]}})
        self.assertEqual((reactions["new"]["trigger"], warnings), ("waiting", []))

    def test_a_bad_setting_keeps_the_reaction_s_default(self):
        given = {
            "sweaty": {"threshold": "lots", "priority": "high"},
            "grumpy": {"trigger": "sad", "duration": -1},
            "sleepy": {"frames": []},
            "nervous": {"threshold": "120%", "window": "month"},
        }
        reactions, warnings = reactions_with(given)
        self.assertEqual(reactions, KITTY_REACTIONS)
        named = ["sweaty.threshold", "sweaty.priority", "grumpy.trigger", "grumpy.duration", "sleepy.frames",
                 "nervous.threshold", "nervous.window"]
        self.assertEqual(len(warnings), len(named), warnings)
        for name, warning in zip(named, warnings):
            self.assertIn("mascot.reactions." + name, warning)

    def test_a_threshold_is_a_number_or_a_percentage_in_quotes(self):
        for threshold in (0, 150000, 75.5, "80%", "0%", "100%", "12.5%"):
            with self.subTest(threshold=threshold):
                self.assertEqual(reactions_with({"sweaty": {"threshold": threshold}})[1], [])
        for threshold in (-1, "80", "%", "101%", "-5%", True, None):
            with self.subTest(threshold=threshold):
                reactions, warnings = reactions_with({"sweaty": {"threshold": threshold}})
                self.assertEqual((reactions, len(warnings)), (KITTY_REACTIONS, 1), warnings)


def renamed(settings, old, new):
    return {(new if key == old else key): value for key, value in settings.items()}


# A made-up history: version 1 called the Mascot "cat", version 2 spelt its colour "colour".
MADE_UP_STEPS = [
    lambda c: renamed(c, "cat", "mascot"),
    lambda c: dict(c, mascot=renamed(c["mascot"], "colour", "color")) if "mascot" in c else c,
]


class MigrationTest(unittest.TestCase):
    def test_an_older_config_is_upgraded_step_by_step(self):
        for given in ({"version": 1, "cat": {"colour": "red"}}, {"version": 2, "mascot": {"colour": "red"}}):
            with self.subTest(given=given):
                theme, warnings = config.resolve(given, migrations=MADE_UP_STEPS)
                self.assertEqual(warnings, [])
                self.assertEqual(theme["mascot"]["color"], "red")
                self.assertEqual(theme["version"], 3)

    def test_a_config_without_a_version_is_read_as_the_current_one(self):
        theme, warnings = config.resolve({"mascot": {"color": "red"}}, migrations=MADE_UP_STEPS)
        self.assertEqual((theme["mascot"]["color"], theme["version"], warnings), ("red", 3, []))

    def test_an_unknown_version_is_read_as_the_current_one_with_a_warning(self):
        for version in (4, 0, "2"):
            with self.subTest(version=version):
                theme, warnings = config.resolve({"version": version, "mascot": {"color": "red"}}, migrations=MADE_UP_STEPS)
                self.assertEqual((theme["mascot"]["color"], theme["version"]), ("red", 3))
                self.assertEqual(len(warnings), 1)
                self.assertIn("version", warnings[0])

    def test_the_shipped_config_version_is_1(self):
        self.assertEqual(config.resolve({})[0]["version"], 1)


def properties(schema_part, where=""):
    """Every named field in a JSON Schema, with where it sits, objects inside lists and any-ofs too."""
    for key, part in schema_part.get("properties", {}).items():
        yield where + key, part
        yield from properties(part, where + key + ".")
    named = schema_part.get("additionalProperties")
    for part in schema_part.get("anyOf", []) + [schema_part.get("items"), named]:
        if isinstance(part, dict):
            yield from properties(part, where + ("*." if part is named else ""))


class SchemaFileTest(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, "config.schema.json"), encoding="utf-8") as f:
            self.shipped = json.load(f)

    def test_the_shipped_json_schema_is_made_from_the_schema_source(self):
        from purrline import schema
        self.assertEqual(self.shipped, schema.json_schema(), "run: python3 -m purrline.schema > config.schema.json")

    def test_every_field_has_a_description_and_the_default_theme_s_value_as_default(self):
        named = dict(properties(self.shipped))
        for where, part in named.items():
            with self.subTest(where=where):
                self.assertTrue(part.get("description"))
        for where in ("mascot.frames", "mascot.reactions", "usage.bar.length", "context.color", "layout.right.separator",
                      "ascii.mascot.frames"):
            with self.subTest(where=where):
                value = SHIPPED
                for key in where.split("."):
                    value = value[key]
                self.assertEqual(named[where]["default"], value)
        self.assertEqual(named["preset"]["enum"], ["classic", "kitty", "minimal"])


class ReadmeReferenceTest(unittest.TestCase):
    """The README's Config reference: every setting, what it takes, its default and what it does, from the schema source."""

    def setUp(self):
        from purrline import schema
        self.schema = schema
        self.reference = schema.reference()

    def test_the_readme_holds_the_reference_made_from_the_schema_source(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn(self.reference, readme)
        self.assertEqual(readme, self.schema.with_reference(readme), "run: python3 -m purrline.schema --readme")

    def test_a_setting_shows_what_it_takes_its_default_and_what_it_does(self):
        for row in (
            "| `usage.bar.length` | a whole number from 1 to 100 | `6` | Cells in the Bar. |",
            '| `preset` | one of "classic", "kitty", "minimal" | `"kitty"` |',
            "| `mascot.frames[].text` | text in quotes |  | The Mascot in this Frame. |",
            "| `mascot.reactions.<name>.trigger` |",
            "| `mascot.frames` | a list in [ ] | see [kitty.json](presets/kitty.json) |",
        ):
            with self.subTest(row=row):
                self.assertIn(row, self.reference)

    def test_the_ascii_overlay_is_one_row_not_a_second_copy_of_the_look(self):
        self.assertIn("| `ascii` |", self.reference)
        self.assertNotIn("| `ascii.", self.reference)


class LogTest(unittest.TestCase):
    def test_the_log_keeps_its_newest_lines_within_its_size_cap(self):
        with tempfile.TemporaryDirectory() as folder:
            environ = {"CLAUDE_CONFIG_DIR": folder}
            for n in range(300):
                config.log_warnings(["x" * 500 + " problem number %d" % n], environ, 1796016000 + n)
            with open(os.path.join(folder, "purrline", "warnings.log"), "rb") as f:
                log = f.read()
        self.assertLessEqual(len(log), config.LOG_LIMIT)
        self.assertGreater(len(log), config.LOG_LIMIT // 4)
        self.assertTrue(log.endswith(b"problem number 299\n"), log[-100:])
        self.assertIn(b"problem number", log.splitlines()[0] + log.splitlines()[1])

    def test_one_entry_past_the_size_cap_keeps_its_time_and_first_warnings(self):
        with tempfile.TemporaryDirectory() as folder:
            environ = {"CLAUDE_CONFIG_DIR": folder}
            config.log_warnings(["an older problem"], environ, 1796016000)
            config.log_warnings(["problem number %d" % n for n in range(10000)], environ, 1796016001)
            with open(os.path.join(folder, "purrline", "warnings.log"), "rb") as f:
                log = f.read()
        self.assertLessEqual(len(log), config.LOG_LIMIT)
        lines = log.decode("utf-8").splitlines()
        self.assertEqual(lines[0], format_time("%Y-%m-%d %H:%M:%S", 1796016001))
        self.assertEqual(lines[1], "  problem number 0")
        self.assertTrue(log.endswith(b"\n"))


    def test_a_garbled_fingerprint_file_does_not_stop_the_log(self):
        with tempfile.TemporaryDirectory() as folder:
            environ = {"CLAUDE_CONFIG_DIR": folder}
            os.makedirs(os.path.join(folder, "purrline"))
            with open(os.path.join(folder, "purrline", "warnings.seen"), "wb") as f:
                f.write(b"\xff\xfe")
            config.log_warnings(["a problem"], environ, 1796016000)
            with open(os.path.join(folder, "purrline", "warnings.log"), encoding="utf-8") as f:
                self.assertIn("a problem", f.read())

    def test_a_session_without_warnings_does_not_make_another_session_s_new_again(self):
        with tempfile.TemporaryDirectory() as folder:
            environ = {"CLAUDE_CONFIG_DIR": folder}
            for n in range(3):
                config.log_warnings(["session A's problem"], environ, 1796016000 + 2 * n)
                config.log_warnings([], environ, 1796016001 + 2 * n)
            with open(os.path.join(folder, "purrline", "warnings.log"), encoding="utf-8") as f:
                self.assertEqual(f.read().count("session A's problem"), 1)


class PluginSettingsTest(unittest.TestCase):
    """The Plugin settings, picked in Claude Code's /plugin screen: a layer between the Preset and the Config."""

    def test_they_sit_between_the_preset_and_the_config(self):
        settings = {"preset": "classic", "color": "never", "model": "always", "branch": "always", "cost": "never"}
        theme, warnings = config.resolve({"model": {"show": "never"}}, plugin_settings=settings)
        self.assertEqual(warnings, [])
        self.assertEqual(theme["mascot"]["frames"][0]["text"], "=^.^=")  # the classic Preset
        self.assertEqual((theme["color"], theme["model"]["show"], theme["branch"]["show"], theme["cost"]["show"]),
                         ("never", "never", "always", "never"))

    def test_the_config_s_preset_beats_the_one_picked_on_screen(self):
        self.assertEqual(config.resolve({"preset": "kitty"}, plugin_settings={"preset": "classic"}), (KITTY, []))

    def test_a_bad_preset_in_the_config_falls_back_to_the_one_picked_on_screen(self):
        theme, warnings = config.resolve({"preset": "emoji"}, plugin_settings={"preset": "classic"})
        self.assertEqual(theme["mascot"]["frames"][0]["text"], "=^.^=")
        self.assertEqual(warnings, ['preset: "emoji" is not one of "classic", "kitty", "minimal"; using "classic"'])

    def test_a_bad_value_keeps_the_layer_below_s_and_names_the_plugin_settings(self):
        theme, warnings = config.resolve(
            {}, plugin_settings={"cost": "sometimes", "preset": "emoji", "unicode": 3, "fast": "always"})
        self.assertEqual(theme, KITTY)
        self.assertEqual(warnings, [
            'plugin settings: preset: "emoji" is not one of "classic", "kitty", "minimal"; using "kitty"',
            'plugin settings: cost: "sometimes" is not one of "auto", "always", "never"; using "auto"',
            'plugin settings: unicode: 3 is not one of "auto", "always", "never"; using "auto"',
            "plugin settings: fast: not a setting purrline knows; left out",
        ])

    def test_unicode_off_on_screen_draws_the_ascii_overlay(self):
        theme, warnings = config.resolve({}, {"LC_ALL": "en_US.UTF-8"}, plugin_settings={"unicode": "never"})
        self.assertEqual(warnings, [])
        self.assertEqual(theme["mascot"]["frames"], SHIPPED["ascii"]["mascot"]["frames"])


class ClockTest(unittest.TestCase):
    def test_a_literal_percent_sign_before_a_dash_stays(self):
        self.assertEqual(format_time("100%%-d", 0), "100%-d")


class FileTest(unittest.TestCase):
    def load(self, text, forced_preset=None):
        with tempfile.TemporaryDirectory() as folder:
            os.makedirs(os.path.join(folder, "purrline"))
            if text is not None:
                with open(os.path.join(folder, "purrline", "config.json"), "w", encoding="utf-8") as f:
                    f.write(text)
            return config.load({"CLAUDE_CONFIG_DIR": folder}, forced_preset=forced_preset)

    def test_no_config_file_gives_the_default_theme_quietly(self):
        self.assertEqual(self.load(None), (KITTY, []))

    def test_a_config_file_holding_null_gives_the_default_theme_and_a_warning(self):
        theme, warnings = self.load("null")
        self.assertEqual(theme, KITTY)
        self.assertEqual(len(warnings), 1, warnings)

    def test_a_config_file_that_is_not_json_gives_the_default_theme_and_a_warning(self):
        theme, warnings = self.load('{"mascot": ')
        self.assertEqual(theme, KITTY)
        self.assertEqual(len(warnings), 1)
        self.assertIn("config.json", warnings[0])

    def test_an_unreadable_config_under_preview_preset_names_that_preset(self):
        theme, warnings = self.load('{"mascot": ', forced_preset="classic")
        self.assertEqual(theme["mascot"]["frames"][0]["text"], "=^.^=")
        self.assertTrue(warnings[0].endswith("; using the classic Preset"), warnings)


if __name__ == "__main__":
    unittest.main()
