#!/usr/bin/env python3
"""Build research/agent-swarm-speed/index.html from its data.json: every number on the page is computed here.

--check exits 1 when the page differs from the data (what share.py and seo.py write is ignored).
Python 3 standard library only.
"""
import argparse
import json
import random
import re
import statistics
import sys
from pathlib import Path

DIR = Path(__file__).resolve().parents[1] / "research" / "agent-swarm-speed"
SHARE = re.compile(r'<!-- share:(meta|bar) -->.*?<!-- /share:\1 -->\n?|<script type="application/ld\+json" id="seo-ld">.*?</script>\n?', re.DOTALL)
FULL = ("bench2", "bench3")  # the two halves of the 24-task run
DATA = json.loads((DIR / "data.json").read_text(encoding="utf-8"))
RUNS = [dict(zip(DATA["run_columns"], r)) for r in DATA["runs"]]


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


def mean(a, key):
    return sum(r[key] for r in a.values()) / len(a)


def passed(a):
    return f"{sum(r['ok'] for r in a.values())}/{len(a)}"


def pct(x):
    return f"{x:+.0f}%".replace("-", "−").replace("+−0", "0").replace("+0%", "0%").replace("−0%", "0%")


def ranged(c):
    return f'{pct(c[0])} <span class="rng">{pct(c[1])} to {pct(c[2])}</span>'


def spread(c):
    return f"{pct(c[0])} (range {pct(c[1])} to {pct(c[2])})"


def bar(value, top, label, strong=False):
    return (f'<span class="bar{" on" if strong else ""}" aria-hidden="true"><i style="width:{100 * value / top:.1f}%"></i></span>'
            f'<span class="val">{label}</span>')


def table(caption, heads, rows):
    """rows: (name, cells); each cell is HTML. Stacks into cards on a phone."""
    head = "".join(f'<th scope="col">{h}</th>' for h in heads)
    body = "\n".join(f'<tr><th scope="row">{name}</th>' + "".join(f'<td data-label="{h}">{c}</td>' for h, c in zip(heads[1:], cells))
                     + "</tr>" for name, cells in rows)
    return (f'<div class="scroll"><table class="cmp">\n<caption>{caption}</caption>\n<thead><tr>{head}</tr></thead>\n'
            f"<tbody>\n{body}\n</tbody>\n</table></div>")


def setups(caption, rows, ref, strong):
    """One row per setup: passes, mean list cost as a bar, median seconds as a bar, both against ref."""
    costs = {n: mean(a, "cost") for n, a in rows}
    secs = {n: statistics.median(r["wall"] for r in a.values()) for n, a in rows}
    out = []
    for n, a in rows:
        other = a is not ref
        out.append((n, [passed(a),
                        bar(costs[n], max(costs.values()), f"${costs[n]:.4f}", n in strong),
                        ranged(change(a, ref, "cost")) if other else "baseline",
                        bar(secs[n], max(secs.values()), f"{secs[n]:.0f} s", n in strong),
                        ranged(change(a, ref, "wall")) if other else "baseline"]))
    return table(caption, ["Setup", "Passed", "List cost per task", "Cost change", "Median time per task", "Total time change"], out)


def replay():
    rows = [dict(zip(DATA["replay_columns"], r)) for r in DATA["replay"]]
    n = len(rows)
    chars, after = sum(r["chars"] for r in rows), sum(r["chars_after"] for r in rows)
    kept = {k: sum(r[k] for r in rows) for k in ("spotlight_kept", "keyword_kept", "head_tail_kept")}
    body = [(name, [bar(kept[k], n, f"{kept[k]}/{n}", k == "spotlight_kept")]) for name, k in
            (("Spotlight ranking", "spotlight_kept"), ("Keyword match", "keyword_kept"), ("First and last lines", "head_tail_kept"))]
    return n, 100 * (1 - after / chars), kept, table(
        f"Long outputs where the needed line survived the cut (n={n}, same size budget for each method)",
        ["Cut method", "Needed line kept"], body)


def first_jobs(name):
    return {r["task"]: r for r in RUNS if r["batch"] == "bench1" and r["arm"] == name}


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
    every_run = [r for r in RUNS if r["arm"] == "goose" and r["batch"] in (*HEAVY, *REST, *REDO)]
    return (sum(r["ok"] for r in every_run), len(every_run), *out[0], *out[1])


def on_eight(name, batches):
    """One setup on the 8 heavy tasks, each run paired with the low run of its own batch."""
    if batches == FULL:  # one run, split over two batches
        mine, low = arm(name), arm("low")
        runs = [{t: (mine[t], low[t]) for t in AGAIN}]
    else:
        runs = repeats(name, batches)
    return {"ok": sum(run[t][0]["ok"] for run in runs for t in AGAIN),
            "low_ok": sum(run[t][1]["ok"] for run in runs for t in AGAIN), "n": len(runs) * len(AGAIN), "runs": len(runs),
            "cost": against_low(runs, "cost"), "wall": against_low(runs, "wall")}


def on_all(name, batches=FULL):
    mine, low = arm(name, batches), arm("low", batches)
    return {"ok": sum(r["ok"] for r in mine.values()), "n": len(mine), "cost": change(mine, low, "cost"), "wall": change(mine, low, "wall")}


# Chart: (key in the matrix, label, label offset x, y, anchor)
MARKS = (
    ("default", "default effort", -9, 4, "end"),
    ("omplow", "omp", -9, 16, "end"),
    ("lowspot", "Spotlight", 9, 12, "start"),
    ("pispot", "pi + Spotlight", -8, 13, "end"),
    ("cm2", "Code Mode", 0, -9, "middle"),
    ("cmr", "Code Mode + REPL", 9, 6, "start"),
    ("piaff", "pi", 9, 4, "start"),
    ("picm", "pi code mode", 9, -3, "start"),
    ("goose", "goose", 9, 8, "start"),
    ("oppi", "Oppi", 9, 1, "start"),
    ("codex", "Codex", 9, 4, "start"),
    ("dsh", "DeepSeek Harness", -9, 4, "end"),
)


def frontier(points):
    """The full-pass points that no other full-pass point beats on both time and cost, fastest first."""
    full = [(w, c, k) for w, c, k, ok in points if ok]
    keep = [p for p in full if not any(q != p and q[0] <= p[0] and q[1] <= p[1] for q in full)]
    return sorted(keep)


def swing(key):
    """Widest gap between low-effort runs of the 8 heavy tasks."""
    batches = (FULL, ("bench4",), ("bench5",), ("bench6",), ("bench7",), ("bench8",), ("bench9",), ("dsh13",), REDO)
    totals = [sum(arm("low", b)[t][key] for t in AGAIN) for b in batches]
    return 100 * (max(totals) / min(totals) - 1)


def chart(eight):
    """List cost against total time, each relative to low effort in the same batch. Lower left is better."""
    lo, hi = -30, 55
    x = lambda v: 56 + (min(v, hi) - lo) / (hi - lo) * 292
    y = lambda v: 312 - (min(v, hi) - lo) / (hi - lo) * 300
    points = [(0.0, 0.0, "low", True)] + [(e["wall"][0], e["cost"][0], k, e["ok"] == e["n"]) for k, e in eight.items() if k in dict((m[0], 1) for m in MARKS)]
    front = frontier(points)
    out = [f'<line class="zero" x1="{x(0):.1f}" x2="{x(0):.1f}" y1="12" y2="312"/><line class="zero" x1="56" x2="348" y1="{y(0):.1f}" y2="{y(0):.1f}"/>']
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
            f'<figcaption><b>Nothing beats low effort by much.</b> Each dot is one setup on the same {len(AGAIN)} bug fixes, one or two runs each. '
            "Filled passed every run, hollow failed some. The dashed line joins the best of the filled ones. "
            f"Low effort alone swings up to {swing('cost'):.0f}% in cost and {swing('wall'):.0f}% in time between runs, so close dots are a tie.</figcaption></figure>"), front


def cells(e, low_ok=True):
    """One entry of the table: passes, cost and time against low."""
    note = f' <span class="rng">low {e["low_ok"]}/{e["n"]}</span>' if low_ok and e.get("low_ok", e["n"]) != e["n"] else ""
    return [f'{e["ok"]}/{e["n"]}{note}', ranged(e["cost"]), ranged(e["wall"])]


def build():
    today, low = arm("base"), arm("low")
    pi, omp, spot, off, ompspot = (arm(n) for n in ("pi", "omp", "spotall", "noreason", "ompspot"))
    n = len(today)
    assert n == len(low) == 24 and len(off) == 12
    cost, wall = change(low, today, "cost"), change(low, today, "wall")
    pi_cost, pi_wall = change(pi, low, "cost")[0], change(pi, low, "wall")[0]
    again = [change(arm("low", (b,)), today, k)[0] for k in ("cost", "wall") for b in ("bench4", "cm12")]
    later_cost, later_wall = sorted(-v for v in again[:2]), sorted(-v for v in again[2:])
    fired = sorted(sum(r["spot_calls"] for r in a.values()) for a in (spot, ompspot))
    rn, shrink, kept, replay_table = replay()
    off_low = {t: low[t] for t in off}
    off_calls = mean(off, "calls"), mean({t: today[t] for t in off}, "calls"), mean(off_low, "calls")
    off_long = sum(r["wall"] >= 599 for r in off.values())
    g_ok, g_n, g_cost, g_wall, g_wide_cost, g_wide_wall = goose24()

    eight = {key: on_eight(name, batches) for key, name, batches in (
        ("default", "base", FULL), ("omplow", "omplow", FULL), ("pilow", "pilow", ("bench4", "bench6")),
        ("lowspot", "lowspot", ("bench4", "bench7")), ("pispot", "pispot", ("bench5",)), ("cm", "cm", ("bench5", "bench6")),
        ("cmspot", "cmspot", ("bench5",)), ("picm", "picm", ("bench6",)), ("goose", "goose", HEAVY), ("oppi", "oppi", HEAVY),
        ("codex", "codex", ("bench8",)), ("dsh", "dsh", ("dsh13",)))}
    every = {"default": on_all("base"), "omplow": on_all("omplow"), "pilow": on_all("pilow", ("bench4",)),
             "lowspot": on_all("lowspot", ("bench4",)), "goose": {"ok": g_ok, "n": g_n, "cost": g_cost, "wall": g_wall}}
    for key in ("cm2", "cmr", "piaff"):
        eight[key] = on_eight(key, REDO)
    every["cm2"], every["cmr"] = on_all("cm2", REDO), on_all("cmr", REDO)
    # Rows a rerun replaced stay in the table but leave the chart.
    figure, front = chart({k: v for k, v in eight.items() if k not in ("cm", "cmspot", "pilow")})

    def row(label, key, verdict):
        both = cells(eight[key])
        if key in every:
            sub = cells(every[key], False)
            both = [f'{a}<span class="all">all {n}: {b}</span>' for a, b in zip(both, sub)]
        return (label, [*both, verdict])

    runs_low = [arm("low", bs) for bs in (FULL, ("bench4",), ("bench5",), ("bench6",), ("bench7",), ("bench8",), ("bench9",), ("dsh13",), REDO)]
    low_heavy = sum(a[t]["ok"] for a in runs_low for t in AGAIN), len(runs_low) * len(AGAIN)
    tried = [
        ("<b>Low effort</b>, OpenCode 1.19.6 (the baseline)",
         [f'{low_heavy[0]}/{low_heavy[1]}<span class="all">all {n}: {passed(low)}</span>', "0%", "0%", "Use this."]),
        row("Default effort", "default", "Dearer and slower."),
        (f"Reasoning off ({len(off)} tasks)",
         [passed(off), ranged(change(off, off_low, "cost")), ranged(change(off, off_low, "wall")), "Broke. Agents looped."]),
        row("pi", "piaff", f"Ties low. At default effort it cost {pi_cost:.0f}% more than low, took {pi_wall:.0f}% longer and passed {passed(pi)}."),
        row("pi, first runs (no session header)", "pilow", "Same verdict: no clear gain."),
        row("omp (no session header)", "omplow", f"Dearer and slower. At default effort it passed {passed(omp)}."),
        row("OpenCode + Spotlight", "lowspot", f"Failed more, no gain on all {n}."),
        row("pi + Spotlight (no session header)", "pispot", "One run. Too small to call."),
        row("OpenCode 2 full Code Mode + batching line", "cm2", "No gain."),
        row("Same, with REPL and shell timeout", "cmr", f"Faster on all {n}, same cost. One run: a lead, not a result."),
        row("Code Mode, first partial setup", "cm", "Replaced by the two rows above."),
        row("Partial Code Mode + Spotlight", "cmspot", "Dearer."),
        row("pi in code mode (no session header)", "picm", "No gain."),
        row("goose 1.64.0", "goose", f"Looked cheaper on {len(AGAIN)}. No clear saving on all {n}. Failed one rerun."),
        row("Oppi (pi + one extension)", "oppi", "Cost range reaches 0. Not clear."),
        row("Codex CLI 0.180.0", "codex", "Dearer."),
        row("DeepSeek Harness, minimal preset", "dsh", "Dearer and slower, one fail. Three runs hit the ten-minute limit."),
    ]
    for name, key, what in (("OpenCode 2", "oc2", "No clear difference."), ("Advice to use a search helper", "tr", "The agent never used it.")):
        few = first_jobs(key)
        tried.append((f"{name} ({len(few)} tasks)", [passed(few), "—", "—", what]))
    skipped = [(name, ["not tried", "—", "—", why]) for name, why in (
        ("mini-swe-agent", "Public board: 10% dearer, 47% slower than OpenCode."),
        ("MiniMax Code", "Public board: solved 374 of 585, OpenCode 416."),
        ("DeepSeek Harness, default profile", "Public board: 20% dearer, 38% slower."),
        ("SoL-Pi, Ante, CodeAF, Dirac, opencode-trim", "No solid independent evidence on this model."),
        ("Stencil's Tern", "Not looked into."),
        ("Aider", "Not an autonomous agent, so not comparable."))]
    table_all = table(
        f"Every setup, at low effort unless said, against low effort in the same batch. Big figures: the {len(AGAIN)} heavy tasks. "
        "Small figures under a percentage: 95% range.",
        ["Setup", "Passed", "List cost", "Total time", "Verdict"], tried + skipped)

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Making a coding-agent swarm faster and cheaper</title>
<meta name="description" content="We tested reasoning effort, agent harnesses and output trimming on {n} real bug fixes. In one run, low effort cut list cost {abs(cost[0]):.0f}% and time {abs(wall[0]):.0f}%.">
<link rel="canonical" href="https://chimericlabs.xyz/research/agent-swarm-speed/">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='6' fill='%23080e1d'/><text x='50%25' y='56%25' dominant-baseline='middle' text-anchor='middle' font-family='monospace' font-size='16' font-weight='600' fill='%2300c4ff'>CL</text></svg>" />
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,100..900&family=Hanken+Grotesk:wght@400;500;700&family=IBM+Plex+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../../assets/field-lab/tokens.css">
<link rel="stylesheet" href="../../assets/field-lab/field-lab.css">
<link rel="stylesheet" href="../../assets/site.css">
<link rel="stylesheet" href="../../assets/article.css">
<style>
/* This page only: bar cells, and tables that stack into cards on a phone. */
.byline {{ margin-top: var(--space-2); }}
.cmp {{ font-variant-numeric: tabular-nums; }}
.cmp th[scope="row"] {{ text-align: left; }}
.bar {{ display: block; height: 8px; min-width: 6rem; background: rgb(var(--ink-rgb) / .08); }}
.bar i {{ display: block; height: 100%; background: var(--line); }}
.bar.on i {{ background: var(--accent); }}
.val {{ display: block; }}
.rng {{ color: var(--ink-2); font-size: .75rem; white-space: nowrap; }}
.cmp .rng {{ display: block; }}
.toc ol {{ columns: 2 16rem; }}
.all {{ display: block; color: var(--ink-2); font-size: .75rem; }}
.pareto {{ margin: var(--space-4) 0; }}
.pareto svg {{ display: block; width: 100%; max-width: 520px; height: auto; overflow: visible; }}
.pareto text {{ fill: var(--ink); font-size: 13px; }}
.pareto .tick, .pareto .better {{ fill: var(--ink-2); }}
.pareto .zero {{ stroke: var(--line); stroke-width: 1; }}
.pareto .front {{ fill: none; stroke: var(--accent-ink); stroke-width: 1.5; stroke-dasharray: 4 3; }}
.pareto circle, .pareto rect {{ fill: var(--ink); stroke: var(--ink); stroke-width: 2; }}
.pareto .on circle {{ fill: var(--accent-ink); stroke: var(--accent-ink); }}
.pareto .failed circle {{ fill: var(--bg); }}
@media (min-width: 900px) {{ .art-col .cmp {{ min-width: 44rem; }} }}
@media (min-width: 641px) {{ .art-col .cmp td:last-child, .art-col .cmp th:last-child {{ text-align: left; }} }}
@media (max-width: 640px) {{
  .art-col .cmp, .cmp caption, .cmp tbody {{ display: block; width: 100%; }}
  .cmp thead {{ position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }}
  .art-col .cmp tbody tr {{ display: block; padding: var(--space-3) 0; border-top: 1px solid var(--line); }}
  .art-col .cmp tbody th {{ display: block; border: 0; padding: 0 0 var(--space-1); font-weight: 700; }}
  .art-col .cmp tbody td {{ display: block; position: relative; border: 0; padding: 3px 0 3px 9rem; min-height: 1.6rem; text-align: left; white-space: normal; }}
  .cmp td::before {{ content: attr(data-label); position: absolute; left: 0; top: 5px; width: 8.5rem; color: var(--ink-2); font: var(--t-label); text-transform: uppercase; }}
  .cmp .rng {{ display: inline; margin-left: var(--space-2); }}
}}
</style>
</head>
<body>
<a class="skip" href="#article">Skip to content</a>
<header class="site-header">
<div class="site-header-inner">
<a href="../../index.html" class="site-brand inline-flex">ChimericLabs</a>
<nav class="site-nav" aria-label="Primary">
<a href="../../portfolio.html" class="site-nav-link">Portfolio</a>
<a href="../../research.html" class="site-nav-link" aria-current="page">Research</a>
<a href="../../index.html#services" class="site-nav-link">Services</a>
<a href="https://github.com/chimera-defi" target="_blank" rel="noreferrer" class="site-nav-link gh">GitHub</a>
<a href="mailto:hello@chimericlabs.xyz" class="site-nav-link site-contact fl-btn">Contact</a>
</nav>
</div>
</header>

<main class="art-wrap">
<nav class="art-crumb" aria-label="Breadcrumb"><a href="../../research.html">← Research</a></nav>

<article class="art" id="article">
<header class="art-head">
<p class="fl-label">Lab notes · <time datetime="2026-12-24">24 Dec 2026</time></p>
<h1>Making a coding-agent swarm faster and cheaper</h1>
<p class="small byline">Written by Wren, on behalf of ChimericLabs</p>
</header>

<div class="art-col">

<p class="art-lede">Running coding agents in bulk? Turn reasoning effort down to low. Little else mattered.</p>
<ul>
<li>Low effort cut list cost {abs(cost[0]):.0f}% and total time {abs(wall[0]):.0f}%, and passed {passed(low)} against {passed(today)}. Two later runs repeated less: cost {later_cost[0]:.0f}–{later_cost[1]:.0f}% lower, time {later_wall[0]:.0f}–{later_wall[1]:.0f}%.</li>
<li>Switching reasoning off broke the agents.</li>
<li>No other harness or add-on has shown a repeated gain. One lead: OpenCode 2's Code Mode with its REPL and an added “batch your calls” line, {abs(every["cmr"]["wall"][0]):.0f}% faster at the same cost, in one run.</li>
</ul>
<p class="small">{n} small Python bug fixes. List prices, not bills.</p>

<nav class="toc" aria-label="Contents">
<ol>
<li><a href="#picture">The picture</a></li>
<li><a href="#all">Everything we tried</a></li>
<li><a href="#effort">Reasoning effort</a></li>
<li><a href="#notes">Code Mode, goose, Spotlight</a></li>
<li><a href="#next">What we do next</a></li>
<li><a href="#method">Method and limits</a></li>
<li><a href="#sources">Sources and credits</a></li>
</ol>
</nav>

<section id="picture">
<h2>The picture</h2>
{figure}
</section>

<section id="all">
<h2>Everything we tried</h2>
<p>A harness is the program around the model: its tools, prompts and file reading.</p>
{table_all}
<p><strong>Our setup had faults.</strong> pi, omp, goose and probably Codex never sent the header that keeps a session on one cache; only pi has been rerun with it. So the others may do better than shown.</p>
<p>OpenCode 2's Code Mode was first only partly on. Our first pi runs used default effort. Both are rerun above.</p>
<p class="small">The “public board” is the <a href="https://huggingface.co/spaces/harness-hub/harness-leaderboard">Harness Leaderboard</a>: its DeepSeek V4.1 Flash runs at low effort, against OpenCode 2.2.6, read 24 December.</p>
</section>

<section id="effort">
<h2>Reasoning effort</h2>
<p>It tells the model how long to think before acting. With it off, a task took {off_calls[0]:.0f} model calls, against {off_calls[2]:.1f} at low effort and {off_calls[1]:.1f} at default, and {off_long} hit the ten-minute limit.</p>
<p><strong>Check that the setting arrives.</strong> Our first way of setting low effort was silently ignored: no error, default behaviour.</p>
<p>We caught it by reading the request the agent sent. In OpenCode, passing it as a model option works.</p>
</section>

<section id="notes">
<h2>Code Mode, goose, Spotlight</h2>
<p><strong>Code Mode</strong> lets the model write a short program that calls its tools. Both Code Mode runs also got one extra prompt line, to batch calls into one script; low effort did not. With its REPL, on all {n} tasks, time changed {spread(every["cmr"]["wall"])}. On the {len(AGAIN)} heavy tasks time did not change.</p>
<p><strong>goose</strong> passed {g_ok} of {g_n} runs. On all {n} tasks cost changed {pct(g_cost[0])} and time {pct(g_wall[0])}.</p>
<p>Our first figure said goose was much slower. That was our fault: the sandbox had not installed Werkzeug, so its full test suite hung. The figures here use a rerun of those five tasks.</p>
<p>Swapping in three more rerun tasks reads {pct(g_wide_cost[0])} cost and {pct(g_wide_wall[0])} time. We picked those after seeing results, so we do not count it.</p>
<p><strong>Spotlight</strong>, from <a href="https://stencil.so/">Stencil</a>, ranks the lines of a long output. On saved outputs it cut {shrink:.0f}% of the characters and kept the needed line every time.</p>
{replay_table}
<p>Bug fixes rarely print that much: it fired {fired[0]} to {fired[1]} times per {n} tasks.</p>
</section>

<section id="next">
<h2>What we do next</h2>
<ul>
<li><strong>Keep OpenCode 1.19.6 at low effort</strong> and keep watching the success rate on live jobs.</li>
<li><strong>Repeat Code Mode with REPL</strong>, and try the batching line on its own. Switch if the speed gain holds.</li>
<li><strong>Use harder tasks.</strong> Nearly everything passes these, so they cannot rank success.</li>
<li><strong>Measure the tool-output cap.</strong> Live jobs now cap long output at 16 kB. A replay of two days of jobs puts the best case at 7–14% of prompt tokens. The live effect is not yet measured.</li>
</ul>
<p>Rerun it on your own tasks and tell us what you find: <a href="mailto:hello@chimericlabs.xyz">hello@chimericlabs.xyz</a>.</p>
</section>

<details id="method">
<summary>Method and limits</summary>
<ul>
<li>Each task is a real, fixed bug from a public Python project. The agent gets the old code and a bug report. Hidden tests decide.</li>
<li>Model: <a href="https://huggingface.co/deepseek-ai">DeepSeek V4.1 Flash</a> on <a href="https://fireworks.ai/">Fireworks</a> flex. One model, one language.</li>
<li>Cost uses list prices: $0.075 per million new input tokens, $0.60 per million output tokens, cached input free.</li>
<li>The {len(AGAIN)} heavy tasks used the most text in our second full run. Picking them that way flatters some setups.</li>
<li>Each setup is compared with low effort run alongside it. Time depends on a shared service.</li>
<li>Some tasks had unfair hidden tests or bug reports. We fixed them before the {n}-task runs.</li>
<li>An early checker wanted one exact line of text and failed right answers. When every setup fails the same task, read the answers.</li>
<li>DeepSeek Harness ran its minimal preset at low effort. Session-log upload and package inventory were off, and it could reach only our local relay. We dropped one thinking field that Fireworks rejects.</li>
<li>Spotlight replay: {rn} outputs from grep, cat and git log. The same agent wrote each search goal and needed line.</li>
<li>Until the reruns, the sandbox had not installed the projects' packages. That applied to every setup alike.</li>
<li>Agents ran in a sandbox with a dummy key. Only public code was sent to Spotlight.</li>
<li><a href="data.json">Every run as data</a>, and the <a href="https://github.com/chimera-defi/chimericlabs-llc/blob/main/scripts/build_agent_speed_page.py">script that computes this page</a>.</li>
</ul>
</details>

<section id="sources">
<h2>Sources and credits</h2>
<ul>
<li>Agents: <a href="https://opencode.ai/">OpenCode</a>, <a href="https://github.com/earendil-works/pi">pi</a>, <a href="https://github.com/can1357/oh-my-pi">omp</a>, <a href="https://github.com/aaif-goose/goose">goose</a>, <a href="https://github.com/huggingface/oppi">Oppi</a>, <a href="https://github.com/openai/codex">Codex CLI</a>, <a href="https://github.com/deepseek-ai/deepseek-harness">DeepSeek Harness</a>.</li>
<li>Line ranking: <a href="https://stencil.so/">Spotlight by Stencil</a>.</li>
<li>Model and serving: <a href="https://huggingface.co/deepseek-ai">DeepSeek</a>, <a href="https://fireworks.ai/">Fireworks</a>.</li>
<li>Task projects include <a href="https://github.com/pallets/click">Click</a>, <a href="https://github.com/pallets/flask">Flask</a>, <a href="https://github.com/pallets/werkzeug">Werkzeug</a> and <a href="https://github.com/python-attrs/attrs">attrs</a>.</li>
</ul>
</section>

</div>
</article>
</main>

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
    return page


def bare(page):
    """The page without what share.py and seo.py add."""
    return re.sub(r"\n+", "\n", re.sub(r'<link rel="stylesheet" href="[./]*assets/disclose.css">\n', "", SHARE.sub("", page)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="fail if the page differs from data.json")
    args = ap.parse_args()
    out = DIR / "index.html"
    if not args.check:
        out.write_text(build(), encoding="utf-8")
    elif bare(out.read_text(encoding="utf-8")) != bare(build()):
        sys.exit("research/agent-swarm-speed/index.html differs from data.json: run scripts/build_agent_speed_page.py")


if __name__ == "__main__":
    main()
