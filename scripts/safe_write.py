"""Atomic text/bytes writes that replace symlinks instead of following them."""
import os
import tempfile
from pathlib import Path


def _mode(path):
    try:
        return Path(path).stat().st_mode & 0o777
    except OSError:
        return 0o644


def write_bytes(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.is_symlink():
        raise ValueError(f"refusing to write through symlinked directory: {path.parent}")
    fd, tmp = tempfile.mkstemp(prefix=".safe-", suffix=".tmp", dir=os.fspath(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, _mode(path))
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return path


def write_text(path, text, encoding="utf-8"):
    return write_bytes(path, text.encode(encoding))
