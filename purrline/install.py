"""Setup and remove: make purrline Claude Code's status line, and put back the one there was.

Only the statusLine entry of Claude Code's settings.json changes; every other setting stays as it is.
Without --yes, each says what it would do and changes nothing.
"""
import argparse
import json
import os

from purrline import launcher
from purrline.files import write_whole
from purrline.paths import claude_folder, folder

REMOVE_COMMAND = "/purrline:remove"


class Refusal(Exception):
    """Why nothing was changed, for the user."""


def _settings_path(environ):
    return os.path.join(claude_folder(environ), "settings.json")


def _backup_path(environ):
    """The status line there was before setup: {"statusLine": entry}, or {} when there was none."""
    return os.path.join(folder(environ), "statusline-before-purrline.json")


def _read_json(path):
    """The JSON object in path, {} when there is no file. Anything else is refused: never overwrite what can't be read."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeError) as e:
        raise Refusal("purrline couldn't read %s (%s), so it changed nothing." % (path, e))
    try:
        value = json.loads(text) if text.strip() else {}
    except ValueError as e:
        raise Refusal("%s isn't valid JSON (%s), so purrline changed nothing. Fix it, then try again." % (path, e))
    if not isinstance(value, dict):
        raise Refusal("%s doesn't hold a JSON object, so purrline changed nothing." % path)
    return value


def _write_json(path, value):
    path = os.path.realpath(path)  # A symlinked settings.json (say, from a dotfiles folder) stays a symlink.
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        mode = os.stat(path).st_mode & 0o7777
    except FileNotFoundError:
        mode = None
    # Whole at once: Claude Code never reads it half written.
    write_whole(path, (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8"), mode, durable=True)


def _describe(entry):
    command = entry.get("command") if isinstance(entry, dict) else None
    return "command: %s" % command if isinstance(command, str) else json.dumps(entry, ensure_ascii=False)


def _is_ours(entry, environ):
    return isinstance(entry, dict) and entry.get("command") == launcher.command(environ)


def setup(environ, yes):
    path, backup_path = _settings_path(environ), _backup_path(environ)
    settings = _read_json(path)
    current = settings.get("statusLine")
    already_ours = _is_ours(current, environ)
    purrline_entry = {"type": "command", "command": launcher.command(environ), "refreshInterval": 1}
    if already_ours:
        purrline_entry = dict(current, **purrline_entry)  # Keys added to it by hand (padding, say) stay.
    if current == purrline_entry:
        launcher.refresh(environ)
        return "purrline is already your status line. Nothing to do."
    replaces_other = "statusLine" in settings and not already_ours
    if not yes:
        return "Setup would:\n%s\nNothing has changed yet." % "\n".join(
            "- " + step for step in _setup_steps(environ, settings, already_ours, replaces_other))
    # The status line there is now is saved, or that there is none. Only purrline's own, from an earlier
    # setup, isn't: the one saved then stays.
    if not already_ours or not os.path.exists(backup_path):
        _write_json(backup_path, {"statusLine": settings["statusLine"]} if replaces_other else {})
    launcher.refresh(environ)
    settings["statusLine"] = purrline_entry
    _write_json(path, settings)
    return ("Done: purrline is your status line, set in %s.\n%s puts back what you had before.\n"
            "If it doesn't show within a few seconds, restart Claude Code." % (path, REMOVE_COMMAND))


def _setup_steps(environ, settings, already_ours, replaces_other):
    """What setup would do, in words, step by step."""
    path, backup_path = _settings_path(environ), _backup_path(environ)
    if replaces_other:
        return ["save your status line now (%s) in %s, so %s can put it back" % (
            _describe(settings["statusLine"]), backup_path, REMOVE_COMMAND),
            "make purrline your status line in %s, refreshed every second" % path]
    if not already_ours:
        return ["note that you have no status line now (%s would leave none)" % REMOVE_COMMAND,
                "make purrline your status line in %s, refreshed every second" % path]
    # purrline's own entry, changed since setup: the line saved then is what remove would put back.
    backup = _read_json(backup_path)
    saved = ("keep the status line you had before purrline (%s), saved in %s, so %s can put it back" % (
        _describe(backup["statusLine"]), backup_path, REMOVE_COMMAND) if "statusLine" in backup
        else "note that you had no status line before purrline (%s would leave none)" % REMOVE_COMMAND)
    return ["set purrline's status line in %s back to refreshing every second (other keys in it stay)" % path, saved]


def remove(environ, yes):
    path, backup_path = _settings_path(environ), _backup_path(environ)
    settings = _read_json(path)
    if not _is_ours(settings.get("statusLine"), environ):
        if "statusLine" not in settings:
            return "You have no status line, so there is nothing to remove."
        return "purrline isn't your status line now (%s), so remove left it alone." % _describe(settings["statusLine"])
    backup = _read_json(backup_path)
    restores = "statusLine" in backup
    if not yes:
        after = ("put back your status line from before setup (%s)" % _describe(backup["statusLine"]) if restores
                 else "leave no status line, as before setup")
        return "Remove would:\n- %s, in %s\nNothing has changed yet." % (after, path)
    if restores:
        settings["statusLine"] = backup["statusLine"]
    else:
        del settings["statusLine"]
    _write_json(path, settings)
    try:
        os.remove(backup_path)
    except OSError:
        pass  # A backup left behind is harmless: the next setup saves the status line there is then.
    if restores:
        return "Done: your status line is back to the one from before setup (%s)." % _describe(backup["statusLine"])
    return "Done: purrline's status line is gone, and you have none, as before setup."


def main(argv, environ):
    parser = argparse.ArgumentParser(prog="purrline " + argv[0])
    parser.add_argument("--yes", action="store_true", help="make the change (without it: only say what it would be)")
    args = parser.parse_args(argv[1:])
    try:
        print((setup if argv[0] == "setup" else remove)(environ, args.yes))
    except Refusal as refusal:
        print(refusal)
        return 1
    except OSError as e:  # settings.json is written last, whole at once: a failure before leaves it as it was.
        print("purrline couldn't write %s (%s), so your status line is as it was." % (
            e.filename or "a file", e.strerror or e))
        return 1
    return 0
