"""Writing a file whole at once."""
import os


def write_whole(path, content, mode=None, durable=False):
    """Put content (bytes) in path at once, so a reader never sees it half written.

    mode: its permissions. Until they are set, and when none are given, only its owner can read it: settings.json
    may hold secrets. durable: on the disk before it takes path's place, so a power cut can't leave it empty.
    Whatever fails, no copy is left behind.
    """
    temporary = "%s.%d.purrline.tmp" % (path, os.getpid())
    try:
        os.remove(temporary)  # Left by an earlier run that died with the same process id.
    except FileNotFoundError:
        pass
    try:
        with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(content)
            if durable:
                f.flush()
                os.fsync(f.fileno())
        if mode is not None:
            os.chmod(temporary, mode)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.remove(temporary)
        except OSError:
            pass
        raise
