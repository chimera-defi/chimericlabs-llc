"""Stream complete transcript scans, including compressed archives."""
import os
import re
import subprocess
import sys


def map_files(name, paths, parse, jobs=8):
    """Use the private per-file cache when TOKEN_USAGE_SRC provides it; else parse lazily."""
    src = os.path.expanduser(os.environ.get("TOKEN_USAGE_SRC", "~/claude-usage-audit"))
    if src not in sys.path:
        sys.path.append(src)
    try:
        from token_cache import map_files as cached
    except ImportError:
        return (parse(path) for path in paths)
    return cached(name, paths, parse, jobs)


def transcripts(root):
    """Every transcript under root, sorted; a file that exists both plain and compressed counts once, as the plain one."""
    found = {os.path.join(d, fn) for d, _, fns in os.walk(root) for fn in fns if fn.endswith(('.jsonl', '.jsonl.zst'))}
    return sorted(p for p in found if not (p.endswith('.zst') and p[:-4] in found))


def lines(path):
    with open(path, 'rb') as source:
        if path.endswith('.zst'):
            with subprocess.Popen(['zstd', '-dc'], stdin=source, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
                yielded = False
                for raw in proc.stdout:
                    yielded = True
                    yield raw
                err = proc.stderr.read().decode('utf8', 'replace') if proc.stderr else ''
                proc.wait()
            if proc.returncode and (not yielded or re.search(r'premature end|corruption|checksum|Read error|Decoding error|Src size|truncat', err)):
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
    errors = 'replace'
    for line in lines(path):
        yield line.decode('utf8', errors)
