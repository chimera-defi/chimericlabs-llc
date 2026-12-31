#!/usr/bin/env python3 -I
"""Daily series for the four non-additive sources (Grok log, Benchmark, Router, Task runs).
The page build keeps only their lifetime totals (data.json nonadditive[]); this writes the per-day rows as
research/token-usage/nonadditive_daily.json so the page can plot them. Never added into hero totals.
Every series uses the same row: [date, requests, input, cached, output]; input INCLUDES cached (cached is a subset).
usage: nonadditive_daily.py HANDOFF_DIR OUT_JSON [DATA_JSON]
  DATA_JSON (optional) is checked: per-series input+output must equal its nonadditive[] raw total, else exit 1."""
import csv, datetime, json, re, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from safe_write import check_input, write_text  # noqa: E402

_DATE = re.compile(r'\d{4}-\d{2}-\d{2}')

def _run():
    H, OUT = Path(sys.argv[1]), Path(sys.argv[2])
    DATA = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    rd = lambda f: [r for r in csv.DictReader(check_input(H/f).open()) if r['date']]

    def validate(source, rows):
        bad = []
        for r in rows:
            try:
                ok = _DATE.fullmatch(r['date']) and datetime.date.fromisoformat(r['date'])
            except (ValueError, TypeError):
                ok = None
            if not ok:
                bad.append(f"{source} {r['date']!r}: not a YYYY-MM-DD date")
            fields = {'grok_requests_daily.csv': ('requests', 'prompt_tokens', 'cached_prompt_subset', 'completion_tokens'),
                      'dispatchbench_requests_daily.csv': ('requests', 'input', 'cached_subset', 'output'),
                      'delegate_router_daily.csv': ('invocations', 'wrapper_input_tokens', 'wrapper_output_tokens'),
                      'server_task_runs_daily.csv': ('runs', 'input', 'cached_input', 'output')}[source]
            for c in fields:
                if int(r[c]) < 0:
                    bad.append(f"{source} {r['date']}: negative {c}")
            if source == 'grok_requests_daily.csv' and int(r['cached_prompt_subset']) > int(r['prompt_tokens']):
                bad.append(f"{source} {r['date']}: cached_prompt_subset exceeds prompt_tokens")
            # agy CLI rows report fresh input with cache reads separate, so cached_subset can exceed input.
            if source == 'dispatchbench_requests_daily.csv' and r.get('cli') != 'agy' and int(r['cached_subset']) > int(r['input']):
                bad.append(f"{source} {r['date']}: cached_subset exceeds input")
            if source == 'server_task_runs_daily.csv':
                if r['agent'] not in ('claude', 'codex', 'swarm'):
                    bad.append(f"{source} {r['date']}: unknown agent {r['agent']!r}")
                if r['agent'] in ('codex', 'swarm') and int(r['cached_input']) > int(r['input']):
                    bad.append(f"{source} {r['date']}: cached_input exceeds input")
        if bad:
            raise ValueError('; '.join(bad))
        return rows

    def fold(rows, f):
        acc = defaultdict(lambda: [0, 0, 0, 0])
        for r in rows:
            for i, x in enumerate(f(r)): acc[r['date']][i] += x
        return [[d, *v] for d, v in sorted(acc.items())]

    # Benchmark lifetime totals use reported input + output. Preserve separate
    # agy reads without counting them as a subset of fresh input.
    agy_reads = defaultdict(int)

    def benchmark(r):
        cached = int(r['cached_subset'])
        if r.get('cli') == 'agy':
            agy_reads[r['date']] += cached
            cached = 0
        return int(r['requests']), int(r['input']), cached, int(r['output'])

    SERIES = [
        ('Grok log', 'OVERLAPS', 'grok_requests_daily.csv',
         lambda r: (int(r['requests']), int(r['prompt_tokens']), int(r['cached_prompt_subset']), int(r['completion_tokens']))),
        ('Benchmark', 'OVERLAPS', 'dispatchbench_requests_daily.csv', benchmark),
        ('Router', 'ESTIMATE', 'delegate_router_daily.csv',
         lambda r: (int(r['invocations']), int(r['wrapper_input_tokens']), 0, int(r['wrapper_output_tokens']))),
        # Claude task rows report input without cache reads, Codex rows with them; fold both to input-including-cached.
        ('Task runs', 'SUBSET', 'server_task_runs_daily.csv',
         lambda r: (int(r['runs']), int(r['input']) + int(r['cached_input']) if r['agent'] == 'claude' else int(r['input']),
                    int(r['cached_input']), int(r['output']))),
    ]
    series = [{'name': n, 'tag': t, 'source': s, 'fields': ['date', 'requests', 'input', 'cached', 'output'], 'rows': fold(validate(s, rd(s)), f)}
              for n, t, s, f in SERIES]
    if agy_reads:
        next(s for s in series if s['name'] == 'Benchmark')['agy_cache_reads_outside_input'] = dict(sorted(agy_reads.items()))
    empty = [s['name'] for s in series if not s['rows']]
    if empty:
        sys.exit('nonadditive_daily: no rows for ' + ', '.join(empty))
    out = {'schema': 'nonadditive-daily-v1',
           'through': max(r[0] for s in series for r in s['rows']),
           'note': 'input includes cached. Series overlap the additive lanes or each other and are never summed into totals.',
           'series': series}
    bad = []
    if DATA:
        raw = {x['name']: x['raw'] for x in json.loads(check_input(DATA).read_text())['nonadditive']}
        for s in series:
            got = sum(r[2] + r[4] for r in s['rows'])
            if raw.get(s['name']) != got: bad.append(f"{s['name']}: daily {got} != data.json {raw.get(s['name'])}")
    if bad: sys.exit('MISMATCH ' + '; '.join(bad))
    write_text(OUT, json.dumps(out, separators=(',', ':')) + '\n')
    for s in series: print(f"{s['name']}: {len(s['rows'])} days {s['rows'][0][0]}..{s['rows'][-1][0]}")


def main():
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    try:
        _run()
    except (OSError, ValueError, KeyError, TypeError, IndexError, csv.Error) as error:
        sys.exit(f"nonadditive_daily: {error}")


if __name__ == "__main__":
    main()
