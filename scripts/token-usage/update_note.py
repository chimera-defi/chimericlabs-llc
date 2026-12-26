#!/usr/bin/env python3 -I
"""Write handoff/update_note.json: what changed since the last update, as lines keyed by the page section that shows them (commits, changes, gaps). Numbers are computed from files.
usage: update_note.py OLD_DATA_JSON NEW_DATA_JSON DAILY_CSV WEEKLY_LIMIT_CSV OUT_JSON CHANGELOG_CSV [DIM_CSV]
OLD_DATA_JSON is the previously published data.json (git show origin/main:research/token-usage/data.json).
Commit and token totals are summed from daily.csv rows (landed = non-merge, on main, copies collapsed); the old totals
come from the old data.json 'daily' rows, so both sides use one definition. Pace comes from the weekly sample's sampled_at.
Dated events a person decided (cuts applied, test results, restated days) live in research/data/changelog.csv (date,section,text) and are
shown for 10 days; no figure is typed into this script."""
import datetime as dt
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from safe_write import check_input, load_json, read_rows, write_text  # noqa: E402

args = sys.argv[1:]
def utc(value):
    t = dt.datetime.fromisoformat(value)
    return t.replace(tzinfo=dt.UTC) if t.tzinfo is None else t.astimezone(dt.UTC)


def _run():
    old_p, new_p, daily_p, weekly_p, changelog_p = (check_input(p) for p in (args[0], args[1], args[2], args[3], args[5]))
    dim_p = check_input(args[6]) if len(args) > 6 else None
    old, new = load_json(old_p), load_json(new_p)
    rows = read_rows(daily_p)
    wk = read_rows(weekly_p)[-1]
    log = read_rows(changelog_p)
    adv = [r for r in read_rows(dim_p) if r['entrypoint'] == 'advisor'] if dim_p else []
    o, n = old['daily'], new['daily']
    d0, d1 = old['data_through'][:10], new['data_through'][:10]
    # daily.csv runs to today's UTC date (DAILY_THROUGH) while this runs before the build, so data.json can lag by the days since the last build:
    # The CSV may have newer days. Its date prefix must match data.json.
    dn = [r['date'] for r in n]
    assert [r['date'] for r in rows][:len(dn)] == dn and all(r['date'] > dn[-1] for r in rows[len(dn):]), 'daily.csv and data.json disagree'
    def tot(daily, col): return sum(int(r[col]) for r in daily)
    c = lambda x: f'{x/1000:.1f}K' if x >= 1000 else str(x); b = lambda x: f'{x/1e9:.1f}B'
    t0, t1 = tot(o, 'tokens_total'), tot(rows, 'tokens_total')
    notes = {'commits': [], 'changes': [], 'gaps': []}   # each line goes to the page section it belongs to
    notes['commits'].append(f"Landed commits, on the main branch only: {c(tot(o,'commits_landed'))} then, {c(tot(rows,'commits_landed'))} now.")
    if d1 != d0: notes['changes'].append(f"Data now runs to {d1}, from {d0}.")   # same day: nothing to say; the page already shows the data date
    rec = [(r['date'], int(r['tokens_claude'])) for r in rows if r['claude_token_status'] == 'recovered']
    cm = new.get('claude_measured', {}).get('from')   # first fully measured Claude day; the page quotes the earlier part alone
    early = sum(v for day, v in rec if cm and day < cm)
    total = sum(v for _, v in rec)
    split = f": {b(early)} before {dt.date.fromisoformat(cm):%-d %b}, {b(total - early)} since" if 0 < early < total else ''
    notes['gaps'] += [
      f"Tokens, all providers, with recovered days: {b(t0)} then, {b(t1)} now.",
      f"That total includes {b(total)} Claude tokens from days when all Claude records were recovered{split}.",
    ]
    read = utc(wk['sampled_at']).strftime('%Y-%m-%d %H:%M:%S UTC') if wk.get('sampled_at') else wk['date']   # the reading time, so the number is not mistaken for end of day
    notes['changes'].append(f"Weekly limit: {wk['percent_used']}% used, read {read}.")
    if wk.get('sampled_at'):
        now, reset = utc(wk['sampled_at']), utc(wk['week_reset'])
        gone = 1 - (reset - now) / dt.timedelta(days=7)
        if 0.05 <= gone <= 1:   # just after a reset the ratio is noise; a stale reset date is a bug, so say nothing rather than a wrong pace
            notes['changes'].append(f"Week gone: {gone*100:.0f}%. Pace: {int(wk['percent_used'])/100/gone:.1f}x the limit's.")
    # the partial last day is marked on the chart's last bar ("so far"), not in a note
    if adv:
        a = sum(int(r['input']) + int(r['output']) for r in adv if r['date'] > (dt.date.fromisoformat(d1) - dt.timedelta(days=8)).isoformat() and r['date'] < d1)
        notes['changes'].append(f"Advisor tokens, input plus output, last 7 days: {a/1e6:.1f}M. Now in every total.")
    cut = (dt.date.fromisoformat(d1) - dt.timedelta(days=10)).isoformat()
    for r in log:
        if r['date'] >= cut: notes[r['section']].append(r['text'])   # KeyError on a missing or unknown section: fix the csv
    buf = io.StringIO()
    json.dump({'data_through': d1, 'sections': notes, 'weekly': {k: wk[k] for k in ('date', 'week_reset', 'percent_used')}}, buf, indent=1)
    write_text(args[4], buf.getvalue())
    for k, v in notes.items(): print(k + ':', *v, sep='\n  ')


def main():
    if not 6 <= len(args) <= 7:
        sys.exit(__doc__)
    try:
        _run()
    except (OSError, ValueError, KeyError, TypeError, IndexError, AssertionError) as error:
        sys.exit(f"update_note: {error}")


if __name__ == "__main__":
    main()
