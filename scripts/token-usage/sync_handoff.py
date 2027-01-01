#!/usr/bin/env python3 -I
"""Copy freshly produced csv/txt datasets from the acquisition tree into the page's handoff/ folder.
Only files that already exist in handoff/ are replaced (same name), so the folder's set of inputs never grows by accident.
Hand-written files (SOURCES.md, notes, mac_codexbar*, the cost file, headline_counts.json) are never touched.
usage: sync_handoff.py ACQ_DIR HANDOFF_DIR"""
import csv, io, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from safe_write import check_input, write_bytes  # noqa: E402

ACQ, H = (Path(sys.argv[1]), Path(sys.argv[2])) if len(sys.argv) > 2 else sys.exit('usage: sync_handoff.py ACQ_DIR HANDOFF_DIR')
ACQ_ROOT = ACQ.resolve()
SUBDIRS = ['.', 'data_refresh', 'ledger', 'commits', 'loc', 'models', 'eth2']
def safe_source(path):
    try:
        check_input(path)
    except ValueError:
        return False
    return path.is_file() and path.resolve().is_relative_to(ACQ_ROOT)
def safe_target(path):
    try:
        check_input(path)
        return True
    except ValueError:
        return False
NEVER = {'headline_counts.json', 'costs'+'_ledger.csv', 'LIFETIME_TOKENS_DAILY_20261029.csv', 'commits.csv', 'commits_daily.csv',
         'commits_actor_daily.csv', 'last7_daily.csv', 'claude_daily_best.csv', 'mac_codexbar.csv'}
RENAME = {'codex_files.csv': 'codex_session_files.csv'}  # acquisition name -> handoff name
changed = []

def merge_dim(old, new):
    """Claude prunes old transcripts, so a fresh export loses early days. Per date keep the larger copy; fresh wins ties."""
    def split(b):
        reader = csv.DictReader(io.StringIO(b.decode()))
        rows = list(reader); out = {}
        for r in rows: out.setdefault(r['date'], []).append(r)
        return reader.fieldnames, out
    def total(rs): return sum(int(r[k]) for r in rs if r['model'] != '<synthetic>' for k in ('input', 'output', 'cache_creation', 'cache_read'))
    cols, o = split(old); ncols, n = split(new)
    cols = list(dict.fromkeys([*(cols or []), *(ncols or [])]))
    if not cols: return new
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=list(cols), lineterminator='\n'); w.writeheader()
    for d in sorted(set(o) | set(n)):
        pick = o[d] if d in o and (d not in n or total(o[d]) > total(n[d])) else n[d]
        w.writerows(pick)
    return buf.getvalue().encode()
for sub in SUBDIRS:
    for src in sorted((ACQ/sub).glob('*')):
        if not safe_source(src) or src.suffix not in ('.csv', '.txt') or src.name in NEVER or src.name.startswith('mac_codexbar'): continue
        dst = H/RENAME.get(src.name, src.name)
        if not safe_target(dst) or not dst.is_file(): continue
        data = src.read_bytes()
        if dst.name == 'claude_daily_dim.csv':
            try:
                data = merge_dim(dst.read_bytes(), data)
            except (OSError, ValueError, KeyError, TypeError, IndexError, csv.Error) as error:
                sys.exit(f'sync_handoff: {error}')
        if dst.read_bytes() != data:
            write_bytes(dst, data); changed.append(dst.name)
extra = [(ACQ/'analysis'/'codex_daily_split.csv', H/'codex_daily_split.csv'),
          (ACQ/'analysis'/'codex_files.csv', H/'codex_session_files.csv')]
extra += [(src, H/'other_sources'/src.name) for src in sorted((ACQ/'other_sources').glob('*.csv'))]
for src, dst in extra:
    if safe_source(src) and safe_target(dst) and dst.is_file() and dst.read_bytes() != src.read_bytes():
        write_bytes(dst, src.read_bytes()); changed.append(str(dst.relative_to(H)))
print('synced', len(changed), 'files:', ', '.join(changed))
