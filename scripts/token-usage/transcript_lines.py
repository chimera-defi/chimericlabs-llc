"""Stream complete transcript scans, including compressed archives."""
import os
import subprocess
import sys


def map_files(name, paths, parse, jobs=8):
    """Use the private per-file cache when TOKEN_USAGE_SRC provides it; else parse lazily."""
    src = os.path.expanduser(os.environ.get("TOKEN_USAGE_SRC", "~/claude-usage-audit"))
    if src not in sys.path:
        sys.path.append(src)
    try:
        from token_cache import map_files as cached
    except ModuleNotFoundError as exc:
        if exc.name != "token_cache":
            raise
        return (parse(path) for path in paths)
    return cached(name, paths, parse, jobs)


def lines(path):
    with open(path, 'rb') as source:
        if path.endswith('.zst'):
            with subprocess.Popen(['zstd', '-dc'], stdin=source, stdout=subprocess.PIPE) as proc:
                yield from proc.stdout
            if proc.returncode:
                raise RuntimeError(f'zstd failed on a transcript (exit {proc.returncode})')
        else:
            yield from source
        # A cold scan exceeds the service memory target even with streaming.
        if hasattr(os, 'posix_fadvise'):
            try:
                os.posix_fadvise(source.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
            except OSError:
                pass  # Some filesystems reject this optional hint.


def text_lines(path):
    errors = 'replace' if path.endswith('.zst') else 'ignore'
    for line in lines(path):
        yield line.decode('utf8', errors)
