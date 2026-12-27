#!/usr/bin/python3 -I
"""Read the private daily totals. The website has no route to this command."""
import argparse
import datetime
import json
import sqlite3

DB = "file:/var/lib/breach-counts/counts.sqlite?mode=ro"
LABELS = {"x": "X", "filmkit": "FilmKit", "other": "Other", "unknown": "Unknown"}
COLUMNS = ("visit", "start", "finish", "whale", "both", "all_finishes", "all_landings", "all_both")


def summary(db, since):
    values = {key: dict.fromkeys(COLUMNS, 0) for key in LABELS}
    sql = "SELECT source, metric, sum(n) FROM totals WHERE day >= ? GROUP BY source, metric"
    for source, metric, total in db.execute(sql, (since,)):
        row = values[source]
        if metric in COLUMNS:
            row[metric] += total
        extra = {"finish": "all_finishes", "whale": "all_landings", "both": "all_both"}
        key = extra.get(metric.removeprefix("extra-"))
        if key:
            row[key] += total
    values["total"] = {c: sum(row[c] for row in values.values()) for c in COLUMNS}
    return values


def show(title, rows):
    print("\n" + title)
    print("Source      Visits  Started  Finished  Landed   Both   |  All finishes  Landings  Both")
    for key, row in rows.items():
        print("{:10} {:7} {:8} {:9} {:7} {:6}   |  {:12} {:9} {:5}".format(
            LABELS.get(key, "Total"), *(row[c] for c in COLUMNS)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Machine-readable snapshot")
    parser.add_argument("--days", type=int, choices=range(1, 3661), metavar="N",
                        help="Last N UTC calendar dates including today")
    args = parser.parse_args()
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    today = now.date()
    dates = {("Today" if args.days == 1 else f"Last {args.days} days"): args.days} if args.days else {"Today": 1, "Last 7 days": 7, "All time": 0}
    db = sqlite3.connect(DB, uri=True)
    try:
        db.execute("BEGIN")
        windows = {title: summary(db, (today - datetime.timedelta(days=n-1)).isoformat() if n else "")
                   for title, n in dates.items()}
    finally:
        db.close()
    if args.json:
        print(json.dumps({"as_of_utc": now.isoformat(), "windows": windows}))
        return
    print("BREACH  /  " + now.strftime("%Y-%m-%d %H:%M UTC"))
    for title, rows in windows.items():
        show(title, rows)
    print("\nLeft columns count visits reaching each milestone once. Reloads count as new visits.")
    print("Both means the player landed and finished the same run. Right columns include repeats.")
    print("Unknown includes direct visits and hidden referrers. Events use their UTC date.")


if __name__ == "__main__":
    main()
