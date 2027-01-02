"""Atomic text/bytes writes that replace symlinks instead of following them, and the two plain readers the scripts share."""
import csv
import datetime as dt
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import quote_from_bytes


def _mode(path):
    try:
        path = Path(path)
        if path.is_symlink():  # do not read metadata of a file outside the site through a symlink
            return 0o644
        return path.stat().st_mode & 0o777
    except OSError:
        return 0o644


def refuse_symlinked_parent(path):
    """Raise when any directory above path resolves through a symlink.

    Checking only path.parent.is_symlink() misses a symlink higher up: root/link -> outside
    with root/link/sub/file still has a real directory as its immediate parent.
    """
    raw_parent = os.fspath(Path(path).parent)
    parent = os.path.abspath(raw_parent)
    # Resolve the path as written: abspath collapses ".." before realpath would see a symlink before it.
    if os.path.realpath(raw_parent) != parent:
        raise ValueError(f"refusing to write through symlinked directory: {parent}")
    # realpath returns a symlink loop unchanged; lstat each prefix to catch loops too.
    written = Path(raw_parent)
    prefixes = [Path(parent), *Path(parent).parents,
                *(Path(*written.parts[:i]) for i in range(1, len(written.parts) + 1))]
    for prefix in prefixes:
        if prefix.is_symlink():
            raise ValueError(f"refusing to write through symlinked directory: {parent}")


def write_bytes(path, data, mode=None):
    path = Path(path)
    refuse_symlinked_parent(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    refuse_symlinked_parent(path)
    fd, tmp = tempfile.mkstemp(prefix=".safe-", suffix=".tmp", dir=os.fspath(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, _mode(path) if mode is None else mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return path


def write_text(path, text, encoding="utf-8", mode=None):
    return write_bytes(path, text.encode(encoding), mode)


def load_json(path):
    with open(check_input(path), encoding="utf-8") as f:
        return json.load(f)


def read_rows(path):
    """A CSV file as a list of dicts, one per row."""
    with open(check_input(path), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def is_inside(root, path):
    """True when path resolves inside root, following symlinks, and is not hardlinked elsewhere."""
    try:
        target = Path(path).resolve()
        if not target.is_relative_to(Path(root).resolve()):
            return False
    except (OSError, ValueError, RuntimeError):
        return False
    try:
        if not target.is_dir() and target.stat().st_nlink > 1:
            return False
    except OSError:
        pass
    return True


def check_input(path):
    """Refuse an input that is a symlink, hardlinked from elsewhere, or under a symlinked directory."""
    path = Path(path)
    if path.is_symlink():
        raise ValueError(f"refusing symlinked input: {path}")
    try:
        if not path.is_dir() and path.stat().st_nlink > 1:
            raise ValueError(f"refusing hardlinked input: {path}")
    except OSError:
        pass
    refuse_symlinked_parent(path)
    return path


def sqlite_uri(path):
    """Read-only SQLite URI with the path percent-encoded, so '?', '#' and '%' stay part of the filename."""
    path = check_input(path)
    return "file:" + quote_from_bytes(os.fsencode(str(path.resolve())), safe=b"/") + "?mode=ro"


def utc(value):
    t = dt.datetime.fromisoformat(value)
    return t.replace(tzinfo=dt.UTC) if t.tzinfo is None else t.astimezone(dt.UTC)
