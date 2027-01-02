#!/usr/bin/env python3
"""Lane bench data: the shared swarm tables in research/data/ -> research/lane-bench/data.json.

usage: lane_bench_data.py [--out PATH] [--data DIR] [--private PATH] [--now 2026-12-22T08:00Z] [--db PATH]
The public file comes from the tables alone (swarm_window.py, the same sums the routers page shows).
--private also writes a full 48-hour per-provider and per-job object for a private page, from telemetry.db and
the METERS.md beside it, read-only; PATH must lie outside the repository. Any failure exits 1 and writes nothing.
The provider names, billing and plan cost rules here are also what scripts/data/swarm_runs.py exports with.
"""
import argparse
import datetime as dt
import json
import os
import re
import sqlite3
import statistics
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from safe_write import check_input, sqlite_uri, write_text  # noqa: E402
import swarm_window as sw  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
DEFAULT_DB = Path.home() / ".sessions/launcher-ledger/swarm/telemetry.db"
DEFAULT_OUT = REPO / "research/lane-bench/data.json"
FMT = "%Y-%m-%dT%H:%MZ"
HOURS = 48
MIN_JOBS = sw.MIN_JOBS
# (id, name, billing, telemetry lanes). billing: plan | payg | trial | free | unmetered | unpriced (a plan with no recorded price)
GROUPS = [
    ("fireworks", "Fireworks", "plan", ["fireworks"]),
    ("opencode-go", "OpenCode Go", "plan", ["godeepseek"]),
    ("vercel", "Vercel", "plan", ["vercel"]),
    ("commandcode", "Command Code", "plan", ["commandcode"]),
    ("opendesign", "OpenDesign", "plan", ["opendesign"]),
    ("omp", "OMP", "plan", ["omp"]),
    ("codex", "Codex", "unpriced", ["codex"]),
    ("devin", "Devin", "plan", ["devin", "devinhaiku", "devinsonnet", "devinopus"]),
    ("deepseek-paid", "DeepSeek paid (Zen)", "payg", ["deepseek"]),
    ("prime-paid", "Prime Paid", "payg", ["primepaid"]),
    ("claude-haiku", "Claude API (Haiku)", "payg", ["apihaiku"]),
    ("claude-large", "Claude API (larger models)", "payg", ["apiopus", "apisonnet", "apifable"]),
    ("claude-haiku-plan", "Claude plan (Haiku)", "unmetered", ["haiku"]),
    ("hamster", "Hamster", "trial", ["hamster"]),
    ("savant-subq", "Savant + SubQ", "unmetered", ["savant", "savantgo", "subq"]),
    ("prime-free", "Prime Free", "free", ["prime"]),
    ("opencode-free", "OpenCode Free", "free", ["free"]),
    ("hy4-free", "Hy4 Free", "free", ["hy4free"]),
    ("flyrouter-free", "FlyRouter Free", "free", ["flyrouter"]),
    ("mimo-free", "MiMo Free", "free", ["mimofree"]),
    ("muse-ember-free", "Muse Ember Free", "free", ["museember"]),
    ("nemotron-free", "Nemotron Free", "free", ["nemolite"]),
    ("iceman-free", "Iceman Free", "free", ["iceman"]),
    ("flint-free", "Flint Free", "free", ["flint"]),
    ("nemosuper-free", "Nemotron Super Free", "free", ["nemosuper"]),
    ("bigpickle-free", "Big Pickle Free", "free", ["bigpickle"]),
    ("grok", "Grok", "unpriced", ["grok"]),
]
PRIVATE_ONLY = {"claude-large", "claude-haiku-plan"}  # in the private object only; the public page leaves them out
KIND_ORDER = ["plan", "pay as you go", "trial credit", "free"]
KIND = {"plan": "plan", "payg": "pay as you go", "trial": "trial credit", "free": "free",
        "unmetered": "pay as you go", "unpriced": "plan"}
# Meter windows that cap a plan, and the days of the monthly price each one stands for. Shorter windows
# (5 hours, a day) only pace the work, so they are left out.
ALLOWANCE_DAYS = {"pass": 30, "monthly": 30, "weekly7d": 7, "weekly": 7}
# A week's limit as a share of the month's, where the provider's usage page shows both. Else 7/30.
WEEK_SHARE = {"commandcode": 0.5}
RAN_OUT = 0.995
MAX_GAP = dt.timedelta(hours=6)  # readings that stop earlier than this before the window end do not cover it
READINGS = Path(__file__).resolve().parent / "plan_readings.txt"
TYPE_CODE = {"build": "b", "review": "r", "scan": "s", "plan": "p"}
PUBLIC_ROW_KEYS = ("provider", "kind", "jobs", "good_jobs", "success_pct", "cents_per_good_job",
                   "good_jobs_per_running_hour", "write_tps", "tokens_per_s", "speed_route", "speed_runs", "build_briefs", "build_lands",
                   "land_pct", "cents_per_landed_build", "cost_basis", "verdict", "about_lowest",
                   "models", "efforts", "speeds")


class Incomplete(Exception):
    """The run cannot produce a complete, correct file; the published file stays."""


def parse(text):
    return dt.datetime.strptime(text, FMT)


def med(values, digits):
    return round(statistics.median(values), digits) if len(values) >= MIN_JOBS else None


def plan_cost(con, lane, a, u, strict):
    """USD spent on a plan lane in [a, u): each price row applies from its ts until the next; the first from a.
    Only price rows before the window end count. strict: raise when the prices cover less than the window."""
    hist = [(parse(ts), usd) for ts, usd in con.execute(
        "select ts, plan_usd from lane_hist where lane=? and plan_usd>0 and ts<? order by ts", (lane, u.strftime(FMT)))]
    usd, periods, covered = 0.0, [], 0.0
    for i, (t, price) in enumerate(hist):
        s = a if i == 0 else max(t, a)  # the first known price applies from the window start
        e = min(hist[i + 1][0], u) if i + 1 < len(hist) else u
        if e <= s:
            continue
        hrs = (e - s).total_seconds() / 3600
        usd += price * hrs / 720
        covered += hrs
        if periods and periods[-1]["usd_month"] == price:
            periods[-1]["hours"] = round(periods[-1]["hours"] + hrs, 1)
        else:
            periods.append({"usd_month": price, "hours": round(hrs, 1)})
    hours = (u - a).total_seconds() / 3600
    if strict and covered < hours - 0.01:
        raise Incomplete(f"{lane}: plan price in force covers {covered:.1f} of {hours:g} hours (missing price)")
    return usd, periods


def metered_use(readings, a, u):
    """(share of the allowance used in [a, u), whether the readings cover it to the end) from [(time, used fraction)],
    or None without a reading in the window. The levels at both ends lie on a line between the readings around them.
    A reset starts again from zero; a single reading that dips and recovers is a glitch."""
    pts = [p for i, p in enumerate(readings)
           if not (0 < i < len(readings) - 1 and p[1] < readings[i - 1][1] <= readings[i + 1][1])]
    inside = [p for p in pts if a <= p[0] <= u]
    if not inside:
        return None
    before, after = [p for p in pts if p[0] < a], [p for p in pts if p[0] > u]
    last = inside[0][1]
    if before and before[-1][1] <= last:
        (t0, f0), (t1, f1) = before[-1], inside[0]
        last = f0 + (f1 - f0) * ((a - t0) / (t1 - t0))
    elif before:
        last = 0.0
    used = 0.0
    for _, frac in inside:
        used += frac - last if frac >= last else frac
        last = frac
    end = inside[-1][0]
    if after and after[0][1] > last:
        used += (after[0][1] - last) * ((u - end) / (after[0][0] - end))
    return used, bool(after) or last >= RAN_OUT or u - end <= MAX_GAP


def plan_readings(path, go_log, until):
    """{(lane, window): [(time, used fraction)]} from the hand-read file and the hourly OpenCode Go log
    ("12-22 01:00Z", then the 5-hour, weekly and monthly percent, tab separated; it has no year)."""
    out = {}
    path, go_log = check_input(path), check_input(go_log)
    for line in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        m = re.match(r"(\w+) (\w+)=([\d.]+) at=(\S+) (\S+)$", line)
        if m:
            out.setdefault((m[1], m[2]), []).append((parse(f"{m[4]}T{m[5]}"), float(m[3]) / 100))
    for line in go_log.read_text(encoding="utf-8").splitlines() if go_log.is_file() else []:
        m = re.match(r"(\d\d-\d\d) (\d\d:\d\dZ)\t[\d.]+\t([\d.]+)\t([\d.]+)\t", line)
        if m:
            at = parse(f"{until.year}-{m[1]}T{m[2]}")
            if at > until + dt.timedelta(days=30):
                at = parse(f"{until.year - 1}-{m[1]}T{m[2]}")
            for window, pct in (("weekly", m[3]), ("monthly", m[4])):
                out.setdefault(("godeepseek", window), []).append((at, float(pct) / 100))
    return out


def meter_notes(path):
    """{lane: [(window, used fraction, read at, allowance start)]} from the swarm's hand-read meter lines:
    "lane weekly=40 reset_weekly=2026-01-08T00:00Z at=2026-01-05 12:00Z". No file: no evidence."""
    out = {}
    path = check_input(path)
    for line in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        at = re.search(r"\bat=(\d{4}-\d\d-\d\d)[ T](\d\d:\d\dZ)", line)
        if line.startswith("#") or not at:
            continue
        read, kv = parse("T".join(at.groups())), dict(re.findall(r"(\w+)=(\S+)", line))
        for window in ("weekly", "monthly"):
            if re.fullmatch(r"\d+(\.\d+)?", kv.get(window, "")):
                reset = re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d", kv.get("reset_" + window, ""))
                end = parse(reset.group() + "Z") if reset else read
                out.setdefault(line.split()[0], []).append(
                    (window, float(kv[window]) / 100, read, end - dt.timedelta(days=ALLOWANCE_DAYS[window])))
    return out


def month_share(lane, window):
    """The share of the monthly price that one full allowance of this window stands for."""
    days = ALLOWANCE_DAYS[window]
    return WEEK_SHARE.get(lane, days / 30) if days == 7 else days / 30


def plan_basis(con, lanes, a, u, even_usd, notes, readings):
    """(USD, basis, most USD) for a plan. "used": the window pays for the share of the allowance used in it.
    "floor": used faster than an even spread, but the readings do not cover the window, so the real cost is higher;
    at most a whole allowance. "even": nothing shows faster use. The even spread is the least a plan can cost."""
    month = even_usd * 720 / ((u - a).total_seconds() / 3600)
    cost, basis, most, metered = even_usd, "even", None, False
    for window in ALLOWANCE_DAYS:
        use = metered_use(sorted([(parse(ts), frac) for ts, frac in con.execute(
            "select ts, used_frac from meter where lane=? and window=? and used_frac is not null", (lanes[0], window))]
            + readings.get((lanes[0], window), [])), a, u)
        if use is None:
            continue
        metered = True
        used_usd = month * month_share(lanes[0], window) * use[0]
        if used_usd > cost:
            cost, basis = used_usd, "used" if use[1] else "floor"
            most = None if use[1] else month * month_share(lanes[0], window)
    for window, frac, read, start in [] if metered else notes.get(lanes[0], []):
        days = ALLOWANCE_DAYS[window]
        if read <= a or start >= u:  # a note about another period says nothing about this window
            continue
        if frac >= RAN_OUT:  # only the end is known: split the allowance by the tokens (else jobs) that used it
            rows = [(parse(ts), tok) for ts, tok in con.execute(
                "select started, coalesce(tok_in_fresh,0)+coalesce(tok_cache_read,0)+coalesce(tok_output,0) from jobs"
                f" where lane in ({','.join('?' * len(lanes))}) and started>=? and started<?",
                (*lanes, start.strftime(FMT), read.strftime(FMT)))]
            weigh = (lambda tok: tok) if any(tok for _, tok in rows) else (lambda tok: 1)
            total = sum(weigh(tok) for _, tok in rows)
            share = sum(weigh(tok) for t, tok in rows if a <= t < u) / total if total else 0.0
            used_usd = month * month_share(lanes[0], window) * share
            if used_usd > cost:
                cost, basis, most = used_usd, "used", None
        elif basis == "even" and frac > (read - start) / dt.timedelta(days=days):
            basis, most = "floor", month * month_share(lanes[0], window)
    return cost, basis, most


def landed_builds(rows):
    return len({r["brief_id"] for r in rows if r["brief_type"] == "build" and r["landed"] == 1})


def group_metrics(con, name, billing, lanes, j, a, u, strict, notes, readings):
    """One provider's numbers, in the private object's shape (the reference's semantics)."""
    good = [r for r in j if r["success"] == 1]
    builds = {r["brief_id"] for r in j if r["brief_type"] == "build"}
    basis = most = None
    if billing == "plan":
        usd, periods = plan_cost(con, lanes[0], a, u, strict)
        if periods:  # no price row in force: the cost is unknown, not zero (strict refused a full-size group above)
            usd, basis, most = plan_basis(con, lanes, a, u, usd, notes, readings)
            costed = j
        else:
            costed = []
    elif billing in ("unmetered", "unpriced"):  # paid, but the cost is not recorded per job: leave it blank, never 0
        usd, periods, costed = 0.0, None, []
    else:
        periods = None
        costed = [r for r in j if r["cost_usd"] is not None]
        usd = sum(r["cost_usd"] for r in costed)
    ok = 2 * len(costed) >= len(j)  # under half the jobs priced: the cost is unknown, not zero
    kg = sum(1 for r in costed if r["success"] == 1)
    kl = landed_builds(costed)
    cents_good = round(100 * usd / kg, 3) if ok and kg else None
    cents_land = round(100 * usd / kl, 2) if ok and kl else None
    speeds = [r["tps"] for r in j if r["tps"] is not None]
    kk = [r for r in j if None not in (r["tok_output"], r["tok_in_fresh"], r["tok_cache_read"])]
    tg = sum(1 for r in kk if r["success"] == 1)
    models, efforts = Counter(), Counter()
    for r in j:
        models[r["model_key"]] += bool(r["model_key"])
        effort = effort_of(r)
        efforts[effort] += bool(effort)
    quota = {}
    for r in con.execute("select window, used_frac, ts from meter where lane=? and ts<=? order by ts", (lanes[0], u.strftime(FMT))):
        if r["used_frac"] is not None:
            quota[r["window"]] = {"used_pct": round(100 * r["used_frac"], 1), "read_at": r["ts"]}
    waits = [r["wait_s"] for r in j if r["wait_s"] is not None]
    runs = [r["dur_s"] / 60 for r in j if r["dur_s"] is not None]
    return {
        "name": name, "kind": billing, "jobs": len(j), "finished_jobs": sum(1 for r in j if r["ok"] == 1),
        "good_jobs": len(good), "success_pct": round(100 * len(good) / len(j), 1),
        "build_briefs": len(builds), "landed_builds": landed_builds(j),
        "land_pct": round(100 * landed_builds(j) / len(builds), 1) if len(builds) >= MIN_JOBS else None,
        "cost_usd": round(usd, 4) if ok else None, "cost_jobs": len(costed), "cost_good": kg, "cost_landed": kl,
        "cents_per_good_job": cents_good, "cents_per_landed_build": cents_land, "cost_periods": periods,
        "cost_basis": basis, "cents_per_landed_build_max": round(100 * most / kl, 2) if most and kl else None,
        "tokens_per_good_job": round(sum(r["tok_in_fresh"] + r["tok_cache_read"] + r["tok_output"] for r in kk) / tg)
        if len(kk) >= MIN_JOBS and tg else None,
        "tokens_jobs": len(kk),
        "token_kinds": {"fresh_in": sum(r["tok_in_fresh"] for r in kk), "cache_read": sum(r["tok_cache_read"] for r in kk),
                        "output": sum(r["tok_output"] for r in kk), "jobs": len(kk)} if len(kk) >= MIN_JOBS else None,
        "tokens_per_s": med(speeds, 1), "speed_jobs": len(speeds),
        "wait_s": med(waits, 1), "wait_jobs": len(waits),
        "run_min": med(runs, 1), "run_jobs": len(runs),
        "models": [{"name": n, "jobs": q} for n, q in sorted(models.items(), key=lambda x: (-x[1], x[0])) if n and n != "nosuchmodel"],
        "efforts": [{"name": n, "jobs": q} for n, q in sorted(efforts.items(), key=lambda x: (-x[1], x[0])) if n],
        "job_mix": dict(Counter(r["brief_type"] or "other" for r in j)),
        "quota": quota or None,
    }


def route_tier(model_key, fast):
    """The route tier a job ran on: read from the model name, else the fast flag."""
    name = (model_key or "").lower()
    if "flex" in name:
        return "flex"
    if "ultra" in name:
        return "ultra fast"
    if "priority" in name or "prio" in name:
        return "priority"
    return "fast" if fast == 1 or name.endswith("-fast") else "regular"


def route_of(job):
    """The route a job ran on: the resolved model name, else the one asked for."""
    return job.get("model_res") or job.get("model_req") or job.get("model_key")


def provider_of(name):
    """The provider prefix of a model name; Fireworks also writes it as accounts/fireworks/..."""
    parts = name.split("/")
    return parts[1] if parts[0] == "accounts" else parts[0]


def short_model(model_key):
    """The model's short name: the last path segment when the provider names it with one."""
    return model_key.rsplit("/", 1)[-1] if model_key and "/" in model_key else model_key


def percentile(values, pct):
    """The value at pct of n-1, so p90 of few runs still sits on a run."""
    order = sorted(values)
    return order[min(len(order) - 1, round(pct * (len(order) - 1)))]


def speed_tier(job):
    """The route tier a job's speed belongs to, or None when it is not one route's: unknown model, an auto alias
    that never says which route ran, or a job that fell over to another provider."""
    model = job.get("model_key")
    if not model or model == "nosuchmodel" or model.startswith("alias:"):
        return None
    route = route_of(job)
    requested, resolved = job.get("model_req"), job.get("model_res")
    fell_over = requested and resolved and "/" in requested and "/" in resolved and provider_of(requested) != provider_of(resolved)
    if route.endswith("/auto") or route.startswith("alias:") or fell_over:
        return None
    return route_tier(route, job.get("fast"))


def speed_setting(job):
    """The speed a job ran at ("standard", "fast", a route tier), or None when nothing says."""
    tier = route_tier(route_of(job), job["fast"])
    return ("standard" if tier == "regular" else tier) if tier != "regular" or job["fast"] is not None else None


def effort_of(job):
    return "provider default" if job["effort"] in ("default", "provider default") else job["effort"]


def private_data(con, until, meters=None, readings=None):
    """The private page's object: the last HOURS of jobs from telemetry, per provider and per job."""
    a = until - dt.timedelta(hours=HOURS)
    jobs = [dict(r) for r in con.execute(
        "select * from jobs where started>=? and started<? order by started",
        (a.strftime(FMT), until.strftime(FMT)))]
    known = {lane for _, _, _, lanes in GROUPS for lane in lanes}
    unknown_lanes(r["lane"] for r in jobs)
    providers, job_rows = [], []
    for pid, name, billing, lanes in GROUPS:
        j = [r for r in jobs if r["lane"] in lanes]
        if not j:
            continue
        m = group_metrics(con, name, billing, lanes, j, a, until, strict=len(j) >= MIN_JOBS and pid not in PRIVATE_ONLY,
                          notes=meters or {}, readings=readings or {})
        del m["cost_basis"], m["cents_per_landed_build_max"]
        m["id"] = pid
        providers.append(m)
        for r in j:
            job_rows.append([len(providers) - 1, round((parse(r["started"]) - a).total_seconds() / 60),
                             round(r["dur_s"] / 60, 1) if r["dur_s"] is not None else None,
                             2 if r["landed"] == 1 and r["brief_type"] == "build" else 1 if r["success"] == 1 else 0,
                             TYPE_CODE.get(r["brief_type"], "o")])
    left = [r for r in jobs if r["lane"] not in known]
    return {"schema": 1, "left_out": {"jobs": len(left), "lanes": sorted({r["lane"] for r in left})},
            "window": {"from": a.strftime(FMT), "to": until.strftime(FMT), "hours": HOURS},
            "job_fields": ["provider_index", "start_min", "run_min", "state_0failed_1good_2landed", "type_b_r_s_p_o"],
            "providers": providers, "jobs": sorted(job_rows, key=lambda r: (r[1], r[0], str(r)))}


def unknown_lanes(lanes):
    """Raise when a lane with no provider has MIN_JOBS jobs: its work would vanish from every page."""
    known = {lane for _, _, _, group in GROUPS for lane in group}
    too_many = {lane: n for lane, n in Counter(x for x in lanes if x not in known).items() if n >= MIN_JOBS}
    if too_many:
        raise Incomplete(f"unknown lane mapping with 10+ jobs: {too_many}; add it to GROUPS")


def public_data(data=sw.DATA):
    """The public page's file, from the shared daily tables."""
    daily = sw.table("swarm_daily.csv", data)
    if not daily:
        raise Incomplete("no swarm_daily.csv")
    first, last = sw.window(daily)
    by = sw.provider_rows(daily, sw.table("swarm_settings.csv", data), first, last)
    order = [name for _, name, _, _ in GROUPS]
    public = sorted((r for r in by.values() if r["jobs"] >= MIN_JOBS), key=lambda r: (
        KIND_ORDER.index(r["kind"]), order.index(r["provider"]) if r["provider"] in order else len(order)))
    if not public:
        raise Incomplete("no provider reached 10 jobs in the window")
    speeds = sw.speed_rows(sw.table("swarm_speed.csv", data), first, last)
    main_route = {s["provider"]: s for s in speeds if s["main"]}
    for row in public:  # the table shows the provider's busiest route, the same rows the speed chart draws
        s = main_route.get(row["provider"], {})
        row.update(write_tps=s.get("write_tps"), tokens_per_s=s.get("median_tps"), speed_route=s.get("tier"),
                   speed_runs=s.get("n", 0))
    start, end = dt.date.fromisoformat(first), dt.date.fromisoformat(last)
    head = f"{start.day} {start:%B} " if (start.month, start.year) != (end.month, end.year) else f"{start.day} "
    span = f"{sw.DAYS} days from {head.strip()} to {end.day} {end:%B %Y}"
    on = {b: listed([r["provider"] for r in public if r["cost_basis"] == b]) for b in ("used", "even", "floor")}
    plan_notes = ["A plan is a flat price, not a per-job charge. So its cost depends on how long the allowance lasts. We work it out each day, then add the days."]
    if on["used"]:
        half = [name for _, name, _, lanes in GROUPS if WEEK_SHARE.get(lanes[0]) == 0.5 and name in on["used"]]
        week = "A weekly limit counts as 7/30 of the monthly price." + (
            f" The exception is {listed(half)}: there a week's limit is half the month's." if half else "")
        plan_notes.append(f"Charged for the allowance used: {on['used']}. The cost is the monthly price times the share used. The share comes from the provider's usage readings. If some allowance is never used, the real cost is higher.")
        plan_notes.append(f"{week} Sometimes we only recorded that a plan ran out. Then we split it by tokens.")
    if on["floor"]:
        one = sum(r["cost_basis"] == "floor" for r in public) == 1
        used = "It used its" if one else "Each used its"
        plan_notes.append(f"At least: {on['floor']}. {used} allowance faster than an even spread. Our readings do not cover every day. The cost shown is the least it can be. It is never marked among the lowest.")
    if on["even"]:
        plan_notes.append(f"Even spread on some or all days: {on['even']}. No reading shows faster use on those days. Each such day with jobs costs 1/30 of the monthly price. Other days are charged for the share of allowance used.")
        plan_notes.append("The 1/30 assumes the plan lasts the month. We have not shown that it does.")
    notes = [
        f"The window is {span} (UTC). Jobs are counted from their start time.",
        "A build counts once per provider, on the day of its first try. So retries do not lower the landed share.",
        "A good job left usable work. A good build leaves a commit or a named report. A good review or scan leaves a written verdict. A good planning job finishes without failing.",
        "A landed build was merged into the project's main branch.",
        "Good jobs per running hour divides good jobs by the hours that provider's jobs ran.",
        *(plan_notes if any(on.values()) else []),
        "Cost per good job is a provider's cost in the window divided by its good jobs.",
        "Cost per landed build divides the same cost by landed builds. So it includes reviews and failed jobs.",
        "Pay-as-you-go and trial cost is the recorded cost, reported or estimated. Only jobs with a recorded cost count. If under half of jobs have one, cost shows as not recorded.",
        f"Keep or drop is judged on builds only. Reviews, scans and planning jobs do not count. Providers with fewer than {MIN_JOBS} builds are not judged.",
        "Savant and SubQ are counted as one provider. SubQ is paid, but we do not record its cost per call. So no cost is shown.",
        "Writing tok/s is how fast the model writes. It divides output and reasoning tokens by the time spent writing them.",
        "Only replies with no tool call count. So the first-token wait and tool runs are left out.",
        "Whole-reply tok/s divides output tokens by the whole reply time. That includes the wait and tool runs.",
        "Both speeds use the provider's busiest route over the same days. We take each day's median, then the middle day. Days with more measured runs weigh more.",
        f"A speed is blank when fewer than {sw.SPEED_MIN_N} runs were measured.",
        f"Providers with fewer than {MIN_JOBS} jobs in the window are left out.",
        '"About equal" means a cost per landed build so close to the lowest that chance could explain the gap (95% level).',
        "Claude plan jobs are not shown. Claude API jobs on models larger than Haiku are not shown.",
    ]
    return {"window": span, "as_of": last, "start": f"{first}T00:00Z", "end": f"{last}T23:59Z", "notes": notes,
            "rows": [{k: r[k] for k in PUBLIC_ROW_KEYS} for r in public], "speeds": speeds}


def listed(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else ""


def repo_roots():
    """This git repository's working trees (the checkout the script lives in first)."""
    roots = [REPO]
    try:
        out = subprocess.run(["git", "-C", str(REPO), "worktree", "list", "--porcelain"],
                             capture_output=True, text=True, timeout=30)
        for line in out.stdout.splitlines():
            if line.startswith("worktree "):
                roots.append(Path(line.split(None, 1)[1].strip()))
    except Exception:
        pass
    return roots


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default=os.environ.get("SWARM_TELEMETRY_DB", str(DEFAULT_DB)))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--data", default=str(sw.DATA), help="the folder with the shared swarm tables")
    ap.add_argument("--private", help="also write the full object here (outside the repository)")
    ap.add_argument("--now", help="end of the private window, e.g. 2026-12-22T08:00Z (default: this UTC hour)")
    args = ap.parse_args(argv)
    try:
        if args.private:
            raw = Path(os.path.abspath(args.private))
            resolved = raw.resolve()
            roots = [root.resolve() for root in repo_roots()]
            if any(p.is_relative_to(root) for p in (raw, resolved) for root in roots):
                raise Incomplete("--private refuses a path inside the repository: it holds plan prices and quota")
        pub = public_data(Path(args.data))
        if args.private:
            until = parse(args.now) if args.now else dt.datetime.now(dt.timezone.utc).replace(
                tzinfo=None, minute=0, second=0, microsecond=0)
            db = Path(args.db)
            if not db.is_file():
                raise Incomplete(f"telemetry database not found: {db}")
            con = sqlite3.connect(sqlite_uri(db), uri=True, timeout=20)
            con.row_factory = sqlite3.Row
            try:
                priv = private_data(con, until, meter_notes(db.with_name("METERS.md")),
                                    plan_readings(READINGS, db.with_name("QUOTA_LOG.tsv"), until))
            finally:
                con.close()
    except Exception as exc:  # any failure: say why, keep the published file, exit 1
        print(f"lane_bench_data: {exc}; published file kept", file=sys.stderr)
        return 1
    try:
        if args.private:
            write_text(Path(args.private), json.dumps(priv, separators=(",", ":")) + "\n", mode=0o600)
        write_text(Path(args.out), json.dumps(pub, indent=1, ensure_ascii=False) + "\n")
    except (OSError, ValueError) as error:
        print(f"lane_bench_data: {error}; published file kept", file=sys.stderr)
        return 1
    print(f"wrote {args.out} ({len(pub['rows'])} providers, window {pub['window']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
