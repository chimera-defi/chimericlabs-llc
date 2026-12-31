#!/usr/bin/env python3
"""Print the data date each server-fed research page shows now.
usage: page_dates.py [SITE]     SITE defaults to the live site; a checkout folder also works."""
import csv
import re
import sys
import urllib.request
from pathlib import Path

SITE = sys.argv[1] if len(sys.argv) > 1 else 'https://chimeraclabs.xyz'
LAST_ROW = 'last csv row'
PAGES = [
    ('token-usage/ and data.html', 'token-usage/data.json', r'"data_through": *"([^"]+)"'),
    ('building/', 'building/charts-data.json', r'"data_through": *"([^"]+)"'),
    ('lane-bench/', 'lane-bench/data.json', r'"as_of": *"([^"]+)"'),
    ('routers/, agent-swarm-speed/ (jobs)', 'data/swarm_daily.csv', LAST_ROW),
    ('routers/, inference-prices/ (prices)', 'data/prices.csv', LAST_ROW),
    ('agent-swarm-map/', 'agent-swarm-map/data/flow.js', r'"as_of": *"([^"]+)"'),
]


def read(path):
    if not SITE.startswith('http'):
        return (Path(SITE) / 'research' / path).read_text(encoding='utf-8')
    with urllib.request.urlopen(f'{SITE}/research/{path}', timeout=60) as reply:
        return reply.read().decode()


def last_csv_date(text):
    for row in reversed(list(csv.reader(text.splitlines()))):
        if row and row[0][:1].isdigit():
            return row[0]
    return None


missing = 0
for page, path, pattern in PAGES:
    try:
        text = read(path)
        if pattern == LAST_ROW:
            date = last_csv_date(text)
            found = date is not None
        else:
            found = re.search(pattern, text)
            date = found[1] if found else None
        date = date or 'no date found'
    except OSError as error:
        found, date = None, error
    missing += not found
    print(f'{page:38} {date}')
sys.exit(bool(missing))
