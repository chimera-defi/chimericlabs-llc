"""Rebuild the generated blocks of research/meshproof/index.html from data.json.
Run with --check to detect drift."""
import argparse
import json
import re
from datetime import date
from html import escape as esc
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1] / "research/meshproof"
page = ROOT / "index.html"
data = json.loads((ROOT / "data.json").read_text())


def day(iso):
    return date.fromisoformat(iso).strftime("%-d %b %Y")


def link(url, label):
    if not url.startswith(('https://', '../', '#', 'data.json')):
        raise ValueError(url)
    return f'<a href="{esc(url)}">{esc(label)}</a>'


def host(url):
    return urlparse(url).hostname.removeprefix('www.')


def basket(p):
    return p['price']['in'] + p['price']['out'] if p.get('price') else None


def money(x):
    return f'{x:,.2f}' if x >= 0.1 else f'{x:.3f}'


TABLES = ('router', 'provider')  # the kinds that get a table; any other kind would vanish from the page


def of_kind(k):
    return [p for p in data['projects'] if p['kind'] == k]


def routers():
    return [p for p in data['projects'] if p['kind'] == 'router']


def base():
    return basket(next(p for p in routers() if p['name'] == 'OpenRouter'))


def ratio(p):
    return basket(p) / base()


def priced():
    return [p for p in routers() if p.get('price')]


def project_rows(kind):
    seen = set()
    for p in data['projects']:
        if p['name'] in seen or not p['sources'] or p['checked'] > data['checked']:
            raise ValueError(f"Check name, sources and date for {p['name']}")
        seen.add(p['name'])
    for p in sorted(of_kind(kind), key=lambda p: p['name'].lower()):
        pr = p.get('price')
        crypto = 'Crypto' if p['crypto'] else 'Non-crypto'
        srcs_price = f' <a href="{esc(pr["src"])}">price: {esc(host(pr["src"]))}</a>' if pr else ''
        srcs = ' '.join(link(u, f'{host(u)} [{i}]') for i, u in enumerate(p['sources'], 1)) + srcs_price
        cells = [
            (f'<th scope="row">{esc(p["name"])}</th>', p['name'].lower()),
            (esc(p['group']), p['group'].lower()),
            (crypto, crypto),
            (esc(p['token'] or 'None'), (p['token'] or '').lower()),
        ]
        cells += [
            (f'${money(basket(p))}' if pr else '–', f'{basket(p):.4f}' if pr else ''),
            (esc(p['fee']), p['fee'].lower()),
            (esc(p['benefit']), p['benefit'].lower()),
            (srcs, ''),
        ]
        out = ''
        for html, key in cells:
            if html.startswith('<th'):
                out += html.replace('<th ', f'<th data-v="{esc(str(key))}" ', 1)
            else:
                out += f'<td data-v="{esc(str(key))}">{html}</td>'
        yield f'<tr data-crypto="{int(p["crypto"])}">{out}</tr>\n'


def table_block(kind, sid, title, intro, cols, num):
    heads = ''.join(f'<th scope="col"{" data-num" if i in num else ""}{' aria-sort="ascending"' if i == 0 else ""}>{h}</th>' for i, h in enumerate(cols))
    yield f"""<section id="{sid}" class="wide tbl">
<h2>{title}</h2>
<p>{intro}</p>
<div class="chips" role="group" aria-label="Filter by type" hidden>
<button type="button" class="chip" data-kind="all" aria-pressed="true">All</button>
<button type="button" class="chip" data-kind="1" aria-pressed="false">Crypto</button>
<button type="button" class="chip" data-kind="0" aria-pressed="false">Non-crypto</button>
</div>
<div class="scroll wide-scroll" tabindex="0" role="region" aria-label="{title} table, scrolls sideways"><table class="cmp"><caption class="sr">{title} by type, token and fee</caption>
<thead><tr>{heads}</tr></thead>
<tbody>
{''.join(project_rows(kind))}</tbody></table></div>
</section>"""


def block_table():
    m = data['matched']
    yield from table_block('router', 'compare-table', 'Inference routers',
        f"One API in front of many models. The price column is in plus out per 1M tokens for {esc(m['label'])}, where the project lists one; – means no public price. Crypto means the project has its own token or buyers pay per call on-chain or by Lightning.",
        ['Project', 'Type', 'Crypto', 'Token · chain', 'In+out $/1M', 'Fee model', 'Benefits', 'Sources'], {4})


def block_providers():
    yield from table_block('provider', 'providers', 'Inference providers',
        'Projects that run or resell their own inference capacity.',
        ['Project', 'Type', 'Crypto', 'Token · chain', 'In+out $/1M', 'Fee model', 'Benefits', 'Sources'], {4})


def block_chart():
    ps = sorted(priced(), key=ratio)
    top = max(ratio(p) for p in ps)
    bars = ''.join(f'<tr><th scope="row">{esc(p["name"])}</th><td><span class="bar" style="width:{100 * ratio(p) / top:.1f}%"></span> {ratio(p):.2f}×</td><td>${money(basket(p))}</td></tr>\n' for p in ps)
    stamp = max(p['price']['date'] for p in ps)
    yield f"""<section id="prices">
<h2>What inference costs today</h2>
<p>In-plus-out price for {esc(data['matched']['label'])}, as a multiple of OpenRouter's. Rates as listed by each router, read {day(stamp)}.</p>
<div class="scroll"><table class="bars"><caption class="sr">In-plus-out price as a multiple of OpenRouter</caption><thead><tr><th scope="col">Router</th><th scope="col">Multiple of OpenRouter</th><th scope="col">In+out $/1M</th></tr></thead>
<tbody>
{bars}</tbody></table></div>
</section>"""


def block_gas():
    m = data['mesh']
    gas = list(m['gas'].items())
    bars = ''.join(f'<tr><th scope="row">{esc(k.title())}</th><td><span class="bar" style="width:{100 * x / y:.1f}%"></span> {100 * x / y:.1f}%</td></tr>\n' for k, (x, y) in gas)
    lo, hi = min(100 * x / y for _, (x, y) in gas), max(100 * x / y for _, (x, y) in gas)
    yield f"""<section id="gas">
<h2>Batching cuts settlement gas</h2>
<p>A batch of {m['batchSize']} vouchers uses {lo:.0f}% to {hi:.0f}% of the gas of {m['batchSize']} single claims. Local test chain, {day(m['date'])}. Sequential and random are voucher nonce layouts.</p>
<div class="scroll"><table class="bars"><caption class="sr">Batch gas as a share of single-claim gas</caption><thead><tr><th scope="col">Method</th><th scope="col">Batch gas, % of singles</th></tr></thead>
<tbody>
{bars}</tbody></table></div>
</section>"""


BLOCKS = {'table': block_table, 'providers': block_providers, 'chart': block_chart, 'gas': block_gas}


def build(text):
    for name, fn in BLOCKS.items():
        pat = re.compile(rf'(<!-- generated:{name} -->\n).*?(<!-- /generated:{name} -->)', re.S)
        if not pat.search(text):
            raise SystemExit(f'missing marker {name}')
        text = pat.sub(lambda mo: mo.group(1) + '\n'.join(fn()) + '\n' + mo.group(2), text)
    return text


COUNT = re.compile(r'(?:a )?(?:sortable )?table of \d+ inference routers')


def synced(text):
    return COUNT.sub(lambda m: re.sub(r'\d+', str(len(routers())), m.group(0)), text)


def check_checklist():
    """Names and keys the page ever carried must stay, or be listed as pending/retired."""
    lst = json.loads((ROOT / "checklist.json").read_text())
    pending, retired = lst['pending'], lst['retired']
    # tracked: names listed on the page outside the tables, each with a one-line reason
    tracked = data.get('tracked', [])
    have = {p['name'] for p in data['projects'] if p.get('kind') in TABLES} | {t['name'] for t in tracked}
    reasons = [*(('tracked name', t['name'], t.get('why')) for t in tracked),
               *((f'retired {kind[:-1]}', k, why) for kind in ('names', 'keys') for k, why in retired[kind].items())]
    gone = [f'{what} {k!r} needs a reason' for what, k, why in reasons if not (isinstance(why, str) and why.strip())]
    gone += [f'project {p["name"]!r} has kind {p.get("kind")!r}; no table shows it' for p in data['projects'] if p.get('kind') not in TABLES]
    # anything new must be enrolled, or it could later vanish unnoticed
    gone += [f'add {n!r} to checklist.json names' for n in sorted(have - set(lst['names']))]
    gone += [f'add key {k!r} to checklist.json keys' for k in sorted(set(data) - set(lst['keys']))]
    for name in lst['names']:
        new = lst['renamed'].get(name)
        here = name in have or (new in have if new else False)
        if here and name in pending['names']:
            gone.append(f'{name!r} is back: remove it from checklist.json pending.names')
        elif not here and name not in [*pending['names'], *retired['names']]:
            gone.append(f'project {name!r} dropped from data.json')
    for key in lst['keys']:
        if key in data and key in pending['keys']:
            gone.append(f'key {key!r} is back: remove it from checklist.json pending.keys')
        elif key not in data and key not in [*pending['keys'], *retired['keys']]:
            gone.append(f'data.json key {key!r} dropped')
    return gone


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--check', action='store_true')
args = parser.parse_args()
repo = ROOT.parents[1]
if args.check:
    missing = check_checklist()
    if missing:
        raise SystemExit('MeshProof checklist: ' + '; '.join(missing))
targets = {page: lambda t: synced(build(t)), repo / 'research.html': synced, repo / 'llms.txt': synced}
stale = []
for path, fn in targets.items():
    before = path.read_text()
    after = fn(before)
    if before != after:
        stale.append(path.name)
        if not args.check:
            path.write_text(after)
if args.check and stale:
    raise SystemExit(f'Run python3 scripts/build_meshproof.py ({", ".join(stale)})')
