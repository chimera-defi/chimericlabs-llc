#!/usr/bin/env python3
"""Build research/token-usage/index.html, the short front page, from page.src.html, data.json and daily.csv.

usage: front_page.py [--data DATA_JSON] [--daily DAILY_CSV] [--page OUT_HTML] [--check]
The full generated page (every chart and table) is data.html beside it. Every number here is read from those two files
(DeepSeek from daily.csv, the rest from data.json);
the build stops when the data no longer supports the lead sentence, so that sentence is then rewritten by hand.
"""
import argparse
import csv
import datetime
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import share  # noqa: E402
from build_building_page import fill  # noqa: E402
from safe_write import check_input, write_text  # noqa: E402

PAGE = ROOT / "research/token-usage/index.html"
MODELS = {"opus": "Opus", "sonnet": "Sonnet", "haiku": "Haiku", "fable": "Fable", "older-other": "Older models"}
KINDS = [("cache_read", "Cache read", "Context the model had already seen, sent again"),
         ("cache_write", "Cache write", "Context stored for later re-reading"),
         ("output", "Output", "What the model wrote"),
         ("fresh_input", "Fresh input", "New text sent for the first time")]


def day(iso):
    d = datetime.date.fromisoformat(iso[:10])
    return f"{d.day} {d:%b}"


def big(n):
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
        return sum(int(float(r.get(c) or 0)) for r in csv.DictReader(f) for c in OTHER_COLUMNS)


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


def same(page, built):
    return SEAL_LINE.sub("", page) == SEAL_LINE.sub("", built)


def deepseek_days(path):
    """{date: tokens} for the days on which DeepSeek jobs recorded tokens (free models have their own column)."""
    with check_input(path).open(encoding="utf-8", newline="") as f:
        return {r["date"]: int(r["tokens_deepseek"]) for r in csv.DictReader(f) if int(r["tokens_deepseek"] or 0)}


def regions(d, deepseek, others=0):
    ledger, audit, week7 = d["claude_ledger_composition"], d["audit"], d["last7"]
    claude, codex = d["composition"]["claude"]["total"], d["composition"]["codex"]["total"]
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
    recovered = d["claude_measured"]["early_recovery"]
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
    ds_total, ds_from, ds_to = sum(deepseek.values()), min(deepseek), max(deepseek)
    combined = claude + codex + ds_total + others
    projects = sorted(d["who"]["project"], key=lambda p: (p[0].startswith("Other projects"), -p[1]))
    in_logs = sum(n for _, n in projects)
    recent = sorted([("Claude", week7["claude"]["raw"]), ("Codex", week7["codex"]["total_own"]),
                     ("DeepSeek", sum(n for date, n in deepseek.items() if week7["start"] <= date <= week7["end"]))],
                    key=lambda r: -r[1])
    return {
        "kicker": f"Lab notes · Data to {day(through)} {year}",
        "lead-chart": f"<p><b>{big(combined)} tokens</b> across all providers, to {day(through)} {year}. "
        '<a href="#hero">By provider and project</a>.</p>\n' + seal_line() + "\n"
        + "<p>Raw means every token counts once. Weighted means each token counts by its estimated relative price."
          " A session is one chat with an agent; subagents are the helpers it starts.</p>\n"
        + bars("Share of Claude tokens. The three overlap, so they do not add up to 100%.", [
            ("Re-reading earlier context", f"Raw tokens, to {day(through)} {year}", f"{reread:.1f}%", reread),
            ("After a session's second hour", weighted, f"{late['percent']:.1f}%", late["percent"]),
            ("Subagents, the helpers a session starts", weighted, f"{sub:.1f}%", sub)]),
        "how-much": finding(f"How much: at least {big(combined)} tokens",
            bars("Raw tokens in our own logs; each bar is a share of the all-provider total", [
                ("Claude", f"{day(d['claude_measured']['from'])} to {day(through)} {year}", big(claude), 100 * claude / combined),
                ("Codex", f"{day(d['coverage']['token_start'])} to {day(d['coverage']['corrected_codex_through'])} {year}", big(codex), 100 * codex / combined, "codex"),
                ("DeepSeek", f"{day(ds_from)} to {day(ds_to)} {ds_to[:4]}", big(ds_total), 100 * ds_total / combined, "deepseek"),
                *([("Others", "Devin, SubQ and free models", big(others), 100 * others / combined, "other")] if others else []),
                ("All providers", "", big(combined), 100, "all")]),
            f"<p>Of Claude, Codex and DeepSeek, {recent[0][0]} used the most in the last seven full days: {big(recent[0][1])}. "
            f"{recent[1][0]} used {big(recent[1][1])} and {recent[2][0]} {big(recent[2][1])}.</p>",
            '<p>The <a href="data.html#hero">data page</a> splits the others out by provider.</p>',
            bars(f"Claude raw tokens by project: {big(in_logs)} that the daily ledger can split",
                 [(name, "", big(n), 100 * n / in_logs) for name, n in projects]),
            '<p>Only Claude logs record a project. <a href="data.html">The data page</a> also counts commits by project.</p>'),
        "what-kind": finding(f"What kind: {reread:.1f}% is old context, read again",
            bars("Claude raw tokens by kind, on days with full records",
                 [(name, note, f"{kinds[k]:.1f}%", kinds[k]) for k, name, note in KINDS]),
            "<p>Each call sends the whole conversation again. A longer session therefore makes every later call bigger.</p>"),
        "when": finding(f"When in a session: {late['percent']:.1f}% comes after hour two",
            bars(f"{weighted}, by time since the session began", [
                ("First two hours", "", f"{100 - late['percent']:.1f}%", 100 - late["percent"]),
                ("After hour two", "", f"{late['percent']:.1f}%", late["percent"])]),
            f"<p>Only {late['sessions_over_2h']} of {late['sessions']} sessions ran past two hours.</p>",
            bars(f"{weighted}, by who used them", [
                ("Main session", "the top-level chat", f"{100 - sub:.1f}%", 100 - sub), ("Subagents", "", f"{sub:.1f}%", sub)])),
        "which-model": finding(f"Which model: {models[0][0]} used the most, at {models[0][1]:.0f}%",
            bars(f"Claude raw tokens by model, week of {day(week['week_start'])} {week['week_start'][:4]}",
                 [(name, "", f"{s:.1f}%", s) for name, s in models]),
            '<p>The <a href="data.html#model-weeks">data page</a> shows every week, for Claude and Codex.</p>'),
        "change": finding("What to change: restart sooner and send less",
            bars(f"Share of tokens each change touches. {weighted}; shares overlap",
                 [(what, why, f"{p:.1f}%", p) for what, why, p in advice]),
            "<p>These shares show where tokens went. They do not promise savings of the same size.</p>"),
        "method": "\n".join([
            "<details><summary>Raw and weighted tokens</summary><ul class=\"plain\">",
            "<li>A raw total adds fresh input, cache writes, cache reads and output.</li>",
            "<li>A weighted total counts fresh input as 1 and output as 5.</li>",
            "<li>Cache writes count 1.25, or 2 when kept longer.</li>",
            "<li>Cache reads count 0.1. Opus 5.5 and Sonnet 5.5 reads count 0.05, and Fable reads 0.025.</li>",
            "<li>The data page's daily weighted figures are simpler: output and cache writes count as 1.</li>",
            "</ul></details>",
            "<details><summary>Why the full tables show three Claude totals</summary><ul class=\"plain\">",
            f"<li>{big(claude)} is the total used here. Each day takes the higher of two counts: a one-off audit or the daily ledger.</li>",
            f"<li>{big(ledger['total'])} is the ledger alone. It splits every token by kind, so the kind shares use it.</li>",
            f"<li>{big(claude + recovered)} is the daily chart. It adds {big(recovered)} recovered from older logs. The all-provider total leaves those out.</li>",
            "</ul></details>",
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


def build(data, deepseek, others=0):
    text = check_input(PAGE.with_name("page.src.html")).read_text(encoding="utf-8")
    for name, body in regions(data, deepseek, others).items():
        text = fill(text, name, body)
    title = share.text(re.search(r"<title>(.*?)</title>", text).group(1))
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
    text = build(json.loads(check_input(args.data).read_text(encoding="utf-8")), deepseek_days(args.daily), other_tokens(args.daily))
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
    except (OSError, ValueError, KeyError, TypeError, StopIteration, IndexError) as error:
        sys.exit(f"front_page: {type(error).__name__}: {error}")
