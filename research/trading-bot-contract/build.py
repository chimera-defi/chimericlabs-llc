#!/usr/bin/env python3 -I
"""Render index.html from page.src.html + data.json. Stdlib only, no network.
usage: build.py [--strict]     (run from anywhere; --strict fails if a bare number sits in the source text)
Tokens in page.src.html:
  {{path|fmt}}   a value in data.json. fmt: k signed dollars (+$28k), ku unsigned ($28k), m dollars in millions ($24.1M), n integer with commas, s as is
  {{chart:daily}} {{table:daily}} {{chart:split}} {{chart:curve}} {{table:curve}}   figures drawn from data.json
A missing path, an unknown token or a leftover {{ fails the build, so a number cannot be typed by hand and go stale."""
import ast, io, json, re, sys, tokenize
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'scripts'))
from safe_write import check_input, write_text  # noqa: E402
try:
    D = json.load(check_input(HERE / 'data.json').open())
except (OSError, ValueError) as error:
    sys.exit(f'build: {error}')
MINUS = '−'


def get(path):
    v = D
    for p in path.split('.'):
        try:
            v = v[int(p)] if isinstance(v, list) else v[p]
        except (KeyError, IndexError, ValueError):
            sys.exit(f'build: no data at {path!r}')
    return v


def k(v, sign=True):
    a = abs(v)
    s = f'${round(a / 1000):,}k' if a >= 1000 else f'${round(a):,}'
    return (('+' if v >= 0 else MINUS + '\u2060') if sign else '') + s


FMT = {'k': k, 'ku': lambda v: k(v, False), 'm': lambda v: f'${v / 1e6:.1f}M', 'n': lambda v: f'{round(v):,}', 's': str}


def sub(m):
    path, _, fmt = m.group(1).partition('|')
    return escape(FMT[fmt or 's'](get(path)), quote=False)


# ---- charts -----------------------------------------------------------------------------------------------------------------
def nice_ticks(lo, hi, step=100_000):
    t = [0]
    x = step
    while x <= hi: t.append(x); x += step
    x = -step
    while x >= lo: t.append(x); x -= step
    return sorted(t)


def daily():
    rows, hs = D['rows'], D['sets']['all']
    n = len(rows)
    X0, X1, TOP, BOT = 64, 346, 40, 292
    vals = [r['all'] for r in rows]
    lo, hi = min(vals + [hs['all']['ci95'][0]]), max(vals + [hs['all']['ci95'][1]])
    ticks = nice_ticks(lo, hi)
    top, bot = max(ticks[-1], hi) + 75_000, min(ticks[0], lo) - 75_000
    y = lambda v: TOP + (top - v) / (top - bot) * (BOT - TOP)
    pitch = (X1 - X0) / n
    bw = pitch * .72
    z = y(0)
    o = []
    for t in ticks:
        o.append(f'<line class="{"zero" if t == 0 else "grid"}" x1="{X0}" x2="{X1}" y1="{y(t):.1f}" y2="{y(t):.1f}"/>')
        o.append(f'<text class="ax" x="{X0 - 6}" y="{y(t) + 5:.1f}" text-anchor="end">{"$0" if t == 0 else k(t)}</text>')
    xs = X0
    o.append(f'<rect class="cib" x="{xs:.1f}" y="{y(hs["all"]["ci95"][1]):.1f}" width="{X1 - xs:.1f}" height="{y(hs["all"]["ci95"][0]) - y(hs["all"]["ci95"][1]):.1f}"/>')
    for i, r in enumerate(rows):
        x = X0 + i * pitch + (pitch - bw) / 2
        v = r['all']
        rest = r['all_ex'] if r['is_fill_day'] else v
        cls = 'dpos' if rest >= 0 else 'dneg'
        yt, yb = sorted((y(rest), z))
        o.append(f'<rect class="{cls}" x="{x:.1f}" y="{yt:.1f}" width="{bw:.1f}" height="{max(yb - yt, .8):.1f}"/>')
        if r['is_fill_day']:
            yt2, yb2 = sorted((y(v), y(rest)))
            o.append(f'<rect class="dfill" x="{x:.1f}" y="{yt2:.1f}" width="{bw:.1f}" height="{yb2 - yt2:.1f}"/>')
        # A label is wider than a bar: next to a taller neighbour it would overlap, so only the taller one keeps it.
        if (v >= 60_000 or r['is_fill_day']) and v == max(vals[max(i - 1, 0):i + 2]):
            up = v >= 0
            yy = (y(v) - 5) if up else (y(v) + 5)
            o.append(f'<text class="note" transform="translate({x + bw / 2 + 4:.1f} {yy:.1f}) rotate({-90 if up else 90})">{k(v)}</text>')
        if i % 3 == (n - 1) % 3:
            o.append(f'<text class="ax" x="{x + bw / 2:.1f}" y="{BOT + 16}" text-anchor="middle">{r["day"].split()[0]}</text>')
    mean = y(hs['all']['mean'])
    o.append(f'<line class="mean" x1="{xs:.1f}" x2="{X1}" y1="{mean:.1f}" y2="{mean:.1f}"/>')
    o.append(f'<text class="note" x="{X1 + 6}" y="{mean - 2:.1f}">mean</text><text class="note" x="{X1 + 6}" y="{mean + 14:.1f}">{k(hs["all"]["mean"])}</text>')
    o.append(f'<line class="wh" x1="{xs:.1f}" x2="{X1}" y1="{BOT + 30}" y2="{BOT + 30}"/>')
    o.append(f'<text class="ax" x="{X1}" y="{BOT + 48}" text-anchor="end">all {n} days</text>')
    lt = D['sets']['latest']['days']
    o.append(f'<line class="wh" x1="{X1 - lt * pitch:.1f}" x2="{X1}" y1="{BOT + 58}" y2="{BOT + 58}"/>')
    o.append(f'<text class="ax" x="{X1}" y="{BOT + 76}" text-anchor="end">latest {lt} days</text>')
    label = '; '.join(f'{r["day"]}: {k(r["all"])}' for r in rows)
    aria = (f'Bar chart: net US dollars per day, five minutes after each trade and after tips and gas, {n} days. '
            f'Over all {n} days the mean is {k(hs["all"]["mean"])} with a 95% range of {k(hs["all"]["ci95"][0])} to {k(hs["all"]["ci95"][1])}. {label}')
    return (f'<svg class="chart" viewBox="0 0 400 {BOT + 86}" role="img" aria-label="{escape(aria)}"><defs><pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" '
            f'patternTransform="rotate(45)"><line class="hl" x1="0" y1="0" x2="0" y2="6"/></pattern></defs>' + ''.join(o) + '</svg>')


def daily_table():
    hs = ('Day', 'All trades', 'Without the one fill', 'Own swaps', 'Other contracts', 'Outside fills')
    th = ''.join(f'<th{" class=txt" if i == 0 else ""}>{h}</th>' for i, h in enumerate(hs))
    body = ''.join('<tr>' + ''.join(f'<td{" class=txt" if j == 0 else ""} data-label="{hs[j]}">{c}</td>' for j, c in enumerate(
        (r["day"], k(r["all"]), k(r["all_ex"]), k(r["own"]), k(r["family"]), k(r["outside"])))) + '</tr>'
                   for r in D['rows'])
    return f'<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>'


def split():
    s = D['sets']['all']
    rows = [
        ('Outside fills', s['outside']['up'], s['outside']['mean']),
        ('Own swaps', s['own']['up'], s['own']['mean']),
        ("The firm's other contracts", s['family']['up'], s['family']['mean']),
    ]
    X0, X1 = 24, 376
    z = (X0 + X1) / 2
    lim = max(abs(v) for _, _, v in rows)
    x = lambda v: z + v / lim * (X1 - X0) / 2
    o = []
    for i, (label, up, v) in enumerate(rows):
        y = 8 + i * 64
        o.append(f'<text class="note" x="{X0}" y="{y + 14}">{escape(label)}</text>')
        o.append(f'<text class="ax" x="{X0}" y="{y + 30}">{up} of {s["days"]} days up</text>')
        o.append(f'<text class="note" x="{X1}" y="{y + 30}" text-anchor="end">{k(v)} a day</text>')
        xa, xb = sorted((z, x(v)))
        cls = 'dpos' if v >= 0 else 'sneg'
        o.append(f'<rect class="{cls}" x="{xa:.1f}" y="{y + 38}" width="{max(xb - xa, .8):.1f}" height="18"/>')
        o.append(f'<line class="zero" x1="{z:.1f}" x2="{z:.1f}" y1="{y + 34}" y2="{y + 60}"/>')
    o.append(f'<text class="ax" x="{z:.1f}" y="208" text-anchor="middle">$0</text>')
    aria = ('Bar chart: mean daily gain over {} days, after tips and gas, at DefiLlama five-minute prices with the day trend removed. '.format(s['days'])
            + '; '.join(f'{label}: {k(v)} a day, {up} of {s["days"]} days up' for label, up, v in rows))
    return (f'<svg class="chart" viewBox="0 0 400 216" role="img" aria-label="{escape(aria)}"><defs><pattern id="hatch-s" width="6" height="6" patternUnits="userSpaceOnUse" '
            f'patternTransform="rotate(45)"><line class="hl" x1="0" y1="0" x2="0" y2="6"/></pattern></defs>' + ''.join(o) + '</svg>')


def curve():
    c = D['studied_day']['curves']
    X0, X1 = 90, 380
    lo, hi = min(p['lo'] for p in c), max(p['hi'] for p in c)
    ticks = nice_ticks(lo, hi, 200_000)
    top, bot = max(ticks[-1], hi), min(ticks[0], lo)
    x = lambda v: X0 + (v - bot) / (top - bot) * (X1 - X0)
    o = []
    for t in ticks:
        o.append(f'<line class="{"zero" if t == 0 else "grid"}" x1="{x(t):.1f}" x2="{x(t):.1f}" y1="8" y2="208"/>')
        o.append(f'<text class="ax" x="{x(t):.1f}" y="232" text-anchor="middle">{"$0" if t == 0 else k(t)}</text>')
    for i, p in enumerate(c):
        yy = 28 + 40 * i
        o.append(f'<text class="ax" x="66" y="{yy + 5}" text-anchor="end">{p["min"]} min</text>')
        o.append(f'<line class="wh" x1="{x(p["lo"]):.1f}" x2="{x(p["hi"]):.1f}" y1="{yy}" y2="{yy}"/><line class="wh" x1="{x(p["lo"]):.1f}" x2="{x(p["lo"]):.1f}" y1="{yy - 6}" y2="{yy + 6}"/>'
                 f'<line class="wh" x1="{x(p["hi"]):.1f}" x2="{x(p["hi"]):.1f}" y1="{yy - 6}" y2="{yy + 6}"/>')
        o.append(f'<rect class="own" x="{x(p["own"]) - 6:.1f}" y="{yy - 6}" width="12" height="12"/><circle class="dot" cx="{x(p["all"]):.1f}" cy="{yy}" r="4.5"/>')
    aria = ('Dot-and-whisker chart: net US dollars of all trades after tips and gas, with the 95% range, and of its own swaps alone, by minutes after the trade. '
            + '; '.join(f'{p["min"]} min: {k(p["all"])} ({k(p["lo"])} to {k(p["hi"])}), own swaps {k(p["own"])}' for p in c))
    return f'<svg class="chart" viewBox="0 0 400 242" role="img" aria-label="{escape(aria)}">' + ''.join(o) + '</svg>'


def curve_table():
    hs = ('Minutes after', 'After tips and gas', '95% range', 'Its own swaps, after tips and gas', 'With the trend')
    th = ''.join(f'<th{" class=txt" if i in (0, 2) else ""}>{h}</th>' for i, h in enumerate(hs))
    body = ''.join('<tr>' + ''.join(f'<td{" class=txt" if j in (0, 2) else ""} data-label="{hs[j]}">{c}</td>' for j, c in enumerate(
        (p["min"], k(p["all"]), f'{k(p["lo"])} to {k(p["hi"])}', k(p["own"]), k(p["with_trend"])))) + '</tr>'
                   for p in D['studied_day']['curves'])
    return f'<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>'


BLOCKS = {'chart:daily': daily, 'table:daily': daily_table, 'chart:split': split, 'chart:curve': curve, 'table:curve': curve_table}

def need(expr):
    """Evaluate a substituted need expression: literals, boolean and comparison operators only."""
    def ev(n):
        if isinstance(n, ast.BoolOp):
            if isinstance(n.op, ast.And):
                return all(ev(v) for v in n.values)
            return any(ev(v) for v in n.values)
        if isinstance(n, ast.UnaryOp):
            v = ev(n.operand)
            if isinstance(n.op, ast.Not): return not v
            if isinstance(n.op, ast.USub): return -v
            if isinstance(n.op, ast.UAdd): return +v
        elif isinstance(n, ast.Compare):
            left = ev(n.left)
            for op, node in zip(n.ops, n.comparators):
                right = ev(node)
                if isinstance(op, ast.Eq): ok = left == right
                elif isinstance(op, ast.NotEq): ok = left != right
                elif isinstance(op, ast.Lt): ok = left < right
                elif isinstance(op, ast.LtE): ok = left <= right
                elif isinstance(op, ast.Gt): ok = left > right
                elif isinstance(op, ast.GtE): ok = left >= right
                elif isinstance(op, ast.In): ok = left in right
                elif isinstance(op, ast.NotIn): ok = left not in right
                elif isinstance(op, ast.Is): ok = left is right
                elif isinstance(op, ast.IsNot): ok = left is not right
                else: raise ValueError(f'unsupported comparison {ast.unparse(n)}')
                if not ok: return False
                left = right
            return True
        elif isinstance(n, ast.BinOp):
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Add): return a + b
            if isinstance(n.op, ast.Sub): return a - b
            if isinstance(n.op, ast.Mult): return a * b
            if isinstance(n.op, ast.Div): return a / b
            if isinstance(n.op, ast.FloorDiv): return a // b
            if isinstance(n.op, ast.Mod): return a % b
            if isinstance(n.op, ast.Pow): return a ** b
        elif isinstance(n, ast.Constant):
            return n.value
        elif isinstance(n, (ast.List, ast.Tuple, ast.Set)):
            values = [ev(v) for v in n.elts]
            return values if isinstance(n, ast.List) else tuple(values) if isinstance(n, ast.Tuple) else set(values)
        elif isinstance(n, ast.Dict):
            return {ev(k): ev(v) for k, v in zip(n.keys, n.values)}
        raise ValueError(f'unsupported in a need expression: {ast.unparse(n)}')
    return ev(ast.parse(expr, mode='eval').body)


KEYWORDS = {'and', 'or', 'not', 'in', 'is', 'True', 'False', 'None'}

def substitute(expr):
    """Fill in data paths, leaving keywords and quoted text as written."""
    out, path = [], []
    def flush():
        if path:
            out.append(repr(get(''.join(path))))
            path.clear()
    for tok in tokenize.generate_tokens(io.StringIO(expr).readline):
        if tok.type == tokenize.NAME and tok.string not in KEYWORDS:
            path.append(tok.string)
        elif path and tok.type == tokenize.OP and tok.string == '.':
            path.append('.')
        elif path and tok.type == tokenize.NUMBER and (tok.string.startswith('.') or path[-1] == '.'):
            path.append(tok.string)  # .0 is one NUMBER token, so a list index stays in the path
        else:
            flush()
            out.append(tok.string)
    flush()
    return ' '.join(out)


try:
    src = check_input(HERE / 'page.src.html').read_text()
except (OSError, ValueError) as error:
    sys.exit(f'build: {error}')
# <!--need: expr--> pins a claim in the words to the data: when new data break it, the build fails and the sentence must change
for expr in re.findall(r'<!--need: (.+?)-->', src):
    try:
        ok = need(substitute(expr))
    except (SyntaxError, ValueError, tokenize.TokenError) as error:
        sys.exit(f'build: bad need expression {expr!r}: {error}')
    if not ok:
        sys.exit(f'build: the words no longer hold: {expr}')
src_out = re.sub(r'<!--need: .+?-->\n?', '', src)
out = re.sub(r'\{\{(chart:\w+|table:\w+)\}\}', lambda m: BLOCKS[m.group(1)](), src_out)
out = re.sub(r'\{\{([\w.]+(?:\|\w+)?)\}\}', sub, out)
if '{{' in out:
    sys.exit('build: unresolved token near ' + out[out.index('{{'):][:80])
write_text(HERE / 'index.html', out)

# coverage: numbers typed in the source outside tags, scripts, styles and tokens
txt = re.sub(r'<(script|style|svg)\b.*?</\1>', '', src, flags=re.S)
txt = re.sub(r'<[^>]+>|\{\{.*?\}\}', ' ', txt)
bare = re.findall(r'[+−$]?\d[\d,.]*', txt)
print(f'build: index.html written ({len(out):,} bytes). Numbers typed in the source text: {len(bare)}')
if '--strict' in sys.argv and bare:
    sys.exit(1)
