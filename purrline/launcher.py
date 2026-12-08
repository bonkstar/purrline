"""The Launcher: Claude Code's status line command, a tiny script in purrline's folder.

The plugin's folder moves on every update, and the statusLine setting can't follow it (ADR 0004). So the
Launcher holds where the plugin is now, and runs it from there. Setup writes it, and the SessionStart hook
rewrites it when the plugin has moved.
"""
import os
import shlex

from purrline.files import write_whole
from purrline.paths import folder

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # This copy of the plugin.


def path(environ):
    return os.path.join(folder(environ), "statusline")


def command(environ):
    """The statusLine command that runs the Launcher."""
    return shlex.quote(path(environ))


def _script(root):
    program = shlex.quote(os.path.join(root, "scripts", "purrline"))
    return (
        "#!/bin/sh\n"
        "# purrline's status line. purrline rewrites this file when its plugin folder moves (on every update).\n"
        "[ -f %s ] || exit 0  # The plugin is gone: an empty line.\n"
        "exec python3 %s \"$@\"\n" % (program, program)
    )


def refresh(environ):
    """Point the Launcher at this copy of the plugin, unless it already does."""
    target, script = path(environ), _script(ROOT)
    try:
        with open(target, encoding="utf-8") as f:
            if f.read() == script:
                return
    except OSError:
        pass
    os.makedirs(os.path.dirname(target), exist_ok=True)
    write_whole(target, script.encode("utf-8"), 0o755)  # Whole at once: sessions start side by side.
