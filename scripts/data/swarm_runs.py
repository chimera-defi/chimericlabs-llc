#!/usr/bin/env python3 -I
"""Export swarm runs from telemetry to research/data/: the one set of run, failure, cost and speed tables.

usage: swarm_runs.py [--db PATH] [--through YYYY-MM-DD] [--out DIR]
swarm_daily.csv     one row per UTC day, provider, model and job type; every count and cost adds up across rows
swarm_failures.csv  failed jobs per day, provider, job type and cause
swarm_speed.csv     per day, provider, model and route: whole-reply tokens a second (tps), writing tokens a second (write_tps)
                    and seconds to the first token (ttft), as research/data/README.md defines them
swarm_settings.csv  jobs per day and provider by the thinking effort and the speed they ran at
Provider names, billing, cost rules and the private lanes come from lane_bench_data.py, so the pages agree."""
import argparse
import datetime as dt
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parents[1] / 'token-usage')]
import lane_bench_data as lb  # noqa: E402
from safe_write import sqlite_uri, write_text  # noqa: E402

OUT = HERE.parents[2] / 'research/data'
TYPES = ('build', 'review', 'scan', 'plan')
CAUSES = {'restart_stopped': 'stopped by a restart', 'restart': 'stopped by a restart', 'quota': 'allowance ran out', 'rate_limit': 'rate limited',
          'noop': 'no change made', 'no_change': 'no change made', 'missing_verdict': 'no verdict', 'missing_output': 'no output', 'missing_report': 'no report',
          'timeout': 'timed out', 'provider_error': 'provider error', 'provider_retry': 'provider error', 'cancelled': 'cancelled', 'requeued': 'cancelled',
          'held': 'cancelled', 'tool_error': 'tool error', 'check_failed': 'failed a check', 'priv_report_in_diff': 'failed a check', 'key_in_diff': 'failed a check'}


def table(out, name, cols, rows):
    write_text(out / name, '\n'.join([','.join(cols)] + [','.join('' if x is None else str(x) for x in r) for r in rows]) + '\n')
    print(name, len(rows))


def model(job):
    m = lb.short_model(job['model_key']) or 'not recorded'
    return 'auto' if m.startswith('alias:') else m


def day_cost(con, billing, lanes, jobs, a, notes, readings):
    """[(job, usd)] and the basis. A plan's day is split over its jobs by tokens, so the rows add up to the plan's cost."""
    if billing == 'plan':
        usd, _ = lb.plan_cost(con, lanes[0], a, a + dt.timedelta(days=1), False)
        if not usd:
            return [None] * len(jobs), 'not recorded'
        usd, basis, _ = lb.plan_basis(con, lanes, a, a + dt.timedelta(days=1), usd, notes, readings)
        weight = [sum(j[k] or 0 for k in ('tok_in_fresh', 'tok_cache_read', 'tok_output')) for j in jobs]
        weight = weight if sum(weight) else [1] * len(jobs)
        return [usd * w / sum(weight) for w in weight], {'used': 'plan (share used)', 'floor': 'plan (at least)', 'even': 'plan (even spread)'}[basis]
    if billing == 'free':
        return [0.0] * len(jobs), 'free'
    if billing in ('unmetered', 'unpriced'):
        return [None] * len(jobs), 'not recorded'
    costs = [j['cost_usd'] for j in jobs]
    if 2 * sum(c is not None for c in costs) < len(jobs):   # same rule as lane-bench: mostly unpriced means unknown
        return [None] * len(jobs), 'not recorded'
    return costs, 'trial credit' if billing == 'trial' else 'metered'


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument('--db', type=Path, default=lb.DEFAULT_DB)
    p.add_argument('--through', default=str(dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1)))
    p.add_argument('--out', type=Path, default=OUT)
    a = p.parse_args(argv)
    con = sqlite3.connect(sqlite_uri(a.db), uri=True)
    con.row_factory = sqlite3.Row
    con.execute('begin')
    end = dt.datetime.fromisoformat(a.through) + dt.timedelta(days=1)
    notes = lb.meter_notes(a.db.parent / 'METERS.md')
    readings = lb.plan_readings(lb.READINGS, a.db.parent / 'QUOTA_LOG.tsv', end)
    daily, fails, speed, settings = [], Counter(), defaultdict(lambda: ([], [], [])), Counter()
    lb.unknown_lanes(j[0] for j in con.execute("select lane from jobs where started>=? and started<?", (
        (end - dt.timedelta(days=7)).strftime(lb.FMT), end.strftime(lb.FMT))))
    for pid, name, billing, lanes in lb.GROUPS:
        if pid in lb.PRIVATE_ONLY:
            continue
        days, seen, landed = defaultdict(list), set(), set()
        for j in con.execute(f"select * from jobs where lane in ({','.join('?' * len(lanes))}) and started<? and coalesce(model_key,'')!='nosuchmodel' order by started, id",
                             (*lanes, end.strftime(lb.FMT))):
            days[j['started'][:10]].append(dict(j))
        for day, jobs in sorted(days.items()):
            costs, basis = day_cost(con, billing, lanes, jobs, dt.datetime.fromisoformat(day), notes, readings)
            cells = defaultdict(lambda: [0] * 9 + [None])
            for j, usd in zip(jobs, costs):
                kind = j['brief_type'] if j['brief_type'] in TYPES else 'other'
                c = cells[model(j), kind]
                c[0] += 1
                c[1] += j['success'] == 1
                if kind == 'build':   # a build counts once per provider: on its first try, and on the first try that landed
                    c[2] += j['brief_id'] not in seen
                    seen.add(j['brief_id'])
                    if j['landed'] == 1:
                        c[3] += j['brief_id'] not in landed
                        landed.add(j['brief_id'])
                c[4] += (j['dur_s'] or 0) / 60
                toks = [j[k] for k in ('tok_in_fresh', 'tok_cache_read', 'tok_output')]
                if None not in toks:
                    c[5] += 1
                    for i, t in enumerate(toks, 6):
                        c[i] += t
                if usd is not None:
                    c[9] = (c[9] or 0) + usd
                for setting, value in (('effort', lb.effort_of(j)), ('speed', lb.speed_setting(j))):
                    if value:
                        settings[day, name, setting, value] += 1
                if j['success'] != 1:
                    fails[day, name, kind, CAUSES.get(j['fail_cause'], 'other')] += 1
                tier = lb.speed_tier(j)
                if tier and j['tps'] and j['tps'] > 0:
                    tps, write, ttft = speed[day, name, model(j), tier]
                    tps.append(j['tps'])
                    if j.get('write_tps'):
                        write.append(j['write_tps'])
                        if j.get('ttft_s') is not None:
                            ttft.append(j['ttft_s'])
            for (m, kind), c in sorted(cells.items()):
                daily.append([day, name, lb.KIND[billing], m, kind, *c[:4], round(c[4], 1), *c[5:9], None if c[9] is None else round(c[9], 5), basis])
    con.close()
    daily.sort(key=lambda r: r[:5])
    table(a.out, 'swarm_daily.csv', ['date', 'provider', 'billing', 'model', 'job_type', 'jobs', 'good_jobs', 'builds', 'landed_builds', 'run_minutes',
                              'jobs_with_tokens', 'tokens_fresh_in', 'tokens_cache_read', 'tokens_out', 'cost_usd', 'cost_basis'], daily)
    table(a.out, 'swarm_failures.csv', ['date', 'provider', 'job_type', 'cause', 'jobs'], [[*k, n] for k, n in sorted(fails.items())])
    table(a.out, 'swarm_settings.csv', ['date', 'provider', 'setting', 'value', 'jobs'], [[*k, n] for k, n in sorted(settings.items())])
    table(a.out, 'swarm_speed.csv', ['date', 'provider', 'model', 'route', 'runs', 'median_tps', 'p90_tps', 'write_runs', 'median_write_tps', 'p90_write_tps', 'median_ttft_s'],
          [[*k, len(tps), round(statistics.median(tps), 1), round(lb.percentile(tps, .9), 1), len(write),
            round(statistics.median(write), 1) if write else None, round(lb.percentile(write, .9), 1) if write else None,
            round(statistics.median(ttft), 2) if ttft else None] for k, (tps, write, ttft) in sorted(speed.items())])


if __name__ == '__main__':
    main()
