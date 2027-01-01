#!/usr/bin/env python3
"""Append today's claude.ai weekly-limit reading to a CSV, one row per UTC date.

Reads `claude -p /usage` (the CLI's own local slash command: no model call, no token handled here).
usage: snapshot_weekly.py [--csv PATH] [--sync-from PATH]
  --csv PATH        file to append to (default research/data/weekly_limit.csv in this repo)
  --sync-from PATH  also copy rows out of PATH (the timer's state file); their reading replaces same-date rows in --csv, columns they leave empty keep the --csv value
Product split (Claude Code / Chats / Cowork / Other) is only on the web Settings > Usage page; the CLI does
not print it, so those columns stay empty until something supplies them.
"""
import argparse, csv, datetime as dt, io, re, subprocess, sys
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from safe_write import check_input, read_rows, write_text  # noqa: E402

COLS = ["date", "week_reset", "percent_used", "fable_percent",
        "split_claude_code", "split_chats", "split_cowork", "split_other", "sampled_at"]
ROW = re.compile(r"Current week \((all models|Fable)\): (\d+)% used(?: · day [1-7] of 7)? · resets (\w{3}) (\d{1,2})(?:, (?P<year>20\d\d))?, (?P<hour>\d{1,2})(?::(?P<minute>\d\d))?(?P<half>am|pm) \((?P<zone>[\w/+-]+)\)")
MONTHS = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}


def read_usage(now):
    try:
        out = subprocess.run(["claude", "-p", "/usage"], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL, cwd="/tmp").stdout
    except (OSError, subprocess.SubprocessError) as error:
        sys.exit(f"snapshot_weekly: could not run `claude -p /usage`: {error}")
    found = {m.group(1): m for m in ROW.finditer(out)}
    if "all models" not in found:
        sys.exit("no 'Current week (all models)' line in `claude -p /usage` output; is the CLI signed in?\n" + out[:500])
    m = found["all models"]
    try:
        month = MONTHS[m.group(3)]
    except KeyError:
        sys.exit(f"snapshot_weekly: unknown month {m.group(3)!r} in the usage line")
    try:
        tz = ZoneInfo(m['zone'])
    except (KeyError, ValueError):
        sys.exit(f"snapshot_weekly: unknown time zone {m['zone']!r} in the usage line")
    hour = int(m["hour"]) % 12 + (12 if m["half"] == "pm" else 0)
    local = now.astimezone(tz)
    try:
        reset = dt.datetime(int(m["year"] or local.year), month, int(m.group(4)), hour, int(m["minute"] or 0), tzinfo=tz)
    except ValueError:
        sys.exit(f"snapshot_weekly: unreadable reset {m.group(0)[m.group(0).find('resets'):]!r} in the usage line")
    if not m["year"] and reset < local - dt.timedelta(days=1):   # the CLI prints the year only when it is not this one
        try:
            reset = reset.replace(year=reset.year + 1)
        except ValueError:
            sys.exit(f"snapshot_weekly: no next year for reset {reset.isoformat()}")
    fable = found.get("Fable")
    return {"sampled_at": now.replace(microsecond=0).isoformat(), "week_reset": reset.isoformat(), "percent_used": m.group(2), "fable_percent": fable.group(2) if fable else ""}


def load(path):
    if not path.exists():
        return []
    try:
        rows = read_rows(path)
    except (OSError, ValueError, csv.Error) as error:
        sys.exit(f"snapshot_weekly: unreadable {path}: {error}")
    if rows and any(not r.get("date") for r in rows):
        sys.exit(f"snapshot_weekly: {path} has a row without a date")
    if rows and any(set(r) - set(COLS) for r in rows):
        sys.exit(f"snapshot_weekly: {path} has columns outside {', '.join(COLS)}")
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", type=Path, default=Path(__file__).resolve().parents[2] / "research/data/weekly_limit.csv")
    ap.add_argument("--sync-from", type=Path)
    a = ap.parse_args()
    now = dt.datetime.now(dt.timezone.utc)
    try:
        check_input(a.csv)
        if a.sync_from:
            check_input(a.sync_from)
    except ValueError as error:
        sys.exit(f"snapshot_weekly: {error}")
    rows = {r["date"]: r for r in load(a.csv)}
    if a.sync_from:
        for r in load(a.sync_from):
            cur = rows.get(r["date"])   # the later reading wins; a row with a timestamp beats one without
            if not cur or (r.get("sampled_at") or "") >= (cur.get("sampled_at") or ""):
                rows[r["date"]] = {**(cur or {}), **{k: v for k, v in r.items() if v}}
    today = now.date().isoformat()
    if today not in rows:
        rows[today] = {"date": today, **read_usage(now)}
    buf = io.StringIO()
    w = csv.DictWriter(buf, COLS, restval="", lineterminator="\r\n")
    w.writeheader()
    w.writerows(rows[d] for d in sorted(rows))
    try:
        write_text(a.csv, buf.getvalue())
    except (OSError, ValueError) as error:
        sys.exit(f"snapshot_weekly: {error}")
    print(f"{a.csv}: {len(rows)} rows, today {rows[today]}")


if __name__ == "__main__":
    main()
