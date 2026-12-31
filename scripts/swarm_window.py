#!/usr/bin/env python3
"""The one way the pages sum the shared swarm tables, so a provider's number is the same wherever it shows.

The window is the last seven days in research/data/swarm_daily.csv. Lane bench, routers and the swarm-speed
article read their provider numbers from here; assets/explore/data.js does the same sums in the browser."""
import csv
import datetime as dt
import math
from collections import Counter
from pathlib import Path

from safe_write import check_input

DATA = Path(__file__).resolve().parents[1] / 'research/data'
DAYS = 7
MIN_JOBS = 10          # fewer jobs: no lane-bench row. Fewer builds: not judged
KEEP_LAND_PCT = 20.0
SPEED_MIN_N = 20
BASES = {'plan (at least)': 'floor', 'plan (even spread)': 'even', 'plan (share used)': 'used'}  # weakest first


def table(name, data=DATA):
    path = data / name
    if not path.is_file():
        return []
    with check_input(path).open(newline='') as f:
        return list(csv.DictReader(f))


def token_total(rows, column, first=''):
    """(tokens, first day with any) of one column of research/token-usage/daily.csv from the day given.
    The token page's totals leave out the recovered Claude days before claude_measured.from in data.json."""
    days = [(r['date'], int(r[column])) for r in rows if r['date'] >= first and int(r[column])]
    return sum(n for _, n in days), min((d for d, _ in days), default=first)


def window(daily):
    """(first day, last day): the last DAYS days the daily table holds."""
    last = max(r['date'] for r in daily)
    return (dt.date.fromisoformat(last) - dt.timedelta(days=DAYS - 1)).isoformat(), last


def ranked(counter):
    return [{'name': n, 'jobs': q} for n, q in sorted(counter.items(), key=lambda x: (-x[1], x[0])) if q]


def provider_rows(daily, settings, first, last):
    """{provider: its numbers from first to last}. Money comes from priced rows only, and is None when
    under half of the provider's jobs are priced."""
    total, models, paid, bases, chosen = {}, {}, {}, {}, {}
    for r in daily:
        if not first <= r['date'] <= last:
            continue
        name, jobs = r['provider'], int(r['jobs'])
        t = total.setdefault(name, Counter())
        for k in ('jobs', 'good_jobs', 'builds', 'landed_builds'):
            t[k] += int(r[k])
        t['minutes'] += float(r['run_minutes'])
        paid.setdefault(name, Counter())[r['billing']] += jobs
        if r['model'] != 'not recorded':
            models.setdefault(name, Counter())[r['model']] += jobs
        if r['cost_usd']:
            t['cost'] += float(r['cost_usd'])
            t['priced_jobs'] += jobs
            t['priced_good'] += int(r['good_jobs'])
            t['priced_landed'] += int(r['landed_builds'])
            bases.setdefault(name, set()).add(r['cost_basis'])
    for r in settings:
        if first <= r['date'] <= last:
            chosen.setdefault((r['provider'], r['setting']), Counter())[r['value']] += int(r['jobs'])
    rows = {}
    for name, t in total.items():
        known = 2 * t['priced_jobs'] >= t['jobs']
        land = round(100 * t['landed_builds'] / t['builds'], 1) if t['builds'] >= MIN_JOBS else None
        rows[name] = {
            'provider': name, 'kind': paid[name].most_common(1)[0][0], 'jobs': t['jobs'], 'good_jobs': t['good_jobs'],
            'success_pct': round(100 * t['good_jobs'] / t['jobs'], 1),
            'cents_per_good_job': round(100 * t['cost'] / t['priced_good'], 3) if known and t['priced_good'] else None,
            'good_jobs_per_running_hour': round(60 * t['good_jobs'] / t['minutes'], 1) if t['minutes'] else None,
            'build_briefs': t['builds'], 'build_lands': t['landed_builds'], 'priced_lands': t['priced_landed'],
            'land_pct': land,
            'cents_per_landed_build': round(100 * t['cost'] / t['priced_landed'], 2) if known and t['priced_landed'] else None,
            'cost_basis': next((v for k, v in BASES.items() if known and k in bases.get(name, ())), None),
            'verdict': 'Not judged' if land is None else 'Keep' if land >= KEEP_LAND_PCT else 'Drop',
            'about_lowest': False, 'models': ranked(models.get(name, {})),
            'efforts': ranked(chosen.get((name, 'effort'), {})), 'speeds': ranked(chosen.get((name, 'speed'), {})),
        }
    # a floor is not a cost, so a plan that only has one cannot be named the cheapest
    for row in about_lowest([r for r in rows.values() if r['kind'] != 'free' and r['cost_basis'] != 'floor'
                             and r['verdict'] == 'Keep' and r['cents_per_landed_build'] is not None]):
        row['about_lowest'] = True
    return rows


def about_lowest(rows):
    """The cheapest landed build, and every other whose gap to it chance alone could give (95%) for so few landings."""
    low = min(rows, key=lambda r: (r['cents_per_landed_build'], -r['build_lands'], r['provider']), default=None)
    if low is None:
        return []
    if low['cents_per_landed_build'] == 0:
        return [r for r in rows if r['cents_per_landed_build'] == 0]
    return [r for r in rows if r is low or (r['cents_per_landed_build'] > 0 and
            math.log(r['cents_per_landed_build'] / low['cents_per_landed_build'])
            < 1.96 * math.sqrt(1 / r['build_lands'] + 1 / low['build_lands']))]


def weighted_median(pairs):
    """The middle value of (value, weight) pairs; None when there is none. assets/explore/data.js does the same."""
    live = sorted((v, w) for v, w in pairs if v is not None and w > 0)
    total, seen = sum(w for _, w in live), 0
    for value, weight in live:
        seen += weight
        if seen * 2 >= total:
            return value
    return None


def speed_rows(speed, first, last):
    """One row per provider and route tier from the daily speed table: the median of each day, then the middle day,
    weighted by the runs behind it. Routes with SPEED_MIN_N runs or more; "main" marks each provider's busiest."""
    buckets = {}
    for r in speed:
        if first <= r['date'] <= last:
            buckets.setdefault((r['provider'], r['route']), []).append(r)
    rows = []
    for (name, tier), days in buckets.items():
        def middle(column, weight):
            return weighted_median((float(d[column]), int(d[weight])) for d in days if d.get(column))
        n = sum(int(d['runs']) for d in days)
        if n < SPEED_MIN_N:
            continue
        written = sum(int(d.get('write_runs') or 0) for d in days)
        measured = written >= SPEED_MIN_N
        models = Counter()
        for d in days:
            models[d['model']] += int(d['runs'])
        rows.append({'provider': name, 'tier': tier, 'model': min(models, key=lambda m: (-models[m], m)),
                     'n': n, 'median_tps': middle('median_tps', 'runs'), 'p90_tps': middle('p90_tps', 'runs'),
                     'write_n': written,
                     'write_tps': middle('median_write_tps', 'write_runs') if measured else None,
                     'write_p90': middle('p90_write_tps', 'write_runs') if measured else None,
                     'first_token_s': middle('median_ttft_s', 'write_runs') if measured else None,
                     'main': False})
    for name in {r['provider'] for r in rows}:
        max((r for r in rows if r['provider'] == name), key=lambda r: (r['n'], r['tier']))['main'] = True
    rows.sort(key=lambda r: (-(r['write_tps'] or 0), -r['median_tps'], r['provider'], r['tier']))
    return rows
