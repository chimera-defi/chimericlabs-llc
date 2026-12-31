#!/usr/bin/env python3 -I
"""Advisor tokens per UTC day and model, from Claude transcripts (read-only). The usage-audit csvs skip these:
a message's usage.iterations holds `advisor_message` rows (a second model reading the whole chat) that the top-level usage omits.
usage: advisor_scan.py OUT_CSV [SINCE_YYYY-MM-DD]   columns: date,model,calls,input,cache_write,cache_read,output
One row per unique message id + requestId (forks and resumes copy lines; the first file wins). Aggregates only: no names, paths or ids leave this script."""
import csv, glob, io, json, os, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'token-usage'))
from transcript_lines import lines, map_files
from safe_write import is_inside, write_text  # noqa: E402


ROOT = os.path.expanduser('~/.claude/projects')
OUT_CSV = sys.argv[1] if len(sys.argv) > 1 else sys.exit('usage: advisor_scan.py OUT_CSV [SINCE_YYYY-MM-DD]')
SINCE = sys.argv[2] if len(sys.argv) > 2 else '2026-07-01'


def scan(path):
    out = []
    for line in lines(path):
        if b'advisor_message' not in line: continue
        try: d = json.loads(line)
        except Exception: continue
        if not isinstance(d, dict): continue
        m = d.get('message') if isinstance(d.get('message'), dict) else {}
        ts = d.get('timestamp') if isinstance(d.get('timestamp'), str) else ''
        usage = m.get('usage') if isinstance(m.get('usage'), dict) else {}
        iterations = usage.get('iterations') if isinstance(usage.get('iterations'), list) else []
        for i, it in enumerate(iterations):
            if isinstance(it, dict) and it.get('type') == 'advisor_message':
                num = lambda v: v if isinstance(v, (int, float)) else 0
                cc = num(it.get('cache_creation_input_tokens'))
                model = it.get('model') if isinstance(it.get('model'), str) else '?'
                mid = m.get('id') if isinstance(m.get('id'), str) else ''
                rid = d.get('requestId') if isinstance(d.get('requestId'), str) else ''
                out.append((mid + '|' + rid + f'#{i}', ts[:10], model,
                            num(it.get('input_tokens')), cc, num(it.get('cache_read_input_tokens')), num(it.get('output_tokens'))))
    return out


if __name__ == '__main__':
    files = sorted(f for f in glob.glob(ROOT + '/**/*.jsonl', recursive=True) + glob.glob(ROOT + '/**/*.jsonl.zst', recursive=True) if is_inside(ROOT, f))
    seen, agg = set(), defaultdict(lambda: [0, 0, 0, 0, 0])
    for rows in map_files('advisor_calls', files, scan):
        for key, day, model, i, cw, cr, o in rows:
            if day < SINCE or key in seen: continue
            seen.add(key); a = agg[(day, model)]
            a[0] += 1; a[1] += i; a[2] += cw; a[3] += cr; a[4] += o
    buf = io.StringIO()
    w = csv.writer(buf); w.writerow('date,model,calls,input,cache_write,cache_read,output'.split(','))
    for (day, model), a in sorted(agg.items()): w.writerow([day, model, *a])
    write_text(OUT_CSV, buf.getvalue())
    print(f'{len(files)} transcripts, {len(seen)} advisor calls, {min((k[0] for k in agg), default="-")}..{max((k[0] for k in agg), default="-")}')
