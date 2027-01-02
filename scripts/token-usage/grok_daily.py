#!/usr/bin/env python3 -I
"""Append daily Grok token counts from the rotating unified.jsonl log to a persistent CSV.

The Grok log rotates, so a day that is not folded into a CSV before it rotates is lost. This reads the
`shell.turn.inference_done` events (only their counts: prompt_tokens, cached_prompt_tokens, completion_tokens)
and merges one row per UTC day into the CSV, keeping the larger value for every field. Re-running the same log
therefore cannot double count, and a shorter rotated log cannot lower a day already recorded.

Row shape is the series nonadditive_daily.py reads: [date, requests, input, cached, output], where input
INCLUDES cached. On disk the columns are date,requests,prompt_tokens,cached_prompt_subset,completion_tokens.
Other event fields (models, sessions, timings) are never copied.

usage: grok_daily.py LOG_JSONL OUT_CSV"""
import csv
import datetime
import io
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from safe_write import check_input, write_text  # noqa: E402

COLUMNS = ['date', 'requests', 'prompt_tokens', 'cached_prompt_subset', 'completion_tokens']
ALIASES = {
    'requests': ('requests',),
    'input': ('prompt_tokens', 'input'),
    'cached': ('cached_prompt_subset', 'cached', 'cached_prompt_tokens'),
    'output': ('completion_tokens', 'output'),
}
MSG = 'shell.turn.inference_done'
DATE_RE = re.compile(r'\d{4}-\d{2}-\d{2}')


def day(ts):
    """The UTC day of a log timestamp; naive timestamps are taken as UTC."""
    t = datetime.datetime.fromisoformat(str(ts).replace('Z', '+00:00'))
    if t.tzinfo is None:
        t = t.replace(tzinfo=datetime.timezone.utc)
    return t.astimezone(datetime.timezone.utc).date().isoformat()


def count(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    if isinstance(value, float):
        if not value.is_integer():
            return 0
        value = int(value)
    return value if value >= 0 else 0


def scan(path):
    """date -> [requests, input, cached, output] summed over inference_done events."""
    days = defaultdict(lambda: [0, 0, 0, 0])
    with check_input(path).open(encoding='utf-8', errors='replace') as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except (TypeError, ValueError):
                continue
            if not isinstance(event, dict) or event.get('msg') != MSG:
                continue
            ctx = event.get('ctx')
            if not isinstance(ctx, dict) or not event.get('ts'):
                continue
            try:
                date = day(event['ts'])
            except (TypeError, ValueError, OverflowError):
                continue
            row = days[date]
            row[0] += 1
            row[1] += count(ctx.get('prompt_tokens'))
            row[2] += count(ctx.get('cached_prompt_tokens'))
            row[3] += count(ctx.get('completion_tokens'))
    return days


def ledger_count(value, path, date):
    text = value or '0'
    if not text.isascii() or not text.isdigit():
        raise ValueError(f"{path}: {date}: count must be a non-negative integer, got {value!r}")
    return int(text)


def read_ledger(path):
    """date -> [requests, input, cached, output] from an existing CSV, accepting either column spelling."""
    path = Path(path)
    if not path.exists():
        return {}
    rows = {}
    with check_input(path).open(newline='') as fh:
        reader = csv.DictReader(fh)
        fields = reader.fieldnames
        if fields is None:
            return {}
        if 'date' not in fields:
            sys.exit(f"grok_daily: {path}: ledger header lacks date")
        pick = lambda name: next((f for f in ALIASES[name] if f in fields), None)
        cols = {name: pick(name) for name in ALIASES}
        missing = [name for name in ALIASES if cols[name] is None]
        if missing:
            sys.exit(f"grok_daily: {path}: ledger header lacks {', '.join(missing)}")
        for r in reader:
            date = r.get('date')
            if not date:
                continue
            try:
                valid = DATE_RE.fullmatch(date) and datetime.date.fromisoformat(date)
            except (TypeError, ValueError):
                valid = False
            if not valid:
                raise ValueError(f"{path}: ledger date must be YYYY-MM-DD, got {date!r}")
            rows[date] = [ledger_count(r.get(c), path, date) for c in
                               (cols['requests'], cols['input'], cols['cached'], cols['output'])]
    return rows


def merge(old, new):
    """One row per day; each field keeps its larger recorded value, so neither duplicates nor rotation lower it."""
    out = {d: list(v) for d, v in old.items()}
    for d, v in new.items():
        if d in out:
            out[d] = [max(a, b) for a, b in zip(out[d], v)]
        else:
            out[d] = list(v)
    return out


def write_ledger(path, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator='\n')
    w.writerow(COLUMNS)
    for d in sorted(rows):
        w.writerow([d, *rows[d]])
    write_text(path, buf.getvalue())


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    log, out = sys.argv[1], sys.argv[2]
    try:
        rows = merge(read_ledger(out), scan(log))
        write_ledger(out, rows)
    except (OSError, ValueError, csv.Error) as error:
        sys.exit(f"grok_daily: {error}")
    print(f"grok_daily: {len(rows)} days through {max(rows)} -> {out}" if rows else f"grok_daily: 0 days -> {out}")


if __name__ == '__main__':
    main()
