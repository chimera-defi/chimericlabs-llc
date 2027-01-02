"""Per-day Codex own tokens split (fresh input, cached input, output, reasoning) from token_count deltas; fork-safe; one row set per rollout file, plain or compressed. Output: analysis/codex_daily_split.csv
Also rewrites codex_daily_corrected.csv so a session that runs for days counts on the days it ran, not all on its last day."""
import collections
import csv
import glob
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from transcript_lines import map_files, text_lines  # noqa: E402
from safe_write import is_inside, read_rows, write_text  # noqa: E402


def thread(name):
    """A rollout's own id, from its file name: a sub-agent's file also carries its parent's session id."""
    return re.sub(r'\.jsonl(\.zst)?$', '', os.path.basename(name))


def parse(path):
    """Extract (thread, fork, ev) from one Codex .zst or .jsonl transcript."""
    fork = ''
    model = ''
    ev = []
    for ln in text_lines(path):   # line by line: one session file can pass 1 GB
        if '"session_meta"' not in ln and '"turn_context"' not in ln and '"token_count"' not in ln:
            continue
        try:
            o = json.loads(ln)
        except Exception:
            continue
        if not isinstance(o, dict):
            continue
        p = o.get('payload') if isinstance(o.get('payload'), dict) else {}
        if o.get('type') == 'session_meta':
            fork = p.get('forked_from_id') or p.get('forked_from') or ''
        if o.get('type') == 'turn_context':
            pm = p.get('model')
            if isinstance(pm, str):
                model = pm
        info = p.get('info')
        if p.get('type') == 'token_count' and isinstance(info, dict) and info:
            u = info.get('total_token_usage') if isinstance(info.get('total_token_usage'), dict) else {}
            num = lambda v: v if isinstance(v, (int, float)) else 0
            ts = o.get('timestamp') if isinstance(o.get('timestamp'), str) else ''
            ev.append((
                ts[:10],
                model,
                num(u.get('input_tokens')),
                num(u.get('cached_input_tokens')),
                num(u.get('output_tokens')),
                num(u.get('reasoning_output_tokens')),
                num(u.get('total_tokens')),
            ))
    return (thread(path), fork, ev)


def by_day(files, sess, days):
    """codex_daily_corrected.csv rows. A session's own tokens are everything after its first event (that one may hold the parent's count)."""
    own, raw, last = collections.Counter(), collections.Counter(), {}
    for r in files:
        tid = thread(r['file'])
        if tid not in sess and int(r['last_total'] or 0) >= int(last.get(tid, {}).get('last_total') or 0):
            last[tid] = r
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
        if not r['file'] or not isinstance(r['last_ts'], str) or not r['last_ts']:
            sys.exit('codex_daily_split: analysis/codex_files.csv needs non-empty file and last_ts values')
        for col in ('last_total', 'first_total'):
            try:
                int(r[col] or 0)
            except (KeyError, ValueError):
                sys.exit(f'codex_daily_split: analysis/codex_files.csv needs numeric {col}')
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
    try:
        corr = read_rows('codex_daily_corrected.csv')
    except (OSError, ValueError, csv.Error) as error:
        sys.exit(f'codex_daily_split: {error}')
    if any('date' not in r for r in corr):
        sys.exit('codex_daily_split: codex_daily_corrected.csv needs a date column')
    fixed = by_day(rows, sess, [r['date'] for r in corr])
    write_text('codex_daily_corrected.csv', '\n'.join(','.join(map(str, r)) for r in [['date', 'own_tokens_corrected', 'raw_final_cumulative'], *fixed]) + '\n')
    print(len(sess), 'sessions')


if __name__ == '__main__':
    main()
