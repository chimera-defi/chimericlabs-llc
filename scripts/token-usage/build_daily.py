#!/usr/bin/env python3
"""Build the consolidated daily table: one row per UTC date, every series on the token-usage page.

usage: build_daily.py COMMITS_CSV DATA_JSON OUT_CSV [MONTHLY_CSV]
  COMMITS_CSV  output of commit_sweep.py
  DATA_JSON    research/token-usage/data.json (token rows, coverage, data_through)
  OUT_CSV      research/token-usage/daily.csv: every day from HISTORY_START (commits) to the data_through day
  MONTHLY_CSV  default: monthly.csv next to OUT_CSV; each month is the exact sum of its daily rows
Tokens only exist from coverage.token_start; earlier days say `before_start` in the status columns.

data.json must be built from this table. validate_daily.py fails when it is not.
Definitions are in docs/commit-and-token-series.md. Python 3 standard library only.
"""
import csv
import datetime
import io
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import delegate_yield  # noqa: E402
from safe_write import check_input, refuse_symlinked_parent, write_text  # noqa: E402

BULK_FILES = delegate_yield.BULK_FILES
HISTORY_START = "2025-10-01"  # first day of the commit series; the page quotes commits since this date
ACTORS = ("claude", "codex", "claude_codex", "other", "human")
DELEGATE_COLUMNS = (
    "tokens_deepseek", "tokens_devin", "tokens_gemini",
    "tokens_grok", "tokens_subq", "tokens_free",
)
TOKEN_PROVIDER_COLUMNS = ("tokens_claude", "tokens_codex") + DELEGATE_COLUMNS + ("tokens_other",)
# One column per delegate_yield lane (plus the commits no trailer or author names), next to the token lanes.
# The Codex lane gets a suffix because commits_landed_codex already means the Codex actor above.
LANE_SLUGS = {lane: ("codex_lane" if lane == "Codex" else re.sub(r"[^a-z0-9]+", "_", lane.lower()).strip("_"))
              for lane in delegate_yield.LANES}
LANE_SLUGS["Unattributed"] = "unattributed"
LANE_COLUMNS = tuple("commits_landed_" + s for s in LANE_SLUGS.values())
CODE_LANE_COLUMNS = tuple("code_added_" + s for s in LANE_SLUGS.values())
COLUMNS = (
    ["date", "day_status"]
    + ["commits_landed"] + ["commits_landed_" + a for a in ACTORS]
    + ["commits_all_refs", "commits_merge"]
    + ["code_added", "code_removed", "code_touched", "all_added_raw", "all_removed_raw"]
    + list(TOKEN_PROVIDER_COLUMNS) + ["tokens_total"]
    + list(LANE_COLUMNS) + list(CODE_LANE_COLUMNS)
    + ["claude_token_status", "codex_token_status"]
)


def actor(tools):
    t = {x for x in tools.split("|") if x}
    if not t:
        return "human"
    if t == {"claude"}:
        return "claude"
    if t == {"codex"}:
        return "codex"
    if t == {"claude", "codex"}:
        return "claude_codex"
    return "other"


def token_total(row):
    if len(row) > 7 and row[7] is not None:
        return row[7]
    return sum(v or 0 for v in row[2:6])


def days(start, end):
    d = datetime.date.fromisoformat(start)
    stop = datetime.date.fromisoformat(end)
    while d <= stop:
        yield d.isoformat()
        d += datetime.timedelta(days=1)


def load_commits(path, start, end):
    """Rows for the window. landed = non-merge on main, with copies of the same change collapsed.

    A rebase, cherry-pick or amend gives the same change a new SHA, so SHA dedupe alone keeps every copy.
    Copies share project, author, UTC date, subject, files changed and lines added/removed; only the first is kept.
    This is a fingerprint, not a patch comparison: two different changes with the same message, size and day would
    merge into one (rare; the sweep keeps no patch ids because hashing every diff costs minutes).

    The same pass fills the lane columns: each landed commit goes to the lane its Co-Authored-By trailer (or
    author name) names, or to unattributed, and its code lines follow the commit. No second sweep.
    """
    out = {d: dict.fromkeys(COLUMNS[2:], 0) for d in days(start, end)}
    seen = set()
    with check_input(path).open(encoding="utf-8", newline="") as fh:
        r = csv.reader(fh)
        header = next(r, None)
        if not header:
            raise ValueError(f"{path}: empty commits CSV, no header row") from None
        ix = {name: i for i, name in enumerate(header)}
        i_date, i_scope = ix["date_utc"], ix["scope"]
        i_merge, i_onmain, i_files = ix["is_merge"], ix["on_main"], ix["files"]
        i_proj, i_author, i_subj, i_tools = ix["project"], ix["author"], ix["subject"], ix["tools_scoped"]
        i_co = ix["coauthors"]
        i_src, i_test = ix["added_src"], ix["added_test"]
        i_rsrc, i_rtest = ix["removed_src"], ix["removed_test"]
        cats = ("src", "test", "doc", "cfg", "other", "noise")
        i_added = [ix["added_" + c] for c in cats]
        i_removed = [ix["removed_" + c] for c in cats]
        for row in r:
            d = row[i_date]
            if row[i_scope] == "third_party" or d not in out:
                continue
            o = out[d]
            added = int(row[i_added[0]]) + int(row[i_added[1]]) + int(row[i_added[2]]) + int(row[i_added[3]]) + int(row[i_added[4]]) + int(row[i_added[5]])
            removed = int(row[i_removed[0]]) + int(row[i_removed[1]]) + int(row[i_removed[2]]) + int(row[i_removed[3]]) + int(row[i_removed[4]]) + int(row[i_removed[5]])
            o["all_added_raw"] += added
            o["all_removed_raw"] += removed
            if row[i_merge] == "True":
                o["commits_merge"] += 1
                o["commits_all_refs"] += 1
                continue
            o["commits_all_refs"] += 1
            if row[i_onmain] != "1":
                continue
            fp = (row[i_proj], row[i_author], d, row[i_subj], row[i_files], added, removed)
            if fp in seen:
                continue
            seen.add(fp)
            o["commits_landed"] += 1
            o["commits_landed_" + actor(row[i_tools])] += 1
            lane, _ = delegate_yield.attribution_of_coauthors(row[i_co])
            if not lane:
                lane, _ = delegate_yield.attribution_of_text(row[i_author])
            slug = LANE_SLUGS.get(lane or "Unattributed", "unattributed")
            o["commits_landed_" + slug] += 1
            if int(row[i_files]) <= BULK_FILES:
                a = int(row[i_src]) + int(row[i_test])
                rm = int(row[i_rsrc]) + int(row[i_rtest])
                o["code_added"] += a
                o["code_added_" + slug] += a
                o["code_removed"] += rm
                o["code_touched"] += a + rm
    return out


def provider_column(prov):
    """Map a token-row provider name to its daily.csv token column."""
    p = prov.lower()
    if p.startswith("claude"):
        return "tokens_claude"
    if p.startswith("codex"):
        return "tokens_codex"
    if "devin" in p:
        return "tokens_devin"
    if "gemini" in p or "antigravity" in p:
        return "tokens_gemini"
    if "grok" in p:
        return "tokens_grok"
    if "subq" in p or "savant" in p:
        return "tokens_subq"
    if "free" in p or "hy4" in p or "mimo" in p:
        return "tokens_free"
    if "deepseek" in p or "opencode" in p:
        return "tokens_deepseek"
    return "tokens_other"


LANE_COLUMN = {
    "DeepSeek": "tokens_deepseek",
    "Devin": "tokens_devin",
    "Gemini": "tokens_gemini",
    "Grok": "tokens_grok",
    "SubQ": "tokens_subq",
    "DeepSeek free": "tokens_free",
    "HY4 free": "tokens_free",
    "MiMo free": "tokens_free",
}


def env_db_path(env_name, default):
    """An env-provided delegate database: refuse one reached through a symlink before sqlite resolves it."""
    value = os.environ.get(env_name)
    if value is None:
        return default
    p = Path(value)
    if p.is_symlink():
        raise ValueError(f"refusing symlinked delegate database: {value}")
    try:
        refuse_symlinked_parent(p)
    except ValueError:
        raise ValueError(f"refusing delegate database under a symlinked directory: {value}") from None
    return value


def opencode_db_path():
    return env_db_path("TOKEN_USAGE_OPENCODE_DB", os.path.expanduser("~/.local/share/opencode/opencode.db"))


def devin_db_path():
    return env_db_path("TOKEN_USAGE_DEVIN_DB", os.path.expanduser("~/.local/share/devin/cli/sessions.db"))


def local_delegate_tokens():
    """Per-day tokens from the opencode and Devin databases, by token column."""
    acc = defaultdict(delegate_yield.blank)
    delegate_yield.opencode_tokens(acc, opencode_db_path(), bucket=lambda d: d)
    telemetry = delegate_yield.telemetry_db()
    if "SWARM_TELEMETRY_DB" in os.environ:
        telemetry = env_db_path("SWARM_TELEMETRY_DB", telemetry)
    delegate_yield.box_tokens(acc, telemetry, opencode_db_path(), bucket=lambda d: d)
    delegate_yield.devin_tokens(acc, devin_db_path(), bucket=lambda d: d)
    out = defaultdict(int)
    for (lane, day), a in acc.items():
        col = LANE_COLUMN.get(lane)
        if col:
            out[(col, day)] += a["tokens"]
    return out


def load_tokens(data, out):
    claude_days, codex_days, recovered_only = set(), set(), {}
    delegate_from_data = set()
    start = data["coverage"]["token_start"]
    try:
        start = datetime.date.fromisoformat(start).isoformat()
    except (TypeError, ValueError):
        raise ValueError(f"data.json coverage.token_start is not an ISO date: {start!r}") from None
    for row in data["rows"]:
        d, prov = row[0], row[1]
        if d not in out:
            continue
        t = token_total(row)
        col = provider_column(prov)
        out[d][col] += t
        if col == "tokens_claude":
            claude_days.add(d)
            recovered_only[d] = recovered_only.get(d, True) and prov == "claude_recovered_quarantine"
        elif col == "tokens_codex":
            codex_days.add(d)
        elif col in DELEGATE_COLUMNS:
            delegate_from_data.add(col)
    if set(DELEGATE_COLUMNS) - delegate_from_data:
        for (col, d), t in local_delegate_tokens().items():
            if col in delegate_from_data or d not in out or d < start:
                continue
            out[d][col] += t
    for d, o in out.items():
        if d < start:
            for col in TOKEN_PROVIDER_COLUMNS:
                o[col] = 0
            o["claude_token_status"] = o["codex_token_status"] = "before_start"
            o["tokens_total"] = 0
            continue
        o["tokens_total"] = sum(o[col] for col in TOKEN_PROVIDER_COLUMNS)
        o["claude_token_status"] = "unmeasured" if d not in claude_days else "recovered" if recovered_only[d] else "measured"
        o["codex_token_status"] = "measured" if d in codex_days else "unmeasured"


MONTHLY_COLUMNS = ["month"] + [c for c in COLUMNS if c not in ("date", "day_status") and not c.endswith("_status")] + ["days"]


def monthly(rows):
    """Sum daily rows into months. A month's `days` counts complete days only: the partial last
    day still sums into the totals, but counting it would make a month ending on its last calendar
    day (Dec 31 partial) look complete, so a "(partial, 30 days)" December disagrees with `days`."""
    out = {}
    for r in rows:
        m = out.setdefault(r["date"][:7], dict.fromkeys(MONTHLY_COLUMNS[1:], 0))
        for c in MONTHLY_COLUMNS[1:-1]:
            m[c] += int(r[c])
        if r.get("day_status") != "partial":
            m["days"] += 1
    return out


def main():
    if len(sys.argv) not in (4, 5):
        sys.exit(__doc__)
    commits_csv, data_json, out_csv = sys.argv[1:4]
    monthly_csv = sys.argv[4] if len(sys.argv) == 5 else os.path.join(os.path.dirname(os.path.abspath(out_csv)), "monthly.csv")
    try:
        with check_input(data_json).open(encoding="utf-8") as fh:
            data = json.load(fh)
        start = HISTORY_START
        # the data_through day is still filling; after a UTC midnight the new build runs one day past the last published data.json, so the table must too (refresh.sh passes today's UTC date in DAILY_THROUGH)
        through = os.environ.get("DAILY_THROUGH", "")
        if through:
            try:
                parsed_through = datetime.date.fromisoformat(through)
            except ValueError:
                raise ValueError(f"DAILY_THROUGH must be a UTC date, got {through!r}") from None
            if parsed_through > datetime.datetime.now(datetime.timezone.utc).date():
                raise ValueError(f"DAILY_THROUGH {through} is after today UTC")
            if parsed_through < datetime.date.fromisoformat(HISTORY_START):
                raise ValueError(f"DAILY_THROUGH {through} is before the commit series {HISTORY_START}")
            last = parsed_through.isoformat()
        else:
            last = data["partial_today"]
            try:
                parsed_last = datetime.date.fromisoformat(last)
            except (TypeError, ValueError):
                raise ValueError(f"partial_today must be a UTC date, got {last!r}") from None
            if parsed_last < datetime.date.fromisoformat(HISTORY_START):
                raise ValueError(f"partial_today {last} is before the commit series {HISTORY_START}")
            last = parsed_last.isoformat()
        table = load_commits(commits_csv, start, last)
        load_tokens(data, table)
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(COLUMNS)
        for d, o in table.items():
            w.writerow([d, "partial" if d == last else "complete"] + [o[c] for c in COLUMNS[2:]])
        write_text(out_csv, buf.getvalue())
        months = monthly(dict(o, date=d, day_status=("partial" if d == last else "complete"))
                         for d, o in table.items())
        mbuf = io.StringIO()
        w = csv.writer(mbuf, lineterminator="\n")
        w.writerow(MONTHLY_COLUMNS)
        for k, m in months.items():
            w.writerow([k] + [m[c] for c in MONTHLY_COLUMNS[1:]])
        write_text(monthly_csv, mbuf.getvalue())
        print(f"wrote {len(table)} days {start}..{last} to {out_csv} and {len(months)} months to {monthly_csv}")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, csv.Error) as error:
        sys.exit(f"build_daily: {error}")


if __name__ == "__main__":
    main()
