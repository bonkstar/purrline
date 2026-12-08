"""What the hooks record about each session, for the Mascot's Reactions.

One small file per fact, in purrline's folder under sessions/: <session>.error holds when the last
Error happened, <session>.waiting since when Claude has waited for the user. Hooks of one event run in
parallel, so a fact is only ever written whole or removed, never read, changed and written back.
"""
import hashlib
import os
import re

from purrline.paths import folder

FACTS = ("error", "waiting")
KEEP_FOR = 7 * 86400  # Seconds a file stays untouched before a starting session cleans it up.
_SAFE_ID = re.compile(r"[A-Za-z0-9_-]{1,100}")


def _path(environ, session_id, fact):
    # A session id goes into a file name: anything but plain letters, digits, - and _ is hashed first.
    name = session_id if _SAFE_ID.fullmatch(session_id) else hashlib.sha256(session_id.encode("utf-8")).hexdigest()
    return os.path.join(folder(environ), "sessions", "%s.%s" % (name, fact))


def read(environ, session_id):
    """{fact: when}, for the facts recorded for this session. Nothing (no session, a bad file) is no fact."""
    out = {}
    if not isinstance(session_id, str) or not session_id:
        return out
    for fact in FACTS:
        try:
            with open(_path(environ, session_id, fact), encoding="utf-8") as f:
                out[fact] = int(f.read())
        except (OSError, ValueError):
            pass
    return out


def record(environ, session_id, fact, when, keep=False):
    """Record that fact happened at when. keep: an earlier time already recorded stays."""
    path = _path(environ, session_id, fact)
    if keep and os.path.exists(path):
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temporary = "%s.%d.tmp" % (path, os.getpid())
    with open(temporary, "w", encoding="utf-8") as f:
        f.write(str(when))
    os.replace(temporary, path)  # Whole at once: the line never reads it half written.


def clear(environ, session_id, fact):
    try:
        os.remove(_path(environ, session_id, fact))
    except FileNotFoundError:
        pass


def forget(environ, session_id):
    """Everything recorded for a session that has ended."""
    for fact in FACTS:
        clear(environ, session_id, fact)


def clean_up(environ, current):
    """Remove files left untouched for KEEP_FOR: sessions that never said they ended, half-written files."""
    where = os.path.join(folder(environ), "sessions")
    try:
        names = os.listdir(where)
    except OSError:
        return
    for name in names:
        try:
            path = os.path.join(where, name)
            if os.stat(path).st_mtime < current - KEEP_FOR:
                os.remove(path)
        except OSError:
            pass
