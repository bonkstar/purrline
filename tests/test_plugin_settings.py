"""Plugin settings: picked in Claude Code's /plugin screen, handed to the SessionStart hook in its environment
(Hooks seam), then drawn by the line under the Config (Renderer seam)."""
import json
import os
import shutil
import tempfile
import unittest

from purrline import schema
from purrline.plugin_settings import NOT_SET, OPTIONS
from purrline.theme import DEFAULT_PRESET, preset_names
from test_reactions import SLEEPY, face
from test_renderer import NOW, ROOT, render, run, run_purrline

SAMPLE = {"rate_limits": {"five_hour": {"used_percentage": 42}}, "model": {"display_name": "Opus"}}


class PluginSettingsTest(unittest.TestCase):
    def setUp(self):
        self.config_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.config_dir)
        self.env = {"CLAUDE_CONFIG_DIR": self.config_dir}

    def session_start(self, source="startup", **options):
        """A session starting, with the Plugin settings Claude Code hands its hooks."""
        env = dict(self.env, **{"CLAUDE_PLUGIN_OPTION_" + key.upper(): value for key, value in options.items()})
        event = {"hook_event_name": "SessionStart", "session_id": "s", "source": source}
        result = run_purrline(["hook"], stdin=json.dumps(event).encode("utf-8"), env=env)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))

    def line(self, config=None):
        return render(SAMPLE, env=self.env, config=config)

    def test_the_line_draws_with_what_the_session_start_was_given(self):
        self.session_start(model="always", color="never", preset="classic")
        self.assertEqual(self.line(), render(SAMPLE, config={"preset": "classic", "model": {"show": "always"},
                                                             "color": "never"}))

    def test_an_option_never_set_counts_for_nothing(self):
        self.session_start(preset="", color="", unicode="", model="", branch="", cost="")
        self.assertEqual(self.line(), render(SAMPLE))
        self.session_start(preset="kitty", color="default", unicode="default", model="default", branch="default",
                           cost="default")  # The pickers' defaults, as /plugin gives them.
        self.assertEqual(self.line(), render(SAMPLE))
        self.assertEqual(self.line({"preset": "classic"}), render(SAMPLE, config={"preset": "classic"}))

    def test_the_config_wins(self):
        self.session_start(model="always", preset="classic")
        self.assertEqual(self.line({"model": {"show": "never"}, "preset": "kitty"}), render(SAMPLE))

    def test_preview_draws_with_them_too_even_with_another_config(self):
        self.session_start(model="always")
        self.assertIn("Opus", run(["preview"], env=self.env))
        self.assertIn("Opus", run(["preview", "--config", self.config_file({"color": "never"})], env=self.env))

    def kept(self):
        """The file the SessionStart hook keeps them in, in purrline's folder."""
        return os.path.join(self.config_dir, "purrline", "plugin-settings.json")

    def warnings(self):
        with open(os.path.join(self.config_dir, "purrline", "warnings.log"), encoding="utf-8") as f:
            return f.read()

    def test_the_file_is_written_only_when_they_change(self):
        self.session_start(model="always")
        os.utime(self.kept(), (NOW, NOW))  # Sessions start side by side, and every line reads it each second.
        self.session_start(model="always")
        self.assertEqual(os.stat(self.kept()).st_mtime, NOW)
        self.session_start(model="never", cost="always")
        self.assertNotEqual(os.stat(self.kept()).st_mtime, NOW)
        self.assertEqual(self.line(), render(SAMPLE, config={"model": {"show": "never"}, "cost": {"show": "always"}}))

    def test_with_nothing_set_there_is_no_file(self):
        self.session_start()
        self.assertFalse(os.path.exists(self.kept()))
        self.session_start(model="always")
        self.session_start(model="")
        self.assertFalse(os.path.exists(self.kept()))
        self.assertEqual(self.line(), render(SAMPLE))
        self.session_start(preset=DEFAULT_PRESET, color=NOT_SET, unicode=NOT_SET, model=NOT_SET, branch=NOT_SET,
                           cost=NOT_SET)  # Every picker left at its default: the same as none set.
        self.assertFalse(os.path.exists(self.kept()))

    def test_a_session_cleared_or_compacted_leaves_them_as_they_are(self):
        # Its values may be older than those of a session started since: changes wait for a restart (ADR 0005).
        self.session_start(model="always")
        for source in ("clear", "compact"):
            with self.subTest(source=source):
                self.session_start(source, model="never")
                self.assertIn("Opus", self.line())
        self.session_start("resume", model="never")
        self.assertNotIn("Opus", self.line())

    def test_with_the_config_unreadable_the_line_still_draws_with_them(self):
        os.makedirs(os.path.dirname(self.kept()))
        with open(self.kept(), "w", encoding="utf-8") as f:
            json.dump({"preset": "classic", "cost": "sometimes"}, f)
        with open(os.path.join(self.config_dir, "purrline", "config.json"), "w", encoding="utf-8") as f:
            f.write("{")
        self.assertEqual(self.line(), render(SAMPLE, config={"preset": "classic"}))
        self.assertIn("using the Plugin settings", self.warnings())
        self.assertIn("plugin settings: cost:", self.warnings())

    def test_a_file_that_can_t_be_read_is_a_warning_and_the_line_as_without_it(self):
        os.makedirs(os.path.dirname(self.kept()))
        for content, problem in (("{", "can't be read"), ('["model"]', '["model"] is not a set of settings in { }')):
            with self.subTest(content=content):
                with open(self.kept(), "w", encoding="utf-8") as f:
                    f.write(content)
                self.assertEqual(self.line(), render(SAMPLE))
                self.assertIn("plugin-settings.json", self.warnings())
                self.assertIn(problem, self.warnings())

    def test_a_file_that_can_t_be_written_doesn_t_stop_the_rest_of_session_start(self):
        os.makedirs(self.kept())  # A folder in its place.
        self.session_start(model="always")
        self.assertEqual(face(render({"session_id": "s"}, env=self.env)), SLEEPY[0])
        self.assertTrue(os.path.isfile(os.path.join(self.config_dir, "purrline", "statusline")))  # The Launcher.

    def config_file(self, config):
        path = self.config_dir + "/given.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(config, f)
        return path


class ScreenTest(unittest.TestCase):
    def test_the_plugin_settings_screen_offers_what_the_config_takes(self):
        with open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            offered = json.load(f)["userConfig"]
        self.assertEqual(sorted(offered), sorted(OPTIONS))
        for option, path in OPTIONS.items():
            with self.subTest(option=option):
                field = schema.THEME
                for step in path:
                    field = field.fields[step]
                # Claude Code wants a default for each picker. One copying the Default theme's would count as set,
                # over a Preset's own (ADR 0005): the Preset picker's is the Default theme's Preset, the others' says
                # "not set".
                if option == "preset":
                    takes, default = preset_names(), DEFAULT_PRESET
                else:
                    takes, default = [NOT_SET] + list(field.options), NOT_SET
                self.assertEqual(sorted(offered[option]["options"]), sorted(takes))
                self.assertEqual(offered[option]["default"], default)
                self.assertEqual(offered[option]["type"], "string")
                self.assertTrue(offered[option]["title"] and offered[option]["description"])


if __name__ == "__main__":
    unittest.main()
