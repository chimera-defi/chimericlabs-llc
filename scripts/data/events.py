#!/usr/bin/env python3 -I
"""Write research/data/events.csv (date,label,kind,source): the only event list the Tokens over Time chart reads.
usage: events.py HANDOFF_DIR      (refresh.sh step 4d, before the build). No network, no model calls.
Rows with source 'raw: ...' are DERIVED every run: first day each Claude model has tokens in claude_daily_dim.csv (only models whose total reaches 1M own tokens),
and first/last day each Codex model appears in codex_session_files.csv (>= 200 session files). 'last' is dropped if the model is still in use.
Every other row (kind tooling | policy | plan) is kept as is: the source column holds a URL, or 'unsourced: ...' when none is on record.
A plan-price row needs a URL; the check fails the run otherwise."""
import csv, datetime as dt, io, re, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from safe_write import check_input, read_rows as rd, refuse_symlinked_parent, write_text  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / 'research/data/events.csv'
def _run():
    H = Path(sys.argv[1])
    nice = lambda m: re.sub(r'(\d)-(\d)', r'\1.\2', m.removeprefix('claude-')).replace('-', ' ').title()

    claude_first, claude_tot = {}, defaultdict(int)
    for r in rd(check_input(H / 'claude_daily_dim.csv')):
        try:
            own = int(r['input']) + int(r['output'])
        except (TypeError, ValueError, KeyError):
            continue
        mcol = r.get('model')
        dcol = r.get('date')
        if mcol is None or dcol is None:
            continue
        if own > 0:
            claude_first[mcol] = min(claude_first.get(mcol, '9'), r['date']); claude_tot[mcol] += own
    codex = {}
    for r in rd(check_input(H / 'codex_session_files.csv')):
        if r.get('model') is None:
            continue
        first_ts, last_ts = r.get('first_ts') or '', r.get('last_ts') or ''
        if not first_ts or not last_ts: continue
        first, last = first_ts[:10], last_ts[:10]
        try:
            dt.date.fromisoformat(first); dt.date.fromisoformat(last)
        except ValueError:
            continue
        a = codex.setdefault(r['model'], [first, last, 0])
        a[0] = min(a[0], first); a[1] = max(a[1], last); a[2] += 1
    if codex:
        end = max(a[1] for a in codex.values()); start = min(a[0] for a in codex.values())   # a model already in use on the first data day has no known start

    rows = []
    for m, d in claude_first.items():
        if claude_tot[m] >= 1_000_000 and not m.startswith('claude-haiku-4'):
            rows.append((d, nice(m) + ' first appears', 'model', 'raw: claude_daily_dim.csv (first day with tokens)'))
    for m, (a, b, n) in codex.items():
        if n >= 200:
            if a != start: rows.append((a, f'Codex {m} first used', 'model', 'raw: codex_session_files.csv (first session start)'))
            if (dt.date.fromisoformat(end) - dt.date.fromisoformat(b)).days > 7:
                rows.append((b, f'Codex {m} last used', 'model', 'raw: codex_session_files.csv (last session end)'))
    if OUT.is_symlink():
        sys.exit('events: refusing symlinked events file')
    try:
        refuse_symlinked_parent(OUT)
    except ValueError as error:
        sys.exit(f'events: {error}')
    keep = [(r['date'], r['label'], r['kind'], r['source']) for r in rd(OUT) if not r['source'].startswith('raw:')] if OUT.exists() else []
    for d, label, kind, src in keep:
        assert kind in ('tooling', 'policy', 'plan'), (label, kind)
        assert kind != 'plan' or src.startswith('https://'), f'plan-price row needs a source URL: {label}'
    rows = sorted(set(rows + keep))
    buf = io.StringIO()
    w = csv.writer(buf); w.writerow(['date', 'label', 'kind', 'source']); w.writerows(rows)
    write_text(OUT, buf.getvalue())
    print(f'events.csv: {len(rows)} rows ({len(keep)} kept by hand, rest derived from raw data)')


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        _run()
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, AssertionError, csv.Error) as error:
        sys.exit(f"events: {error}")


if __name__ == "__main__":
    main()
