"""Reactions: the Mascot reacting to the status line data (Renderer seam) and to hook-written state (Hooks seam)."""
import json
import os
import shutil
import tempfile
import unittest

from test_renderer import NOW, PINK, RESET, render, run, run_purrline

GREEN = "\033[32m"
RED = "\033[31m"
IDLE_LOOP = [PINK + frame + RESET for frame in (
    "(=^･ω･^=)  ♪", "(=^･ω･^=) ♪ ", "(=^-ω-^=) ♫  ", "(=^･ω･^=)  ♫", "(=^･ｪ･^=) ♪ ", "(=^-ｪ-^=) z Z",
)]
IDLE = IDLE_LOOP[0]  # The Idle loop's Frame at NOW
SWEATY = PINK + "(=^;ω;^=)" + RESET
NERVOUS = PINK + "(=^°ω°^=)" + RESET
GRUMPY = PINK + "(=^ò_ó^=)" + RESET
SLEEPY = [PINK + "(=^-ω-^=)" + extra + RESET for extra in (" ", " z", " z Z")]


def idle_loop_at(at):
    return IDLE_LOOP[(at - NOW) % len(IDLE_LOOP)]


def face(line):
    """The Mascot: the line's first painted run, or with no colour, all before the gap."""
    return line[:line.index(RESET) + len(RESET)] if line.startswith("\033[") else line.split("  ")[0]


def tokens(n, percentage=None):
    return {"context_window": {"total_input_tokens": n, "used_percentage": percentage}}


def five_hour(pct, week=None):
    limits = {"five_hour": {"used_percentage": pct}}
    if week is not None:
        limits["seven_day"] = {"used_percentage": week}
    return {"rate_limits": limits}


class HighContextTest(unittest.TestCase):
    def test_sweaty_at_or_above_200k_tokens(self):
        self.assertEqual(face(render(tokens(199999))), IDLE)
        self.assertEqual(face(render(tokens(200000))), SWEATY)
        self.assertEqual(face(render(tokens(350000))), SWEATY)

    def test_a_percentage_threshold_follows_claude_code_s_used_percentage(self):
        config = {"mascot": {"reactions": {"sweaty": {"threshold": "80%"}}}}
        self.assertEqual(face(render(tokens(500000, 79.9), config=config)), IDLE)
        self.assertEqual(face(render(tokens(1000, 80), config=config)), SWEATY)
        self.assertEqual(face(render(tokens(500000, None), config=config)), IDLE)

    def test_a_count_sent_as_text_is_read_as_a_number(self):
        self.assertEqual(face(render(tokens("250000"))), SWEATY)
        config = {"mascot": {"reactions": {"sweaty": {"threshold": "80%"}}}}
        self.assertEqual(face(render(tokens(1000, "85"), config=config)), SWEATY)
        self.assertEqual(face(render(tokens(1000, "lots"), config=config)), IDLE)

    def test_no_count_no_reaction(self):
        self.assertEqual(face(render({})), IDLE)
        self.assertEqual(face(render({"context_window": None})), IDLE)


class HighUsageTest(unittest.TestCase):
    def test_nervous_while_the_5h_meter_shows_75_or_more(self):
        self.assertEqual(face(render(five_hour(74.4))), IDLE)
        self.assertEqual(face(render(five_hour(74.6))), NERVOUS)  # shown as 75%
        self.assertEqual(face(render(five_hour(100))), NERVOUS)
        self.assertEqual(face(render(five_hour(10, week=99))), IDLE)

    def test_it_can_watch_the_7d_meter_instead(self):
        config = {"mascot": {"reactions": {"nervous": {"window": "seven_day", "threshold": "50%"}}}}
        self.assertEqual(face(render(five_hour(99, week=49), config=config)), IDLE)
        self.assertEqual(face(render(five_hour(0, week=50), config=config)), NERVOUS)


class PriorityTest(unittest.TestCase):
    def test_the_highest_priority_reaction_that_is_on_shows(self):
        both = dict(tokens(250000), **five_hour(90))
        self.assertEqual(face(render(both)), SWEATY)
        config = {"mascot": {"reactions": {"nervous": {"priority": 25}}}}
        self.assertEqual(face(render(both, config=config)), NERVOUS)

    def test_a_reaction_turned_off_never_shows(self):
        config = {"mascot": {"reactions": {"sweaty": False}}}
        self.assertEqual(face(render(tokens(250000), config=config)), IDLE)


class LookTest(unittest.TestCase):
    def test_a_reaction_takes_the_mascot_s_colour_unless_it_has_its_own(self):
        config = {"mascot": {"color": "green", "extra_color": "red"}}
        self.assertEqual(face(render(tokens(250000), config=config)), GREEN + "(=^;ω;^=)" + RESET)
        config["mascot"]["reactions"] = {"sweaty": {"color": "red", "frames": [{"text": "A", "extra": "!"}]}}
        self.assertEqual(face(render(tokens(250000), config=config)), RED + "A!" + RESET)
        config["mascot"]["reactions"]["sweaty"]["extra_color"] = "green"
        self.assertEqual(face(render(tokens(250000), config=config)), RED + "A" + GREEN + "!" + RESET)

    def test_a_condition_s_frames_follow_the_clock_like_the_idle_loop(self):
        frames = [{"text": "A"}, {"text": "B", "duration": 2}]
        config = {"mascot": {"color": "", "reactions": {"sweaty": {"frames": frames}}}}
        shown = [face(render(tokens(250000), now=NOW + s, config=config)) for s in range(4)]
        self.assertEqual(shown, ["A", "B", "B", "A"])


class PreviewReactionTest(unittest.TestCase):
    def test_preview_shows_a_reaction_whatever_the_numbers(self):
        self.assertEqual(face(run(["preview", "--reaction", "grumpy"])), GRUMPY)
        self.assertEqual(face(run(["preview", "--reaction", "sweaty", "--tokens", "10"])), SWEATY)

    def test_preview_frames_shows_each_frame_of_the_reaction(self):
        lines = run(["preview", "--reaction", "sleepy", "--frames"], now=NOW + 1).splitlines()
        self.assertEqual([face(line) for line in lines], SLEEPY)

    def test_preview_frames_shows_the_reaction_the_numbers_turn_on(self):
        lines = run(["preview", "--five", "80", "--frames"]).splitlines()
        self.assertEqual([face(line) for line in lines], [NERVOUS])

    def test_preview_names_the_reactions_there_are_when_given_another(self):
        result = run_purrline(["preview", "--reaction", "happy"], config={"mascot": {"reactions": {"sweaty": False}}})
        self.assertEqual(result.returncode, 2)
        self.assertIn("--reaction: no Reaction called 'happy' (there are: grumpy, sleepy, nervous)",
                      result.stderr.decode("utf-8"))


class HooksTest(unittest.TestCase):
    """Hook events in (as Claude Code sends them on stdin), then the Mascot the line draws for that session."""

    def setUp(self):
        self.config_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.config_dir)

    def hook(self, event, at=NOW, session="session-1", **fields):
        given = dict(fields, hook_event_name=event, session_id=session, cwd="/tmp", transcript_path="/tmp/t.jsonl")
        result = run_purrline(["hook"], stdin=json.dumps(given).encode("utf-8"), now=at,
                              env={"CLAUDE_CONFIG_DIR": self.config_dir})
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))

    def face(self, at=NOW, session="session-1", config=None):
        return face(render({"session_id": session}, now=at, config=config, env={"CLAUDE_CONFIG_DIR": self.config_dir}))

    def test_grumpy_for_2_seconds_after_a_tool_fails(self):
        self.hook("PostToolUseFailure", tool_name="Bash", error="exit 1")
        self.assertEqual([self.face(NOW + s) for s in range(3)], [GRUMPY, GRUMPY, idle_loop_at(NOW + 2)])

    def test_a_user_interrupt_is_not_an_error(self):
        self.hook("PostToolUseFailure", tool_name="Bash", error="aborted", is_interrupt=True)
        self.assertEqual(self.face(), IDLE)

    def test_a_turn_ending_on_an_api_error_is_grumpy_then_sleepy(self):
        self.hook("StopFailure", error="rate_limit")
        # Sleepy's Frames count from when Claude began to wait, under grumpy.
        self.assertEqual([self.face(NOW + s) for s in range(3)], [GRUMPY, GRUMPY, SLEEPY[2]])

    def test_sleepy_from_the_turn_s_end_until_the_next_prompt(self):
        self.hook("Stop", stop_hook_active=False)
        self.assertEqual([self.face(NOW + s) for s in range(4)], SLEEPY + SLEEPY[:1])
        self.hook("UserPromptSubmit", at=NOW + 10, prompt="go on")
        self.assertEqual(self.face(NOW + 10), idle_loop_at(NOW + 10))

    def test_sleepy_while_a_permission_prompt_is_open(self):
        self.hook("Notification", notification_type="auth_success", message="ok")
        self.assertEqual(self.face(), IDLE)
        self.hook("Notification", notification_type="permission_prompt", message="Claude needs your permission")
        self.assertEqual(self.face(), SLEEPY[0])
        self.hook("PostToolUse", at=NOW + 5, tool_name="Bash")
        self.assertEqual(self.face(NOW + 5), idle_loop_at(NOW + 5))

    def test_a_new_session_waits_for_the_user_but_compacting_does_not(self):
        self.hook("SessionStart", source="startup")
        self.assertEqual(self.face(), SLEEPY[0])
        self.hook("UserPromptSubmit", prompt="hi")
        self.hook("SessionStart", source="compact")
        self.assertEqual(self.face(), IDLE)

    def test_the_waiting_delay(self):
        config = {"mascot": {"reactions": {"sleepy": {"delay": 30}}}}
        self.hook("Stop")
        self.hook("Notification", at=NOW + 20, notification_type="idle_prompt")  # still waiting since NOW
        self.assertEqual(self.face(NOW + 29, config=config), idle_loop_at(NOW + 29))
        self.assertEqual(self.face(NOW + 30, config=config), SLEEPY[0])

    def test_each_session_has_its_own_state(self):
        self.hook("Stop", session="session-1")
        self.assertEqual(self.face(session="session-2"), IDLE)
        self.assertEqual(face(render({}, env={"CLAUDE_CONFIG_DIR": self.config_dir})), IDLE)

    def run_hook(self, stdin, config_dir=None):
        return run_purrline(["hook"], stdin=stdin, env={"CLAUDE_CONFIG_DIR": config_dir or self.config_dir})

    def test_a_hook_prints_nothing_and_exits_0_whatever_it_gets(self):
        stop = json.dumps({"hook_event_name": "Stop", "session_id": "s"}).encode("utf-8")
        handle, not_a_folder = tempfile.mkstemp(dir=self.config_dir)
        os.close(handle)
        for stdin, config_dir in (
            (b"", None), (b"not json", None), (b"\xff\xfe", None), (b"[1, 2]", None), (b"null", None),
            (b'{"hook_event_name": "Stop"}', None), (b'{"hook_event_name": "Stop", "session_id": 5}', None),
            (stop, not_a_folder),  # purrline's folder can't be made
        ):
            with self.subTest(stdin=stdin, config_dir=config_dir):
                result = self.run_hook(stdin, config_dir)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))

    def test_an_odd_session_id_stays_inside_purrline_s_folder(self):
        for session in ("../../escape", "a/b", "x" * 500, "ünï cödé"):
            with self.subTest(session=session):
                self.hook("Stop", session=session)
                self.assertEqual(self.face(session=session), SLEEPY[0])
        sessions = os.path.join(self.config_dir, "purrline", "sessions")
        for where, _, names in os.walk(self.config_dir):
            for name in names:
                self.assertEqual(where, sessions, name)

    def test_a_session_s_state_goes_when_it_ends(self):
        self.hook("StopFailure", error="server_error")
        self.hook("SessionEnd", reason="prompt_input_exit")
        self.assertEqual(self.face(), IDLE)
        self.assertEqual(os.listdir(os.path.join(self.config_dir, "purrline", "sessions")), [])

    def test_state_older_than_a_week_is_cleaned_up_when_a_session_starts(self):
        self.hook("Stop", session="old")
        self.hook("Stop", session="recent")
        sessions = os.path.join(self.config_dir, "purrline", "sessions")
        eight_days_ago = NOW - 8 * 86400
        for name in os.listdir(sessions):
            if name.startswith("old."):
                os.utime(os.path.join(sessions, name), (eight_days_ago, eight_days_ago))
        self.hook("SessionStart", session="new", source="startup")
        self.assertEqual(self.face(session="old"), IDLE)
        self.assertEqual(self.face(session="recent"), SLEEPY[0])
