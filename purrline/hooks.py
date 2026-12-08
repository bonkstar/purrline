"""Claude Code hooks: each records what just happened, for the Mascot's Reactions (ADR 0001). As a session starts, they
also keep the Launcher (ADR 0004) and the Plugin settings (ADR 0005) up to date.

Runs on every tool call, so it stays tiny: it prints nothing (some events would add any output to
Claude's context) and always exits 0 (some events would show Claude the error).
"""
import json
import os
import sys

from purrline import state
from purrline.clock import now

# Notifications that mean Claude needs the user.
WAITING_NOTICES = ("permission_prompt", "idle_prompt", "elicitation_dialog", "elicitation_url_dialog")


def handle(event, environ, current):
    """Record what the hook event means for its session."""
    session, name = event.get("session_id"), event.get("hook_event_name")
    if not isinstance(session, str) or not session:
        return

    def waiting():
        # Waiting since the first sign of it: a later one (an idle reminder) doesn't restart a delay.
        state.record(environ, session, "waiting", current, keep=True)

    def working():
        state.clear(environ, session, "waiting")

    if name == "PostToolUseFailure" and not event.get("is_interrupt"):
        state.record(environ, session, "error", current)
        working()
    elif name == "StopFailure":
        state.record(environ, session, "error", current)
        waiting()
    elif name == "Stop":
        waiting()
    elif name == "Notification" and event.get("notification_type") in WAITING_NOTICES:
        waiting()
    elif name in ("UserPromptSubmit", "PostToolUse"):
        working()
    elif name == "SessionStart":
        state.clean_up(environ, current)
        if event.get("source") != "compact":
            # A fresh or resumed session waits for the user; compacting happens mid-turn too.
            waiting()
        from purrline import launcher, plugin_settings  # Only here: the other hooks run on every tool call.

        # Changes in /plugin reach a session's hooks from its start (ADR 0005); an update moved the plugin, and
        # the status line follows it. Last, each on its own, so a file that can't be written costs nothing else.
        keep_ups = [launcher.refresh]
        if event.get("source") not in ("clear", "compact"):
            # Not a session running on: its Plugin settings may be older than those of one started since.
            keep_ups.insert(0, plugin_settings.save)
        for keep_up in keep_ups:
            try:
                keep_up(environ)
            except Exception:
                pass
    elif name == "SessionEnd":
        state.forget(environ, session)


def main():
    try:
        event = json.loads(sys.stdin.buffer.read() or b"{}")
        if isinstance(event, dict):
            handle(event, os.environ, now())
    except Exception:  # Never a word to Claude: a Reaction missed is better than a hook error.
        pass
    return 0
