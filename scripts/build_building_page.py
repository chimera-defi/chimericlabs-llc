#!/usr/bin/env python3
"""Build research/building/index.html from page.src.html and the research data.

Reads research/data/ (written by scripts/data/commits.py, the one commit series):
  projects.json                 per-project label, first/last date, commits, public repos, carried rows
  commits_monthly.csv           commits per project per month (the last month may be partial)
  before_ai.json                before-AI baseline
  commits_daily.csv             commit counts per project and day
  meta.json                     when the commit sweep ran
and research/token-usage/daily.csv (token totals) with data.json (claude_measured.from, data_through).
Writes research/building/charts-data.json for charts.js (derived, never typed).
--check regenerates in memory and exits 1 if the page or charts-data.json differ.

Private repositories are never named: research/data/ carries display labels only.

Generated regions in the source use
<!-- gen:NAME --> ... <!-- /gen:NAME -->. Inside <style>, use
/* gen:NAME */ ... /* /gen:NAME */ instead, because HTML comments there break
the CSS rule that follows them. Share tags come from the site's share helpers.
No timestamps are written, so re-running the script produces no diff.

Python 3 standard library only. No JavaScript, no external resources.
"""
import argparse
import csv
import datetime
import html
import json
import os
import re
import sys
from pathlib import Path

import share
from safe_write import check_input
from swarm_window import DAYS, table, token_total

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PAGE = os.path.join(REPO_ROOT, "research", "building", "index.html")
SOURCE_PAGE = Path(DEFAULT_PAGE).with_name("page.src.html")

# key, label, GitHub repos that roll into this group (public rows only)
GROUPS = [
    ("experiments", "Experiments monorepo", ["chimera-defi/Etc-mono-repo"]),
    ("eth2", "eth2-quickstart", ["chimera-defi/eth2-quickstart"]),
    ("crss", "crss", ["chimera-defi/claude-remote-session-skill"]),
    ("sharedstake", "SharedStake", ["SharedStake/SharedStake-ui", "chimera-defi/SharedDeposit"]),
    ("intelex", "Intelex", ["chimera-defi/ethglobal-cannes-2026-intelligence-exchange"]),
    ("walletradar", "Wallet Radar", ["chimera-defi/walletradar"]),
    ("skills", "Agent skills", ["chimera-defi/token-reduce-skill", "chimera-defi/devin-delegate", "chimera-defi/kimi-delegate-skill", "chimera-defi/delegate-skill", "chimera-defi/grok-delegate"]),
    ("specforge", "SpecForge", ["chimera-defi/specforge"]),
    ("dispatchbench", "DispatchBench", ["chimera-defi/dispatchbench"]),
    ("site", "This site", ["chimera-defi/chimericlabs-llc"]),
]

# Skill-card breakdown: label as printed, GitHub repo
SKILL_MEMBERS = [
    ("token-reduce", "chimera-defi/token-reduce-skill"),
    ("Devin", "chimera-defi/devin-delegate"),
    ("Kimi", "chimera-defi/kimi-delegate-skill"),
    ("index", "chimera-defi/delegate-skill"),
    ("Grok", "chimera-defi/grok-delegate"),
]

# The token page's public leak scan refuses the eth2 repo name, so its donut keeps a generic label.
# The building page names eth2-quickstart to match its card; project_donut.py keeps DONUT_LABELS.
DONUT_LABELS = {"eth2": "Staking tools"}
BUILDING_LABELS = {}
FOLD_BELOW_PCT = 1.5
OTHER_PUBLIC = ("other-public", "Other public")
OTHER_PRIVATE = ("other-private", "Other private work")
SPARE_SLICE_COLOURS = 12  # --data-1 .. --data-12 cycle for named and aliased slices
GAP_UNITS = 3  # visible gap between donut slices, in pathLength units (out of 1000)

# First-commit corrections, checked against GitHub, for repos whose handoff date is wrong.
# chimericlabs-llc: the handoff says 2026-04-30; GitHub's first commit is 2026-03-30.
FIRST_COMMIT_FIXES = {"chimera-defi/chimericlabs-llc": "2026-03-30"}  # used by scripts/data/commits.py

# Before-AI baseline, pulled 2026-11-03 from GitHub's GraphQL API, once per calendar year:
#   user(login: "chimera-defi") { contributionsCollection(from: "YYYY-01-01T00:00:00Z",
#     to: "YYYY-12-31T23:59:59Z") { totalCommitContributions restrictedContributionsCount } }
# totalCommitContributions 2021: 289, 2022: 9, 2023: 204, 2024: 112. This account only;
# earlier employer work is not in it. Same field, 2026-01-01 to 2026-10-31: 5,433.
# (restrictedContributionsCount is left out: it is not commits only.)
BEFORE_AI = {"from": "2021", "to": "2024", "commits": 289 + 9 + 204 + 112, "months": 48,
             "github_2026": 5433, "github_2026_span": "January to October 2026", "github_2026_months": 10,
             "pulled": "2026-11-03"}


def slugify(label):
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


DATA = os.path.join(REPO_ROOT, "research", "data")
TOKENS = os.path.join(REPO_ROOT, "research", "token-usage", "data.json")
TOKEN_DAILY = os.path.join(REPO_ROOT, "research", "token-usage", "daily.csv")
CHARTS_DATA = os.path.join(REPO_ROOT, "research", "building", "charts-data.json")


def assign_group(row):
    """(key, label, aliased) for a projects.json row or a CSV row from the exporter."""
    label = row["label"]
    for key, glabel, _ in GROUPS:
        if glabel == label:
            return key, label, False
    if label == OTHER_PUBLIC[1]:
        return OTHER_PUBLIC[0], label, False
    if label == OTHER_PRIVATE[1]:
        return OTHER_PRIVATE[0], label, False
    return slugify(label), label, True


def empty_group(key, label, aliased=False):
    return {"key": key, "label": label, "n": 0, "first": None, "last": None, "aliased": aliased, "repos": {}}


def build_groups(projects, carried=()):
    groups = {}
    for key, label, _ in GROUPS:
        groups[key] = empty_group(key, label)
    for key, label in (OTHER_PUBLIC, OTHER_PRIVATE):
        groups[key] = empty_group(key, label)
    for p in projects:
        key, label, aliased = assign_group(p)
        if key in groups and groups[key]["label"] != label:  # an alias label can slugify to a named group's key
            base, n = key, 2
            while key in groups and groups[key]["label"] != label:
                key, n = f"{base}-{n}", n + 1
        g = groups.setdefault(key, empty_group(key, label, aliased))
        g["n"] += p["commits_all_refs"]
        g["first"] = p["first"] if g["first"] is None else min(g["first"], p["first"])
        g["last"] = p["last"] if g["last"] is None else max(g["last"], p["last"])
        g["repos"].update(p["repos"])
    carried_labels = set(carried) if isinstance(carried, dict) else {
        c.get("label") if isinstance(c, dict) else c for c in carried}
    for key, _, _ in GROUPS:
        if groups[key]["n"] == 0 and groups[key]["label"] not in carried_labels:
            sys.exit(f"no commits matched named group {key}")
    return groups


def days_in_month(m):
    y, mo = int(m[:4]), int(m[5:])
    return (datetime.date(y + mo // 12, mo % 12 + 1, 1) - datetime.timedelta(days=1)).day


def monthly_series(path):
    """[(month, commits, days_counted, days_in_month)] from commits_monthly.csv, all projects summed."""
    tot, days = {}, {}
    with check_input(path).open(encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            tot[r["month"]] = tot.get(r["month"], 0) + int(r["commits_all_refs"])
            days[r["month"]] = int(r["days"])
    return [(m, tot[m], days[m], days_in_month(m)) for m in sorted(tot)]


def skill_counts(group):
    return [group["repos"].get(repo, 0) for _, repo in SKILL_MEMBERS]


def donut_slices(groups, total, labels=None):
    """Named and aliased groups above the fold, then Other public, then Other private work."""
    if not total:
        return []
    named_keys = {k for k, _, _ in GROUPS}
    named = [g for g in groups.values() if g["key"] in named_keys]
    others = {OTHER_PUBLIC[0], OTHER_PRIVATE[0]}
    aliased = [g for g in groups.values() if g["aliased"] and g["key"] not in named_keys and g["key"] not in others]
    kept, folded = [], 0
    for g in named:
        if 100.0 * g["n"] / total < FOLD_BELOW_PCT:
            folded += g["n"]
        else:
            kept.append(g)
    kept += aliased
    kept.sort(key=lambda g: (-g["n"], g["label"]))
    label_overrides = DONUT_LABELS if labels is None else labels
    slices = [dict(g, colour=None, label=label_overrides.get(g["key"], g["label"])) for g in kept]
    other_pub = groups[OTHER_PUBLIC[0]]["n"] + folded
    if other_pub:
        slices.append({"key": OTHER_PUBLIC[0], "label": OTHER_PUBLIC[1], "n": other_pub, "colour": "var(--data-effort-medium)"})
    other_priv = groups[OTHER_PRIVATE[0]]["n"]
    if other_priv:
        slices.append({"key": OTHER_PRIVATE[0], "label": OTHER_PRIVATE[1], "n": other_priv, "colour": "var(--data-effort-low)"})
    spare = 0
    for s in slices:
        if s["colour"] is None:
            s["colour"] = f"var(--data-{spare % SPARE_SLICE_COLOURS + 1})"
            spare += 1
    return slices


def tenths(slices, total):
    """Percentages to one decimal that add up to exactly 100.0 (largest remainder)."""
    if not total:
        return [0.0] * len(slices)
    raw = [1000.0 * s["n"] / total for s in slices]
    out = [int(r) for r in raw]
    order = sorted(range(len(raw)), key=lambda i: (out[i] - raw[i], i))
    for i in order[:1000 - sum(out)]:
        out[i] += 1
    return [t / 10 for t in out]


def month_year(iso):
    return f"{datetime.date.fromisoformat(iso):%B %Y}"


def donut_html(slices, total, data_through, *, compact=False, folded_note="", since="2025-10-01"):
    circles, legend, css = [], [], []
    cum = 0
    pcts = tenths(slices, total)
    for i, s in enumerate(slices, start=1):
        start = round(1000 * cum / total) if total else 0
        cum += s["n"]
        end = round(1000 * cum / total) if total else 0
        length = max(end - start - GAP_UNITS, 1)
        circles.append(
            f'<circle cx="100" cy="100" r="70" fill="none" stroke-width="36" class="slice slice-{i}" '
            f'pathLength="1000" stroke-dasharray="{length} {1000 - length}" stroke-dashoffset="{-start}"></circle>'
        )
        pct = pcts[i - 1]
        legend.append(
            f'<li><i class="swatch slice-bg-{i}" aria-hidden="true"></i><span>{html.escape(s["label"])}</span>'
            f'<span class="donut-n">{s["n"]:,} · {pct:.1f}%</span></li>'
        )
        css.append(f".slice-{i} {{ stroke: {s['colour']}; }} .slice-bg-{i} {{ background: {s['colour']}; }}")
    ranked = sorted(range(len(slices)), key=lambda i: (-slices[i]["n"], i))[:3]
    top = [f'{html.escape(slices[i]["label"])} {pcts[i]:.1f}%' for i in ranked]
    aria = (f"Commits by project since {month_year(since)}, {total:,} in all, merged or not. Largest: "
            f"{', '.join(top) or 'none'}.")
    private_pct = next((p for s, p in zip(slices, pcts) if s["key"] == OTHER_PRIVATE[0]), 0.0)
    private_n = next((s["n"] for s in slices if s["key"] == OTHER_PRIVATE[0]), 0)
    biggest_private = private_n > 0 and all(s["n"] < private_n for s in slices if s["key"] != OTHER_PRIVATE[0])
    finding = (f'“Other private work” is the largest slice: {private_n:,} commits. ' if biggest_private
               else f'“Other private work” has {private_n:,} commits. ')
    folded = (f'<details><summary>What is in “Other public”?</summary><p>{folded_note}</p></details>' if folded_note else "")
    caption = (f'<figcaption>{finding}It is {private_pct:.1f}% of all commits. '
               f'It holds unnamed private repos (code folders), including Agent Host and the Questrade UI adapter. '
               f'“Trading tools” holds the other unnamed private repos. '
               f'Data through {html.escape(str(data_through))}. '
               f'<a href="https://github.com/chimera-defi/chimericlabs-llc/tree/main/research/data">Commit data</a>.</figcaption>{folded}'
               if compact else
               f'<figcaption>Data through {html.escape(str(data_through))}. Private repos are not named; '
               f'they sit in “Trading tools” or “Other private work”.</figcaption>')
    figure = "\n".join([
        '<figure class="article-chart article-donut">',
        '<h2 class="article-chart-title">Commits by project, merged or not</h2>' if compact else f'<h3>Commits by project since {month_year(since)}, merged or not</h3>',
        '<div class="donut-wrap">',
        f'<svg viewBox="0 0 200 200" role="img" aria-label="{aria}" xmlns="http://www.w3.org/2000/svg">',
        '<g transform="rotate(-90 100 100)">',
        *circles,
        '</g>',
        f'<text x="100" y="96" text-anchor="middle" class="donut-total">{total:,}</text>',
        '<text x="100" y="118" text-anchor="middle" class="chart-small">commits</text>',
        '</svg>',
        '<ol class="donut-legend">',
        *legend,
        '</ol>',
        '</div>',
        caption,
        '</figure>',
    ])
    return figure, "\n".join(css)


def monthly_html(months, before_ai):
    """Bar chart of commits per month with a dashed before-AI reference line."""
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    month_name = lambda m: f"{names[int(m[5:]) - 1]} {m[:4]}"
    if len(months) < 2:
        sys.exit("monthly chart needs at least two full months of commits")
    base = before_ai["commits"] / before_ai["months"]
    left, right, top, bottom, w, h = 52, 56, 12, 28, 420, 220
    peak = max(n for _, n, _, _ in months)
    STEPS = (1000, 2000, 5000, 10000, 20000, 50000)
    step = next((s for s in STEPS if peak / s <= 7), STEPS[-1])
    top_n = max(step, -(-peak // step) * step)
    slot = (w - left - right) / len(months)
    y = lambda v: top + (h - top - bottom) * (1 - v / top_n)
    parts = []
    for t in range(0, top_n + 1, step):
        parts.append(f'<line class="bars-grid" x1="{left}" x2="{w - right}" y1="{y(t):.1f}" y2="{y(t):.1f}"></line>')
        parts.append(f'<text x="{left - 6}" y="{y(t) + 4:.1f}" text-anchor="end" class="chart-small">{t:,}</text>')
    for i, (m, n, got, full) in enumerate(months):
        x = left + i * slot + slot * 0.15
        part = got < full
        label = f"{names[int(m[5:]) - 1]} {html.escape(m[:4])}: {n:,} commits" + (f" (partial: {got} of {full} days)" if part else "")
        parts.append(f'<rect class="bars-bar{" bars-partial" if part else ""}" x="{x:.1f}" y="{y(n):.1f}" width="{slot * 0.7:.1f}" height="{y(0) - y(n):.1f}"><title>{label}</title></rect>')
        if i % 3 == 0:
            parts.append(f'<text x="{x + slot * 0.35:.1f}" y="{h - 8}" text-anchor="middle" class="chart-small">{names[int(m[5:]) - 1]} ’{html.escape(m[2:4])}</text>')
    parts.append(f'<line class="bars-base" x1="{left}" x2="{w - right}" y1="{y(base):.1f}" y2="{y(base):.1f}"></line>')
    parts.append(f'<text x="{w - right + 4}" y="{y(base) - 4:.1f}" class="chart-small">≈{base:.0f}/mo</text>')
    first, last = months[0], months[-1]
    last_note = f" The last month is partial ({last[2]} of {last[3]} days)." if last[2] < last[3] else ""
    ai_from, ai_to = html.escape(str(before_ai["from"])), html.escape(str(before_ai["to"]))
    full = months[-2] if last[2] < last[3] else last  # a running month would read as a fall
    aria = (f"Commits per month, {names[int(first[0][5:]) - 1]} {first[0][:4]} to {names[int(last[0][5:]) - 1]} {last[0][:4]}, "
            f"from {first[1]:,} to {last[1]:,}. A dashed line at about {base:.0f} a month marks the "
            f"{before_ai['from']}–{before_ai['to']} average before AI agents.{last_note}")
    return "\n".join([
        '<figure class="article-chart article-bars">',
        '<h3>Monthly commits</h3>',
        f'<p>Commits went from {first[1]:,} in {html.escape(month_name(first[0]))} to {full[1]:,} in {html.escape(month_name(full[0]))}.</p>',
        f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{html.escape(aria)}" xmlns="http://www.w3.org/2000/svg">',
        *parts,
        '</svg>',
        ('<p class="article-legend"><span><i class="swatch-bars" aria-hidden="true"></i>Commits that month</span>'
         f'<span><i class="swatch-base" aria-hidden="true"></i><span>About {base:.0f} commits a month before AI agents ({ai_from}–{ai_to}, <a href="https://github.com/chimera-defi">this GitHub account</a>)</span></span></p>'),
        *([f'<figcaption>The lighter bar is partial. It has {last[1]:,} commits. It covers {last[2]} of {last[3]} days. The last day is partial.</figcaption>'] if last[2] < last[3] else []),
        '</figure>',
    ])


def fill(text, name, body):
    """Replace the body of exactly one marker pair named NAME. Accepts HTML or CSS-comment markers."""
    hits = 0
    for open_m, close_m in (
        (f"<!-- gen:{name} -->", f"<!-- /gen:{name} -->"),
        (f"/* gen:{name} */", f"/* /gen:{name} */"),
    ):
        opens, closes = text.count(open_m), text.count(close_m)
        if opens == closes == 0:
            continue
        a, b = text.find(open_m), text.find(close_m)
        if opens != 1 or closes != 1 or b < a:
            sys.exit(f"marker gen:{name}: {opens} opening and {closes} closing, expected one pair in order")
        hits += 1
        text = text[:a + len(open_m)] + body + text[b:]
    if hits != 1:
        sys.exit(f"marker gen:{name} found {hits} times, expected 1")
    return text


def main():
    try:
        _main()
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, ZeroDivisionError, csv.Error) as error:
        sys.exit(f"build_building_page: {error}")


def _main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--page", default=DEFAULT_PAGE, help="output HTML (default: research/building/index.html)")
    ap.add_argument("--data", default=DATA, help="research/data directory")
    ap.add_argument("--check", action="store_true", help="fail if the page or charts-data.json differ from what the data gives")
    args = ap.parse_args()

    with check_input(os.path.join(args.data, "projects.json")).open(encoding="utf-8") as fh:
        pj = json.load(fh)
    with check_input(os.path.join(args.data, "before_ai.json")).open(encoding="utf-8") as fh:
        before_ai = json.load(fh)
    with check_input(TOKENS).open(encoding="utf-8") as fh:
        tok = json.load(fh)
    with check_input(os.path.join(args.data, "commits_daily.csv")).open(encoding="utf-8", newline="") as fh:
        daily = list(csv.DictReader(fh))
    landed = sum(int(r["commits_landed"]) for r in daily)
    counted = {}
    for r in daily:
        counted[r["project"]] = counted.get(r["project"], 0) + int(r["commits_all_refs"])
    for p in pj["projects"]:
        p["commits_all_refs"] = counted.get(p["label"], 0)
    since, data_through = pj["since"], pj["data_through"]
    since_month = month_year(since)
    with check_input(os.path.join(args.data, "meta.json")).open(encoding="utf-8") as fh:
        swept = json.load(fh)["commits"]["generated_at"]
    part_day = f" The last day runs to {html.escape(str(swept[11:16]))} UTC." if swept[:10] == data_through else ""
    carried = {c["label"]: c for c in pj.get("carried", [])}
    groups = build_groups(pj["projects"], carried)
    total = sum(g["n"] for g in groups.values())
    named_keys = [k for k, _, _ in GROUPS]

    projects = [g for g in groups.values() if g["key"] in named_keys or g["aliased"]]
    biggest = max(projects, key=lambda g: g["n"])
    slices = donut_slices(groups, total, BUILDING_LABELS)
    largest_slice = max((s["n"] for s in slices), default=0)
    biggest_kind = "project" if biggest["n"] >= largest_slice else "named project"
    months = monthly_series(os.path.join(args.data, "commits_monthly.csv"))
    chart_labels = {s["label"] for s in slices}
    folded_public = sorted(
        (g for g in groups.values()
         if g["key"] not in (OTHER_PUBLIC[0], OTHER_PRIVATE[0]) and g["n"]
         and g["label"] not in chart_labels),
        key=lambda g: (-g["n"], g["label"]))
    folded_note = ""
    if folded_public:
        items = ", ".join(f"{html.escape(g['label'])} ({g['n']:,})" for g in folded_public)
        folded_note = f"“Other public” folds in {items} and smaller public repos."
    donut_figure, donut_css = donut_html(slices, total, data_through, compact=True, folded_note=folded_note, since=since)
    monthly_figure = monthly_html(months, before_ai)
    last_month = months[-1]
    month_names = ["January", "February", "March", "April", "May", "June", "July",
                   "August", "September", "October", "November", "December"]
    last_month_name = month_names[int(last_month[0][5:]) - 1]
    hero = "\n".join([
        f"<li>The total counts merged and unmerged work. {landed:,} commits landed on main, each project’s primary branch.</li>",
        f"<li>{last_month_name} alone had {last_month[1]:,} commits. {last_month[2]} of {last_month[3]} days are counted."
        f"{part_day} Commits measure activity, not value.</li>",
        f"<li>{html.escape(biggest['label'])} is the biggest {biggest_kind}, with {biggest['n']:,} commits.</li>",
    ])
    answer = (f"<p class=\"article-answer\"><strong>{total:,} commits since {since_month}.</strong> "
              f"A commit is one saved change to code. The work spans public and private projects.</p>"
              f"<p>It covers trading research, Ethereum staking tools, wallet data, specs and agent skills.</p>")
    chart_counts = {(s["key"], s["label"], s["n"]) for s in slices}

    since_short = f"{datetime.date.fromisoformat(since):%b %Y}"

    def meta(g):
        c = carried.get(g["label"])
        if c:
            e = lambda v: html.escape(str(v))
            return (f'<p class="ds-meta">{e(c["first"])} → {e(c["last"])} · {c["commits_all_refs"]:,} commits since {since_short} '
                    f'(last counted {e(c["as_of"])}: {e(c["reason"])}; not in the total)</p>')
        dates = f'{html.escape(str(g["first"]))} → {html.escape(str(g["last"]))}'
        if (g["key"], g["label"], g["n"]) in chart_counts:
            return f'<p class="ds-meta">{dates}</p>'
        return f'<p class="ds-meta">{g["n"]:,} commits since {since_short} · {dates}</p>'

    card_meta = {}
    for key in named_keys + ["claudefolio"]:
        g = groups.get(key)
        if g is None:
            sys.exit(f"no card group {key}: research/data/projects.json has no row labelled Claudefolio")
        card_meta[key] = meta(g)
        if key == "skills":
            c = skill_counts(g)
            card_meta[key] += (f'<details><summary>Commits by skill</summary><p class="ds-meta">'
                               f'token-reduce {c[0]}, Devin {c[1]}, Kimi {c[2]}, skill index {c[3]}, Grok {c[4]}</p></details>')

    # film and video work: Claude session logs of the film and Ghibli folders (scripts/data/film_tokens.py), numbers only
    with check_input(os.path.join(args.data, "film_tokens.json")).open(encoding="utf-8") as fh:
        film = json.load(fh)
    raw = lambda t: t["fresh_input"] + t["output"] + t["cache_write"] + t["cache_read"]
    film_all, film_kit, film_ghibli = (raw(film["overall"]) / 1e9, raw(film["groups"]["film"]) / 1e9,
                                       raw(film["groups"]["ghibli"]) / 1e9)
    days = table(os.path.basename(TOKEN_DAILY), Path(TOKEN_DAILY).parent)
    full_days = [r for r in days if r["day_status"] == "complete"]
    claude_from = tok["claude_measured"]["from"]
    claude, claude_first = token_total(days, "tokens_claude", claude_from)
    codex, codex_first = token_total(days, "tokens_codex")
    early = token_total(days, "tokens_claude")[0] - claude

    def recent(rows):
        return (token_total(rows, "tokens_claude")[0] / 1e9, token_total(rows, "tokens_codex")[0] / 1e9)

    d30_claude, d30_codex = recent(days[-30:])
    d7_claude, d7_codex = recent(full_days[-DAYS:])
    last_day, counted_to = days[-1]["date"], tok["data_through"]
    if counted_to[:10] != last_day:
        sys.exit(f"daily.csv ends {last_day} but data.json was counted to {counted_to}")
    claude, codex = claude / 1e9, codex / 1e9
    scale = max(claude, codex, film_all) or 1

    def token_card(label, n, digits, copy=""):
        return (f'<article class="card"><h3>{label}</h3><p class="token-n">{n:.{digits}f} billion tokens</p>'
                f'<span class="token-bar" style="--token-share: {100 * n / scale:.2f}%" aria-hidden="true"></span>'
                f'{copy}</article>')

    tokens = "\n".join([
        '<div class="article-grid">',
        token_card("Claude", claude, 1),
        token_card("Codex", codex, 1),
        token_card("Film and video", film_all, 2,
                   f'<p>Part of Claude’s total, from {html.escape(str(film["first_day"]))} to {html.escape(str(film["last_day"]))}.</p>'
                   f'<p>FilmKit and the map films used {film_kit:.2f} billion.</p>'
                   f'<p>The Ghibli and Astra films used {film_ghibli:.2f} billion.</p>'),
        '</div>',
        '<table class="table">',
        '<caption>Recent use, in billions of tokens</caption>',
        f'<thead><tr><th scope="col">Tool</th><th scope="col">Last 30 days</th><th scope="col">Last {DAYS} full days</th></tr></thead>',
        '<tbody>',
        f'<tr><th scope="row">Claude</th><td>{d30_claude:.1f}</td><td>{d7_claude:.1f}</td></tr>',
        f'<tr><th scope="row">Codex</th><td>{d30_codex:.1f}</td><td>{d7_codex:.1f}</td></tr>',
        '</tbody></table>',
        f'<p>Claude is counted from {html.escape(str(claude_first))} to {html.escape(str(last_day))}.</p>',
        f'<p>Codex is counted from {html.escape(str(codex_first))} to {html.escape(str(last_day))}.</p>',
        f'<p>The last day is partial. The token count runs to {html.escape(str(counted_to)[11:16])} UTC.</p>',
        '<p><a href="../token-usage/">Read the full token usage study.</a></p>',
        ('<details><summary>What the token totals include</summary><p>All figures are raw tokens. '
         'They include cache reads, which are re-reads.</p>'
         f'<p>The Claude total leaves out {early / 1e9:.1f} billion tokens of recovered records. '
         f'Those date from before {html.escape(str(claude_from))}.</p></details>'),
    ])
    method = "\n".join([
        "<li><strong>What is counted:</strong> commits in every git repo on this server.</li>",
        "<li>Every branch, remote and tag counts. A commit found in several copies counts once.</li>",
        f"<li>The count runs from {html.escape(str(since))} to {html.escape(str(data_through))}.</li>",
        "<li>Outside authors are left out. Merge and pull-request branch commits count.</li>",
        "<li>The same sweep feeds <a href=\"../token-usage/\">the token study</a>.</li>",
        "<li>Private repos are unnamed. They sit under “Trading tools” or “Other private work”.</li>",
        "<li>Claude tokens come from local session logs. Each message counts once.</li>",
        "<li>The figure is the higher of the 2026-10-29 audit or the daily ledger.</li>",
        "<li>Film and video tokens use the same method on the film and Ghibli logs.</li>",
        "<li>For Codex, only the session’s own use counts. History from its parent session does not.</li>",
        "<li><strong>Not counted:</strong> ChatGPT chat usage, which has no readable token meter.</li>",
        "<li>Also left out: small Grok, Devin and Kimi runs, and outside authors’ commits.</li>",
        "<li>Tokens are shown because there is no invoice-backed dollar total yet.</li>",
    ])

    root, page = Path(REPO_ROOT), Path(DEFAULT_PAGE)
    text = check_input(SOURCE_PAGE).read_text(encoding="utf-8")
    text = fill(text, "kicker", f"Lab notes · Data through {html.escape(str(data_through))}")
    text = fill(text, "answer", answer)
    text = fill(text, "hero-bullets", "\n" + hero + "\n")
    cut = html.escape(str(data_through))
    text = fill(text, "data-cut", f'<time class="ds-when" datetime="{cut}">{cut}</time>')
    text = fill(text, "donut", donut_figure)
    text = fill(text, "donut-css", "\n" + donut_css + "\n")
    text = fill(text, "monthly", monthly_figure)
    for key, line in card_meta.items():
        text = fill(text, f"card-meta-{key}", line)
    if args.check:
        page_path = Path(args.page)
        page_root = root if page_path.absolute().is_relative_to(root.absolute()) else page_path.parent
        if not share.inside_root(page_root, page_path):
            raise ValueError(f"refusing to read outside the output directory: {page_path}")
        old = check_input(page_path).read_text(encoding="utf-8")
    text = fill(text, "tokens", tokens)
    text = fill(text, "method", "\n" + method + "\n")

    title = share.text(re.search(r"<title>(.*?)</title>", text).group(1)).removesuffix(" — ChimericLabs")
    info = {"title": title, "desc": share.meta(text, "description") or title, "type": "article"}
    text = share.put_bars(text, share.bar(share.url_of(root, page), title, "Share this page"), [])
    text = share.put_block(text, share.tags(root, page, info, collapsible="<details" in text))

    pcts = tenths(slices, total)
    charts = {"since": since_month, "data_through": data_through, "total": total, "before_ai": before_ai,
              "donut": [{"label": s["label"], "n": s["n"], "colour": s["colour"], "pct": p}
                        for s, p in zip(slices, pcts)],
              "months": [{"month": m, "n": n, "days": d, "days_in_month": f} for m, n, d, f in months]}
    charts_text = json.dumps(charts, indent=1, sort_keys=True) + "\n"

    if args.check:
        if os.path.exists(CHARTS_DATA):
            with check_input(CHARTS_DATA).open(encoding="utf-8") as f:
                old_c = f.read()
        else:
            old_c = ""
        if old != text or old_c != charts_text:
            sys.exit("building page or charts-data.json does not match research/data: run scripts/build_building_page.py")
        print("ok: building page matches research/data")
        return
    for target, content in ((Path(args.page), text), (Path(CHARTS_DATA), charts_text)):
        target_root = root if target.absolute().is_relative_to(root.absolute()) else target.parent
        if not share.write_inside(target_root, target, content):
            raise ValueError(f"refusing to write outside the output directory: {target}")
    print(f"ok: {len(groups)} groups, {len(slices)} donut slices, total {total:,}")


if __name__ == "__main__":
    main()
