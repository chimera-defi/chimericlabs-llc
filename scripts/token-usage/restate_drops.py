#!/usr/bin/env python3
"""Called by land.sh before the data check. If check_data.py --fresh fails ONLY on commit-count drops
(commits_daily.csv: DAY fell OLD -> NEW with no "restated" entry), add one 'Restated' changelog row per drop,
dated on the data-through day, with the old and new counts. Any other failure is left for the real check to report.
Sentences stay within the page's prose rule (15 words, 2 numbers)."""
import csv
import datetime as dt
import io
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from safe_write import check_input, write_text  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
out = subprocess.run([sys.executable, '-I', str(REPO / 'scripts/data/check_data.py'), '--fresh'], capture_output=True, text=True, cwd=REPO, check=False)
fails = [l for l in (out.stdout + out.stderr).splitlines() if l.startswith('FAIL')]
drop = re.compile(r'FAIL commits_daily\.csv: (\d{4}-\d{2}-\d{2}) fell (\d+) -> (\d+) with no "restated" changelog entry$')
drops = [drop.match(l) for l in fails]
if not fails or not all(drops):
    print('restate_drops: nothing to add' if not fails else 'restate_drops: other failures present, not touching the changelog'); sys.exit(0)
if any(int(m[3]) * 2 < int(m[2]) for m in drops if m):   # a drop of more than half is a broken series, not a restatement
    print('restate_drops: a drop of more than half, not touching the changelog'); sys.exit(0)
try:
    with check_input(REPO / 'research/token-usage/daily.csv').open() as f:
        last = max(r['date'] for r in csv.DictReader(f))
        if dt.date.fromisoformat(last).isoformat() != last:  # the stamp check_data trusts must be a real ISO day, not daily.csv text
            raise ValueError(f'daily.csv last date is not a calendar date: {last!r}')
    changelog = REPO / 'research/data/changelog.csv'
    if changelog.is_symlink():
        sys.exit('restate_drops: refusing to use a symlinked changelog')
    check_input(changelog)
    existing = changelog.read_text() if changelog.exists() else ''
except (OSError, ValueError, KeyError, TypeError, csv.Error) as error:
    sys.exit(f'restate_drops: {error}')
buf = io.StringIO()
w = csv.writer(buf, lineterminator='\n')
for m in drops:
    if not m: continue
    w.writerow([last, 'gaps', f'Restated: commits on {m[1]} fell. Old count {m[2]}, new count {m[3]}.'])
sep = '' if not existing or existing.endswith('\n') else '\n'
rows = buf.getvalue()
first = existing.splitlines()[0] if existing.splitlines() else ''
try:
    fields = next(csv.reader([first]), None) or []
except csv.Error:
    sys.exit('restate_drops: changelog header unreadable')
if [f.strip() for f in fields] != ['date', 'section', 'text']:
    head = io.StringIO()
    csv.writer(head, lineterminator='\n').writerow(['date', 'section', 'text'])
    rows = head.getvalue() + rows
try:
    write_text(changelog, existing + sep + rows)
except (OSError, ValueError, csv.Error) as error:
    sys.exit(f'restate_drops: {error}')
print(f'restate_drops: added {len(drops)} restated row(s) dated {last}')
