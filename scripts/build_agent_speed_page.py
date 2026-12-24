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


def every_input(r):
    return r["input"] + r["cached"]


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


def checker():
    rows = [dict(zip(DATA["checker_columns"], r)) for r in DATA["checker"]]
    names = {"1A": "OpenCode 1.19.6", "1B": "1.19.6 + Spotlight", "2A": "OpenCode 2", "2B": "OpenCode 2 + Spotlight"}
    out = []
    for k, name in names.items():
        mine = [r for r in rows if r["setup"] == k]
        cells = [bar(sum(r[c] for r in mine), len(mine), f"{sum(r[c] for r in mine)}/{len(mine)}", c == "new_checker")
                 for c in ("old_checker", "new_checker")]
        out.append((name, cells))
    return table("Same saved answers, scored by the first checker and the repaired one",
                 ["Setup", "First checker", "Repaired checker"], out)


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


def round_two():
    lows = [arm("low", bs) for bs in (FULL, ("bench4",), ("bench5",), ("bench6",), ("bench7",))]
    anchor = {t: lows[2][t] for t in AGAIN}
    swing = {k: [change({t: a[t] for t in AGAIN}, anchor, k)[0] for a in lows] for k in ("wall", "cost")}
    rows = [("Low effort alone (baseline)", [str(len(lows)), f"{sum(a[t]['ok'] for a in lows for t in AGAIN)}/{len(lows) * len(AGAIN)}",
                                              "baseline", "baseline"])]
    for name, setup, batches in (("Default effort", "base", ("bench2", "bench3")), ("Low + Spotlight", "lowspot", ("bench4", "bench7")),
                                 ("Low + pi", "pilow", ("bench4", "bench6")), ("Low + pi + Spotlight", "pispot", ("bench5",)),
                                 ("Low + OpenCode 2 Code Mode", "cm", ("bench5", "bench6")),
                                 ("Low + Code Mode + Spotlight", "cmspot", ("bench5",)), ("Low + pi in code mode", "picm", ("bench6",))):
        if setup == "base":  # one run, split over two batches
            runs = [{t: pair for b in batches for t, pair in ((t, (arm(setup, (b,)).get(t), arm("low", (b,)).get(t))) for t in AGAIN) if pair[0]}]
        else:
            runs = repeats(setup, batches)
        rows.append((name, [str(len(runs)), f"{sum(run[t][0]['ok'] for run in runs for t in AGAIN)}/{len(runs) * len(AGAIN)}",
                            ranged(against_low(runs, "cost")), ranged(against_low(runs, "wall"))]))
    whole = arm("lowspot", ("bench4",)), arm("low", ("bench4",))
    return (swing, change(*whole, "cost")[0], change(*whole, "wall")[0],
            table(f"Each setup against low effort alone, on the same {len(AGAIN)} tasks",
                  ["Setup", "Runs", "Passed", "List cost change", "Total time change"], rows))


HEAVY = ("bench8", "bench9")  # two same-hour runs on the 8 tasks
REST = ("bench10",)  # goose and low, once each, on the other 16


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


def round_three():
    eight = []
    for name, key in (("goose 1.64.0", "goose"), ("Oppi on pi", "oppi"), ("Codex CLI 0.180.0", "codex")):
        mine, lows, k, (ok, low_ok), total = paired(key, HEAVY)
        eight.append((name, [str(k), f"{ok}/{total}", f"{low_ok}/{total}",
                             ranged(change(mine, lows, "cost")), ranged(change(mine, lows, "wall"))]))
    heavy, rest = paired("goose", HEAVY), paired("goose", REST)
    assert set(heavy[0]) == set(AGAIN) and len(rest[0]) == 16
    every = {**heavy[0], **rest[0]}, {**heavy[1], **rest[1]}
    whole = []
    results = {}
    for name, a, low, ok, low_ok, total in (
            ("All 24 tasks", *every, heavy[3][0] + rest[3][0], heavy[3][1] + rest[3][1], heavy[4] + rest[4]),
            ("The 8 heavy tasks", heavy[0], heavy[1], *heavy[3], heavy[4]),
            ("The other 16", rest[0], rest[1], *rest[3], rest[4])):
        results[name] = change(a, low, "cost"), change(a, low, "wall"), f"{ok}/{total}", f"{low_ok}/{total}"
        whole.append((name, [f"{ok}/{total}", f"{low_ok}/{total}", ranged(results[name][0]), ranged(results[name][1])]))
    slow = [t for t in rest[0] if t.startswith("werkzeug") and rest[0][t]["wall"] > 2 * rest[1][t]["wall"]]
    assert len(slow) == 3
    without = [{t: r for t, r in side.items() if t not in slow} for side in every]
    heads = ["Passed", "Low passed", "List cost change", "Total time change"]
    return (results, len(without[0]), change(*without, "cost")[0], change(*without, "wall")[0],
            table(f"Other harnesses at low effort, on the same {len(AGAIN)} tasks, against OpenCode 1.19.6 at low",
                  ["Harness", "Runs", *heads], eight),
            table("goose against OpenCode 1.19.6, both at low effort. Passes count runs: the 8 heavy tasks ran twice.", ["Tasks", *heads], whole))


def build():
    today, low = arm("base"), arm("low")
    pi, omp, omplow, ompspot, spot, off = (arm(n) for n in ("pi", "omp", "omplow", "ompspot", "spotall", "noreason"))
    low2, pilow, lowspot = (arm(n, ("bench4",)) for n in ("low", "pilow", "lowspot"))
    n = len(today)
    assert n == len(low) == len(low2) == 24 and len(off) == 12
    cost, wall = change(low, today, "cost"), change(low, today, "wall")
    off_base = {t: today[t] for t in off}
    calls_off, calls_on = mean(off, "calls"), mean(off_base, "calls")
    timeouts = sum(r["wall"] >= 599 for r in off.values())
    input_pi = change(pi, today, every_input)
    pl_in, pl_cost, pl_wall = change(pilow, low2, every_input), change(pilow, low2, "cost"), change(pilow, low2, "wall")
    omp_cost = change(ompspot, omp, "cost")
    fired = sorted(sum(r["spot_calls"] for r in a.values()) for a in (spot, ompspot))
    rn, shrink, kept, replay_table = replay()

    headline = setups(f"The old setup against each single change and two stacks (n={n} tasks, one run each, same trial)",
                      [("Before: default effort", today), ("Low effort", low), ("pi harness", pi), ("omp harness", omp),
                       ("omp + low effort", omplow), ("OpenCode + Spotlight", spot), ("omp + Spotlight", ompspot)], today, {"Low effort"})
    effort = setups(f"Reasoning off, on the {len(off)} tasks it ran",
                    [("Default effort", off_base), ("Low effort", {t: low[t] for t in off}), ("Reasoning off", off)],
                    off_base, {"Low effort"})
    combos = setups(f"Stacking on low effort (n={len(low2)}, a second full run)",
                    [("Low effort", low2), ("Low + pi", pilow), ("Low + Spotlight", lowspot)], low2, {"Low effort"})
    inputs = table(
        f"Text sent to the model per task, new plus cached (n={n})", ["Setup", "Input tokens per task"],
        [(name, [bar(mean(a, "input") + mean(a, "cached"), mean(today, "input") + mean(today, "cached"),
                     f"{(mean(a, 'input') + mean(a, 'cached')) / 1000:.0f}k", a is pi)])
         for name, a in (("OpenCode 1.19.6", today), ("omp", omp), ("pi", pi))])
    swing, spot_cost, spot_wall, again = round_two()
    goose, n_rest, rest_cost, rest_wall, others, goose_table = round_three()
    g_all, g_heavy = goose["All 24 tasks"], goose["The 8 heavy tasks"]
    oc2_n = len(first_jobs("oc2"))
    jobs = [dict(zip(DATA["checker_columns"], r)) for r in DATA["checker"]]
    n_jobs = len({r["job"] for r in jobs})
    failed = len({r["job"] for r in jobs if not r["old_checker"]})

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Making a coding-agent swarm faster and cheaper</title>
<meta name="description" content="We tested reasoning effort, agent harnesses and output trimming on {n} real bug fixes. Low effort cut list cost {abs(cost[0]):.0f}% and time {abs(wall[0]):.0f}%.">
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
@media (min-width: 900px) {{ .art-col .cmp {{ min-width: 44rem; }} }}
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

<p class="art-lede">For anyone who runs coding agents in bulk: turn reasoning effort down to low first.</p>
<ul>
<li>Low effort cut list cost {abs(cost[0]):.0f}% and total time {abs(wall[0]):.0f}%.</li>
<li>It passed {passed(low)} bug fixes, against {passed(today)} before.</li>
<li>Switching reasoning off broke the agents.</li>
<li>Nothing added on top of low effort held up as a clear gain.</li>
<li>Another harness, goose, looked cheaper on {len(AGAIN)} tasks. The saving did not hold on all {n}.</li>
</ul>
<p class="small">{n} small Python bug fixes, one run each. List prices, not bills.</p>

<section id="answer">
{headline}
<p class="small">“Change” compares totals on the same tasks. The small figures are a 95% range from resampling tasks. A range that crosses 0% is not a clear gain.</p>
</section>

<nav class="toc" aria-label="Contents">
<ol>
<li><a href="#test">How we tested</a></li>
<li><a href="#effort">Reasoning effort</a></li>
<li><a href="#harness">Harnesses</a></li>
<li><a href="#spotlight">Spotlight</a></li>
<li><a href="#combos">Combinations</a></li>
<li><a href="#repeat">Round two: repeats</a></li>
<li><a href="#others">Round three: goose</a></li>
<li><a href="#nowork">What did not work</a></li>
<li><a href="#checker">Our checker was wrong</a></li>
<li><a href="#next">What we do next</a></li>
<li><a href="#method">Method and limits</a></li>
<li><a href="#sources">Sources and credits</a></li>
</ol>
</nav>

<section id="test">
<h2>How we tested</h2>
<p>Our swarm is a queue of coding agents that pick up small jobs. We wanted each job faster and cheaper, without failing more.</p>
<p>Each task is a real, fixed bug from a public Python project. The agent gets the old code and a bug report. Hidden tests decide pass or fail.</p>
<p>The model was <a href="https://huggingface.co/deepseek-ai">DeepSeek V4.1 Flash</a> on <a href="https://fireworks.ai/">Fireworks</a> flex. Our setup before this test was <a href="https://opencode.ai/">OpenCode</a> 1.19.6 with no effort setting.</p>
</section>

<section id="effort">
<h2>Reasoning effort: low wins, off loses</h2>
<p>Reasoning effort tells the model how long to think before acting. Low effort wrote {abs(change(low, today, "output")[0]):.0f}% fewer output tokens than the default.</p>
<p>So why not switch thinking off? We tried. The agents went round in circles.</p>
{effort}
<p>With reasoning off, a task took {calls_off:.0f} model calls instead of {calls_on:.0f}. {timeouts} tasks hit the ten-minute limit.</p>
<p>The saving repeated in a second full run of low effort: {passed(low2)} passed, at ${mean(low2, "cost"):.4f} a task.</p>
<h3>The setting that did nothing</h3>
<p>Our first way of setting low effort was silently ignored. No error, no warning, default behaviour.</p>
<p>We caught it by reading the request the agent actually sent. Do that check before trusting any saving.</p>
<p>Passing the effort as a model option in OpenCode's config did work. In our queue that needed one line of code. It is now switched on.</p>
</section>

<section id="harness">
<h2>Harnesses: pi reads less</h2>
<p>A harness is the program around the model: its tools, prompts and file reading. We tried <a href="https://github.com/earendil-works/pi">pi</a> by Mario Zechner and <a href="https://github.com/can1357/oh-my-pi">omp</a> by can1357.</p>
<p>pi sent {abs(input_pi[0]):.0f}% less text to the model and passed {passed(pi)}.</p>
{inputs}
<p>Most of that text is cached, which this list price counts as free. So pi's cost gain is small and unclear. Where cached text is billed, it should matter more.</p>
<p>We also tried <a href="https://opencode.ai/">OpenCode 2</a> early, on {oc2_n} tasks. We saw no clear difference from 1.19.6. Its Code Mode got a fuller test in <a href="#repeat">round two</a>.</p>
</section>

<section id="spotlight">
<h2>Spotlight: great on long output, rare in bug fixes</h2>
<p><a href="https://stencil.so/">Spotlight</a>, from Stencil, ranks the lines of a long output. We kept the best lines and saved the full text to a file.</p>
<p>Replayed on saved outputs, it cut {shrink:.0f}% of the characters and kept the needed line every time.</p>
{replay_table}
<p>In real bug fixes there was little to cut. Agents rarely produced outputs long enough.</p>
<p>It fired {fired[0]} to {fired[1]} times per {n} tasks. Against plain omp, omp with Spotlight cost {spread(omp_cost)}.</p>
<p>It may still pay where jobs print huge logs or listings. We have not measured that on real work.</p>
</section>

<section id="combos">
<h2>Combinations: the gains do not simply add</h2>
<p>We stacked changes on top of low effort.</p>
{combos}
<p>Low plus pi sent {abs(pl_in[0]):.0f}% less input than low alone. Its cost and time ranges both cross 0%.</p>
<p>Low plus Spotlight passed {passed(lowspot)}. We saw no gain over low alone.</p>
</section>

<section id="repeat">
<h2>Round two: no add-on clearly held</h2>
<p>We reran the best candidates on {len(AGAIN)} tasks, the ones that used the most text in the second full run.</p>
<p>We also tried OpenCode 2's Code Mode. There the model writes a short program that calls its tools.</p>
{again}
<p>Read it with the noise in mind. Low effort alone moved between runs on these tasks:</p>
<ul>
<li>Total time: {pct(min(swing["wall"]))} to {pct(max(swing["wall"]))}.</li>
<li>List cost: {pct(min(swing["cost"]))} to {pct(max(swing["cost"]))}.</li>
</ul>
<p>Spotlight and pi still lean the right way. Neither gain is shown.</p>
<p>These {len(AGAIN)} tasks also flatter Spotlight. On all {n}, it changed cost {pct(spot_cost)} and time {pct(spot_wall)}.</p>
<p>Code Mode cost more in both repeats. Adding Spotlight to it cost more again.</p>
<p>OpenCode 2 switches Code Mode on with the flag <code>full_codemode</code>. We checked the model's tool list to confirm it.</p>
</section>

<section id="others">
<h2>Round three: goose's saving did not hold</h2>
<p>We tried more harnesses at low effort: <a href="https://github.com/aaif-goose/goose">goose</a>, <a href="https://github.com/huggingface/oppi">Oppi</a> and <a href="https://github.com/openai/codex">Codex CLI</a>. We did not run <a href="https://github.com/deepseek-ai/deepseek-harness">DeepSeek Harness</a>.</p>
{others}
<p>goose looked like a winner: cost {pct(g_heavy[0][0])} with every task passed, twice over. So we ran it on the other 16 tasks too.</p>
{goose_table}
<p>On all {n}, the cost range crosses 0% and goose was not faster. We stay on OpenCode 1.19.6 at low effort.</p>
<p>Nearly all the extra time came from three Werkzeug tasks. goose ran the whole test suite, which hung until goose's command time limit.</p>
<p>Without those three, on {n_rest} tasks, cost changed {pct(rest_cost)} and time {pct(rest_wall)}.</p>
</section>

<section id="nowork">
<h2>What did not work</h2>
<ul>
<li><strong>Reasoning off.</strong> It passed {passed(off)} and looped.</li>
<li><strong>Telling the agent to use a search helper.</strong> We added the advice to its instructions. It never called the helper, on {len(first_jobs("tr"))} tasks.</li>
<li><strong>Spotlight in bug fixes.</strong> Too few long outputs to matter.</li>
<li><strong>Code Mode in bug fixes.</strong> No saving on list cost.</li>
<li><strong>Switching harness to goose.</strong> Across all {n} tasks, total time changed {pct(g_all[1][0])} and the cost saving was unclear.</li>
<li><strong>Chasing a higher pass rate.</strong> The old setup already passed {passed(today)}. These tasks are too easy to show a gain.</li>
</ul>
</section>

<section id="checker">
<h2>Our checker was wrong first</h2>
<p>Before the bug fixes, we ran {n_jobs} “find this line” jobs. Each setup failed the same {failed}. That pattern was the clue.</p>
<p>The checker looked for one exact piece of text. The agents had given right answers in other words: a renamed function, different punctuation, another correct line.</p>
{checker()}
<p>The bug-fix tests needed the same care. 6 of {n} had unfair hidden tests or bug reports, all fixed before the {n}-task runs.</p>
<p><strong>Rule:</strong> when every setup fails the same task, read the answers before blaming the model.</p>
</section>

<section id="next">
<h2>What we do next</h2>
<ul>
<li><strong>Stay on OpenCode 1.19.6 with low effort on</strong>, and watch the pass rate on live jobs.</li>
<li><strong>Check the request on the wire</strong> after every config change.</li>
<li><strong>Repeat pi and Spotlight on more jobs.</strong> pi reads much less.</li>
<li><strong>Use harder tasks</strong> (larger projects, fixes across files) to compare pass rates.</li>
<li><strong>Cap long tool output.</strong> A replay of two days of jobs puts the best case at 7–14% of prompt tokens.</li>
<li><strong>Trim old output in long jobs.</strong> 59% of our prompt tokens come after a job's 40th step.</li>
<li><strong>Start jobs with less setup text.</strong> Some open with 9k tokens, others with 21k.</li>
</ul>
<p>The last three come from our job logs. None has a measured saving yet.</p>
<p>Rerun it on your own tasks and tell us what you find: <a href="mailto:hello@chimericlabs.xyz">hello@chimericlabs.xyz</a>.</p>
</section>

<details id="method">
<summary>Method and limits</summary>
<ul>
<li>One model, small-to-medium Python bug fixes. Another model or language may differ.</li>
<li>Round one ran each task once per setup. Rounds two and three paired each run with low effort from its batch.</li>
<li>In round three, the {len(AGAIN)} heavy tasks are averaged over their two runs before joining the other 16, which ran once.</li>
<li>Cost uses list prices of $0.075 per million new input tokens and $0.60 per million output tokens. Cached input is counted as free. It is not a bill.</li>
<li>Time depends on a shared service, so compare setups only within one table.</li>
<li>Passes sit near the top of the scale, so small differences in success would not show.</li>
<li>Spotlight replay: {rn} outputs from grep, cat and git log. The same agent wrote each search goal and needed line.</li>
<li>Agents ran in a sandbox. Only public code was sent to Spotlight.</li>
<li><a href="data.json">Every run as data</a>, and the <a href="https://github.com/chimera-defi/chimericlabs-llc/blob/main/scripts/build_agent_speed_page.py">script that computes this page</a>.</li>
</ul>
</details>

<section id="sources">
<h2>Sources and credits</h2>
<ul>
<li>Agents: <a href="https://opencode.ai/">OpenCode</a>, <a href="https://github.com/earendil-works/pi">pi</a>, <a href="https://github.com/can1357/oh-my-pi">omp</a>, <a href="https://github.com/aaif-goose/goose">goose</a>, <a href="https://github.com/huggingface/oppi">Oppi</a>, <a href="https://github.com/openai/codex">Codex CLI</a>.</li>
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
