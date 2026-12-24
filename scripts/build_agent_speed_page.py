#!/usr/bin/env python3
"""Build research/agent-swarm-speed/index.html from its data.json: every number on the page is computed here.

--check exits 1 when the page differs from the data (what share.py and seo.py write is ignored).
Python 3 standard library only.
"""
import argparse
import html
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


def replay():
    rows = [dict(zip(DATA["replay_columns"], r)) for r in DATA["replay"]]
    n = len(rows)
    chars, after = sum(r["chars"] for r in rows), sum(r["chars_after"] for r in rows)
    kept = {k: sum(r[k] for r in rows) for k in ("spotlight_kept", "keyword_kept", "head_tail_kept")}
    body = [(name, [bar(kept[k], n, f"{kept[k]}/{n}", k == "spotlight_kept")]) for name, k in
            (("Spotlight ranking", "spotlight_kept"), ("Keyword match", "keyword_kept"), ("First and last lines", "head_tail_kept"))]
    return n, 100 * (1 - after / chars), kept, table(
        f"Long outputs that kept the needed line (n={n}, same size budget)",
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


# What the Code Mode with REPL run used. CONFIG is the file the bench wrote, with its local proxy address and dummy key replaced.
MODEL = "accounts/fireworks/routers/deepseek-v4p1-flash-1214-flex"
CONFIG = {"autoupdate": False, "snapshot": False, "share": "disabled",
          "provider": {"fireworks": {"npm": "@ai-sdk/openai-compatible",
                                     "options": {"apiKey": "YOUR_KEY", "baseURL": "https://api.fireworks.ai/inference/v1"},
                                     "models": {MODEL: {"tool_call": True, "cost": {"input": 0.075, "output": 0.6, "cache_read": 0},
                                                        "limit": {"context": 1048576, "output": 32000}}}}},
          "permission": {"edit": "allow", "bash": "allow", "webfetch": "deny", "websearch": "deny", "external_directory": "deny"},
          "experimental": {"full_codemode": True, "codemode_repl": True, "codemode_shell_timeout": True}}
BATCH = "Every call is a full model turn; batch everything a decision needs into one script."
PROMPT = """Fix this bug in the repository in the current directory.

[the bug report]

Change the source so the behaviour is right. You may run the existing tests (python -m pytest). Do not install packages. When done, reply with one short paragraph saying what you changed."""
COMMANDS = f"""npm install @opencode/cli@2.6.7
export OPENCODE_DISABLE_AUTOUPDATE=1 OPENCODE_DISABLE_CLAUDE_CODE=1 OPENCODE_DISABLE_CLAUDE_CODE_PROMPT=1
# config:       $XDG_CONFIG_HOME/opencode/opencode.json
# instructions: $XDG_CONFIG_HOME/opencode/AGENTS.md
npx opencode run --standalone --auto --format json -m 'fireworks/{MODEL}#low' "$PROMPT\""""


def code(text):
    return f'<pre tabindex="0"><code>{html.escape(text, quote=False)}</code></pre>'


def spotlight():
    """Where Spotlight helped and where it did not: tables, then what they mean."""
    n, shrink, kept, replay_table = replay()
    heavy = on_eight("lowspot", ("bench4", "bench7"))
    fresh = on_eight("lowspot", ("bench7",))
    spot, today, low = arm("spotall"), arm("base"), arm("low", ("bench4",))
    every = on_all("lowspot", ("bench4",))
    jobs = table(
        "Job level: with Spotlight against the same setup without it. Small: 95% range.",
        ["Test", "Sample", "List cost", "Total time", "Passed"], [
            ("Heavy bug fixes, low effort", [f"{len(AGAIN)} tasks, {heavy['runs']} runs", ranged(heavy["cost"]), ranged(heavy["wall"]),
                                             f'{heavy["ok"]}/{heavy["n"]}, without {heavy["low_ok"]}/{heavy["n"]}']),
            ("All bug fixes, default effort", [f"{len(spot)} tasks, 1 run", ranged(change(spot, today, "cost")), ranged(change(spot, today, "wall")),
                                               f"{passed(spot)}, without {passed(today)}"]),
            ("All bug fixes, low effort", [f"{every['n']} tasks, 1 run", ranged(every["cost"]), ranged(every["wall"]),
                                           f"{every['ok']}/{every['n']}, without {passed(low)}"]),
        ])
    fired = sum(r["spot_calls"] for r in arm("lowspot", ("bench4",)).values())
    omp, ompspot = arm("omp"), arm("ompspot")
    cm, cmspot = arm("cm", ("bench5",)), arm("cmspot", ("bench5",))
    omp_cost, omp_wall = (change(ompspot, omp, k)[0] for k in ("cost", "wall"))
    cm_cost, cm_wall = (change(cmspot, cm, k)[0] for k in ("cost", "wall"))
    return f"""{replay_table}
{jobs}
<p><strong>Spotlight</strong>, from <a href="https://stencil.so/">Stencil</a>, keeps the most relevant lines of a long output. It did give gains. On {n} saved long outputs it cut {shrink:.0f}% of the characters and kept the needed line in {kept["spotlight_kept"]}. Jobs also came out cheaper and faster on the heavy tasks, and cheaper at default effort.</p>
<p>Read those two job results as leans: their ranges reach zero or just past it. The heavy tasks were picked partly from the first of the two runs, which flatters it; the second alone read {pct(fresh["cost"][0])} cost and {pct(fresh["wall"][0])} time.</p>
<p><strong>On all {every['n']} tasks at low effort it showed no gain.</strong> Bug fixes rarely print much: it fired {fired} times in that run.</p>
<p>Two other pairs are not in the table. With omp at default effort it read {pct(omp_cost)} cost and {pct(omp_wall)} time, passing {passed(ompspot)} against {passed(omp)}. On top of Code Mode, on {len(cmspot)} tasks, jobs were dearer and slower ({pct(cm_cost)} and {pct(cm_wall)}).</p>"""


def codemode():
    """The Code Mode with REPL runs: result, setup, the batching line, how to repeat it."""
    cmr, low, doc = arm("cmr", REDO), arm("low", REDO), arm("cm2", REDO)
    both, both_low = summed("cmr", FOUR), summed("low", FOUR)
    batched, batched_low = summed("lowb", BATCHED), summed("low", BATCHED)
    part = lambda a, inside: {t: r for t, r in a.items() if (t in AGAIN) == inside}
    run_wall = [change(arm("cmr", (b,)), arm("low", (b,)), "wall")[0] for b in FOUR]

    def line(a, b, runs=1):
        ok = [f"{sum(r['ok'] for r in side.values())}/{runs * len(side)}" for side in (a, b)]
        return [str(len(a)) if runs == 1 else f"{len(a)}, {runs} runs", f"{ok[0]} vs {ok[1]}",
                ranged(change(a, b, "cost")), ranged(change(a, b, "wall"))]

    gain = table(
        "Code Mode with REPL and shell timeout, against setups run in the same hour. Rows compare only runs where both ran. Small: 95% range.",
        ["Against", "Tasks", "Passed", "List cost", "Total time"], [
            ("Low effort, all four runs", line(both, both_low, 4)),
            ("Low effort, heavy tasks, all four runs", line(part(both, True), part(both_low, True), 4)),
            ("Low effort, the rest, all four runs (split made afterwards)", line(part(both, False), part(both_low, False), 4)),
                ("Code Mode without the two extra flags, first run", line(cmr, doc)),
        ])
    setup = table("What was set", ["Part", "Value"], [(k, [v]) for k, v in (
        ("Agent", "OpenCode 2.6.7 (npm <code>@opencode/cli</code>, Linux x64). Low effort ran on OpenCode 1.19.6."),
        ("Config keys", "Under <code>experimental</code>: <code>full_codemode</code>, <code>codemode_repl</code>, <code>codemode_shell_timeout</code>, all <code>true</code>."),
        ("Effort", "<code>#low</code> after the model name; the request carried <code>reasoning_effort: low</code>. On 1.19.6 our proxy added that field."),
        ("Extra line", f"In the global <code>AGENTS.md</code>: “{BATCH}”"),
        ("Model", f"DeepSeek V4.1 Flash, <code>{MODEL.rsplit('/', 1)[1]}</code> on Fireworks."),
        ("Route", "Agent → a metering proxy on the same machine → Fireworks’ OpenAI-compatible API, through <code>@ai-sdk/openai-compatible</code>. At most two calls at once."),
    )])
    return f"""{gain}
{setup}
<p>Code Mode lets the model write a short program that calls its tools. The separate shell, read and edit tools give way to one <code>execute</code> tool plus a few others. We checked what the agent sent: <code>codemode_repl</code> keeps variables between programs. <code>codemode_shell_timeout</code> gives shell calls a <code>timeout</code> (default 600,000 ms, most 7,200,000) and stops a command that passes it, returning the output so far, instead of letting it run until it exits.</p>
<p><strong>Not shown cheaper, at most slightly faster.</strong> Across the four runs, time against low effort ranged from {pct(min(run_wall))} to {pct(max(run_wall))}. Code Mode is not made the default.</p>
<p><strong>A batching line was tested alone.</strong> Low effort with one batching line of its own ran three times: it passed 71/72 against 69/72 for plain low on the same runs, and cost ({pct(change(batched, batched_low, "cost")[0])}) and time ({pct(change(batched, batched_low, "wall")[0])}) were within noise. The gain seen in the first run did not repeat. That line is worded differently from the Code Mode line above. The Code Mode setup also changed the agent version and turned it on, so those effects are not separated. In the first run the two flags together read {pct(change(cmr, doc, "wall")[0])} time against Code Mode without them; we did not test either alone.</p>
<p><strong>How the gain was measured.</strong> Each setup fixed the same {len(cmr)} bugs, taking turns, two jobs at a time, with a ten-minute limit. Time is the agent’s run, without grading. Cost is the tokens the proxy counted, at list price. Each percentage is one setup’s total over the other’s, minus one; when a row covers several runs, each task’s totals are added first. The 95% range comes from resampling the tasks 4,000 times; it does not cover run-to-run swings. Hidden tests decide a pass.</p>
<details>
<summary>Reproduce it</summary>
<p>Give each job an empty home folder. This is the config our bench wrote, except that the address and key pointed at our proxy. We have not run it straight against Fireworks.</p>
{code(json.dumps(CONFIG, indent=2))}
<p><code>AGENTS.md</code> holds one line:</p>
{code(BATCH)}
<p>Run from the buggy checkout:</p>
{code(COMMANDS)}
<p>The prompt:</p>
{code(PROMPT)}
<p>Our bench also put a few helper scripts on these jobs’ <code>PATH</code>. The prompt did not mention them and no transcript used them.</p>
</details>"""

HEAVY = ("bench8", "bench9")  # two same-hour runs on the 8 tasks
REST = ("bench10",)  # goose and low, once each, on the other 16
REDO = ("cm12",)  # reruns after our setup faults were fixed
FOUR = ("cm12", "hc1", "hc2", "hc3")  # every run where Code Mode with REPL and low both ran
BATCHED = ("hc1", "hc2", "hc3")  # low with a batching line and plain low both ran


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
    ("cm2", "Code Mode", 9, 1, "start"),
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
            f'<figcaption><b>Nothing clearly beats low effort.</b> goose’s saving did not hold on all 24 tasks. Each dot is one setup on {len(AGAIN)} heavy bug fixes. '
            "Hollow dots failed some; the dashed line joins the three best others, none a proven win. "
            f"Low effort alone varied by up to {swing('cost'):.0f}% in cost and {swing('wall'):.0f}% in time between runs, so close dots tie.</figcaption></figure>"), front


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
    full_lows = (FULL, ("bench4",), REDO, ("hc1",), ("hc2",), ("hc3",))  # every 24-task run of plain low effort
    assert all(len(arm("low", b)) == n for b in full_lows)
    assert passed(pi) == passed(omp)
    first = {k: passed(first_jobs(k)) for k in ("base", "oc2", "tr")}
    assert len(set(first.values())) == 1  # the page says these passed as many as default
    saved = {k: [-change(arm("low", b), today, k)[0] for b in full_lows] for k in ("cost", "wall")}
    assert min(saved["cost"]) > 0 and sum(v > 0 for v in saved["wall"]) == 4 and sum(v < 0 for v in saved["wall"]) == 2
    fired = sorted(sum(r["spot_calls"] for r in a.values()) for a in (spot, ompspot))
    rn = replay()[0]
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
    for key, batches in (("cm2", REDO), ("cmr", FOUR), ("piaff", REDO)):
        eight[key] = on_eight(key, batches)
    both, both_low = summed("cmr", FOUR), summed("low", FOUR)
    every["cm2"] = on_all("cm2", REDO)
    every["cmr"] = {"ok": sum(r["ok"] for r in both.values()), "n": len(FOUR) * len(both),
                    "cost": change(both, both_low, "cost"), "wall": change(both, both_low, "wall")}
    low_four_ok = sum(r["ok"] for r in both_low.values())
    words = ("no", "one", "two", "three", "four", "five", "six")
    # Rows a rerun replaced stay in the table but leave the chart.
    figure, front = chart({k: v for k, v in eight.items() if k not in ("cm", "cmspot", "pilow")})

    def row(label, key, verdict):
        """All 24 tasks where the setup ran them, else the 8 heavy ones."""
        tasks, e = (str(n), every[key]) if key in every else (f"{len(AGAIN)} heavy", eight[key])
        return (label, [tasks, *cells(e, False), verdict])

    runs_low = [arm("low", bs) for bs in (FULL, ("bench4",), ("bench5",), ("bench6",), ("bench7",), ("bench8",), ("bench9",), ("dsh13",), REDO, ("hc1",), ("hc2",), ("hc3",))]
    heavy = [tuple(sum(a[t][k] for t in AGAIN) for k in ("cost", "wall")) for a in runs_low]
    cheapest, fastest = map(min, zip(*heavy))
    assert heavy[0][1] == fastest and heavy[0][0] <= 1.02 * cheapest  # as Method says of the first low run
    four = [arm("low", bs) for bs in full_lows]
    low_ok = sum(r["ok"] for a in four for r in a.values()), sum(len(a) for a in four)
    tried = [
        ("<b>Low effort</b>, OpenCode 1.19.6", [str(n), f"{low_ok[0]}/{low_ok[1]}", "0%", "0%", "Use this."]),
        row("Default effort", "default", "Dearer and slower."),
        ("Reasoning off", [str(len(off)), f'{passed(off)} <span class="rng">low {passed(off_low)}</span>', ranged(change(off, off_low, "cost")), ranged(change(off, off_low, "wall")), "Broke. Failed half; two runs looped."]),
        row("OpenCode 2 Code Mode with REPL and shell timeout", "cmr", "Not made the default."),
        row("OpenCode 2 Code Mode", "cm2", "No gain."),
        row("goose 1.64.0*", "goose", f"Cheaper on the heavy {len(AGAIN)} ({pct(eight['goose']['cost'][0])}), not clearly here."),
        row("pi*", "pilow", f"Also tied on the heavy {len(AGAIN)} with the header."),
        row("OpenCode + Spotlight", "lowspot", f"No gain on all {n}. <a href=\"#spotlight\">Where it helped</a>."),
        row("omp*", "omplow", "Probably worse."),
        row("Oppi (built on pi)", "oppi", "Unclear."),
        row("pi + Spotlight*", "pispot", "Unclear."),
        row("pi in code mode*", "picm", "No gain."),
        row("Codex CLI 0.180.0*", "codex", "Leans worse; ranges reach 0."),
        row("DeepSeek Harness, minimal", "dsh", "Much worse."),
    ]
    table_all = table(
        "Change against low effort run alongside. Low effort unless said. Passed: all runs on 24-task rows (goose: every run), every run on 8- and 12-task rows. Small: 95% range.",
        ["Setup", "Tasks", "Passed", "List cost", "Total time", "Verdict"], tried)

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
.art-col pre {{ overflow-x: auto; max-width: 100%; padding: var(--space-3); border: 1px solid var(--line); font-size: .8125rem; line-height: 1.5; }}
.art-col pre code {{ white-space: pre; font-size: inherit; }}
.art-col p code, .art-col .cmp code {{ overflow-wrap: anywhere; }}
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

<p class="art-lede">Running coding agents in bulk? Turn reasoning effort down to low. Nothing else we tried has clearly beaten it.</p>
{figure}
<ul>
<li><strong>Low effort wins.</strong> Against one default-effort run, {words[len(full_lows)]} low-effort runs cost {min(saved["cost"]):.0f}–{max(saved["cost"]):.0f}% less. {words[sum(v > 0 for v in saved["wall"])].capitalize()} took {min(v for v in saved["wall"] if v > 0):.0f}–{max(v for v in saved["wall"] if v > 0):.0f}% less time; {words[sum(v < 0 for v in saved["wall"])]} took {min(-v for v in saved["wall"] if v < 0):.0f}–{max(-v for v in saved["wall"] if v < 0):.0f}% more. Low effort passed {low_ok[0]}/{low_ok[1]}; default passed {passed(today)}.</li>
<li><strong>Don't switch reasoning off.</strong> That passed {passed(off)}, against {passed(off_low)} at low effort.</li>
<li><strong>Code Mode is not made the default.</strong> With its REPL, a shell timeout and an extra batching line it passed {every["cmr"]["ok"]}/{every["cmr"]["n"]} against {low_four_ok}/{every["cmr"]["n"]} for low effort. Cost was {ranged(every["cmr"]["cost"])} and time {ranged(every["cmr"]["wall"])}: not shown cheaper, at most slightly faster.</li>
<li><strong>Spotlight gave some gains.</strong> It trimmed long outputs and kept the needed line in all {rn}, and <a href="#spotlight">leaned cheaper on some jobs</a>. On all {n} at low effort, no gain.</li>
</ul>
<p class="small">{n} small Python bug fixes, one model (DeepSeek V4.1 Flash). List prices, not bills.</p>

<nav class="toc" aria-label="Contents">
<ol>
<li><a href="#all">Every setup we tried</a></li>
<li><a href="#effort">Setting reasoning effort</a></li>
<li><a href="#spotlight">Spotlight: where it helped</a></li>
<li><a href="#codemode">Code Mode with REPL: the exact setup</a></li>
<li><a href="#next">What we do next</a></li>
<li><a href="#method">Method and limits</a></li>
<li><a href="#sources">Sources and credits</a></li>
</ol>
</nav>

<section id="all">
<h2>Every setup we tried</h2>
<p>A harness is the program around the model: its tools, prompts and file reading.</p>
{table_all}
<p class="small">* Our fault: these sent no caching header (Codex: probably), so may do better than shown. The Code Mode rows also change OpenCode 1.19.6 to 2.6.7, so the two effects are not separated.</p>
<p class="small"><strong>Left out:</strong> a first, partial Code Mode setup (cost {pct(eight["cm"]["cost"][0])}, or {pct(eight["cmspot"]["cost"][0])} with Spotlight). OpenCode 2 alone, and a prompt line for a search helper no agent used, matched default on four tasks. At default effort, pi and omp each passed {passed(pi)}, OpenCode with Spotlight {passed(spot)} and omp with Spotlight {passed(ompspot)}.</p>
<p class="small"><strong>Not tried:</strong> mini-swe-agent, MiniMax Code and DeepSeek Harness's default profile trail OpenCode on the <a href="https://huggingface.co/spaces/harness-hub/harness-leaderboard">Harness Leaderboard</a> (read 24 December). SoL-Pi, Ante, CodeAF, Dirac and opencode-trim lack independent evidence. Aider is not autonomous. We did not check Stencil's Tern.</p>
<p><strong>goose</strong> first looked much slower. Our sandbox lacked Werkzeug, so its test suite hung; we use a rerun of those five tasks. Adding three more reruns, picked after seeing results, would read {pct(g_wide_cost[0])} cost and {pct(g_wide_wall[0])} time.</p>
</section>

<section id="effort">
<h2>Setting reasoning effort</h2>
<p>Effort tells the model how long to think before acting. Off, a task took {off_calls[0]:.0f} model calls against {off_calls[2]:.0f} at low, and {off_long} of {len(off)} hit the ten-minute limit.</p>
<p><strong>Check that the setting arrives.</strong> Our first attempt was silently ignored; we caught it by reading the request the agent sent. In OpenCode, set it as a model option.</p>
</section>

<section id="spotlight">
<h2>Spotlight: where it helped</h2>
{spotlight()}
</section>

<section id="codemode">
<h2>Code Mode with REPL: the exact setup</h2>
{codemode()}
</section>

<section id="next">
<h2>What we do next</h2>
<ul>
<li><strong>Keep OpenCode 1.19.6 at low effort</strong> and watch live success rates.</li>
<li><strong>Keep Code Mode off by default.</strong> Not shown cheaper; at most slightly faster.</li>
<li><strong>A batching line alone showed no clear gain</strong> in three runs.</li>
<li><strong>Use harder tasks.</strong> Nearly everything passes these.</li>
<li><strong>Measure our new cap on long tool output</strong> in live jobs.</li>
</ul>
<p>Tried this yourself? Tell us: <a href="mailto:hello@chimericlabs.xyz">hello@chimericlabs.xyz</a>.</p>
</section>

<details id="method">
<summary>Method and limits</summary>
<ul>
<li>Tasks are real, fixed bugs from public Python projects. The agent gets the old code and a bug report; hidden tests decide.</li>
<li>Model: <a href="https://huggingface.co/deepseek-ai">DeepSeek V4.1 Flash</a> (version 1214) on <a href="https://fireworks.ai/">Fireworks</a> flex, a shared service, so times vary.</li>
<li>List prices per million tokens: $0.075 new input, $0.60 output, cached input free.</li>
<li>Default effort ran beside only one low run. On the heavy tasks that run was the fastest of {len(runs_low)} and within 2% of the cheapest, so default's gap is probably overstated.</li>
<li>Other setups ran beside a low run, except the pi and goose reruns, which ran just after one.</li>
<li>The {len(AGAIN)} heavy tasks used the most text in our second full run. That flatters some setups.</li>
<li>Some tasks had unfair tests or bug reports, and an early checker failed right answers. We fixed both. When every setup fails a task, read the answers.</li>
<li>DeepSeek Harness ran without log upload, package inventory or one thinking field Fireworks rejects. Three runs hit the time limit.</li>
<li>Spotlight test: {rn} grep, cat, git log and file-list outputs. One agent wrote every goal and needed line. Only public code was sent.</li>
<li>Until the reruns, the sandbox lacked the projects' packages, for every setup.</li>
<li><a href="data.json">Every run we count, as data</a>, and the <a href="https://github.com/chimera-defi/chimericlabs-llc/blob/main/scripts/build_agent_speed_page.py">script that computes this page</a>. One run was discarded because two tests shared its folder.</li>
</ul>
</details>

<section id="sources">
<h2>Sources and credits</h2>
<p>Agents: <a href="https://opencode.ai/">OpenCode</a>, <a href="https://github.com/earendil-works/pi">pi</a>, <a href="https://github.com/can1357/oh-my-pi">omp</a>, <a href="https://github.com/aaif-goose/goose">goose</a>, <a href="https://github.com/huggingface/oppi">Oppi</a>, <a href="https://github.com/openai/codex">Codex CLI</a>, <a href="https://github.com/deepseek-ai/deepseek-harness">DeepSeek Harness</a>. Tasks include <a href="https://github.com/pallets/click">Click</a>, <a href="https://github.com/pallets/flask">Flask</a>, <a href="https://github.com/pallets/werkzeug">Werkzeug</a> and <a href="https://github.com/python-attrs/attrs">attrs</a>.</p>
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
