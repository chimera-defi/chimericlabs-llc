#!/usr/bin/env python3
"""Claude token use for film and video work (session folders whose name has film, ghibli or astra).
usage: film_tokens.py OUT_JSON
Counts each assistant message once (message id), same weights as the token study. Writes numbers only.
The session folders are read from ~/.claude/projects; nothing from a transcript is copied."""
import sys
import json
import re
import subprocess
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from safe_write import is_inside, write_text  # noqa: E402

ROOT = Path.home() / '.claude' / 'projects'
FIELDS = ('fresh_input', 'output', 'cache_write', 'cache_read', 'weighted')


def blank():
    return dict.fromkeys(FIELDS, 0) | {'records': 0}


def read_lines(path):
    if path.name.endswith('.zst'):
        proc = subprocess.Popen(['zstd', '-q', '-d', '-c', str(path)], stdout=subprocess.PIPE)
        try:
            for line in proc.stdout:
                yield line
        finally:
            proc.stdout.close()
            if proc.wait():
                raise RuntimeError('Failed to decompress a transcript')
    else:
        with path.open('rb') as stream:
            yield from stream


def weight(model):
    model = (model or '').lower()
    if re.search(r'(?:opus|sonnet)-5[-.]5(?!\d)', model):
        return 0.05
    if 'fable' in model:
        return 0.025
    return 0.1


def add(total, record):
    for key in FIELDS:
        total[key] += record[key]
    total['records'] += 1


def main():
    best = {}
    names = sorted(p.name for p in ROOT.iterdir() if p.is_dir() and is_inside(ROOT, p) and re.search(r'film|ghibli|astra', p.name.lower()))
    for name in dict.fromkeys(names):
        if Path(name).name != name or name in ('.', '..'):
            raise ValueError('Each entry must be a directory name')
        root = ROOT / name
        if not root.is_dir():
            raise FileNotFoundError('A listed project directory is missing')
        label = 'film' if 'film' in name.lower() else 'ghibli' if any(
            word in name.lower() for word in ('ghibli', 'astra')) else 'video bench'
        for path in sorted(root.rglob('*')):
            if not is_inside(root, path) or not path.is_file() or not (path.name.endswith('.jsonl') or path.name.endswith('.jsonl.zst')):
                continue
            for line in read_lines(path):
                try:
                    data = json.loads(line)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    raise ValueError('Invalid JSON in a transcript') from None
                if data.get('type') != 'assistant':
                    continue
                msg = data.get('message') or {}
                usage = msg.get('usage')
                if msg.get('model') == '<synthetic>' or not usage:
                    continue
                ts = data.get('timestamp') or ''
                key = msg.get('id') or data.get('requestId') or data.get('uuid')
                out = usage.get('output_tokens') or 0
                rec = {'ts': ts, 'group': label, 'model': msg.get('model'),
                       'fresh_input': usage.get('input_tokens') or 0, 'output': out,
                       'cache_write': usage.get('cache_creation_input_tokens') or 0,
                       'cache_read': usage.get('cache_read_input_tokens') or 0}
                old = best.get(key)
                if old is None:
                    best[key] = rec
                else:
                    earliest = min(old['ts'], ts)
                    if out > old['output']:
                        best[key] = rec
                    best[key]['ts'] = earliest
    days = defaultdict(blank)
    groups = {name: blank() for name in ('film', 'ghibli', 'video bench')}
    overall = blank()
    for rec in best.values():
        dt = datetime.fromisoformat(rec['ts'].replace('Z', '+00:00'))
        if dt.tzinfo is None:
            raise ValueError('A record timestamp lacks a timezone')
        day = dt.astimezone(timezone.utc).date().isoformat()
        rec['weighted'] = (rec['fresh_input'] + rec['cache_write'] + rec['output']
                           + rec['cache_read'] * weight(rec['model']))
        for total in (days[day], groups[rec['group']], overall):
            add(total, rec)
    for total in [*days.values(), *groups.values(), overall]:
        total['weighted'] = round(total['weighted'], 3)
    result = {'days': dict(sorted(days.items())), 'groups': groups, 'overall': overall,
              'records': overall['records'], 'first_day': min(days, default=None),
              'last_day': max(days, default=None)}
    write_text(Path(sys.argv[1]), json.dumps(result, indent=2) + '\n')
    print(json.dumps(overall, indent=2))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit("usage: film_tokens.py OUT_JSON")
    try:
        main()
    except (OSError, ValueError, TypeError, AttributeError, RuntimeError) as error:
        sys.exit(f"film_tokens: {error}")
