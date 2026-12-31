#!/usr/bin/env python3
"""Fail when the page's series disagree with the consolidated daily table or with each other.

usage: validate_daily.py DAILY_CSV DATA_JSON [--legacy] [--monthly MONTHLY_CSV]
Checks (each failure is printed, exit 1 if any):
  1. Dates: one row per UTC day, contiguous, starting at HISTORY_START and ending at the data_through day.
  2. Definitions: landed commits = sum of the actor columns and of the lane columns; code_added = sum of the
     lane code columns; touched = added + removed; token total = sum of providers;
     landed <= all_refs; merge <= all_refs; code lines <= all-lines; the partial day is the last row and only the last.
  3. data.json["daily"] (the table the page is built from) equals DAILY_CSV, row for row.
  4. Every per-day series (strict mode also compares commit totals and code lines per day; token statuses are always compared with the rows) in data.json (token rows, commits, loc.daily) lies inside the table's date range, and the
     table's token columns equal the token rows. A date with no token row must be marked unmeasured, not 0.
  5. With --monthly: MONTHLY_CSV is exactly the sum of the daily rows, month by month (default: monthly.csv beside DAILY_CSV, if present).
  --legacy  demote check 3 and the value comparisons of check 4 to warnings or skip them, for data.json files from before the page was switched to the table.
Python 3 standard library only.
"""
import csv
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from build_daily import ACTORS, CODE_LANE_COLUMNS, COLUMNS, HISTORY_START, LANE_COLUMNS, MONTHLY_COLUMNS, TOKEN_PROVIDER_COLUMNS, monthly, provider_column, token_total  # noqa: E402
from safe_write import check_input  # noqa: E402

INT_COLS = [c for c in COLUMNS if c not in ("date", "day_status", "claude_token_status", "codex_token_status")]


def check_unattributed_weekly(week_rows, now=None):
    now = now or datetime.datetime.now(datetime.timezone.utc).date()
    if isinstance(now, datetime.datetime): now = now.date()
    current = (now - datetime.timedelta(days=now.weekday())).isoformat()
    by_week = {}
    for r in week_rows:
        w = (r.get("week") or "").strip()
        if not w or w == "total": continue
        try:
            n = int(float(r.get("swarm_commits") or 0))
            u = int(float(r.get("unattributed_swarm_commits") or 0))
        except (TypeError, ValueError):
            continue
        if r.get("swarm_commits") not in (None, ""): by_week[w] = (n, u)
    complete = sorted(w for w in by_week if w < current)
    if not complete: return []
    latest = complete[-1]
    prior_week = (datetime.date.fromisoformat(latest) - datetime.timedelta(days=7)).isoformat()
    if prior_week not in by_week: return []
    n, u = by_week[latest]; share = 100 * u / n if n else 0.0
    pn, pu = by_week[prior_week]; prior = 100 * pu / pn if pn else 0.0
    if share > 5.0 and share - prior > 5.0:
        return [f"unattributed swarm commits week {latest}: {u}/{n} ({share:.1f}%), over 5% and up {share - prior:.1f} points from {prior_week} ({prior:.1f}%)"]
    return []


def check_unattributed_file(path, now=None):
    if not path or not os.path.isfile(path): return []
    with open(check_input(path), encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in ("week", "swarm_commits", "unattributed_swarm_commits") if c not in (reader.fieldnames or [])]
        if missing: return [f"delegate_yield.csv lacks {', '.join(missing)}"]
        return check_unattributed_weekly(list(reader), now=now)


def validate(daily_csv, data_json, legacy=False, monthly_csv=None, now=None):
    errors, warnings = [], []
    daily_csv, data_json = check_input(daily_csv), check_input(data_json)
    with open(daily_csv, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != COLUMNS:
            return [f"columns differ from schema: {reader.fieldnames}"], []
        rows = list(reader)
    with open(data_json, encoding="utf-8") as fh:
        data = json.load(fh)
    if not rows:
        return ["daily table is empty"], []

    # 1. dates
    dates = [r["date"] for r in rows]
    start, last = HISTORY_START, data["partial_today"]
    try:
        start_date = datetime.date.fromisoformat(start)
        last_date = datetime.date.fromisoformat(last)
    except (TypeError, ValueError):
        return [f"data.json partial_today is not an ISO date: {last!r}"], []
    span = (last_date - start_date).days + 1
    contiguous = span >= 0 and len(dates) == span and all(
        x == (start_date + datetime.timedelta(days=i)).isoformat() for i, x in enumerate(dates))
    if not contiguous:
        actual = set(dates)
        missing, d = [], start_date
        while d <= last_date and len(missing) < 5:
            if d.isoformat() not in actual:
                missing.append(d.isoformat())
            d += datetime.timedelta(days=1)
        extra = []
        for x in sorted(actual):
            try:
                parsed = datetime.date.fromisoformat(x)
            except (TypeError, ValueError):
                extra.append(x)
                continue
            if not (start_date <= parsed <= last_date) or parsed.isoformat() != x:
                extra.append(x)
        errors.append(f"dates are not {start}..{last} contiguous: missing {missing}, extra {extra[:5]}, duplicates {len(dates) - len(actual)}")
    if not data["data_through"].startswith(last):
        errors.append(f"data_through {data['data_through']} is not the last row date {last}")
    partial = [r["date"] for r in rows if r["day_status"] == "partial"]
    if partial != [rows[-1]["date"]]:
        errors.append(f"exactly the last day must be partial, got {partial}")
    for r in rows[:-1]:
        if r["day_status"] != "complete":
            errors.append(f"{r['date']}: day_status must be complete before the last row, got {r['day_status']!r}")

    # 2. definitions
    for r in rows:
        v = {c: int(r[c]) for c in INT_COLS}
        negative = [c for c in INT_COLS if v[c] < 0]
        if negative:
            errors.append(f"{r['date']}: negative values in {', '.join(negative)}")
        if v["commits_landed"] != sum(v["commits_landed_" + a] for a in ACTORS):
            errors.append(f"{r['date']}: commits_landed != sum of actors")
        if v["commits_landed"] != sum(v[c] for c in LANE_COLUMNS):
            errors.append(f"{r['date']}: commits_landed != sum of lane columns")
        if v["code_added"] != sum(v[c] for c in CODE_LANE_COLUMNS):
            errors.append(f"{r['date']}: code_added != sum of lane columns")
        if v["code_touched"] != v["code_added"] + v["code_removed"]:
            errors.append(f"{r['date']}: code_touched != added + removed")
        if v["tokens_total"] != sum(v[c] for c in TOKEN_PROVIDER_COLUMNS):
            errors.append(f"{r['date']}: tokens_total != sum of providers")
        if v["commits_landed"] + v["commits_merge"] > v["commits_all_refs"]:
            errors.append(f"{r['date']}: landed or merge commits exceed all-refs commits")
        if v["code_added"] > v["all_added_raw"] or v["code_removed"] > v["all_removed_raw"]:
            errors.append(f"{r['date']}: code lines exceed all-lines added/removed")
        if r["claude_token_status"] in ("unmeasured", "before_start") and v["tokens_claude"]:
            errors.append(f"{r['date']}: claude tokens present but marked unmeasured")
        if r["codex_token_status"] == "unmeasured" and v["tokens_codex"]:
            errors.append(f"{r['date']}: codex tokens present but marked unmeasured")

    # 3. data.json is built from the table
    table = [dict(r) for r in rows]
    if data.get("daily") is None:
        (warnings if legacy else errors).append('data.json has no "daily" key: the page is not built from the consolidated table')
    elif data["daily"] != table:
        diff = [a["date"] for a, b in zip(data["daily"], table) if a != b]
        msg = f'data.json["daily"] differs from {daily_csv}: {len(data["daily"])} vs {len(table)} rows, first differing days {diff[:5]}'
        (warnings if legacy else errors).append(msg)

    # 4. other series in data.json
    tok, data_cols = {}, set()
    for row in data["rows"]:
        col = provider_column(row[1])
        data_cols.add(col)
        tok.setdefault(row[0], dict.fromkeys(TOKEN_PROVIDER_COLUMNS, 0))[col] += token_total(row)
    series = {
        "token rows": sorted(tok),
        "commits": [x["date"] for x in data.get("commits", [])],
        "loc.daily": [x.get("date") for x in data.get("loc", {}).get("daily", [])],
    }
    for name, ds in series.items():
        if not ds:
            continue
        before = [x for x in ds if x < dates[0]]
        after = [x for x in ds if x > dates[-1]]
        if before and name == "loc.daily":
            warnings.append(f"loc.daily keeps {len(before)} days of pre-window history (ignored)")
        outside = after if name == "loc.daily" else before + after
        if outside:
            errors.append(f"{name} has dates outside the table range: {outside[:5]}")
        if name != "loc.daily" and set(ds) != set(dates):
            gap = sorted(set(dates) - set(ds))
            msg = f"{name} covers {len(set(ds))} of {len(dates)} days; missing {gap[:5]}{'...' if len(gap) > 5 else ''}"
            (errors if name == "commits" and not legacy else warnings).append(msg)
    if not legacy:
        # page series must carry the table's definitions, not just its dates
        if not data.get("commits"):
            errors.append("data.json has no commits series")
        by = {r["date"]: r for r in rows}
        for x in data.get("commits", []):
            if x["date"] in by and x.get("total") != int(by[x["date"]]["commits_landed"]):
                errors.append(f"commits {x['date']}: page total {x.get('total')} != table commits_landed {by[x['date']]['commits_landed']}")
        loc = {}
        for x in data.get("loc", {}).get("daily", []):
            a = loc.setdefault(x["date"], [0, 0])
            a[0] += x["added"]; a[1] += x["removed"]
        for r in rows:
            got = loc.get(r["date"], [0, 0])
            if got != [int(r["code_added"]), int(r["code_removed"])]:
                errors.append(f"loc.daily {r['date']}: page {got} != table code lines {[int(r['code_added']), int(r['code_removed'])]}")
    claude_rows, codex_rows = {}, set()
    for row in data["rows"]:
        col = provider_column(row[1])
        if col == "tokens_claude":
            claude_rows[row[0]] = claude_rows.get(row[0], True) and row[1] == "claude_recovered_quarantine"
        elif col == "tokens_codex":
            codex_rows.add(row[0])
    for r in rows:
        d = r["date"]
        if d < data["coverage"]["token_start"]:
            if (r["claude_token_status"], r["codex_token_status"]) != ("before_start",) * 2 or int(r["tokens_total"]):
                errors.append(f"{d}: before token_start both statuses must be before_start with 0 tokens")
            continue
        want_claude = "unmeasured" if d not in claude_rows else "recovered" if claude_rows[d] else "measured"
        if r["claude_token_status"] != want_claude:
            errors.append(f"{d}: claude_token_status {r['claude_token_status']} but token rows say {want_claude}")
        if r["codex_token_status"] != ("measured" if d in codex_rows else "unmeasured"):
            errors.append(f"{d}: codex_token_status {r['codex_token_status']} disagrees with token rows")
    # delegate lanes absent from data.json are filled from local sources by build_daily, so only compare
    # columns that data.json carries (plus claude, codex and other, which are always data.json-only)
    checked = list(dict.fromkeys(["tokens_claude", "tokens_codex", "tokens_other"] + [c for c in TOKEN_PROVIDER_COLUMNS if c in data_cols]))
    for r in rows:
        d = r["date"]
        want = [tok.get(d, {}).get(c, 0) for c in checked]
        got = [int(r[c]) for c in checked]
        if want != got:
            errors.append(f"{d}: table tokens {got} != data.json token rows {want} for {checked}")

    # 5. monthly rollup
    if monthly_csv and os.path.exists(monthly_csv):
        with open(check_input(monthly_csv), encoding="utf-8", newline="") as fh:
            mr = csv.DictReader(fh)
            if mr.fieldnames != MONTHLY_COLUMNS:
                errors.append(f"monthly columns differ from schema: {mr.fieldnames}")
            else:
                got = {}
                for r in mr:
                    if r["month"] in got:
                        errors.append(f"monthly has duplicate month {r['month']}")
                    got[r["month"]] = {c: int(r[c]) for c in MONTHLY_COLUMNS[1:]}
                want = monthly(rows)
                for m in sorted(set(got) | set(want)):
                    if got.get(m) != want.get(m):
                        errors.append(f"monthly {m}: {got.get(m)} != sum of daily rows {want.get(m)}")
    elif monthly_csv:
        errors.append(f"{monthly_csv} not found")
    errors.extend(check_unattributed_file(os.path.join(os.path.dirname(os.path.abspath(daily_csv)), "delegate_yield.csv"), now=now))
    return errors, warnings


def main():
    argv = sys.argv[1:]
    monthly_csv = None
    if "--monthly" in argv:
        i = argv.index("--monthly")
        if i + 1 >= len(argv):
            sys.exit("validate_daily: --monthly needs a CSV path")
        monthly_csv = argv[i + 1]
        del argv[i:i + 2]
    args = [a for a in argv if a != "--legacy"]
    if len(args) != 2:
        sys.exit(__doc__)
    if monthly_csv is None:
        monthly_csv = os.path.join(os.path.dirname(os.path.abspath(args[0])), "monthly.csv")
        if not os.path.exists(monthly_csv):
            monthly_csv = None
    try:
        errors, warnings = validate(args[0], args[1], "--legacy" in sys.argv, monthly_csv)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, csv.Error) as error:
        sys.exit(f"validate_daily: {error}")
    for w in warnings:
        print("WARN", w)
    for e in errors:
        print("FAIL", e)
    print(f"{len(errors)} failures, {len(warnings)} warnings")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
