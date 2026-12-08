"""Writing a file whole at once."""
import os


def write_whole(path, content, mode=None):
    """Put content (bytes) in path at once, so a reader never sees it half written. mode: its permissions."""
    temporary = "%s.%d.purrline.tmp" % (path, os.getpid())
    with open(temporary, "wb") as f:
        f.write(content)
    if mode is not None:
        os.chmod(temporary, mode)
    os.replace(temporary, path)
