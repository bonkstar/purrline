"""Where purrline keeps its files. Imported by the hooks too, so it stays tiny."""
import os


def folder(environ):
    """purrline's folder: under CLAUDE_CONFIG_DIR when Claude Code's config lives elsewhere, else ~/.claude."""
    claude = environ.get("CLAUDE_CONFIG_DIR") or os.path.join(environ.get("HOME") or os.path.expanduser("~"), ".claude")
    return os.path.join(claude, "purrline")
