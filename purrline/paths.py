"""Where purrline keeps its files. Imported by the hooks too, so it stays tiny."""
import os


def claude_folder(environ):
    """Claude Code's own folder: CLAUDE_CONFIG_DIR when its config lives elsewhere, else ~/.claude.

    Always a full path: the Launcher's path in settings.json is run from whatever folder a project is in.
    """
    home = environ.get("HOME") or os.path.expanduser("~")
    configured = environ.get("CLAUDE_CONFIG_DIR")
    if not configured:
        return os.path.join(home, ".claude")
    if configured == "~" or configured.startswith("~/"):
        configured = home + configured[1:]
    return os.path.abspath(configured)


def folder(environ):
    """purrline's folder, inside Claude Code's."""
    return os.path.join(claude_folder(environ), "purrline")
