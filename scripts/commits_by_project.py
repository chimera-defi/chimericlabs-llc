#!/usr/bin/env python3
"""Build commits_by_project.csv, the commit input of build_building_page.py, from a commit sweep.

Reads commits_scoped.csv (one row per commit, SHA-deduped across clones and branches, with
`scope` and `tools_scoped` columns) and keeps operator and agent commits, dropping upstream authors.
github_repo and visibility are copied from the previous commits_by_project.csv. A project
that is new since then gets no GitHub repo and is treated as private, so it can only ever
appear under "Other private work" until someone fills its row in.

usage: commits_by_project.py SCOPED_CSV PREVIOUS_CSV OUT_CSV [--through YYYY-MM-DD]
Python 3 standard library only.
"""
import argparse
import csv
import datetime as dt
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from safe_write import check_input, write_text  # noqa: E402

SINCE = "2025-10-01"
PRIVATE = "local_only_no_github_remote"


def is_ymd(value):
    """True for a real calendar date written YYYY-MM-DD, so date columns sort and compare as dates."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value or ""):
        return False
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def actor(tools):
    kinds = {"claude": "claude", "codex": "codex"}
    found = {kinds.get(t, "other") for t in tools.split("|") if t}
    if not found:
        return "human"
    if found == {"claude", "codex"}:
        return "claude_codex"
    if len(found) == 1:
        return next(iter(found))
    return "other"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("scoped")
    ap.add_argument("previous")
    ap.add_argument("out")
    ap.add_argument("--through", default="9999-12-31", help="ignore commits after this UTC date")
    args = ap.parse_args()
    if not is_ymd(args.through):
        sys.exit(f"--through must be YYYY-MM-DD, got {args.through!r}")

    required_prev = ("project", "github_repo", "visibility", "commits_since_2025-10_total",
                     "first_commit_all_history", "last_commit", "commits_all_history_total")
    try:
        with check_input(args.previous).open(encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            cols = list(reader.fieldnames or [])
            if not cols:
                sys.exit(f"{args.previous}: missing header row")
            missing = [c for c in required_prev if c not in cols]
            if missing:
                sys.exit(f"{args.previous}: missing columns {', '.join(missing)}")
            prev = {}
            for r in reader:
                if any(r.get(c) is None for c in required_prev):
                    sys.exit(f"{args.previous}: row {reader.line_num} is missing values")
                prev[r["project"]] = r
    except (OSError, ValueError, csv.Error) as error:
        sys.exit(f"{args.previous}: {error}")
    count_cols = [c for c in cols if c.startswith("commits_since_2025-10_") and c != "commits_since_2025-10_total"]

    stats = {}
    required_scoped = ("project", "scope", "date_utc", "tools_scoped")
    scoped_rows = 0
    try:
        with check_input(args.scoped).open(encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            fields = list(reader.fieldnames or [])
            if not fields:
                sys.exit(f"{args.scoped}: missing header row")
            missing = [c for c in required_scoped if c not in fields]
            if missing:
                sys.exit(f"{args.scoped}: missing columns {', '.join(missing)}")
            for r in reader:
                scoped_rows += 1
                if any(r.get(c) is None for c in required_scoped):
                    sys.exit(f"{args.scoped}: row {reader.line_num} is missing values")
                if not is_ymd(r["date_utc"]):
                    sys.exit(f"{args.scoped}: row {reader.line_num}: date_utc {r['date_utc']!r} is not YYYY-MM-DD")
                if r["scope"] == "third_party" or r["date_utc"] > args.through:
                    continue
                s = stats.setdefault(r["project"], {"by": {}, "since": 0, "all": 0, "first": r["date_utc"], "last": r["date_utc"]})
                s["all"] += 1
                s["first"] = min(s["first"], r["date_utc"])
                s["last"] = max(s["last"], r["date_utc"])
                if r["date_utc"] >= SINCE:
                    s["since"] += 1
                    a = actor(r["tools_scoped"])
                    s["by"][a] = s["by"].get(a, 0) + 1
    except (OSError, ValueError, csv.Error) as error:
        sys.exit(f"{args.scoped}: {error}")
    if not scoped_rows:
        sys.exit(f"{args.scoped}: no data rows")

    stub = {project for project in prev if project not in stats}
    for project in prev:
        stats.setdefault(project, {"by": {}, "since": 0, "all": 0, "first": "", "last": ""})

    rows = []
    for project, s in stats.items():
        if not s["since"] and project not in prev:
            continue
        old = prev.get(project, {})
        row = {"project": project, "github_repo": old.get("github_repo", ""), "visibility": old.get("visibility", PRIVATE)}
        for c in count_cols:
            row[c] = s["by"].get(c.removeprefix("commits_since_2025-10_"), 0)
        row.update({"commits_since_2025-10_total": s["since"], "first_commit_all_history": s["first"], "last_commit": s["last"], "commits_all_history_total": s["all"]})
        if project in stub:
            row.update({"first_commit_all_history": old.get("first_commit_all_history", ""),
                        "last_commit": old.get("last_commit", ""),
                        "commits_all_history_total": old.get("commits_all_history_total", 0)})
        rows.append(row)
        if project not in prev:
            print(f"new project, treated as private: {project} ({s['since']} commits)", file=sys.stderr)
    rows.sort(key=lambda r: (-r["commits_since_2025-10_total"], r["project"]))
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    try:
        write_text(args.out, buf.getvalue())
    except (OSError, ValueError) as error:
        sys.exit(f"{args.out}: {error}")
    print(f"wrote {len(rows)} projects, {sum(r['commits_since_2025-10_total'] for r in rows)} commits since {SINCE}")


if __name__ == "__main__":
    main()
