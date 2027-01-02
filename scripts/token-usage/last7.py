#!/usr/bin/env python3 -I
"""Rebuild handoff/last7.json and last7_daily.csv: the last 7 complete UTC days before data_through.
Claude comes from claude_daily_dim.csv, Codex totals from codex_daily_corrected.csv, fresh/output split from codex_daily_split.csv. Aggregates only.
usage: last7.py HANDOFF_DIR [OUT_DIR]   (OUT_DIR defaults to HANDOFF_DIR)"""
import csv
import io
import json
import re
import sys
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from safe_write import check_input, write_text  # noqa: E402

H = Path(sys.argv[1]) if len(sys.argv) > 1 else sys.exit('usage: last7.py HANDOFF_DIR [OUT_DIR]')
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else H
try:
    through = check_input(H/'data_through.txt').read_text().strip()
except (OSError, ValueError) as error:
    sys.exit(f'last7: {error}')
try:
    t = datetime.fromisoformat(through)
    t = t.replace(tzinfo=UTC) if t.tzinfo is None else t.astimezone(UTC)
    today = t.date()
    days = [(today - timedelta(days=n)).isoformat() for n in range(7, 0, -1)]
except (ValueError, OverflowError) as error:
    sys.exit(f'last7: data_through.txt is not a usable ISO date: {through[:60]!r} ({error})')
partial = today.isoformat()


def cache_read_weight(model):
    m = (model or '').lower()
    if 'fable' in m: return Decimal('.025')
    if re.search(r'(?:opus|sonnet)-5[-.]5(?!\d)', m): return Decimal('.05')
    return Decimal('.1')


def csv_rows(name):
    try:
        return list(csv.DictReader(check_input(H / name).open()))
    except (OSError, ValueError, csv.Error) as error:
        sys.exit(f'last7: {error}')

try:
    claude = defaultdict(lambda: {'fresh_input': 0, 'output': 0, 'cache_write': 0, 'cache_read': 0, 'weighted': Decimal(0)})
    for r in csv_rows('claude_daily_dim.csv'):
        if r['model'] == '<synthetic>': continue
        c = claude[r['date']]
        for col in ('input', 'output', 'cache_creation', 'cache_read'):
            if int(r[col]) < 0: raise ValueError(f'negative {col} {r["date"]} {r["model"]}')
        c['fresh_input'] += int(r['input']); c['output'] += int(r['output'])
        c['cache_write'] += int(r['cache_creation']); c['cache_read'] += int(r['cache_read'])
        c['weighted'] += int(r['input']) + int(r['cache_creation']) + int(r['output']) + cache_read_weight(r['model'])*int(r['cache_read'])
    codex = defaultdict(lambda: {'fresh_input': 0, 'cached_input': 0, 'output': 0})
    for r in csv_rows('codex_daily_split.csv'):
        c = codex[r['date']]
        for col in ('fresh_input', 'output'):
            if int(r[col]) < 0: raise ValueError(f'negative {col} {r["date"]}')
        c['fresh_input'] += int(r['fresh_input']); c['output'] += int(r['output'])
    # Own-token totals come from the corrected series the daily table and the main chart use; the event-date split only supplies fresh and output.
    corrected = {r['date']: int(r['own_tokens_corrected']) for r in csv_rows('codex_daily_corrected.csv')}
    for d, v in corrected.items():
        if v < 0: raise ValueError(f'negative own_tokens_corrected {d}')
except (KeyError, ValueError, TypeError) as error:
    sys.exit(f'last7: bad input row: {error}')
for d, x in codex.items():
    if d not in corrected: raise SystemExit(f'codex_daily_corrected.csv has no row for {d}')
    if d in corrected: x['cached_input'] = max(0, corrected[d] - x['fresh_input'] - x['output'])
# Complete days whose Codex sessions all ended in usage_limit_exceeded (checked in ~/.codex/sessions: 11 such errors on 22 and 23 Nov, no usage; Codex stayed out on 24 Nov). Zero is real here even with no later Codex day.
KNOWN_CODEX_ZERO = {'2026-11-22', '2026-11-23', '2026-11-24'}
for d in days:
    # A Codex day with no rows is a real zero (e.g. 2026-11-05..07, every session hit usage_limit_exceeded) only when the corrected series has no usage that day and later Codex days exist, or lists that day explicitly at 0 (Codex out since 28 Nov: no later day will come).
    if d not in claude or (d not in codex and d not in KNOWN_CODEX_ZERO and corrected.get(d) != 0 and (corrected.get(d, 0) or not any(x > d for x in codex))):
        sys.exit(f'last7: no Claude or Codex data for complete day {d}; refresh the inputs first')

head = ['date', 'complete_day', 'claude_fresh_input', 'claude_output', 'claude_cache_write', 'claude_cache_read', 'claude_weighted', 'codex_fresh_input', 'codex_output', 'codex_cached_input', 'codex_total_own']
rows = []
for d in days + [partial]:
    c, x = claude.get(d), codex.get(d, {'fresh_input': 0, 'cached_input': 0, 'output': 0} if d in days else None)
    if c is None or x is None: continue
    flag = 'yes' if d in days else f'partial (data through {t:%H:%M}Z)'
    rows.append([d, flag, c['fresh_input'], c['output'], c['cache_write'], c['cache_read'], round(c['weighted']),
                 x['fresh_input'], x['output'], x['cached_input'], x['fresh_input'] + x['cached_input'] + x['output']])
buf = io.StringIO()
w = csv.writer(buf); w.writerow(head); w.writerows(rows)
write_text(OUT/'last7_daily.csv', buf.getvalue())

body = [r for r in rows if r[1] == 'yes']
s = lambda i: sum(r[i] for r in body)
doc = {
    'data_through': through,
    'window': f'{days[0]}..{days[-1]} (last 7 complete UTC days)',
    'partial_today': partial,
    # Weighted total rounds once over the week (not a sum of rounded days), as check_v5 recomputes it.
    'claude': {'fresh_input': s(2), 'output': s(3), 'cache_write': s(4), 'cache_read': s(5), 'weighted': int(Decimal(sum(claude[d]['weighted'] for d in days)).to_integral_value()),
               'weighting': 'input+cache_write+output+cache_read*0.05 (opus/sonnet-5.5; 0.025 fable; 0.1 other)',
               'source': 'data_refresh/claude_daily_dim.csv'},
    'codex': {'fresh_input': s(7), 'cached_input': s(9), 'output': s(8), 'total_own': s(10),
              'weighted': 'NOT_ESTABLISHED (no published Codex cache weights)',
              'source': 'codex_daily_corrected.csv totals (as the daily table); fresh and output from codex_daily_split.csv, cache is the remainder'},
}
write_text(OUT/'last7.json', json.dumps(doc, indent=1))
print('last7', doc['window'], 'claude weighted', doc['claude']['weighted'], 'codex own', doc['codex']['total_own'])
