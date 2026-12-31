#!/usr/bin/env python3
"""Lane bench data: 48 hours of swarm telemetry -> research/lane-bench/data.json.

usage: lane_bench_data.py [--out PATH] [--private PATH] [--now 2026-12-22T08:00Z] [--db PATH]
Reads telemetry.db, and the meter lines in METERS.md beside it, read-only. --private also writes the full per-provider and per-job object for a
private page; PATH must lie outside the repository. Any failure (unknown lane with 10+ jobs, a plan
lane without a price covering the window, no database) exits 1 and writes nothing.
"""
import argparse
import csv
import datetime as dt
import json
import math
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

REPO = Path(__file__).resolve().parents[2]
DEFAULT_DB = Path.home() / ".sessions/launcher-ledger/swarm/telemetry.db"
DEFAULT_OUT = REPO / "research/lane-bench/data.json"
SPEED_CSV = REPO / "research/data/swarm_speed.csv"  # written by scripts/data/swarm_runs.py
FMT = "%Y-%m-%dT%H:%MZ"
HOURS = 48
MIN_JOBS = 10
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
SPEED_DAYS = 7  # the per-route speed chart looks a week back, not the cost window
SPEED_MIN_N = 20


PUBLIC_ROW_KEYS = ("provider", "kind", "jobs", "good_jobs", "success_pct", "cents_per_good_job",
                   "good_jobs_per_running_hour", "write_tps", "tokens_per_s", "speed_route", "speed_runs", "build_briefs", "build_lands",
                   "land_pct", "cents_per_landed_build", "cents_per_landed_build_max", "cost_basis", "verdict", "about_lowest",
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
    if strict and covered < HOURS - 0.01:
        raise Incomplete(f"{lane}: plan price in force covers {covered:.1f} of {HOURS} hours (missing price)")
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
    for line in check_input(path).read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        m = re.match(r"(\w+) (\w+)=([\d.]+) at=(\S+) (\S+)$", line)
        if m:
            out.setdefault((m[1], m[2]), []).append((parse(f"{m[4]}T{m[5]}"), float(m[3]) / 100))
    for line in check_input(go_log).read_text(encoding="utf-8").splitlines() if go_log.is_file() else []:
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
    for line in check_input(path).read_text(encoding="utf-8").splitlines() if path.is_file() else []:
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
    month = even_usd * 720 / HOURS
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
    """One provider's numbers, in the private object's shape (the reference's semantics). The public row is
    derived from this by public_row()."""
    good = [r for r in j if r["success"] == 1]
    builds = {r["brief_id"] for r in j if r["brief_type"] == "build"}
    basis = most = None
    if billing == "plan":
        usd, periods = plan_cost(con, lanes[0], a, u, strict)
        usd, basis, most = plan_basis(con, lanes, a, u, usd, notes, readings)
        costed = j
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
        effort = "provider default" if r["effort"] in ("default", "provider default") else r["effort"]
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


def public_row(name, billing, m, j, basis, most):
    """The public page's row: the same numbers as the private object, with the public rules
    (free lanes cost 0). The speeds are filled in from the shared speed table."""
    hours = sum(r["dur_s"] or 0 for r in j) / 3600
    cents_good, cents_land = m["cents_per_good_job"], m["cents_per_landed_build"]
    if billing == "free":
        cents_good, cents_land = 0.0, (0.0 if m["landed_builds"] else None)
    tiers = ((route_tier(route_of(r), r["fast"]), r["fast"]) for r in j)
    speed_setting = Counter("standard" if t == "regular" else t for t, fast in tiers if t != "regular" or fast is not None)
    return {
        "provider": name, "kind": KIND[billing], "jobs": m["jobs"], "good_jobs": m["good_jobs"],
        "success_pct": m["success_pct"], "cents_per_good_job": cents_good,
        "good_jobs_per_running_hour": round(m["good_jobs"] / hours, 1) if hours > 0 else None,
        "write_tps": None, "tokens_per_s": None, "speed_route": None,
        "speed_runs": 0, "build_briefs": m["build_briefs"], "build_lands": m["landed_builds"],
        "land_pct": m["land_pct"], "cents_per_landed_build": cents_land,
        "cents_per_landed_build_max": most, "cost_basis": basis,
        "verdict": "Not judged" if m["land_pct"] is None else "Keep" if m["land_pct"] >= 20.0 else "Drop", "about_lowest": False,
        "models": m["models"], "efforts": m["efforts"],
        "speeds": [{"name": n, "jobs": q} for n, q in sorted(speed_setting.items(), key=lambda x: (-x[1], x[0]))],
    }


def about_lowest(rows):
    """The cheapest landed build, and every other whose gap to it chance alone could give (95%) for so few landings."""
    low = min(rows, key=lambda r: (r["cents_per_landed_build"], -r["build_lands"], r["provider"]), default=None)
    if low is None:
        return []
    if low["cents_per_landed_build"] == 0:
        return [r for r in rows if r["cents_per_landed_build"] == 0]
    return [r for r in rows if r is low or (r["cents_per_landed_build"] > 0 and
            math.log(r["cents_per_landed_build"] / low["cents_per_landed_build"])
            < 1.96 * math.sqrt(1 / r["build_lands"] + 1 / low["build_lands"]))]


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


def weighted_median(pairs):
    """The middle value of (value, weight) pairs; None when there is none. assets/explore/data.js does the same."""
    live = sorted((v, w) for v, w in pairs if v is not None and w > 0)
    total, seen = sum(w for _, w in live), 0
    for value, weight in live:
        seen += weight
        if seen * 2 >= total:
            return value
    return None


def speed_rows(path, until):
    """Per-route speed rows for the pages, from the shared daily table: one per provider and route tier over the
    seven days before the window end, routes with 20 runs or more. "main" marks each provider's busiest route."""
    first, end = (until.date() - dt.timedelta(days=SPEED_DAYS)).isoformat(), until.date().isoformat()
    buckets = {}
    if path.is_file():
        with path.open(newline="") as handle:
            for r in csv.DictReader(handle):
                if first <= r["date"] < end:
                    buckets.setdefault((r["provider"], r["route"]), []).append(r)
    rows = []
    for (name, tier), days in buckets.items():
        def middle(column, weight):
            return weighted_median((float(d[column]), int(d[weight])) for d in days if d.get(column))
        n = sum(int(d["runs"]) for d in days)
        if n < SPEED_MIN_N:
            continue
        written = sum(int(d.get("write_runs") or 0) for d in days)
        measured = written >= SPEED_MIN_N
        models = Counter()
        for d in days:
            models[d["model"]] += int(d["runs"])
        rows.append({"provider": name, "tier": tier, "model": min(models, key=lambda m: (-models[m], m)),
                     "n": n, "median_tps": middle("median_tps", "runs"), "p90_tps": middle("p90_tps", "runs"),
                     "write_n": written,
                     "write_tps": middle("median_write_tps", "write_runs") if measured else None,
                     "write_p90": middle("p90_write_tps", "write_runs") if measured else None,
                     "first_token_s": middle("median_ttft_s", "write_runs") if measured else None,
                     "main": False})
    for name in {r["provider"] for r in rows}:
        max((r for r in rows if r["provider"] == name), key=lambda r: (r["n"], r["tier"]))["main"] = True
    rows.sort(key=lambda r: (-(r["write_tps"] or 0), -r["median_tps"], r["provider"], r["tier"]))
    return rows


def build(con, until, meters=None, readings=None, speed_csv=None):
    a = until - dt.timedelta(hours=HOURS)
    jobs = [dict(r) for r in con.execute(
        "select * from jobs where started>=? and started<? order by started",
        (a.strftime(FMT), until.strftime(FMT)))]
    known = {lane for _, _, _, lanes in GROUPS for lane in lanes}
    public_lanes = {lane for pid, _, _, lanes in GROUPS if pid not in PRIVATE_ONLY for lane in lanes}
    unknown = Counter(r["lane"] for r in jobs if r["lane"] not in known)
    too_many = {lane: n for lane, n in unknown.items() if n >= MIN_JOBS}
    if too_many:
        raise Incomplete(f"unknown lane mapping with 10+ jobs: {too_many}; add it to GROUPS")
    counts = Counter(r["lane"] for r in jobs)
    hidden = any(counts[lane] for lane in known - public_lanes)
    meters = meters or {}
    providers, public, job_rows = [], [], []
    for pid, name, billing, lanes in GROUPS:
        j = [r for r in jobs if r["lane"] in lanes]
        if not j:
            continue
        public_group = len(j) >= MIN_JOBS and pid not in PRIVATE_ONLY
        m = group_metrics(con, name, billing, lanes, j, a, until, strict=public_group, notes=meters, readings=readings or {})
        basis, most = m.pop("cost_basis"), m.pop("cents_per_landed_build_max")  # the private object keeps its shape
        m["id"] = pid
        providers.append(m)
        for r in j:
            job_rows.append([len(providers) - 1, round((parse(r["started"]) - a).total_seconds() / 60),
                             round(r["dur_s"] / 60, 1) if r["dur_s"] is not None else None,
                             2 if r["landed"] == 1 and r["brief_type"] == "build" else 1 if r["success"] == 1 else 0,
                             TYPE_CODE.get(r["brief_type"], "o")])
        if public_group:
            public.append(public_row(name, billing, m, j, basis, most))
    if not public:
        raise Incomplete("no provider reached 10 jobs in the window")
    speeds = speed_rows(speed_csv or SPEED_CSV, until)
    main_route = {s["provider"]: s for s in speeds if s["main"]}
    for row in public:  # the table shows the provider's busiest route, the same rows the speed chart draws
        s = main_route.get(row["provider"])
        if s:
            row.update(write_tps=s["write_tps"], tokens_per_s=s["median_tps"], speed_route=s["tier"], speed_runs=s["n"])
    public.sort(key=lambda r: KIND_ORDER.index(r["kind"]))  # stable: plan, pay as you go, trial credit, free
    # a floor is not a cost, so a plan that only has one cannot be named the cheapest
    candidates = [r for r in public if r["kind"] != "free" and r["cost_basis"] != "floor" and r["verdict"] == "Keep" and r["cents_per_landed_build"] is not None]
    for r in about_lowest(candidates):
        r["about_lowest"] = True
    as_of = until.strftime("%Y-%m-%d %H:%M UTC")
    days = HOURS // 24
    on = {b: listed([r["provider"] for r in public if r["cost_basis"] == b]) for b in ("used", "even", "floor")}
    plan_notes = ["A plan is a flat price, not a per-job charge, so its cost depends on how long the allowance lasts."]
    if on["used"]:
        half = [name for _, name, _, lanes in GROUPS if WEEK_SHARE.get(lanes[0]) == 0.5 and name in on["used"]]
        week = "A weekly limit counts as 7/30 of the monthly price" + (
            f", except for {listed(half)}, where a week's limit is half the month's." if half else ".")
        plan_notes.append(f"Charged for the allowance used: {on['used']}. The cost is the monthly price times the share of the allowance used in the window, from the provider's usage readings. If part of the allowance is never used, the real cost is higher. {week} Where we only recorded that a plan ran out, we split it by tokens.")
    if on["floor"]:
        plan_notes.append(f"At least: {on['floor']}. It used its allowance faster than an even spread, but our readings do not cover the whole window. The cost shown is the least it can be, and it is never marked among the lowest.")
    if on["even"]:
        plan_notes.append(f"Even spread: {on['even']}. The cost is {days}/30 of the monthly price, which assumes the plan lasts the month. We have not shown that it does.")
    notes = [
        f"The window is {HOURS} hours, to {as_of}. Jobs are counted from their start time. Each build counts once per provider, so retries do not lower the landed share.",
        "A good build leaves a commit or a named report. A good review or scan leaves a written verdict. A good plan job finishes without failing.",
        "A landed build was merged into the project's main branch.",
        "Good jobs per running hour is good jobs divided by the hours that provider's jobs ran.",
        *(plan_notes if any(on.values()) else []),
        "Cost per good job is a provider's whole cost in the window divided by its good jobs. Cost per landed build divides the same cost by landed builds, so it includes reviews and failed jobs.",
        "Pay-as-you-go and trial cost is the recorded cost, reported or estimated, and counts only jobs that have one. When under half of a provider's jobs have one, the cost shows as not recorded.",
        f"Keep or drop is judged on builds only. Reviews, scans and plan jobs do not count. Providers with fewer than {MIN_JOBS} builds are not judged.",
        "Savant and SubQ are counted as one provider. SubQ is paid, but its cost per call is not recorded, so no cost is shown.",
        f"Writing tok/s is how fast the model writes: output and reasoning tokens divided by the time spent writing them, in replies with no tool call, so the wait for the first token and tool runs are left out. Whole-reply tok/s is output tokens divided by the time of the whole reply, that wait and tool runs included. Both are for the provider's busiest route over the last {SPEED_DAYS} days: the median of each day, then the middle day weighted by the runs that speed was measured on, blank when fewer than {SPEED_MIN_N} runs were measured.",
        f"Providers with fewer than {MIN_JOBS} jobs in the window are left out.",
        "Providers marked about equal have a cost per landed build so close to the lowest that chance could explain the gap, given how few builds landed (95% level).",
    ] + (["Claude plan jobs and Claude API jobs on models larger than Haiku are not shown."] if hidden else [])
    start, end = a.strftime(FMT), until.strftime(FMT)
    pub = {"window": f"{HOURS} hours to {as_of}", "as_of": as_of, "start": start, "end": end,
           "notes": notes, "rows": public, "speeds": speeds}
    left = [r for r in jobs if r["lane"] not in known]
    priv = {"schema": 1, "left_out": {"jobs": len(left), "lanes": sorted({r["lane"] for r in left})},
            "window": {"from": start, "to": end, "hours": HOURS},
            "job_fields": ["provider_index", "start_min", "run_min", "state_0failed_1good_2landed", "type_b_r_s_p_o"],
            "providers": providers, "jobs": sorted(job_rows, key=lambda r: (r[1], r[0], str(r)))}
    return pub, priv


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
    ap.add_argument("--private", help="also write the full object here (outside the repository)")
    ap.add_argument("--now", help="window end, e.g. 2026-12-22T08:00Z (default: this UTC hour)")
    args = ap.parse_args(argv)
    try:
        if args.private:
            raw = Path(os.path.abspath(args.private))
            resolved = raw.resolve()
            roots = [root.resolve() for root in repo_roots()]
            if any(p.is_relative_to(root) for p in (raw, resolved) for root in roots):
                raise Incomplete("--private refuses a path inside the repository: it holds plan prices and quota")
        until = parse(args.now) if args.now else dt.datetime.now(dt.timezone.utc).replace(
            tzinfo=None, minute=0, second=0, microsecond=0)
        db = Path(args.db)
        if not db.is_file():
            raise Incomplete(f"telemetry database not found: {db}")
        con = sqlite3.connect(sqlite_uri(db), uri=True, timeout=20)
        con.row_factory = sqlite3.Row
        try:
            pub, priv = build(con, until, meter_notes(db.with_name("METERS.md")),
                              plan_readings(READINGS, db.with_name("QUOTA_LOG.tsv"), until))
        finally:
            con.close()
    except Exception as exc:  # any failure: say why, keep the published file, exit 1
        print(f"lane_bench_data: {exc}; published file kept", file=sys.stderr)
        return 1
    try:
        if args.private:
            write_text(Path(args.private), json.dumps(priv, separators=(",", ":")) + "\n")
        write_text(Path(args.out), json.dumps(pub, indent=1, ensure_ascii=False) + "\n")
    except (OSError, ValueError) as error:
        print(f"lane_bench_data: {error}; published file kept", file=sys.stderr)
        return 1
    print(f"wrote {args.out} ({len(pub['rows'])} providers, window {pub['window']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
