"""Setup and remove seam: settings.json before → after, the old status line saved and put back.

Always in a temporary config dir (CLAUDE_CONFIG_DIR), never the real ~/.claude.
"""
import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest

from test_reactions import SLEEPY, face
from test_renderer import EMPTY_HOME, NOW, ROOT, render, run_purrline

FIVE_HOUR_42 = {"rate_limits": {"five_hour": {"used_percentage": 42}}}
OLD = {"type": "command", "command": "~/old.sh", "padding": 2}


class SetupTest(unittest.TestCase):
    def setUp(self):
        self.config_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.config_dir)
        self.settings_path = os.path.join(self.config_dir, "settings.json")
        self.env = {"CLAUDE_CONFIG_DIR": self.config_dir}

    def write_settings(self, settings):
        with open(self.settings_path, "w", encoding="utf-8") as f:
            json.dump(settings, f)

    def raw_settings(self):
        with open(self.settings_path, encoding="utf-8") as f:
            return f.read()

    def settings(self):
        with open(self.settings_path, encoding="utf-8") as f:
            return json.load(f)

    def purrline(self, *args):
        result = run_purrline(list(args), env=self.env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout.decode("utf-8")

    def status_line(self, command, data):
        """Run a statusLine command the way Claude Code does: through a shell, the JSON on stdin."""
        env = {"PATH": os.environ.get("PATH", ""), "TZ": "UTC", "PURRLINE_NOW": str(NOW), "HOME": EMPTY_HOME,
               "COLUMNS": "120", "CLAUDE_CONFIG_DIR": self.config_dir}
        result = subprocess.run(command, shell=True, input=json.dumps(data).encode("utf-8"), env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        return result.returncode, result.stdout.decode("utf-8"), result.stderr.decode("utf-8")

    def test_setup_makes_purrline_the_status_line_and_keeps_every_other_setting(self):
        self.write_settings({"model": "opus", "statusLine": {"type": "command", "command": "~/old.sh", "padding": 2},
                             "env": {"NO_COLOR": "1"}})
        self.purrline("setup", "--yes")
        after = self.settings()
        self.assertEqual(list(after), ["model", "statusLine", "env"])
        self.assertEqual((after["model"], after["env"]), ("opus", {"NO_COLOR": "1"}))
        status_line = after["statusLine"]
        self.assertEqual((status_line["type"], status_line["refreshInterval"]), ("command", 1))
        self.assertEqual(sorted(status_line), ["command", "refreshInterval", "type"])

    def test_its_command_draws_the_line(self):
        self.purrline("setup", "--yes")  # no settings.json yet
        command = self.settings()["statusLine"]["command"]
        self.assertEqual(self.status_line(command, FIVE_HOUR_42),
                         (0, render(FIVE_HOUR_42, env=self.env), ""))


    def test_remove_puts_back_the_status_line_there_was(self):
        self.write_settings({"statusLine": OLD, "model": "opus"})
        self.purrline("setup", "--yes")
        backup = os.path.join(self.config_dir, "purrline", "statusline-before-purrline.json")
        with open(backup, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"statusLine": OLD})
        self.purrline("remove", "--yes")
        self.assertEqual(self.settings(), {"statusLine": OLD, "model": "opus"})
        self.assertFalse(os.path.exists(backup))

    def test_remove_leaves_no_status_line_when_there_was_none(self):
        self.write_settings({"model": "opus"})
        self.purrline("setup", "--yes")
        self.purrline("remove", "--yes")
        self.assertEqual(self.settings(), {"model": "opus"})


    def test_without_yes_nothing_changes_and_it_says_what_it_would_do(self):
        self.write_settings({"statusLine": OLD})
        before = self.raw_settings()
        said = self.purrline("setup")
        self.assertEqual(self.raw_settings(), before)
        self.assertIn("~/old.sh", said)
        self.assertIn("Nothing has changed yet.", said)
        self.purrline("setup", "--yes")
        before = self.raw_settings()
        said = self.purrline("remove")
        self.assertEqual(self.raw_settings(), before)
        self.assertIn("~/old.sh", said)
        self.assertIn("Nothing has changed yet.", said)

    def test_a_second_setup_keeps_the_status_line_there_was(self):
        self.write_settings({"statusLine": OLD})
        self.purrline("setup", "--yes")
        self.assertIn("already", self.purrline("setup", "--yes"))
        self.purrline("remove", "--yes")
        self.assertEqual(self.settings(), {"statusLine": OLD})

    def test_setup_over_its_own_changed_entry_names_the_saved_line_and_keeps_added_keys(self):
        self.write_settings({"statusLine": OLD})
        self.purrline("setup", "--yes")
        settings = self.settings()
        settings["statusLine"].update(refreshInterval=5, padding=0)
        self.write_settings(settings)
        said = self.purrline("setup")
        self.assertIn("~/old.sh", said)
        self.assertNotIn("no status line", said)
        self.purrline("setup", "--yes")
        status_line = self.settings()["statusLine"]
        self.assertEqual((status_line["refreshInterval"], status_line["padding"]), (1, 0))
        self.purrline("remove", "--yes")
        self.assertEqual(self.settings(), {"statusLine": OLD})

    def test_a_new_settings_file_only_its_owner_can_read(self):
        self.purrline("setup", "--yes")
        self.assertEqual(stat.S_IMODE(os.stat(self.settings_path).st_mode) & 0o077, 0)

    def test_a_failed_write_leaves_no_copy_behind(self):
        from purrline.files import write_whole

        target = os.path.join(self.config_dir, "a-folder")
        os.mkdir(target)
        with self.assertRaises(OSError):
            write_whole(target, b"x")
        self.assertEqual(os.listdir(self.config_dir), ["a-folder"])

    def test_a_config_dir_with_a_tilde_or_a_relative_path_becomes_a_full_path(self):
        from purrline.paths import claude_folder

        self.assertEqual(claude_folder({"CLAUDE_CONFIG_DIR": "~/cc", "HOME": "/h"}), "/h/cc")
        self.assertEqual(claude_folder({"CLAUDE_CONFIG_DIR": "cc", "HOME": "/h"}), os.path.join(os.getcwd(), "cc"))

    def test_a_status_line_deleted_by_hand_is_not_brought_back(self):
        self.write_settings({"statusLine": OLD})
        self.purrline("setup", "--yes")
        self.write_settings({})
        self.purrline("setup", "--yes")
        self.purrline("remove", "--yes")
        self.assertEqual(self.settings(), {})

    def test_a_folder_it_cannot_write_to_leaves_the_status_line_as_it_was(self):
        self.write_settings({"statusLine": OLD})
        self.addCleanup(os.chmod, self.config_dir, 0o755)
        os.chmod(self.config_dir, 0o555)
        result = run_purrline(["setup", "--yes"], env=self.env)
        self.assertEqual((result.returncode, result.stderr), (1, b""))
        self.assertIn("as it was", result.stdout.decode("utf-8"))
        self.assertEqual(self.settings(), {"statusLine": OLD})
        os.chmod(self.config_dir, 0o755)
        self.purrline("setup", "--yes")
        purrline_line = self.settings()
        os.chmod(self.config_dir, 0o555)
        result = run_purrline(["remove", "--yes"], env=self.env)
        self.assertEqual((result.returncode, result.stderr), (1, b""))
        self.assertIn("as it was", result.stdout.decode("utf-8"))
        self.assertEqual(self.settings(), purrline_line)

    def test_remove_leaves_a_status_line_changed_since_setup_alone(self):
        self.purrline("setup", "--yes")
        self.write_settings({"statusLine": OLD})
        self.assertIn("purrline isn't your status line", self.purrline("remove", "--yes"))
        self.assertEqual(self.settings(), {"statusLine": OLD})

    def test_a_settings_file_that_is_not_a_json_object_is_left_alone(self):
        for broken in ('{"model": ', "[1, 2]"):
            with open(self.settings_path, "w", encoding="utf-8") as f:
                f.write(broken)
            for command in ("setup", "remove"):
                result = run_purrline([command, "--yes"], env=self.env)
                self.assertEqual(result.returncode, 1)
                self.assertIn(self.settings_path, result.stdout.decode("utf-8"))
                self.assertEqual(self.raw_settings(), broken)

    def test_a_symlinked_settings_file_stays_a_symlink_with_its_permissions(self):
        real = os.path.join(self.config_dir, "dotfiles", "settings.json")
        os.makedirs(os.path.dirname(real))
        with open(real, "w", encoding="utf-8") as f:
            json.dump({"model": "opus"}, f)
        os.chmod(real, 0o600)
        os.symlink(real, self.settings_path)
        self.purrline("setup", "--yes")
        self.assertTrue(os.path.islink(self.settings_path))
        self.assertEqual(stat.S_IMODE(os.stat(real).st_mode), 0o600)
        self.assertEqual(self.settings()["statusLine"]["refreshInterval"], 1)


    def copy_plugin(self, version):
        """A copy of the plugin's files, as Claude Code keeps one per version, each in its own folder."""
        where = os.path.join(self.config_dir, "plugins", "cache", "purrline", "purrline", version)
        for part in ("scripts", "purrline", "presets"):
            shutil.copytree(os.path.join(ROOT, part), os.path.join(where, part),
                            ignore=shutil.ignore_patterns("__pycache__"))
        return where

    def test_the_status_line_follows_the_plugin_when_an_update_moves_it(self):
        old = self.copy_plugin("1.0.0")
        run_purrline(["setup", "--yes"], env=self.env, program=os.path.join(old, "scripts", "purrline"))
        command = self.settings()["statusLine"]["command"]
        new = self.copy_plugin("1.0.1")
        session_start = {"hook_event_name": "SessionStart", "session_id": "s", "source": "startup"}
        run_purrline(["hook"], stdin=json.dumps(session_start).encode("utf-8"), env=self.env,
                     program=os.path.join(new, "scripts", "purrline"))
        shutil.rmtree(old)
        self.assertEqual(self.status_line(command, FIVE_HOUR_42), (0, render(FIVE_HOUR_42, env=self.env), ""))

    def test_a_launcher_that_cannot_be_written_does_not_stop_session_start(self):
        os.makedirs(os.path.join(self.config_dir, "purrline", "statusline"))  # A folder in the Launcher's place.
        session_start = {"hook_event_name": "SessionStart", "session_id": "s", "source": "startup"}
        run_purrline(["hook"], stdin=json.dumps(session_start).encode("utf-8"), env=self.env)
        self.assertEqual(face(render({"session_id": "s"}, env=self.env)), SLEEPY[0])

    def test_with_the_plugin_gone_the_line_is_empty(self):
        plugin = self.copy_plugin("1.0.0")
        run_purrline(["setup", "--yes"], env=self.env, program=os.path.join(plugin, "scripts", "purrline"))
        shutil.rmtree(plugin)
        self.assertEqual(self.status_line(self.settings()["statusLine"]["command"], FIVE_HOUR_42), (0, "", ""))


class PluginTest(unittest.TestCase):
    def test_every_hook_claude_code_runs_records_its_event(self):
        with open(os.path.join(ROOT, "hooks", "hooks.json"), encoding="utf-8") as f:
            wired = json.load(f)["hooks"]
        self.assertEqual(sorted(wired), sorted([
            "PostToolUseFailure", "StopFailure", "Stop", "Notification", "UserPromptSubmit", "PostToolUse",
            "SessionStart", "SessionEnd"]))
        [notification] = wired["Notification"]
        self.assertEqual(sorted(notification["matcher"].split("|")), sorted([
            "permission_prompt", "idle_prompt", "elicitation_dialog", "elicitation_url_dialog"]))
        config_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, config_dir)
        env = {"PATH": os.environ.get("PATH", ""), "HOME": EMPTY_HOME, "PURRLINE_NOW": str(NOW),
               "CLAUDE_CONFIG_DIR": config_dir, "CLAUDE_PLUGIN_ROOT": ROOT}
        for event, groups in wired.items():
            for hook in (hook for group in groups for hook in group["hooks"]):
                # The way Claude Code runs it: through a shell, the plugin's folder in CLAUDE_PLUGIN_ROOT.
                given = {"hook_event_name": event, "session_id": event, "notification_type": "idle_prompt"}
                result = subprocess.run(hook["command"], shell=True, input=json.dumps(given).encode("utf-8"), env=env,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""), event)
        for event in ("Stop", "Notification", "SessionStart"):
            self.assertEqual(face(render({"session_id": event}, env={"CLAUDE_CONFIG_DIR": config_dir})), SLEEPY[0],
                             event)


if __name__ == "__main__":
    unittest.main()
