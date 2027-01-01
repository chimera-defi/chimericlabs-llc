"""Mine Claude Code JSONL transcripts for repeated tool-error families. Usage: error_families.py OUT.csv"""
import collections, csv, io, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from transcript_lines import lines, map_files, transcripts  # noqa: E402
from safe_write import is_inside, write_text  # noqa: E402

TAG_RE = re.compile(r'</?tool_use_error>')
PATH_RE = re.compile(r'(?<![:\w/])/(?:[\w.@~+-]+/?)+')
URL_RE = re.compile(r'[a-zA-Z][a-zA-Z0-9+.-]*://[^\s<>"\']+')
UUID_RE = re.compile(r'\b[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\b')
HEX_RE = re.compile(r'\b(?:0x[0-9a-fA-F]+|(?=[0-9a-fA-F]*\d)(?=[0-9a-fA-F]*[a-fA-F])[0-9a-fA-F]{7,})\b')  # needs a digit, so words like "defaced" stay
NUM_RE = re.compile(r'\d+')
EXIT_RE = re.compile(r'Exit code \d+')


def normalise(content):
    """First non-blank error line (two for a bare Exit code), with URLs, paths, ids and numbers masked."""
    if isinstance(content, list):
        text = '\n'.join(b['text'] for b in content if isinstance(b, dict) and b.get('type') == 'text' and isinstance(b.get('text'), str))
    else:
        text = content if isinstance(content, str) else ''
    # Strip wrapper tags first so multiline tags do not mask the first line.
    lines = [ln.strip() for ln in TAG_RE.sub('', text).splitlines() if ln.strip()][:2]
    # Bash errors open with a bare "Exit code N"; the line after it names the failure
    line = ' | '.join(lines) if lines and EXIT_RE.fullmatch(lines[0]) else (lines or [''])[0]
    for pat, rep in ((URL_RE, '<url>'), (PATH_RE, '<path>'), (UUID_RE, '<id>'), (HEX_RE, '<id>'), (NUM_RE, '<n>')):
        line = pat.sub(rep, line)
    return re.sub(r'\s+', ' ', line).strip()[:120]


def parse(path):
    """Return Counter of (date, tool, family) for one Claude Code transcript."""
    counts, tools = collections.Counter(), {}
    for ln in lines(path):
        # Cheap substring prefilter skips lines without tool calls or errors.
        if b'"tool_use"' not in ln and b'"is_error"' not in ln:
            continue
        try:
            rec = json.loads(ln.decode('utf8', 'replace'))
        except Exception:
            continue
        msg = rec.get('message') if isinstance(rec, dict) else None
        blocks = msg.get('content') if isinstance(msg, dict) else None
        if not isinstance(blocks, list):
            continue
        day = str(rec.get('timestamp') or '')[:10]
        for b in blocks:
            if not isinstance(b, dict):
                continue
            if b.get('type') == 'tool_use' and b.get('id'):
                tools[b['id']] = b.get('name') or 'unknown'
            elif b.get('type') == 'tool_result' and b.get('is_error') is True:
                counts[(day, tools.get(b.get('tool_use_id'), 'unknown'), normalise(b.get('content')))] += 1
    return counts


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else sys.exit('usage: error_families.py OUT_CSV')
    if os.path.isdir(out):
        sys.exit(f'error_families: {out} is a directory')
    root = os.path.expanduser(os.environ.get('CLAUDE_PROJECTS', '~/.claude/projects'))
    if not os.path.isdir(root):
        sys.exit(f'error_families: CLAUDE_PROJECTS {root} is not a directory')
    paths = [p for p in transcripts(root) if is_inside(root, p) and os.path.isfile(p)]
    total = collections.Counter()
    for c in map_files('error_families', paths, parse):
        if c:
            total.update(c)
    rows = sorted(total.items(), key=lambda kv: (kv[0][0], -kv[1], kv[0][1], kv[0][2]))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(['date', 'tool', 'family', 'count'])
    for (day, tool, fam), cnt in rows:
        w.writerow([day, tool, fam, cnt])
    write_text(out, buf.getvalue())
    print(f'{len(rows)} rows, {sum(total.values())} errors, {len(paths)} files -> {out}')


if __name__ == '__main__':
    main()
