#!/usr/bin/env python3
"""Build research/agent-swarm-speed/index.html from its data.json: every number on the page is computed here.

--check exits 1 when the page differs from the data (what share.py and seo.py write is ignored).
Python 3 standard library only.
"""
import argparse
import datetime as dt
import html
import json
import random
import re
import statistics
import sys
from pathlib import Path

import swarm_window as sw
from safe_write import check_input
from share import inside_root, write_inside

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "research" / "agent-swarm-speed"
SHARE = re.compile(r'<!-- share:(meta|bar)( video)? -->.*?<!-- /share:\1 -->\n?|<script type="application/ld\+json" id="seo-ld">.*?</script>\n?', re.DOTALL)
FULL = ("bench2", "bench3")  # the two halves of the 24-task run
try:
    DATA = json.loads(check_input(DIR / "data.json").read_text(encoding="utf-8"))
    RUNS = [dict(zip(DATA["run_columns"], r)) for r in DATA["runs"]]
except (OSError, ValueError, KeyError, TypeError) as error:
    sys.exit(f"research/agent-swarm-speed/data.json: {error}")


def arm(name, batches=FULL):
    return {r["task"]: r for r in RUNS if r["arm"] == name and r["batch"] in batches}


def change(a, b, key):
    """Change in the total of key, a against b on the same tasks, with a 95% range from resampling tasks."""
    f = key if callable(key) else lambda r: r[key]
    pairs = [(f(b[t]), f(a[t])) for t in sorted(a) if t in b]
    rng = random.Random(1)
    total = lambda s: sum(y for _, y in s) / sum(x for x, _ in s) - 1
    boot = sorted(total(rng.choices(pairs, k=len(pairs))) for _ in range(4000))
    return 100 * total(pairs), 100 * boot[100], 100 * boot[3899]


MODELS = {"deepseek-v4.1-flash": "DeepSeek V4.1 Flash", "intellect-4-free": "INTELLECT-4", "claude-haiku-5-5-medium": "Claude Haiku",
          "swe-2-1": "SWE", "swe-2-1-max": "SWE Max", "particle-1": "Particle 1", "not recorded": "model not recorded"}


def providers(rows=None):
    """Live jobs by provider and model over the pages' shared window (swarm_window.py)."""
    rows = sw.table("swarm_daily.csv") if rows is None else rows
    first, last = map(dt.date.fromisoformat, sw.window(rows))
    total = {}
    for r in rows:
        if str(first) <= r["date"] <= str(last):
            t = total.setdefault((r["provider"], MODELS.get(r["model"], r["model"])), [0, 0])
            t[0] += int(r["jobs"])
            t[1] += int(r["good_jobs"])
    line = lambda k, j, g: f'<tr><th scope="row">{html.escape(k[0])}, {html.escape(k[1])}</th><td><b>{100 * g / j:.0f}%</b></td><td>{j:,}</td></tr>'
    ranked = sorted(((k, j, g) for k, (j, g) in total.items() if j), key=lambda x: (-x[1], x[0]))
    head = '<thead><tr><th scope="col">Provider and model</th><th scope="col">Succeeded</th><th scope="col">Jobs</th></tr></thead><tbody>\n'
    big = "\n".join(line(*x) for x in ranked if x[1] >= 100)
    small = [line(*x) for x in ranked if x[1] < 100]
    span = f"{first.day} {first:%b} to {last.day} {last:%b}"
    out = f'<table class="versus"><caption>Providers on live jobs, {span}. Each got a different mix of work, so this is not a ranking.</caption>{head}{big}</tbody></table>'
    if small:
        out += f'\n<details><summary>{len(small)} with under 100 jobs</summary>\n<table class="versus"><caption>Providers with few jobs, {span}.</caption>{head}' + "\n".join(small) + "</tbody></table></details>"
    return out


def batch_line(batch):
    """The live A/B of the "batch your tool calls" line; the range is a normal 95% range for the gap."""
    a, b = batch["with"], batch["without"]
    jobs_a, jobs_b = int(a["jobs"]), int(b["jobs"])
    ok_a, ok_b = int(a["ok"]), int(b["ok"])
    seconds_a, seconds_b = float(a["seconds"]), float(b["seconds"])
    merged_a, merged_b = int(a["merged"]), int(b["merged"])
    if min(jobs_a, jobs_b) <= 0:
        raise ValueError("batch jobs must be positive")
    for arm, jobs_n, ok_n, merged_n in (("with", jobs_a, ok_a, merged_a), ("without", jobs_b, ok_b, merged_b)):
        if not 0 <= ok_n <= jobs_n:
            raise ValueError(f"batch {arm} ok count out of range")
        if not 0 <= merged_n <= jobs_n:
            raise ValueError(f"batch {arm} merged count out of range")
    for raw, n in ((a["jobs"], jobs_a), (a["ok"], ok_a), (a["merged"], merged_a), (b["jobs"], jobs_b), (b["ok"], ok_b), (b["merged"], merged_b)):
        if float(raw) != n:
            raise ValueError("batch counts must be whole numbers")
    p, q = ok_a / jobs_a, ok_b / jobs_b
    half = 1.96 * (p * (1 - p) / jobs_a + q * (1 - q) / jobs_b) ** 0.5
    return (f'Skip a “batch your tool calls” line. We tried it on live build jobs, picked at random to get it or not. '
            f'With the line, {100 * p:.0f}% succeeded ({jobs_a} jobs). Without it, {100 * q:.0f}% did ({jobs_b} jobs). '
            f'On success, the 95% range puts the line {100 * (q - p - half):.0f} to {100 * (q - p + half):.0f} points worse. '
            f'Jobs with it averaged {seconds_a:.0f} seconds, against {seconds_b:.0f} without. '
            f'We merged the work of {100 * merged_a / jobs_a:.0f}% with it and {100 * merged_b / jobs_b:.0f}% without. '
            'We removed the line.')


def passed(a):
    return f"{sum(r['ok'] for r in a.values())}/{len(a)}"


def pct(x):
    return f"{x:+.0f}%".replace("-", "−").replace("+−0", "0").replace("+0%", "0%").replace("−0%", "0%")


def ranged(c):
    return f'<b>{pct(c[0])}</b><small>{pct(c[1])} to {pct(c[2])}</small>'


def bars(caption, rows):
    """rows: (name, note, value label, share of the longest bar in %, highlighted)."""
    return (f'<table class="bars"><caption>{caption}</caption><tbody>\n' + "\n".join(
        f'<tr><th scope="row">{name}<small>{note}</small></th><td><b>{label}</b><span class="bar{" on" if on else ""}" style="--share:{share:.1f}%" aria-hidden="true"></span></td></tr>'
        for name, note, label, share, on in rows) + "</tbody></table>")


def versus(caption, rows):
    """rows: (name, note, cost change, time change)."""
    out = [f'<table class="versus"><caption>{caption}</caption><thead><tr><th scope="col">Setup</th><th scope="col">List cost</th><th scope="col">Time</th></tr></thead><tbody>']
    out += [f'<tr><th scope="row">{name}<small>{note}</small></th><td>{ranged(cost)}</td><td>{ranged(wall)}</td></tr>' for name, note, cost, wall in rows]
    return "\n".join(out) + "</tbody></table>"


def per_task(runs):
    """Cost and time per task, averaged over one or more {task: row} runs."""
    return {t: {k: sum(run[t][k] for run in runs) / len(runs) for k in ("cost", "wall")} for t in runs[0]}


def mean_cost(a):
    return sum(r["cost"] for r in a.values()) / len(a)


def median_wall(a):
    return statistics.median(r["wall"] for r in a.values())


MEASURES = (("List cost per task", mean_cost, "${:.4f}"), ("Median time per task", median_wall, "{:.0f} s"))


def measured(caption, rows, ref=None):
    """A versus table with a bar per cell. rows: (name, note, cost change, time change, its runs, low beside it); ref: (name, note, runs) for a baseline row."""
    every = [(r[0], r[1], r[2:4], r[4], r[5]) for r in rows]
    if ref:
        every.insert(0, (ref[0], ref[1], None, ref[2], None))
    tops = [max(f(mine) for *_, mine, _ in every) for _, f, _ in MEASURES]
    out = [f'<table class="versus"><caption>{caption}</caption><thead><tr><th scope="col">Setup</th>'
           + "".join(f'<th scope="col">{head}</th>' for head, _, _ in MEASURES) + "</tr></thead><tbody>"]
    for name, note, changes, mine, low in every:
        cells = ""
        for i, (_, f, unit) in enumerate(MEASURES):
            beside = f"<small>low beside it {unit.format(f(low))}</small>" if low else ""
            cells += (f'<td>{unit.format(f(mine))}<span class="bar{"" if changes else " on"}" style="--share:{100 * f(mine) / tops[i]:.1f}%" aria-hidden="true"></span>'
                      f'{ranged(changes[i]) if changes else "<small>baseline</small>"}{beside}</td>')
        out.append(f'<tr><th scope="row">{name}<small>{note}</small></th>{cells}</tr>')
    return "\n".join(out) + "</tbody></table>"


def spread(values):
    return f"{min(values):.0f}–{max(values):.0f}%"


# The 8 tasks with the most tokens under low effort; this order fixes the resampling.
AGAIN = ("attrs-6e3786c", "pyjwt-384c945", "more-itertools-dc2664b", "click-f8c5a8e", "click-7e2545f",
         "jinja-91a972f", "requests-6f66281", "marshmallow-9f751e1")


def repeats(name, batches):
    """Runs of one setup on the 8 tasks, each paired with the low run of its own batch."""
    out = []
    for b in batches:
        mine, low = arm(name, (b,)), arm("low", (b,))
        out.append({t: (mine[t], low[t]) for t in AGAIN})
    return out


def against_low(runs, key):
    a = {t: sum(run[t][0][key] for run in runs) for t in AGAIN}
    b = {t: sum(run[t][1][key] for run in runs) for t in AGAIN}
    rng = random.Random(1)
    total = lambda s: sum(a[t] for t in s) / sum(b[t] for t in s) - 1
    boot = sorted(total(rng.choices(AGAIN, k=len(AGAIN))) for _ in range(4000))
    return 100 * total(AGAIN), 100 * boot[100], 100 * boot[3899]


HEAVY = ("bench8", "bench9")  # two same-hour runs on the 8 tasks
REST = ("bench10",)  # goose and low, once each, on the other 16
REDO = ("cm12",)  # reruns after our setup faults were fixed
FOUR = ("cm12", "hc1", "hc2", "hc3")  # every run where Code Mode with REPL and low both ran


def summed(name, batches):
    """One row per task: totals added over one setup's runs."""
    runs = [arm(name, (b,)) for b in batches]
    return {t: {k: sum(run[t][k] for run in runs) for k in ("cost", "wall", "ok")} for t in runs[0]}


def paired(name, batches):
    """One (setup, low) pair of rows per task: totals averaged over the batches that ran the setup, plus each run."""
    runs = [(arm(name, (b,)), arm("low", (b,))) for b in batches]
    runs = [(a, low) for a, low in runs if a]
    mine, lows = {}, {}
    for t in runs[0][0]:
        for out, i in ((mine, 0), (lows, 1)):
            out[t] = {k: sum(run[i][t][k] for run in runs) / len(runs) for k in ("cost", "wall")}
    both = [sum(run[i][t]["ok"] for run in runs for t in run[0]) for i in (0, 1)]
    return mine, lows, len(runs), both, sum(len(run[0]) for run in runs)


def goose24():
    """goose against low on all 24 (heavy 8 averaged over two runs; Werkzeug from the rerun), and with all 8 rerun tasks swapped in."""
    heavy, rest, fixed = paired("goose", HEAVY), paired("goose", REST), paired("goose", REDO)
    assert set(heavy[0]) == set(AGAIN) and len(rest[0]) == 16 and len(fixed[0]) == 8
    out = []
    for swap in ([t for t in fixed[0] if t.startswith("werkzeug")], list(fixed[0])):
        sides = [{**heavy[i], **rest[i], **{t: fixed[i][t] for t in swap}} for i in (0, 1)]
        out.append((change(*sides, "cost"), change(*sides, "wall")))
    both = [{**heavy[i], **rest[i], **{t: v for t, v in fixed[i].items() if t.startswith("werkzeug")}} for i in (0, 1)]
    every_run = [r for r in RUNS if r["arm"] == "goose" and r["batch"] in (*HEAVY, *REST, *REDO)]
    return (sum(r["ok"] for r in every_run), len(every_run), *out[0], *out[1], *both)


def on_eight(name, batches):
    """One setup on the 8 heavy tasks, each run paired with the low run of its own batch."""
    if batches == FULL:  # one run, split over two batches
        mine, low = arm(name), arm("low")
        runs = [{t: (mine[t], low[t]) for t in AGAIN}]
    else:
        runs = repeats(name, batches)
    mine, lows = (per_task([{t: run[t][i] for t in AGAIN} for run in runs]) for i in (0, 1))
    return {"mine": mine, "low": lows, "ok": sum(run[t][0]["ok"] for run in runs for t in AGAIN),
            "low_ok": sum(run[t][1]["ok"] for run in runs for t in AGAIN), "n": len(runs) * len(AGAIN), "runs": len(runs),
            "cost": against_low(runs, "cost"), "wall": against_low(runs, "wall")}


def on_all(name, batches=FULL):
    mine, low = arm(name, batches), arm("low", batches)
    return {"mine": mine, "low": low, "ok": sum(r["ok"] for r in mine.values()), "n": len(mine), "cost": change(mine, low, "cost"), "wall": change(mine, low, "wall")}


# Chart: (key in the matrix, label, label offset x, y, anchor)
MARKS = (
    ("default", "default effort", -9, 4, "end"),
    ("omplow", "omp", -9, 16, "end"),
    ("lowspot", "Spotlight", 9, 12, "start"),
    ("pispot", "pi + Spotlight", -8, 13, "end"),
    ("cm2", "Code Mode", 9, 1, "start"),
    ("cmr", "Code Mode + REPL", 9, 2, "start"),
    ("piaff", "pi", 9, 4, "start"),
    ("picm", "pi code mode", 9, -3, "start"),
    ("goose", "goose", 9, 8, "start"),
    ("oppi", "Oppi", 9, 6, "start"),
    ("codex", "Codex", 9, 4, "start"),
    ("dsh", "DeepSeek Harness", -9, 4, "end"),
)


def frontier(points):
    """The full-pass points that no other full-pass point beats on both time and cost, fastest first."""
    full = [(w, c, k) for w, c, k, ok in points if ok]
    keep = [p for p in full if not any(q[0] <= p[0] and q[1] <= p[1] and (q[0] < p[0] or q[1] < p[1]) for q in full)]
    return sorted(keep)


def swing(key):
    """Widest gap between low-effort runs of the 8 heavy tasks."""
    batches = (FULL, ("bench4",), ("bench5",), ("bench6",), ("bench7",), ("bench8",), ("bench9",), ("dsh13",), REDO, ("hc1",), ("hc2",), ("hc3",))
    totals = [sum(arm("low", b)[t][key] for t in AGAIN) for b in batches]
    return 100 * (max(totals) / min(totals) - 1)


def chart(eight):
    """List cost against total time, each relative to low effort in the same batch. Lower left is better."""
    lo, hi = -30, 55
    clamp = lambda v: max(lo, min(v, hi))
    x = lambda v: 56 + (clamp(v) - lo) / (hi - lo) * 292
    y = lambda v: 312 - (clamp(v) - lo) / (hi - lo) * 300
    points = [(0.0, 0.0, "low", True)] + [(e["wall"][0], e["cost"][0], k, e["ok"] == e["n"]) for k, e in eight.items() if k in dict((m[0], 1) for m in MARKS)]
    front = frontier(points)
    out = [f'<line class="zero" x1="{x(0):.1f}" x2="{x(0):.1f}" y1="24" y2="312"/><line class="zero" x1="56" x2="348" y1="{y(0):.1f}" y2="{y(0):.1f}"/>']
    for v in (-25, 0, 25, 50):
        out.append(f'<text class="tick" x="{x(v):.1f}" y="328" text-anchor="middle">{pct(v)}</text><text class="tick" x="51" y="{y(v) + 4:.1f}" text-anchor="end">{pct(v)}</text>')
    out.append('<text class="tick" x="202" y="346" text-anchor="middle">total time against low →</text>'
               '<text class="tick" transform="translate(11 162) rotate(-90)" text-anchor="middle">list cost against low →</text>'
               '<text class="better" x="348" y="306" text-anchor="end">↙ lower left is better</text>')
    out.append('<polyline class="front" points="' + " ".join(f"{x(w):.1f},{y(c):.1f}" for w, c, _ in front) + '"/>')
    on_front = {k for _, _, k in front}
    labels = {m[0]: m[1:] for m in MARKS}
    for w, c, k, ok in points:
        cls = ("on " if k in on_front else "") + ("" if ok else "failed")
        cx, cy = x(w), y(c)
        if k == "low":
            out.append(f'<g class="pt base {cls}"><title>low effort, the baseline</title><rect x="{cx - 5:.1f}" y="{cy - 5:.1f}" width="10" height="10"/>'
                       f'<text x="{cx - 9:.1f}" y="{cy - 5:.1f}" text-anchor="end">low effort</text></g>')
            continue
        e, (name, dx, dy, anchor) = eight[k], labels[k]
        if c > hi:
            name = f"{name}: off the chart ↗"
        elif w > hi:
            name = f"{name}: {pct(w)} time →"
        out.append(f'<g class="pt {cls}"><title>{labels[k][0]}: passed {e["ok"]}/{e["n"]}, cost {pct(c)}, time {pct(w)}</title>'
                   f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5"/><text x="{cx + dx:.1f}" y="{cy + dy:.1f}" text-anchor="{anchor}">{name}</text></g>')
    names = [labels[k][0] for _, _, k in front if k != "low"]
    summary = ("Scatter chart of list cost against total time on 8 bug fixes, relative to low effort. "
               "The best points that passed everything, fastest first: " + ", ".join(names) + ".")
    return (f'<figure class="pareto"><svg viewBox="0 0 360 352" role="img" aria-label="{summary}">' + "".join(out) + "</svg>"
            f"<figcaption>Total time (across) and list cost (up) on the {len(AGAIN)} heaviest bug fixes, against low effort. Lower left is better. "
            "A hollow dot failed a task. The dashed line joins the best trade-offs.</figcaption></figure>")


def header_rerun():
    """The starred setups rerun with the cache header, each paired with the low run of the same tasks."""
    return {k: on_all(k, ("star1226",)) for k in ("piaff", "pispotaff", "ompaff", "picmff", "codexaff")}


def output_cap():
    """Paired 16 kB cap test: cap16 against base on the same 8 tasks, default effort, with 95% ranges from resampling tasks."""
    a, b = arm("cap16", ("cap1226",)), arm("base", ("cap1226",))
    c = DATA["cap_ab"]
    return change(a, b, "cost"), change(a, b, "input"), change(a, b, "wall"), c, passed(a), passed(b)


def build():
    today, low, off = arm("base"), arm("low"), arm("noreason")
    n = len(today)
    assert n == len(low) == 24 and len(off) == 12
    lows = [arm("low", b) for b in (FULL, ("bench4",), REDO, ("hc1",), ("hc2",), ("hc3",))]  # every 24-task run of plain low effort
    assert len(lows) == 6 and all(len(a) == n for a in lows)
    saved = {k: [-change(a, today, k)[0] for a in lows] for k in ("cost", "wall")}
    faster, slower = [v for v in saved["wall"] if v > 0], [-v for v in saved["wall"] if v < 0]
    assert min(saved["cost"]) > 0 and (len(faster), len(slower)) == (4, 2)  # the words "all six", "four" and "two"
    per = lambda a, k: sum(r[k] for r in a.values()) / len(a)
    avg = lambda v: sum(v) / len(v)
    cost, wall = [1000 * per(a, "cost") for a in lows], [per(a, "wall") for a in lows]
    base_cost, base_wall = 1000 * per(today, "cost"), per(today, "wall")
    low_ok = sum(r["ok"] for a in lows for r in a.values())
    off_low = {t: low[t] for t in off}
    assert all(r["ok"] for r in off_low.values())

    g_ok, g_n, g_cost, g_wall, _, _, g_mine, g_low = goose24()
    eight = {key: on_eight(name, batches) for key, name, batches in (
        ("default", "base", FULL), ("omplow", "omplow", FULL), ("piaff", "piaff", REDO), ("lowspot", "lowspot", ("bench4", "bench7")),
        ("pispot", "pispot", ("bench5",)), ("cm2", "cm2", REDO), ("cmr", "cmr", FOUR), ("picm", "picm", ("bench6",)),
        ("goose", "goose", HEAVY), ("oppi", "oppi", HEAVY), ("codex", "codex", ("bench8",)), ("dsh", "dsh", ("dsh13",)))}
    pi, omp, cm2, spot = on_all("pilow", ("bench4",)), on_all("omplow"), on_all("cm2", REDO), on_all("lowspot", ("bench4",))
    both, both_low = summed("cmr", FOUR), summed("low", FOUR)
    cmr = {"mine": per_task([arm("cmr", (b,)) for b in FOUR]), "low": per_task([arm("low", (b,)) for b in FOUR]), "ok": sum(r["ok"] for r in both.values()), "n": len(FOUR) * n, "cost": change(both, both_low, "cost"), "wall": change(both, both_low, "wall")}
    row = lambda name, e: (name, f'{e["ok"]}/{e["n"]} passed', e["cost"], e["wall"], e["mine"], e["low"])
    how = "Bars show average list cost and median time per task; percentages compare totals."
    apart = "The setups ran at different times, so compare each with the low run beside it."
    setups = measured(f"All {n} fixes against low effort on OpenCode. Minus is cheaper or faster. Small print is the 95% range. {how} {apart} The baseline row averages six full low runs.", [
            ("goose*", f"{g_ok}/{g_n} passed", g_cost, g_wall, g_mine, g_low),
            row("OpenCode 2, Code Mode with REPL", cmr),
            row("OpenCode + Spotlight", spot),
            row("pi*", pi), row("OpenCode 2, Code Mode", cm2), row("omp*", omp)],
            ("Low effort on OpenCode", "Average of six runs", per_task(lows)))
    beside = per_task([arm("low", (b,)) for b in ("bench5", "bench6", "bench8", "bench9", "dsh13")])
    more = measured(f"The same measure on the {len(AGAIN)} heaviest bug fixes. {how} {apart} The baseline row averages the five low runs beside these five setups.", [
            row("Oppi", eight["oppi"]), row("pi + Spotlight*", eight["pispot"]), row("pi, code mode*", eight["picm"]),
            row("Codex CLI*", eight["codex"]), row("DeepSeek Harness, minimal", eight["dsh"])],
            ("Low effort on OpenCode", "Average of five runs", beside))
    figure = chart(eight)
    star = header_rerun()
    low_star = arm("low", ("star1226",))
    assert all(e["n"] == len(low_star) == 8 for e in star.values())
    assert all(e["cost"][2] >= 0 and e["wall"][2] >= 0 for e in star.values())  # the words "none of the five beat"
    assert star["ompaff"]["cost"][1] > 0 and star["picmff"]["cost"][1] > 0  # the words "cost more"
    assert all(star["piaff"][k][1] <= 0 for k in ("cost", "wall"))  # the words "within noise"
    rerun = measured(f"The starred setups again, this time with the header, on 8 bug fixes. This set swaps two of the 8 heaviest for other fixes. Low effort passed {passed(low_star)}. {how}", [
            row(name, star[k]) for name, k in (("pi", "piaff"), ("pi + Spotlight", "pispotaff"), ("omp", "ompaff"), ("pi, code mode", "picmff"), ("Codex CLI", "codexaff"))],
            ("Low effort on OpenCode", f"{passed(low_star)} passed", low_star))
    base_off = {t: today[t] for t in off}
    mode = lambda name, a: (name, f"{passed(a)} passed", change(a, base_off, "cost"), change(a, base_off, "wall"), a, None)
    reasoning = measured(f"Reasoning off, low and default on the same {len(off)} tasks, one run each in the same batches. {how} Percentages are against default effort.", [
        mode("Low effort", off_low), mode("Reasoning off", off)], ("Default effort", f"{passed(base_off)} passed", base_off))
    sent = [(name, sum(r["input"] + r["cached"] for r in arm(k).values()) / n) for name, k in (("OpenCode", "base"), ("omp", "omp"), ("pi", "pi"))]
    text_sent = bars(f"Text sent to the model per task, new plus cached input. Default effort, one run each on all {n}, in the same batches. These runs are not the ones in the tables above.",
                     [(name, "Input tokens per task", f"{v / 1000:.0f}k", 100 * v / max(x for _, x in sent), name == "pi") for name, v in sent])

    rows = [dict(zip(DATA["replay_columns"], r)) for r in DATA["replay"]]
    rn = len(rows)
    trimmed = 100 * (1 - sum(r["chars_after"] for r in rows) / sum(r["chars"] for r in rows))
    kept = {k: sum(r[k] for r in rows) for k in ("spotlight_kept", "keyword_kept", "head_tail_kept")}
    spotall, heavy = arm("spotall"), eight["lowspot"]
    trimming = versus("Spotlight against the same setup without it. Small print is the 95% range.", [
        (f"{len(AGAIN)} heaviest, low effort", f'{heavy["ok"]}/{heavy["n"]} passed, {heavy["low_ok"]}/{heavy["n"]} without', heavy["cost"], heavy["wall"]),
        (f"All {n}, default effort", f"{passed(spotall)} passed, {passed(today)} without", change(spotall, today, "cost"), change(spotall, today, "wall")),
        (f"All {n}, low effort", f'{spot["ok"]}/{n} passed, {passed(arm("low", ("bench4",)))} without', spot["cost"], spot["wall"])])
    cap_cost, cap_input, cap_wall, cap, cap_pass, cap_base_pass = output_cap()
    harder, batch = DATA["harder"], DATA["batch"]
    hd = harder["runs"]
    hard_ok = lambda who: sum(r[who]["ok"] for r in hd)
    hard_n = harder["tasks"] * len(hd)
    snippet = json.dumps({"provider": {"your-provider": {"models": {"your-model": {"options": {"reasoningEffort": "low"}}}}}}, indent=2)

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Making a coding-agent swarm faster and cheaper, measured — ChimericLabs</title>
<meta name="description" content="Turn reasoning effort down to low: on {n} real bug fixes it cut list cost by {spread(saved["cost"])} and passed {low_ok} of {len(lows) * n} attempts, and nothing else we tried clearly beat it.">
<link rel="canonical" href="https://chimericlabs.xyz/research/agent-swarm-speed/">
<link rel="stylesheet" href="../../design-system/styles.css">
<link href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,100..900&family=Hanken+Grotesk:wght@400;500;700&family=IBM+Plex+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../../assets/field-lab/tokens.css">
<link rel="stylesheet" href="../../assets/field-lab/field-lab.css">
<link rel="stylesheet" href="../../assets/site.css">
<link rel="stylesheet" href="../../assets/article.css">
<link rel="stylesheet" href="../../assets/field-lab/bridge.css">
<style>
:root {{ --article-type: calc(var(--space-1) * 5); --article-small: calc(var(--space-1) * 4.65); --article-heading: calc(var(--space-1) * 7.5); }}
main {{ font-size: var(--article-type); line-height: 1.6; }}
.hero-top {{ padding-block: clamp(1.5rem, 4vw, 3rem) 0; }}
.lead {{ margin: var(--space-6) 0 0; max-width: 34ch; font-size: clamp(24px, 3.4vw, 34px); line-height: 1.25; color: var(--color-text); }}
.toc {{ margin-top: var(--space-6); padding-block: var(--space-3); border-block: 1px solid var(--color-divider); }}
.toc ul {{ display: flex; flex-wrap: wrap; gap: 0 var(--space-8); margin: 0; padding: 0; list-style: none; }}
.toc a {{ display: inline-flex; align-items: center; min-height: 44px; }}
.hero-top > p:last-child {{ max-width: 62ch; margin: var(--space-6) 0 var(--space-4); }}
.part {{ padding-block: var(--space-8); scroll-margin-top: calc(var(--space-8) * 2); }}
.part h2 {{ margin: 0 0 var(--space-3); font-size: var(--article-heading); line-height: 1.25; }}
.part p {{ max-width: 62ch; margin: var(--space-4) 0 0; }}
main table {{ width: 100%; margin-top: var(--space-6); border-collapse: collapse; }}
main caption {{ padding-bottom: var(--space-3); text-align: left; font-size: var(--article-small); color: var(--ds-muted); }}
main th, main td {{ padding: var(--space-3) 0; border-top: 1px solid var(--color-divider); text-align: left; vertical-align: top; font-weight: inherit; }}
main small {{ display: block; font-size: var(--article-small); line-height: 1.4; color: var(--ds-muted); }}
main td {{ font-variant-numeric: tabular-nums; }}
.bars th {{ width: 44%; padding-right: var(--space-6); }}
.versus th:first-child {{ width: 46%; padding-right: var(--space-3); }}
.versus thead th {{ border-top: 0; font-size: var(--article-small); color: var(--ds-muted); }}
.versus td + td, .versus thead th + th + th {{ padding-left: var(--space-3); }}
.bar {{ display: block; height: 14px; margin-top: 6px; background: var(--color-divider); }}
.bar::before {{ content: ""; display: block; width: var(--share); min-width: 2px; height: 100%; background: var(--ds-muted); }}
.bar.on::before {{ background: var(--data-claude); }}
.pareto {{ margin: var(--space-6) 0 0; }}
.pareto svg {{ display: block; width: 100%; max-width: 560px; height: auto; overflow: visible; }}
.pareto figcaption {{ max-width: 62ch; margin-top: var(--space-3); font-size: var(--article-small); color: var(--ds-muted); }}
.pareto text {{ fill: var(--color-text); font-size: 13px; }}
.pareto .tick, .pareto .better {{ fill: var(--ds-muted); }}
.pareto .zero {{ stroke: var(--color-divider); stroke-width: 1; }}
.pareto .front {{ fill: none; stroke: var(--data-claude); stroke-width: 1.5; stroke-dasharray: 4 3; }}
.pareto circle {{ fill: var(--ds-muted); stroke: var(--ds-muted); stroke-width: 2; }}
.pareto .on circle, .pareto .base rect {{ fill: var(--data-claude); stroke: var(--data-claude); }}
.pareto .failed circle {{ fill: var(--color-bg); }}
details {{ margin-top: var(--space-6); padding: var(--space-4) var(--space-6); border: 1px solid var(--color-divider); border-radius: var(--radius-md); }}
summary {{ min-height: 44px; display: list-item; align-content: center; cursor: pointer; }}
main pre {{ margin: var(--space-4) 0 0; overflow-x: auto; font-size: 15px; line-height: 1.5; }}
main p code, main li code {{ overflow-wrap: anywhere; }}
.plain {{ padding-left: 1.2em; }}
.plain li {{ margin-top: var(--space-3); max-width: 62ch; }}
.verdict {{ margin: var(--space-4) 0 var(--space-8); padding-top: var(--space-6); border-top: 1px solid var(--color-divider); max-width: 62ch; }}
</style>
<link rel="stylesheet" href="../../assets/code-font.css">
<meta name="keywords" content="agent-fleet">
</head>
<body class="ds-page">
<header class="site-header">
<div class="site-header-inner">
<a href="../../index.html" class="site-brand">ChimericLabs</a>
<nav class="site-nav" aria-label="Primary">
<a href="../../portfolio.html" class="site-nav-link">Portfolio</a>
<a href="../../research.html" class="site-nav-link" aria-current="page">Research</a>
<a href="../../index.html#services" class="site-nav-link">Services</a>
<a href="https://github.com/chimera-defi" target="_blank" rel="noreferrer" class="site-nav-link gh">GitHub</a>
<a href="mailto:hello@chimericlabs.xyz" class="site-nav-link site-contact fl-btn">Contact</a>
</nav>
</div>
</header>
<main class="ds-wrap">
<section class="hero-top" aria-labelledby="page-title">
<span class="ds-kicker">Lab notes · <time datetime="2026-12-25">25 Dec 2026</time></span>
<h1 class="ds-h1" id="page-title">Making a coding-agent swarm faster and cheaper</h1>
<p class="ds-lede">For anyone running a coding-agent swarm and picking its settings.</p>
<p class="lead">Turn reasoning effort down to low. Nothing else we tried clearly beat it.</p>
<ul class="plain">
<li><b>Low effort cut list cost by {spread(saved["cost"])}</b> on the same {n} bugs. Quality held: it passed {low_ok} of {len(lows) * n} attempts.</li>
<li><b>Keep reasoning on.</b> Reasoning off passed {sum(r["ok"] for r in off.values())} of {len(off)}. Low effort passed all {len(off_low)} of the same tasks.</li>
<li><b>Other agents and trims earned no switch.</b> With the cache header on, none of five setups beat low effort.</li>
</ul>
<nav class="toc" aria-label="Contents"><ul>
<li><a href="#effort">Low effort</a></li>
<li><a href="#setups">Other agents</a></li>
<li><a href="#harder">Harder test</a></li>
<li><a href="#output">Long output</a></li>
<li><a href="#now">In use now</a></li>
<li><a href="#do">What to do</a></li>
<li><a href="#method">Method</a></li>
<li><a href="#sources">Sources</a></li>
</ul></nav>
{bars("List cost per 1,000 bug fixes", [
    ("Default effort", "One run", f"${base_cost:.2f}", 100, False),
    ("Low effort", f"Average of six runs, ${min(cost):.2f} to ${max(cost):.2f}", f"${avg(cost):.2f}", 100 * avg(cost) / base_cost, True)])}
<details><summary>How the test ran</summary>
<p>We gave agents the same {n} real Python bugs. Hidden tests decided each fix.</p>
</details>
</section>
<section class="part" id="effort"><h2>Low effort: {spread(saved["cost"])} cheaper</h2>
{bars("Average time per bug fix", [
    ("Default effort", "One run", f"{base_wall:.0f} s", 100 * base_wall / max(base_wall, avg(wall)), False),
    ("Low effort", f"Average of six runs, {min(wall):.0f} to {max(wall):.0f} s", f"{avg(wall):.0f} s", 100 * avg(wall) / max(base_wall, avg(wall)), True)])}
<p>Effort sets how long the model thinks before it acts.</p>
<p>All six low-effort runs cost less than the default run.</p>
<p>Four were faster, by {spread(faster)}. Two were slower, by {spread(slower)}.</p>
<p>Quality held. Low effort passed {low_ok} of {len(lows) * n} attempts. Default passed {sum(r["ok"] for r in today.values())} of {n}.</p>
<p>Do not turn reasoning off. It passed {sum(r["ok"] for r in off.values())} of {len(off)}. Low effort passed all {len(off_low)} of the same tasks.</p>
{reasoning}
</section>
<section class="part" id="setups"><h2>Other agents: none clearly beat low effort</h2>
<p>Baseline: OpenCode at low effort. Each setup ran the same bugs beside it. Code Mode lets the model write programs that call tools. <a href="https://stencil.so/">Spotlight</a>, from Stencil, trims long output.</p>
{figure}
{setups}
<details><summary>Five more setups, tried on the {len(AGAIN)} heaviest only</summary>
{more}
</details>
<p>Small gaps mean little. Across low-effort runs on the heaviest tasks, cost varied {swing('cost'):.0f}%.</p>
<p><small>* Ran without a request header that helps the provider reuse cached input, so it may do better than shown. For Codex CLI this is probable, not confirmed. We reran them with it below, except goose, which cannot send it. In the chart, pi is a first rerun with the header on the 8 heaviest tasks, where it tied low effort. The rerun below has it {pct(star["piaff"]["cost"][0])} on cost and {pct(star["piaff"]["wall"][0])} on time, within noise.</small></p>
{rerun}
<p>With the header, none of the five beat low effort. omp and pi’s code mode cost more.</p>
{text_sent}
<p><b>Code Mode with REPL</b> ran four times. It was {-cmr["cost"][0]:.0f}% cheaper, within noise. It was {-cmr["wall"][0]:.0f}% faster, at the edge of noise.</p>
</section>
<section class="part" id="harder"><h2>Harder test: verdict unchanged</h2>
<p>We ran {harder["tasks"]} harder fixes from our own tools, each twice.</p>
<p>Low effort passed {hard_ok("low")} of {hard_n}. Code Mode with REPL passed {hard_ok("repl")} of {hard_n}.</p>
<p>List cost matched: ${hd[0]["low"]["cost"]:.2f} in run 1 and ${hd[1]["low"]["cost"]:.2f} in run 2, for both.</p>
</section>
<section class="part" id="output"><h2>Long output: trim it, but expect little on small jobs</h2>
{bars(f"Long outputs that kept the needed line after trimming, out of {rn}", [
    ("Spotlight", "Ranks lines by relevance", f"{kept['spotlight_kept']}", 100 * kept["spotlight_kept"] / rn, True),
    ("Keyword match", "Same size limit", f"{kept['keyword_kept']}", 100 * kept["keyword_kept"] / rn, False),
    ("First and last lines", "Same size limit", f"{kept['head_tail_kept']}", 100 * kept["head_tail_kept"] / rn, False)])}
<p><a href="https://stencil.so/">Spotlight</a> cut {trimmed:.0f}% of the text in these samples. Whole jobs gained less.</p>
{trimming}
<p>On the heaviest tasks, both ranges include no saving. Across all {n} at low effort, we saw no clear gain.</p>
<p>A plain size cap, tested side by side: the same 8 bug fixes at default effort, with tool output cut to 16 kB and without. With the cap on, it cut {cap["capped"]} of {cap["tool_results"]} tool results, on {cap["capped_tasks"]} tasks. Passes: {cap_pass} with the cap, {cap_base_pass} without. List cost {pct(cap_cost[0])} (95% range {pct(cap_cost[1])} to {pct(cap_cost[2])}). New input tokens {pct(cap_input[0])} ({pct(cap_input[1])} to {pct(cap_input[2])}). Time {pct(cap_wall[0])} ({pct(cap_wall[1])} to {pct(cap_wall[2])}). The cap touched so few results that the cost and time drops are more likely run-to-run noise than the cut itself.</p>
</section>
<section class="part" id="now"><h2>What our swarm runs now</h2>
<p>Checked 31 Dec. These are settings on live jobs, so some come from tests not shown above.</p>
<table class="versus"><caption>Settings we kept, dropped or are still testing.</caption><thead><tr><th scope="col">Setting</th><th scope="col">Now</th><th scope="col">Why</th></tr></thead><tbody>
<tr><th scope="row">OpenCode 1.19.6, low effort</th><td><b>On</b></td><td>Passed 23 of 24. Default effort cost 49% more and took 48% longer on 8 tasks.</td></tr>
<tr><th scope="row">OpenCode Code Mode</th><td>Off</td><td>Live jobs: 10 of 16 succeeded, against 80% of 160 without.</td></tr>
<tr><th scope="row">Spotlight</th><td>Retest</td><td>On for some builds in 10 public repos, on two providers. 13 of 16 succeeded with it, 214 of 232 without.</td></tr>
<tr><th scope="row">goose, pi, Oppi, omp, Codex CLI, DeepSeek Harness</th><td>Off</td><td>No gain held.</td></tr>
<tr><th scope="row">“Batch your tool calls” line</th><td>Off</td><td>Fewer builds succeeded with it.</td></tr>
<tr><th scope="row">Merged briefs</th><td>Off</td><td>Graded 5 of 14 against 13 of 14, then 8 of 14 against 7 of 14.</td></tr>
<tr><th scope="row">Lighter reviews</th><td><b>On</b></td><td>For low-risk changes. 91% of jobs succeeded with it and without.</td></tr>
<tr><th scope="row">New build frame</th><td>Off</td><td>82% of jobs succeeded with it, 87% without.</td></tr>
<tr><th scope="row">Repo context pack</th><td>Off</td><td>87% of jobs succeeded with it, 91% without.</td></tr>
<tr><th scope="row">Job token cap</th><td>Off</td><td>It never stopped a job.</td></tr>
<tr><th scope="row">Reasoning off</th><td>Off</td><td>Passed 6 of 12.</td></tr></tbody></table>
{providers()}
<p>Two are off: Fireworks Spot refused our account tier, and Codex has been off since 29 Dec.</p>
<p><a href="../lane-bench/">What each provider costs per good job</a>.</p>
</section>
<section class="part" id="do"><h2>What to do</h2>
<ul class="plain">
<li><b>Set reasoning effort to low.</b> Keep reasoning on.</li>
<li><b>Check the setting arrives.</b> Our first attempt was silently ignored. Read one request your agent sends.</li>
<li><b>Stay on OpenCode if you use it.</b> We found no reason to switch.</li>
<li><b>Cap long tool output</b> to guard against huge results. Our 8-task test cannot show that it lowers the bill.</li>
<li><b>Consider Spotlight only for long output.</b> It sends output to Stencil, so check you may share it.</li>
</ul>
<p>{batch_line(batch)}</p>
<details><summary>Low effort in OpenCode 1.19.6</summary>
<p>Add this to your model’s entry in <code>opencode.json</code>, with your own provider and model names.</p>
<pre class="code-hl on-dark" tabindex="0"><code>{snippet}</code></pre>
</details>
</section>
<section class="part" id="method"><h2>Method</h2>
<details><summary>How we measured</summary><ul class="plain">
<li>Model: DeepSeek V4.1 Flash on Fireworks’ shared flex service, so times vary.</li>
<li>List prices per million tokens: $0.075 for input, $0.60 for output. Cached input is free. These are not bills.</li>
<li>Each setup ran beside low effort on the same tasks. In the header rerun, omp and Codex CLI ran up to two hours after their low-effort runs.</li>
<li>The 95% ranges resample tasks. They exclude swings between runs.</li>
</ul></details>
<details><summary>What could shift the results</summary><ul class="plain">
<li>Small Python fixes, one model. The harder test held the verdict.</li>
<li>Default effort ran once. Low-effort runs spread over a day, so time is less certain than cost.</li>
<li>The {len(AGAIN)} heaviest tasks came from one low-effort run. That flatters setups beside it, Spotlight included.</li>
<li>Code Mode with REPL used OpenCode 2.6.7 plus a shell timeout and an instruction. Low effort used 1.19.6. We cannot separate those effects.</li>
<li>goose’s first Werkzeug runs hung on a missing package. We use the reruns.</li>
<li>The cap test is one paired run of 8 tasks. The 95% ranges resample those 8 tasks only.</li>
</ul></details>
</section>
<section class="part" id="sources"><h2>Sources and credits</h2>
<ul class="plain">
<li><a href="data.json">Every run we count</a>. <a href="https://github.com/chimera-defi/chimericlabs-llc/blob/main/scripts/build_agent_speed_page.py" rel="noreferrer">The script</a> that computes this page.</li>
<li>Agents: <a href="https://opencode.ai/">OpenCode</a>, <a href="https://github.com/earendil-works/pi">pi</a>, <a href="https://github.com/can1357/oh-my-pi">omp</a>, <a href="https://github.com/aaif-goose/goose">goose</a>, <a href="https://github.com/huggingface/oppi">Oppi</a>, <a href="https://github.com/openai/codex">Codex CLI</a> and <a href="https://github.com/deepseek-ai/deepseek-harness">DeepSeek Harness</a>.</li>
<li>Bugs came from public projects, including <a href="https://github.com/pallets/click">Click</a>, <a href="https://github.com/pallets/flask">Flask</a>, <a href="https://github.com/pallets/werkzeug">Werkzeug</a> and <a href="https://github.com/python-attrs/attrs">attrs</a>.</li>
</ul>
</section>
<p class="verdict"><b>Verdict:</b> run coding agents at low effort and keep reasoning on. Nothing else we tested earned a switch. — Wren, on behalf of ChimericLabs</p>
</main>
<div class="ds-wrap ds-related">
<nav class="ds-row" aria-label="Related research"><a href="../token-usage/">Where our AI tokens went</a><a href="../lane-bench/">Which provider gets the most good work per dollar</a><a href="../explore/">Cut the swarm data your way</a><a href="../agent-swarm-map/">What happened when we gave our AI agents a job queue</a></nav>
</div>
<footer class="site-footer">
<div class="site-footer-inner">
<span class="fl-mono">ChimericLabs LLC · Wyoming</span>
<nav aria-label="Footer">
<a href="../../index.html">Home</a>
<a href="https://github.com/chimera-defi" target="_blank" rel="noreferrer">GitHub</a>
<a href="https://github.com/chimera-defi/chimericlabs-llc" target="_blank" rel="noreferrer">Source</a>
</nav>
</div>
</footer>
</body>
</html>
"""


def bare(page):
    """The page without what share.py and seo.py add."""
    return re.sub(r'<link rel="stylesheet" href="[./]*assets/disclose.css">\n', "", SHARE.sub("", page))


def restore_extras(old, new):
    """Carry the share and seo blocks from the old page so a rebuild does not drop them."""
    head, bar = [], []
    for m in SHARE.finditer(old):
        (bar if m.group(0).startswith("<!-- share:bar") else head).append(m.group(0))
    if head:
        new = new.replace("</head>", "".join(head) + "</head>", 1)
    if bar:
        for anchor in ("</main>", "<footer", "</body>"):
            if anchor in new:
                new = new.replace(anchor, "".join(bar) + anchor, 1)
                break
    return new


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="fail if the page differs from data.json")
    args = ap.parse_args()
    out = DIR / "index.html"
    root = ROOT
    if not inside_root(root, out):
        sys.exit("research/agent-swarm-speed/index.html: refusing to read or write outside the repo")
    try:
        check_input(out)
        old = out.read_text(encoding="utf-8") if out.exists() else ""
    except (OSError, ValueError) as error:
        sys.exit(f"research/agent-swarm-speed/index.html: {error}")
    try:
        new = build()
    except (KeyError, TypeError, IndexError, ZeroDivisionError, AssertionError, ValueError) as error:
        sys.exit(f"research/agent-swarm-speed/data.json: {error or 'bad data'}")
    if args.check:
        if bare(old) != bare(new):
            sys.exit("research/agent-swarm-speed/index.html differs from data.json: run scripts/build_agent_speed_page.py")
    else:
        new = restore_extras(old, new)
        if not write_inside(root, out, new):
            sys.exit("research/agent-swarm-speed/index.html: refusing to write outside the repo")


if __name__ == "__main__":
    main()
