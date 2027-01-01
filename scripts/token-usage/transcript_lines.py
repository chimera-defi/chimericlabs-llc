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


ZSTD_MAGIC = 0xFD2FB528


def frame_end(source, size):
    """Byte offset after one complete zstd frame at the current position, or None."""
    magic = source.read(4)
    if len(magic) < 4:
        return None
    magic = int.from_bytes(magic, 'little')
    if 0x184D2A50 <= magic <= 0x184D2A5F:
        length = source.read(4)
        if len(length) < 4:
            return None
        end = source.tell() + int.from_bytes(length, 'little')
        return end if end <= size else None
    if magic != ZSTD_MAGIC:
        return None
    head = source.read(1)
    if not head:
        return None
    desc = head[0]
    fcs = desc >> 6
    single = (desc >> 5) & 1
    if not single and len(source.read(1)) < 1:
        return None
    skip = (0, 1, 2, 4)[desc & 3] + ((1 if single else 0) if fcs == 0 else (2, 4, 8)[fcs - 1])
    if len(source.read(skip)) < skip:
        return None
    while True:
        header = source.read(3)
        if len(header) < 3:
            return None
        word = int.from_bytes(header, 'little')
        last, block_type, block_size = word & 1, (word >> 1) & 3, word >> 3
        if block_type == 3:
            return None
        pos = source.tell() + (block_size if block_type in (0, 2) else 1)
        if pos > size:
            return None
        source.seek(pos)
        if last:
            break
    if (desc >> 2) & 1:
        if source.tell() + 4 > size:
            return None
        source.seek(4, 1)
    return source.tell()


def has_later_frame(source):
    """True if bytes after the leading valid frames contain another complete frame."""
    source.seek(0, 2)
    size = source.tell()
    pos = 0
    while True:
        source.seek(pos)
        end = frame_end(source, size)
        if end is None:
            break
        pos = end
    if pos == 0:
        return True
    magic = b'\x28\xb5\x2f\xfd'
    while pos < size:
        source.seek(pos)
        chunk = source.read(1 << 16)
        if not chunk:
            break
        idx = chunk.find(magic)
        while idx >= 0:
            source.seek(pos + idx)
            if frame_end(source, size) is not None:
                return True
            idx = chunk.find(magic, idx + 1)
        pos += len(chunk) - 3 if len(chunk) > 3 else len(chunk)
    return False


def lines(path):
    with open(path, 'rb') as source:
        if path.endswith('.zst'):
            try:
                proc = subprocess.Popen(['zstd', '-dc'], stdin=source, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            except FileNotFoundError:
                raise RuntimeError('zstd failed on a transcript (zstd not found)') from None
            with proc:
                yielded = False
                for raw in proc.stdout:
                    yielded = True
                    yield raw
                err = proc.stderr.read().decode('utf8', 'replace') if proc.stderr else ''
                proc.wait()
            if proc.returncode and (not yielded or re.search(r'premature end|corruption|checksum|Read error|Decoding error|Src size|truncat', err) or has_later_frame(source)):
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
