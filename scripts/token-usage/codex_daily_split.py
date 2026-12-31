"""Per-day Codex own tokens split (fresh input, cached input, output, reasoning) from token_count deltas; fork-safe; dedup by session id (keep most events). Output: analysis/codex_daily_split.csv
Also rewrites codex_daily_corrected.csv so a session that runs for days counts on the days it ran, not all on its last day."""
import collections
import csv
import glob
import io
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from transcript_lines import map_files  # noqa: E402
from safe_write import is_inside, read_rows, write_text  # noqa: E402

MAX_TRANSCRIPT_BYTES = 512 * 1024 * 1024


def parse(path):
    """Extract (sid, fork, ev) from one Codex .zst or .jsonl transcript."""
    if path.endswith('.zst'):
        proc = subprocess.Popen(['zstd', '-dc', '-q', path], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        data = bytearray()
        oversized = False
        while True:
            chunk = proc.stdout.read(1 << 20)
            if not chunk:
                break
            data += chunk
            if len(data) > MAX_TRANSCRIPT_BYTES:
                oversized = True
                proc.kill()
                break
        proc.stdout.close()
        err = proc.stderr.read() if proc.stderr else b''
        proc.wait()
        if oversized:
            raise RuntimeError(f'transcript decompresses past {MAX_TRANSCRIPT_BYTES} bytes: {path}')
        if proc.returncode:
            raise RuntimeError(f'zstd failed on {path} (exit {proc.returncode}): {err.decode("utf8", "replace").strip()[:200]}')
        data = bytes(data).decode('utf8', 'replace')
    else:
        with open(path, errors='replace') as fh:
            data = fh.read()
    sid = ''
    fork = ''
    model = ''
    ev = []
    for ln in data.split('\n'):
        if not ln:
            continue
        try:
            o = json.loads(ln)
        except Exception:
            continue
        p = o.get('payload') or {}
        if o.get('type') == 'session_meta':
            sid = p.get('id', '')
            fork = p.get('forked_from_id') or p.get('forked_from') or ''
        if o.get('type') == 'turn_context':
            model = p.get('model', model)
        if p.get('type') == 'token_count' and p.get('info'):
            u = p['info'].get('total_token_usage') or {}
            ev.append((
                o.get('timestamp', '')[:10],
                model,
                u.get('input_tokens', 0),
                u.get('cached_input_tokens', 0),
                u.get('output_tokens', 0),
                u.get('reasoning_output_tokens', 0),
                u.get('total_tokens', 0),
            ))
    return (sid, fork, ev)


def by_day(files, sess, days):
    """codex_daily_corrected.csv rows. A session's own tokens are everything after its first event (that one may hold the parent's count)."""
    own, raw, last = collections.Counter(), collections.Counter(), {}
    for r in files:
        if r['sid'] not in sess and int(r['last_total'] or 0) >= int(last.get(r['sid'], {}).get('last_total') or 0):
            last[r['sid']] = r
    for r in last.values():   # ended before the split starts: one day each, as before
        day, total = r['last_ts'][:10], int(r['last_total'] or 0)
        own[day] += total - int(r['first_total'] or 0)
        raw[day] += total
    for _, ev in sess.values():
        raw[ev[0][0]] += ev[0][6]
        for a, b in zip(ev, ev[1:]):
            used = max(0, b[6] - a[6])
            own[b[0]] += used
            raw[b[0]] += used
    return [[d, own[d], raw[d]] for d in sorted(set(own) | set(raw) | set(days))]


def main():
    h = os.path.expanduser('~/.codex')
    since = sys.argv[1] if len(sys.argv) > 1 else '2026-10-18'
    keep = {}
    try:
        rows = read_rows('analysis/codex_files.csv')
    except (OSError, ValueError, csv.Error) as error:
        sys.exit(f'codex_daily_split: {error}')
    for r in rows:
        if 'last_ts' not in r or 'file' not in r:
            sys.exit('codex_daily_split: analysis/codex_files.csv needs file and last_ts columns')
        if r['last_ts'][:10] >= since:
            keep.setdefault(r['file'], r)
    paths = {}
    for f in (
        glob.glob(h + '/archived_sessions/*.zst')
        + glob.glob(h + '/sessions/**/*.jsonl', recursive=True)
        + glob.glob(h + '/sessions/**/*.zst', recursive=True)
    ):
        b = os.path.basename(f)
        if b in keep and is_inside(h, f):
            paths[b] = f
    # Keep dict insertion order so first wins on event-count ties.
    paths_list = list(paths.values())
    sess = {}
    for res in map_files('codex_daily_split', paths_list, parse):
        if not res:
            continue
        sid, fork, ev = res
        if not ev:
            continue
        if sid not in sess or len(ev) > len(sess[sid][1]):
            sess[sid] = (fork, ev)
    totals = collections.defaultdict(lambda: [0, 0, 0, 0, 0, set()])
    for sid, (fork, ev) in sess.items():
        prev = ev[0][2:7] if fork else (0, 0, 0, 0, 0)
        for i, e in enumerate(ev):
            if fork and i == 0:
                continue
            d = [max(0, a - b) for a, b in zip(e[2:7], prev)]
            prev = e[2:7]
            if e[0] < since:
                continue
            x = totals[(e[0], e[1])]
            x[0] += d[0] - d[1]
            x[1] += d[1]
            x[2] += d[2]
            x[3] += d[3]
            x[4] += d[4]
            x[5].add(sid)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow('date,model,sessions,fresh_input,cached_input,output,reasoning_output_(included_in_output?),total_tokens'.split(','))
    for (day, m), x in sorted(totals.items()):
        w.writerow([day, m, len(x[5]), x[0], x[1], x[2], x[3], x[4]])
    write_text('analysis/codex_daily_split.csv', buf.getvalue())
    fixed = by_day(rows, sess, [r['date'] for r in read_rows('codex_daily_corrected.csv')])
    write_text('codex_daily_corrected.csv', '\n'.join(','.join(map(str, r)) for r in [['date', 'own_tokens_corrected', 'raw_final_cumulative'], *fixed]) + '\n')
    print(len(sess), 'sessions')


if __name__ == '__main__':
    main()
