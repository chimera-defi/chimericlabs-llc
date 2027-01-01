#!/usr/bin/env python3
"""Build research/token-usage/index.html, the short front page, from page.src.html, data.json and daily.csv.

usage: front_page.py [--data DATA_JSON] [--daily DAILY_CSV] [--page OUT_HTML] [--check]
The full generated page (every chart and table) is data.html beside it. Every number here is read from those two files
(every token total from daily.csv, the shares and dates from data.json);
the build stops when the data no longer supports the lead sentence, so that sentence is then rewritten by hand.
"""
import argparse
import csv
import datetime
import html
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves the script's directory off the path
import project_donut  # noqa: E402
import share  # noqa: E402
from build_building_page import fill  # noqa: E402
from safe_write import check_input, write_text  # noqa: E402

PAGE = ROOT / "research/token-usage/index.html"
MODELS = {"opus": "Opus", "sonnet": "Sonnet", "haiku": "Haiku", "fable": "Fable", "older-other": "Older models"}
KINDS = [("cache_read", "Cache re-read", "Context the model had already seen, sent again"),
         ("cache_write", "Cache write", "Context stored for later re-reading"),
         ("output", "Output", "What the model wrote"),
         ("fresh_input", "Fresh input", "New text sent for the first time")]


def day(iso):
    d = datetime.date.fromisoformat(iso[:10])
    return f"{d.day} {d:%b}"


def count(value):
    """Parse a token count from CSV, refusing values that are not finite numbers."""
    try:
        n = float(value or 0)
        if not math.isfinite(n):
            raise ValueError
        return int(n)
    except (ValueError, OverflowError, TypeError):
        raise ValueError(f"not a finite token count: {value!r}") from None


def big(n):
    if n < 50_000:  # would print as 0.0M
        return "<0.1M" if n else "0"
    return f"{n / 1e9:.1f}B" if n >= 1e8 else f"{n / 1e6:.1f}M"


def bars(caption, rows):
    """A real table whose cells carry the bar. rows: (label, note, shown value, bar width in percent[, css class])."""
    out = [f'<table class="bars"><caption>{html.escape(caption)}</caption><tbody>']
    for label, note, value, width, *css in rows:
        small = f"<small>{html.escape(note)}</small>" if note else ""
        out.append(f'<tr><th scope="row">{html.escape(label)}{small}</th><td><b>{html.escape(value)}</b>'
                   f'<span class="{" ".join(["bar", *css])}" style="--share:{width:.1f}%" aria-hidden="true"></span></td></tr>')
    return "\n".join(out) + "</tbody></table>"


def finding(heading, *body):
    return f"<h2>{html.escape(heading)}</h2>\n" + "\n".join(body)


SEAL_PAGE = ROOT / "research/claudefolio/index.html"
SEAL_LINE = re.compile(r'<p class="seal-line">.*?</p>', re.S)
OTHER_COLUMNS = ("tokens_devin", "tokens_gemini", "tokens_grok", "tokens_subq", "tokens_free", "tokens_other")


def other_tokens(path):
    """Tokens of the providers that have no row of their own on this page."""
    with check_input(path).open(encoding="utf-8", newline="") as f:
        return sum(count(r.get(c)) for r in csv.DictReader(f) for c in OTHER_COLUMNS)


def seal_line():
    """The counter the Claudefolio page shows. It is synced apart from this build, so the check below skips this line."""
    page = check_input(SEAL_PAGE).read_text(encoding="utf-8")
    block = page[page.index("<!-- seal-ledger:start"):page.index("<!-- seal-ledger:end")]
    counts = dict(re.findall(r'<span class="ds-label">([^<]+)</span><p class="seal-count ds-num">([^<]+)</p>', block))
    looks = int(counts["Allowed reads"]) + int(counts["Reads without approval"])
    return ('<p class="seal-line">Agents looked at Claudefolio\'s sealed test data '
            f'<b>{looks}</b> times, {int(counts["Reads without approval"])} of them without approval and '
            f'{int(counts["Used in a live call"])} used in a live call. '
            '<a href="../claudefolio/">See the seal ledger</a>.</p>')


# projects.json is exported apart from this build, like the seal counter.
DONUT = re.compile(r'<figure class="article-chart article-donut">.*?</figure>', re.S)


def same(page, built):
    strip = lambda text: DONUT.sub("", SEAL_LINE.sub("", text))
    return strip(page) == strip(built)


def deepseek_days(path, column="tokens_deepseek"):
    """{date: tokens} for the days on which the column (DeepSeek jobs unless named) recorded tokens (free models have their own)."""
    out = {}
    with check_input(path).open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            n = count(r[column])
            if n:
                out[r["date"]] = n
    return out


WEEK_COLUMNS = [("claude", "Claude", "tokens_claude"), ("codex", "Codex", "tokens_codex"),
                ("deepseek", "DeepSeek", "tokens_deepseek")]
def weekly_totals(path, claude_from="0000"):
    """Weekly Monday-start sums from daily.csv, from the first week with tokens to the last row."""
    with check_input(path).open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    weeks = {}
    gaps = set()
    days = {}
    unmeasured = {}
    last_date = None
    for r in rows:
        date = datetime.date.fromisoformat(r["date"])
        last_date = date if last_date is None else max(last_date, date)
        monday = date - datetime.timedelta(days=date.weekday())
        w = weeks.setdefault(monday, dict.fromkeys([k for k, _, _ in WEEK_COLUMNS] + ["others"], 0))
        for key, _, col in WEEK_COLUMNS:
            w[key] += count(r.get(col))
        w["others"] += sum(count(r.get(col)) for col in OTHER_COLUMNS)
        days[monday] = days.get(monday, 0) + 1
        u = unmeasured.setdefault(monday, {"claude": 0, "codex": 0})
        for key, status in (("claude", "claude_token_status"), ("codex", "codex_token_status")):
            if r.get(status) == "unmeasured":
                u[key] += 1
        if r.get("claude_token_status") == "unmeasured" or r.get("codex_token_status") == "unmeasured":
            gaps.add(monday)
    first = min(w for w, v in weeks.items() if sum(v.values()) > 0)
    last = last_date - datetime.timedelta(days=last_date.weekday())
    out = []
    monday = first
    while monday <= last:
        v = weeks.get(monday) or dict.fromkeys([k for k, _, _ in WEEK_COLUMNS] + ["others"], 0)
        present = monday in weeks
        out.append({"week": monday.isoformat(), **v, "gap": monday in gaps or not present,
                    "unmeasured": {k: not present or unmeasured[monday][k] == days[monday] for k in ("claude", "codex")}})
        monday += datetime.timedelta(days=7)
    early = sum(count(r.get("tokens_claude")) for r in rows if r["date"] < claude_from)
    return {"weeks": out, "last_date": last_date.isoformat(), "claude_early": early,
            "gaps": any(w["gap"] for w in out)}


def weekly_chart(data, claude_from):
    """Static CSS stacked bars, one per Monday-start week, with a details table of the values."""
    weeks = data["weeks"]
    last_date = datetime.date.fromisoformat(data["last_date"])
    max_total = max(sum(w[k] for k, _, _ in WEEK_COLUMNS) + w["others"] for w in weeks) or 1
    raw_b = max_total / 1e9
    step = 10 if raw_b > 20 else 5 if raw_b > 8 else 2 if raw_b > 3 else 1
    top = max(step, int(-(-raw_b // step)) * step)
    ticks = list(range(top, -1, -step))
    rows = len(ticks) - 1
    providers = [(name, key, css) for (key, name, _), css in zip(
        WEEK_COLUMNS, ("var(--data-claude)", "var(--data-codex)", "var(--data-pipeline)"))]
    providers.append(("Others", "others", "var(--ds-muted)"))
    out = ['<div class="week-chart">',
           f'<div class="wc-grid" style="--rows:{rows}">',
           '<div class="wc-y" aria-hidden="true">' + "".join(
               f'<span>{f"{t:g}B" if t else "0"}</span>' for t in ticks) + '</div>',
           '<div class="wc-plot"><div class="wc-bars" role="img" aria-label="Weekly tokens by provider, stacked">']
    for w in weeks:
        tip = f"Week of {day(w['week'])} {w['week'][:4]}: " + ", ".join(
            f"{name} {big(w[k]) if w[k] else ('–' if w.get('unmeasured', {}).get(k) else 0)}" for name, k, _ in providers)
        segs = []
        for name, key, css in providers:
            if w[key]:
                pct = 100 * w[key] / (top * 1e9)
                segs.append(f'<span style="height:{pct:.3f}%;background:{css}" aria-hidden="true"></span>')
        out.append(f'<div class="wc-col" title="{html.escape(tip)}">' + "".join(segs) + '</div>')
    out.append('</div></div>')
    first_month = datetime.date.fromisoformat(weeks[0]["week"])
    last_month = datetime.date.fromisoformat(weeks[-1]["week"])
    out.append(f'<div></div><div class="wc-x" aria-hidden="true"><span>{first_month:%b %Y}</span>'
               f'<span>{last_month:%b %Y}</span></div>')
    out.append('</div>')
    out.append('<ul class="weekly-legend">' + "".join(
        f'<li><i style="background:{css}"></i>{name}</li>' for name, _, css in providers) + '</ul>')
    partial = last_date.weekday() != 6
    caption = ("Each bar is one week, Monday to Sunday, split by provider. "
               + (f"The last week is partial (to {day(last_date.isoformat())})." if partial
                  else f"The last week ends {day(last_date.isoformat())}."))
    if data["gaps"]:
        caption += " Empty stretches mean Claude or Codex logs are missing."
    if data["claude_early"]:
        caption += (f" Claude days before {day(claude_from)} are recovered records "
                    f"({big(data['claude_early'])}). They are not in the totals below.")
    out.append(f'<p class="wc-caption">{html.escape(caption)}</p>')
    out.append('<details class="week-table"><summary>Weekly values</summary><table><thead><tr>'
               '<th scope="col">Week</th>' + "".join(f'<th scope="col">{name}</th>' for name, _, _ in providers)
               + '<th scope="col">Total</th></tr></thead><tbody>')
    for w in weeks:
        total = sum(w[k] for _, k, _ in providers)
        label = day(w["week"]) + (f" {w['week'][:4]}" if w["week"] == weeks[0]["week"] else "")
        if partial and w["week"] == weeks[-1]["week"]:
            label += " (partial)"
        cells = []
        for _, k, _ in providers:
            if w[k]:
                cells.append(f'<td>{big(w[k])}</td>')
            elif w.get("unmeasured", {}).get(k):
                cells.append('<td>–</td>')
            else:
                cells.append('<td>0</td>')
        out.append(f'<tr><th scope="row">{html.escape(label)}</th>' + "".join(cells)
                   + f'<td>{big(total)}</td></tr>')
    out.append('</tbody></table></details></div>')
    return "\n".join(out)


def regions(d, deepseek, others=0, weekly=None, claude_days=None, codex_days=None):
    """The all-provider total is daily.csv's tokens_total less the recovered Claude days before claude_measured.from."""
    ledger, audit, week7 = d["claude_ledger_composition"], d["audit"], d["last7"]
    claude_days = deepseek_days(PAGE.with_name("daily.csv"), "tokens_claude") if claude_days is None else claude_days
    codex_days = deepseek_days(PAGE.with_name("daily.csv"), "tokens_codex") if codex_days is None else codex_days
    claude_from = d["claude_measured"]["from"]
    claude = sum(n for date, n in claude_days.items() if date >= claude_from)
    codex = sum(codex_days.values())
    reread = 100 * ledger["cache_read"] / ledger["total"]
    late, sub = audit["after_hour_2"], audit["subagent"]["percent"]
    if reread < 50 or late["percent"] < 50:
        raise ValueError(f"the lead sentence no longer holds: re-reads {reread:.1f}%, after hour two {late['percent']}%")
    if ledger["total"] > claude:
        raise ValueError("the ledger total is above the Claude total: the reconciliation in Method is wrong")
    through = d["claude_measured"]["through"]
    year = through[:4]
    start, end = d["audit_window"].split("..")
    audit_week = f"{day(start)} to {day(end)} {end[:4]}"
    weighted = f"Weighted tokens, {audit_week}"
    recovered = sum(claude_days.values()) - claude
    kinds = {k: 100 * ledger[k] / ledger["total"] for k, _, _ in KINDS}

    # the newest week whose seven days are all in the data; data.json marks the running week as complete
    full = [w for w in d["models"]["claude"]["weekly"]
            if datetime.date.fromisoformat(w["week_start"]) + datetime.timedelta(days=6) <= datetime.date.fromisoformat(week7["end"])]
    week = full[-1]
    models = sorted(((MODELS[g], 100 * s) for g, s in zip(d["models"]["claude"]["groups"], week["raw"]) if s >= 0.0005),
                    key=lambda m: -m[1])
    shell = next(b["percent"] for b in audit["buckets"] if b["name"] == "tool:Bash")
    fixed = next(b["percent"] for b in audit["buckets"] if b["name"] == "fixed")
    advice = sorted([("Restart long sessions sooner", "Used after a session's second hour", late["percent"]),
                     ("Keep subagent briefs short", "Used by subagents", sub),
                     ("Trim the prompts sent on every call", "Fixed prompts, sent again each call", fixed),
                     ("Cap shell output", "Shell results, read again on later calls", shell)], key=lambda a: -a[2])
    ds_total = sum(deepseek.values())
    ds_from, ds_to = (min(deepseek), max(deepseek)) if deepseek else (None, None)
    combined = claude + codex + ds_total + others
    projects = sorted(d["who"]["project"], key=lambda p: (p[0].startswith("Other projects"), -p[1]))
    in_logs = sum(n for _, n in projects)
    recent = sorted([(name, sum(n for date, n in days.items() if week7["start"] <= date <= week7["end"]))
                     for name, days in (("Claude", claude_days), ("Codex", codex_days), ("DeepSeek", deepseek))],
                    key=lambda r: -r[1])
    return {
        "kicker": f"Lab notes · Data to {day(through)} {year}",
        "lead-chart": "\n".join([
            "<ul>",
            f"<li>We used <b>{big(combined)} tokens</b> across all providers, to {day(through)} {year}. "
            'A token is a small piece of text. <a href="#hero">By provider and project</a>.</li>',
            f"<li><b>{reread:.1f}%</b> of Claude tokens were cache re-reads: old context, sent again.</li>",
            f"<li>In one audited week, <b>{late['percent']:.1f}%</b> of weighted tokens (weighted by price) came after a session's second hour.</li>",
            "</ul>", ""])
        + bars("Share of Claude tokens. The three overlap, so they do not add up to 100%.", [
            ("Cache re-reads", f"Raw tokens, to {day(through)} {year}", f"{reread:.1f}%", reread),
            ("After a session's second hour", weighted, f"{late['percent']:.1f}%", late["percent"]),
            ("Subagents, the helpers a session starts", weighted, f"{sub:.1f}%", sub)])
        + "\n<p>A session is one chat with an agent. Raw counts every token once."
          " Weighted counts each token by its estimated relative price.</p>\n",
        "how-much": finding(f"How much did we use? At least {big(combined)} tokens",
            weekly_chart(weekly or weekly_totals(PAGE.with_name("daily.csv"), d["claude_measured"]["from"]),
                         d["claude_measured"]["from"]),
            bars("Raw tokens in our own logs; each bar is a share of the all-provider total", [
                ("Claude", f"{day(d['claude_measured']['from'])} to {day(through)} {year}", big(claude), 100 * claude / combined),
                ("Codex", f"{day(d['coverage']['token_start'])} to {day(d['coverage']['corrected_codex_through'])} {year}", big(codex), 100 * codex / combined, "codex"),
                 ("DeepSeek", "no days with tokens recorded" if not deepseek else f"{day(ds_from)} to {day(ds_to)} {ds_to[:4]}",
                  big(ds_total), 100 * ds_total / combined, "deepseek"),
                *([("Others", "Devin, SubQ and free models", big(others), 100 * others / combined, "other")] if others else []),
                ("All providers", "", big(combined), 100, "all")]),
            f"<p>Of Claude, Codex and DeepSeek, {recent[0][0]} used the most in the last seven full days: {big(recent[0][1])}. "
            f"{recent[1][0]} used {big(recent[1][1])}. {recent[2][0]} used {big(recent[2][1])}.</p>",
            '<p>The daily counts are in <a href="daily.csv">daily.csv</a>. '
            'The <a href="data.html#hero">data page</a> splits the others out by provider.</p>',
            bars(f"Claude raw tokens by project: {big(in_logs)} where the logs name a project",
                 [(name, "", big(n), 100 * n / in_logs) for name, n in projects]),
            '<p>Only Claude logs record a project. Commits, which are saved code changes, cover every agent. '
            'So the chart below counts those.</p>',
            project_donut.block()),
        "what-kind": finding(f"What kind of tokens? {reread:.1f}% are cache re-reads",
            bars("Claude raw tokens by kind, on days with full records",
                 [(name, note, f"{kinds[k]:.1f}%", kinds[k]) for k, name, note in KINDS]),
            "<p>Each call sends the whole conversation again. So longer sessions make every later call bigger.</p>"),
        "when": finding(f"When in a session? {late['percent']:.1f}% comes after the second hour",
            bars(f"{weighted}, by time since the session began", [
                ("First two hours", "", f"{100 - late['percent']:.1f}%", 100 - late["percent"]),
                ("After the second hour", "", f"{late['percent']:.1f}%", late["percent"])]),
            f"<p>Only {late['sessions_over_2h']} of {late['sessions']} sessions ran past two hours.</p>",
            bars(f"{weighted}, by who used them", [
                ("Main session", "the top-level chat", f"{100 - sub:.1f}%", 100 - sub), ("Subagents", "", f"{sub:.1f}%", sub)])),
        "which-model": finding(f"Which Claude model used the most? {models[0][0]}, at {models[0][1]:.0f}%",
            bars(f"Claude raw tokens by model, week of {day(week['week_start'])} {week['week_start'][:4]}",
                 [(name, "", f"{s:.1f}%", s) for name, s in models]),
            '<p>The <a href="data.html#model-weeks">data page</a> shows every week, for Claude and Codex.</p>'),
        "change": finding("What should change? Restart sooner and send less",
            bars(f"Share of tokens each change touches. {weighted}; shares overlap",
                 [(what, why, f"{p:.1f}%", p) for what, why, p in advice]),
            "<p>These shares show where tokens went. They do not promise savings of the same size.</p>"),
        "method": "\n".join([
            "<details><summary>Raw and weighted tokens</summary><ul class=\"plain\">",
            "<li>A raw total adds fresh input, cache writes, cache re-reads and output.</li>",
            "<li>A weighted total counts fresh input as 1 and output as 5.</li>",
            "<li>Cache writes count 1.25, or 2 when kept longer.</li>",
            "<li>Cache re-reads count 0.1. For Opus 5.5 and Sonnet 5.5, they count 0.05. For Fable, they count 0.025.</li>",
            "<li>The data page's daily weighted figures are simpler: output and cache writes count as 1.</li>",
            "</ul></details>",
            "<details><summary>Why the full tables show three Claude totals</summary><ul class=\"plain\">",
            f"<li>{big(claude)} is the total used here. Each day takes the higher of two counts. They are a one-off audit and the daily ledger.</li>",
            f"<li>{big(ledger['total'])} is the ledger alone. It splits every token by kind, so the kind shares use it.</li>",
            f"<li>{big(claude + recovered)} is the daily chart. It adds {big(recovered)} recovered from older logs. The all-provider total leaves those out.</li>",
            "</ul></details>",
            "<details><summary>Did agents look at sealed test data?</summary>",
            seal_line(),
            "</details>",
            "<details><summary>What is missing</summary><ul class=\"plain\">",
            "<li>Most Claude logs from before 7 September were deleted, so the Claude total is a minimum.</li>",
            "<li>Some DeepSeek jobs recorded no tokens, so its total is a minimum too.</li>",
            "<li>Fireworks jobs that did not name their model are counted as DeepSeek.</li>",
            "<li>Some newer models from other providers are not counted yet, on this page or the data page.</li>",
            "<li>Web chats and machines without logs are not counted.</li>",
            f"<li>The weighted shares come from one audited week, {audit_week}. They do not change with the daily data.</li>",
            "<li>Codex has no published weights, so only its raw tokens are shown.</li>",
            "</ul></details>"]),
    }


def build(data, deepseek, others=0, weekly=None, claude_days=None, codex_days=None):
    text = check_input(PAGE.with_name("page.src.html")).read_text(encoding="utf-8")
    for name, body in regions(data, deepseek, others, weekly, claude_days, codex_days).items():
        text = fill(text, name, body)
    title = share.text(re.search(r"<title>(.*?)</title>", text).group(1)).removesuffix(" — ChimericLabs")
    info = {"title": title, "desc": share.meta(text, "description"), "type": "article"}
    text = share.put_bars(text, share.bar(share.url_of(ROOT, PAGE), title, "Share this page"), [])
    return share.put_block(text, share.tags(ROOT, PAGE, info, collapsible=True))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, default=PAGE.with_name("data.json"))
    ap.add_argument("--daily", type=Path, default=PAGE.with_name("daily.csv"))
    ap.add_argument("--page", type=Path, default=PAGE)
    ap.add_argument("--check", action="store_true", help="fail if the page differs from what the data gives")
    args = ap.parse_args()
    data = json.loads(check_input(args.data).read_text(encoding="utf-8"))
    text = build(data, deepseek_days(args.daily), other_tokens(args.daily),
                 weekly_totals(args.daily, data["claude_measured"]["from"]),
                 deepseek_days(args.daily, "tokens_claude"), deepseek_days(args.daily, "tokens_codex"))
    if args.check:
        if not same(check_input(args.page).read_text(encoding="utf-8"), text):
            sys.exit("token-usage front page does not match its data: run scripts/token-usage/front_page.py")
        print("ok: token-usage front page matches its data")
        return
    write_text(args.page, text)
    print(f"wrote {args.page} ({len(text):,} bytes)")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, StopIteration, IndexError, ZeroDivisionError, csv.Error) as error:
        sys.exit(f"front_page: {type(error).__name__}: {error}")
