#!/usr/bin/env python3
"""Lane bench data: 48 hours of swarm telemetry -> research/lane-bench/data.json.

usage: lane_bench_data.py [--out PATH] [--private PATH] [--now 2026-12-22T08:00Z] [--db PATH]
Reads telemetry.db, and the meter lines in METERS.md beside it, read-only. --private also writes the full per-provider and per-job object for a
private page; PATH must lie outside the repository. Any failure (unknown lane with 10+ jobs, a plan
lane without a price covering the window, no database) exits 1 and writes nothing.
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
import tempfile
import urllib.parse
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from safe_write import refuse_symlinked_parent  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
DEFAULT_DB = Path.home() / ".sessions/launcher-ledger/swarm/telemetry.db"
DEFAULT_OUT = REPO / "research/lane-bench/data.json"
FMT = "%Y-%m-%dT%H:%MZ"
HOURS = 48
MIN_JOBS = 10
MIN_SPEED_RUNS = 10
# (id, name, billing, telemetry lanes). billing: plan | payg | trial | free | unmetered
GROUPS = [
    ("fireworks", "Fireworks", "plan", ["fireworks"]),
    ("opencode-go", "OpenCode Go", "plan", ["godeepseek"]),
    ("vercel", "Vercel", "plan", ["vercel"]),
    ("commandcode", "Command Code", "plan", ["commandcode"]),
    ("opendesign", "OpenDesign", "plan", ["opendesign"]),
    ("omp", "OMP", "plan", ["omp"]),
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
    ("flyrouter-free", "FlyRouter Free", "free", ["flyrouter"]),
]
PRIVATE_ONLY = {"claude-large", "claude-haiku-plan"}  # in the private object only; the public page keeps its 14 providers
KIND_ORDER = ["plan", "pay as you go", "trial credit", "free"]
KIND = {"plan": "plan", "payg": "pay as you go", "trial": "trial credit", "free": "free",
        "unmetered": "pay as you go"}
# Meter windows that cap a plan, and the days of the monthly price each one stands for. Shorter windows
# (5 hours, a day) only pace the work, so they are left out.
ALLOWANCE_DAYS = {"pass": 30, "monthly": 30, "weekly7d": 7, "weekly": 7}
# A week's limit as a share of the month's, where the provider's usage page shows both. Else 7/30.
WEEK_SHARE = {"commandcode": 0.5}
RAN_OUT = 0.995
TYPE_CODE = {"build": "b", "review": "r", "scan": "s", "plan": "p"}


PUBLIC_ROW_KEYS = ("provider", "kind", "jobs", "good_jobs", "success_pct", "cents_per_good_job",
                   "good_jobs_per_running_hour", "tokens_per_s", "speed_runs", "build_briefs", "build_lands",
                   "land_pct", "cents_per_landed_build", "cost_basis", "verdict", "best_value")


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
    """(share of the allowance used in [a, u), ran out in it) from [(time, used fraction)], or None without
    a reading in the window. A reset starts again from zero; a single reading that dips and recovers is a glitch."""
    pts = [p for i, p in enumerate(readings)
           if not (0 < i < len(readings) - 1 and p[1] < readings[i - 1][1] <= readings[i + 1][1])]
    inside = [p for p in pts if a <= p[0] <= u]
    if not inside:
        return None
    before = [p for p in pts if p[0] < a]
    last = inside[0][1]
    if before and before[-1][1] <= last:  # the level at the window start, on a line between its two readings
        (t0, f0), (t1, f1) = before[-1], inside[0]
        last = f0 + (f1 - f0) * ((a - t0) / (t1 - t0))
    elif before:
        last = 0.0
    used, ran_out = 0.0, False
    for _, frac in inside:
        step = frac - last if frac >= last else frac
        used += step
        ran_out = ran_out or (step > 0 and frac >= RAN_OUT)
        last = frac
    return used, ran_out


def meter_notes(path):
    """{lane: [(window, used fraction, read at, allowance start)]} from the swarm's hand-read meter lines:
    "lane weekly=40 reset_weekly=2026-01-08T00:00Z at=2026-01-05 12:00Z". No file: no evidence."""
    out = {}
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


def plan_basis(con, lanes, a, u, even_usd, notes):
    """(USD, basis) for a plan. "used": an allowance ran out, so the window pays for the share of it used here.
    "floor": still running, but used faster than an even spread, so the real cost is higher.
    "even": nothing shows either. The even spread is the least a plan can cost."""
    month = even_usd * 720 / HOURS
    cost, basis, metered = even_usd, "even", False
    for window, days in ALLOWANCE_DAYS.items():
        use = metered_use([(parse(ts), frac) for ts, frac in con.execute(
            "select ts, used_frac from meter where lane=? and window=? and used_frac is not null and ts<=? order by ts",
            (lanes[0], window, u.strftime(FMT)))], a, u)
        if use is None:
            continue
        metered = True
        share, ran_out = use
        used_usd = month * month_share(lanes[0], window) * share
        if ran_out and used_usd > cost:
            cost, basis = used_usd, "used"
        elif basis == "even" and share > HOURS / 24 / days:
            basis = "floor"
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
                cost, basis = used_usd, "used"
        elif basis == "even" and frac > (read - start) / dt.timedelta(days=days):
            basis = "floor"
    return cost, basis


def landed_builds(rows):
    return len({r["brief_id"] for r in rows if r["brief_type"] == "build" and r["landed"] == 1})


def group_metrics(con, name, billing, lanes, j, a, u, strict, notes):
    """One provider's numbers, in the private object's shape (the reference's semantics). The public row is
    derived from this by public_row()."""
    good = [r for r in j if r["success"] == 1]
    builds = {r["brief_id"] for r in j if r["brief_type"] == "build"}
    basis = None
    if billing == "plan":
        usd, periods = plan_cost(con, lanes[0], a, u, strict)
        usd, basis = plan_basis(con, lanes, a, u, usd, notes)
        costed = j
    elif billing == "unmetered":  # paid, but the cost is not recorded per job: leave it blank, never 0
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
        efforts[r["effort"]] += bool(r["effort"])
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
        "cost_basis": basis,
        "tokens_per_good_job": round(sum(r["tok_in_fresh"] + r["tok_cache_read"] + r["tok_output"] for r in kk) / tg)
        if len(kk) >= MIN_JOBS and tg else None,
        "tokens_jobs": len(kk),
        "token_kinds": {"fresh_in": sum(r["tok_in_fresh"] for r in kk), "cache_read": sum(r["tok_cache_read"] for r in kk),
                        "output": sum(r["tok_output"] for r in kk), "jobs": len(kk)} if len(kk) >= MIN_JOBS else None,
        "tokens_per_s": med(speeds, 1), "speed_jobs": len(speeds),
        "wait_s": med(waits, 1), "wait_jobs": len(waits),
        "run_min": med(runs, 1), "run_jobs": len(runs),
        "models": [{"name": n, "jobs": q} for n, q in sorted(models.items(), key=lambda x: (-x[1], x[0])) if n],
        "efforts": [{"name": n, "jobs": q} for n, q in sorted(efforts.items(), key=lambda x: (-x[1], x[0])) if n],
        "job_mix": dict(Counter(r["brief_type"] or "other" for r in j)),
        "quota": quota or None,
    }


def public_row(name, billing, m, j, basis):
    """The public page's row: the same numbers as the private object, with the public rules
    (free lanes cost 0; speed median over runs above 0 tokens/s, as an integer)."""
    speeds = [r["tps"] for r in j if r["tps"] is not None and r["tps"] > 0]
    hours = sum(r["dur_s"] or 0 for r in j) / 3600
    cents_good, cents_land = m["cents_per_good_job"], m["cents_per_landed_build"]
    if billing == "free":
        cents_good, cents_land = 0.0, (0.0 if m["landed_builds"] else None)
    return {
        "provider": name, "kind": KIND[billing], "jobs": m["jobs"], "good_jobs": m["good_jobs"],
        "success_pct": m["success_pct"], "cents_per_good_job": cents_good,
        "good_jobs_per_running_hour": round(m["good_jobs"] / hours, 1) if hours > 0 else None,
        "tokens_per_s": round(statistics.median(speeds)) if len(speeds) >= MIN_SPEED_RUNS else None,
        "speed_runs": len(speeds), "build_briefs": m["build_briefs"], "build_lands": m["landed_builds"],
        "land_pct": m["land_pct"], "cents_per_landed_build": cents_land,
        "cost_basis": basis,
        "verdict": "Not judged" if m["land_pct"] is None else "Keep" if m["land_pct"] >= 20.0 else "Drop", "best_value": False,
    }


def build(con, until, meters=None):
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
        m = group_metrics(con, name, billing, lanes, j, a, until, strict=public_group, notes=meters)
        basis = m.pop("cost_basis")  # the private object keeps its shape
        m["id"] = pid
        providers.append(m)
        for r in j:
            job_rows.append([len(providers) - 1, round((parse(r["started"]) - a).total_seconds() / 60),
                             round(r["dur_s"] / 60, 1) if r["dur_s"] is not None else None,
                             2 if r["landed"] == 1 and r["brief_type"] == "build" else 1 if r["success"] == 1 else 0,
                             TYPE_CODE.get(r["brief_type"], "o")])
        if public_group:
            public.append(public_row(name, billing, m, j, basis))
    if not public:
        raise Incomplete("no provider reached 10 jobs in the window")
    public.sort(key=lambda r: KIND_ORDER.index(r["kind"]))  # stable: plan, pay as you go, trial credit, free
    # a floor is not a cost, so a plan that only has one cannot be named the cheapest
    candidates = [r for r in public if r["kind"] != "free" and r["cost_basis"] != "floor" and r["verdict"] == "Keep" and r["cents_per_landed_build"] is not None]
    if candidates:
        min(candidates, key=lambda r: (r["cents_per_landed_build"], -r["build_lands"], r["provider"]))["best_value"] = True
    as_of = until.strftime("%Y-%m-%d %H:%M UTC")
    days = HOURS // 24
    on = {b: listed([r["provider"] for r in public if r["cost_basis"] == b]) for b in ("used", "even", "floor")}
    plan_notes = ["A plan is a flat price, not a per-job charge, so its cost depends on how long the allowance lasts."]
    if on["used"]:
        half = [name for _, name, _, lanes in GROUPS if WEEK_SHARE.get(lanes[0]) == 0.5 and name in on["used"]]
        week = "A weekly limit counts as 7/30 of the monthly price" + (
            f", except for {listed(half)}, where a week's limit is half the month's." if half else ".")
        plan_notes.append(f"Ran out: {on['used']}. Our records show the allowance ran out, so the cost is the share of it used in the window. {week} Where we only recorded that it ran out, we split it by tokens.")
    if on["floor"]:
        plan_notes.append(f"Still running, but used faster than an even spread: {on['floor']}. The cost shown is {days}/30 of the monthly price. The real cost is higher, so it reads \"at least\" and cannot be marked lowest cost.")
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
        f"Tokens/s is the median over measured runs, and blank under {MIN_SPEED_RUNS} runs.",
        f"Providers with fewer than {MIN_JOBS} jobs in the window are left out.",
    ] + (["Claude plan jobs and Claude API jobs on models larger than Haiku are not shown."] if hidden else [])
    start, end = a.strftime(FMT), until.strftime(FMT)
    pub = {"window": f"{HOURS} hours to {as_of}", "as_of": as_of, "start": start, "end": end,
           "notes": notes, "rows": public}
    left = [r for r in jobs if r["lane"] not in known]
    priv = {"schema": 1, "left_out": {"jobs": len(left), "lanes": sorted({r["lane"] for r in left})},
            "window": {"from": start, "to": end, "hours": HOURS},
            "job_fields": ["provider_index", "start_min", "run_min", "state_0failed_1good_2landed", "type_b_r_s_p_o"],
            "providers": providers, "jobs": sorted(job_rows, key=lambda r: (r[1], r[0], str(r)))}
    return pub, priv


def listed(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else ""


def write_atomic(path, text):
    refuse_symlinked_parent(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    refuse_symlinked_parent(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".lane_bench.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        try:
            mode = 0o644 if path.is_symlink() else path.stat().st_mode & 0o777
        except OSError:
            mode = 0o644
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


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
        if args.private and any(Path(args.private).resolve().is_relative_to(root) for root in repo_roots()):
            raise Incomplete("--private refuses a path inside the repository: it holds plan prices and quota")
        until = parse(args.now) if args.now else dt.datetime.now(dt.timezone.utc).replace(
            tzinfo=None, minute=0, second=0, microsecond=0)
        db = Path(args.db)
        if not db.is_file():
            raise Incomplete(f"telemetry database not found: {db}")
        con = sqlite3.connect(f"file:{urllib.parse.quote(str(db.resolve()))}?mode=ro", uri=True, timeout=20)
        con.row_factory = sqlite3.Row
        try:
            pub, priv = build(con, until, meter_notes(db.with_name("METERS.md")))
        finally:
            con.close()
    except Exception as exc:  # any failure: say why, keep the published file, exit 1
        print(f"lane_bench_data: {exc}; published file kept", file=sys.stderr)
        return 1
    try:
        if args.private:
            write_atomic(Path(args.private), json.dumps(priv, separators=(",", ":")) + "\n")
        write_atomic(Path(args.out), json.dumps(pub, indent=1, ensure_ascii=False) + "\n")
    except (OSError, ValueError) as error:
        print(f"lane_bench_data: {error}; published file kept", file=sys.stderr)
        return 1
    print(f"wrote {args.out} ({len(pub['rows'])} providers, window {pub['window']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
