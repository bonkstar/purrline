"""The git HEAD of the folder Claude Code is in, read from git's own files: git itself never runs.

Running git every second would cost far more than reading one small file, and git runs programs that a folder's
own git config names.
"""
import os
import re

# More than any HEAD holds: one line, a branch's ref or a commit id.
_MOST = 4096
_BRANCH = "ref: refs/heads/"
# A reftable repository's HEAD, kept only for older gits: its real branch is elsewhere.
_REFTABLE_STUB = _BRANCH + ".invalid"
_COMMIT_ID = re.compile("[0-9a-f]{40}|[0-9a-f]{64}")  # SHA-1, or SHA-256


def head(data):
    """{"branch": name}, {"commit": id} on a detached HEAD, or None: no repo, or one that can't be read or is odd.

    Found from workspace.current_dir (else cwd) upward, as git finds it.
    """
    workspace = data.get("workspace")
    folder = workspace.get("current_dir") if isinstance(workspace, dict) else None
    if not (isinstance(folder, str) and folder):
        folder = data.get("cwd")
    # Claude Code sends whole paths; any other would be read from wherever purrline happens to run.
    if not (isinstance(folder, str) and os.path.isabs(folder)):
        return None
    try:
        git_dir = _git_dir(os.path.normpath(folder))
        return None if git_dir is None else _read_head(os.path.join(git_dir, "HEAD"))
    except (OSError, ValueError):  # ValueError: a null byte in a path, or a file that isn't UTF-8.
        return None


def _git_dir(folder):
    """The git folder of the repo holding folder: its .git folder, or where its .git file points, or None."""
    while True:
        dot_git = os.path.join(folder, ".git")
        if os.path.isdir(dot_git):
            return dot_git
        if os.path.isfile(dot_git):
            return _linked(dot_git)
        parent = os.path.dirname(folder)
        if parent == folder:
            return None
        folder = parent


def _linked(dot_git):
    """Where a .git file points ("gitdir: <path>", from its own folder): a worktree's or a submodule's git folder."""
    line = _first_line(dot_git)
    if not line.startswith("gitdir: "):
        return None
    return os.path.join(os.path.dirname(dot_git), line[len("gitdir: "):])


def _read_head(path):
    line = _first_line(path)
    if line.startswith(_BRANCH) and line != _REFTABLE_STUB:
        return {"branch": line[len(_BRANCH):]} if len(line) > len(_BRANCH) else None
    return {"commit": line} if _COMMIT_ID.fullmatch(line) else None


def _first_line(path):
    with open(path, "rb") as f:
        text = f.read(_MOST).decode("utf-8")
    return (text.splitlines() or [""])[0].rstrip()
