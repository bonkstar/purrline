"""Where purrline keeps its files. Imported by the hooks too, so it stays tiny."""
import os


def claude_folder(environ):
    """Claude Code's own folder: CLAUDE_CONFIG_DIR when its config lives elsewhere, else ~/.claude."""
    return environ.get("CLAUDE_CONFIG_DIR") or os.path.join(environ.get("HOME") or os.path.expanduser("~"), ".claude")


def folder(environ):
    """purrline's folder, inside Claude Code's."""
    return os.path.join(claude_folder(environ), "purrline")
