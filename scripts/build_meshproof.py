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


def routers():
    return [p for p in data['projects'] if p['kind'] == 'router']


def base():
    return basket(next(p for p in routers() if p['name'] == 'OpenRouter'))


def ratio(p):
    return basket(p) / base()


def priced():
    return [p for p in routers() if p.get('price')]


def project_rows():
    seen = set()
    for p in data['projects']:
        if p['name'] in seen or not p['sources'] or p['checked'] > data['checked']:
            raise ValueError(f"Check name, sources and date for {p['name']}")
        seen.add(p['name'])
    for p in sorted(routers(), key=lambda p: p['name'].lower()):
        pr = p.get('price')
        kind = 'Crypto' if p['crypto'] else 'Non-crypto'
        if pr:
            pin, pout = money(pr['in']), money(pr['out'])
            rat = f"{ratio(p):.2f}×"
            stamp = f"{day(pr['date'])} {pr['time']} UTC"
            keys = (pr['in'], pr['out'], ratio(p))
            srcs_price = f' <a href="{esc(pr["src"])}">price: {esc(host(pr["src"]))}</a>'
        else:
            pin = pout = rat = stamp = 'not listed'
            keys = ('', '', '')
            srcs_price = ''
        srcs = ' '.join(link(u, f'{host(u)} [{i}]') for i, u in enumerate(p['sources'], 1)) + srcs_price
        cells = [
            (f'<th scope="row">{esc(p["name"])}</th>', p['name'].lower()),
            (esc(p['group']), p['group'].lower()),
            (kind, kind),
            (esc(p['token'] or 'None'), (p['token'] or '').lower()),
            (pin, keys[0]), (pout, keys[1]), (rat, keys[2]),
            (esc(stamp), pr['date'] + pr['time'] if pr else ''),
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


COLS = ['Project', 'Type', 'Crypto', 'Token · chain', 'Input $/1M', 'Output $/1M', 'In+out vs OpenRouter',
        'Price read', 'Fee model', 'Benefits', 'Sources']
NUMERIC = {4, 5, 6}


def block_table():
    rs = routers()
    n = len(rs)
    c = sum(p['crypto'] for p in rs)
    heads = ''.join(f'<th scope="col"{" data-num" if i in NUMERIC else ""}{' aria-sort="ascending"' if i == 0 else ""}>{h}</th>' for i, h in enumerate(COLS))
    m = data['matched']
    yield f"""<section id="compare-table" class="wide">
<h2>Inference routers</h2>
<p>USD per million tokens for {esc(m['label'])}. OpenRouter is 1.00×; below 1 is cheaper. Crypto means the project has its own token or buyers pay per call on-chain or by Lightning.</p>
<div class="chips" role="group" aria-label="Filter by type" hidden>
<button type="button" class="chip" data-kind="all" aria-pressed="true">All <span>{n}</span></button>
<button type="button" class="chip" data-kind="1" aria-pressed="false">Crypto <span>{c}</span></button>
<button type="button" class="chip" data-kind="0" aria-pressed="false">Non-crypto <span>{n - c}</span></button>
</div>
<div class="scroll wide-scroll" tabindex="0" role="region" aria-label="Router table, scrolls sideways"><table id="cmp"><caption class="sr">Routers by type, token, price and fee</caption>
<thead><tr>{heads}</tr></thead>
<tbody>
{''.join(project_rows())}</tbody></table></div>
</section>"""


def block_chart():
    ps = sorted(priced(), key=ratio)
    top = max(ratio(p) for p in ps)
    bars = ''.join(f'<tr><th scope="row">{esc(p["name"])}</th><td><span class="bar" style="width:{100 * ratio(p) / top:.1f}%"></span> {ratio(p):.2f}×</td></tr>\n' for p in ps)
    stamp = max(p['price']['date'] for p in ps)
    yield f"""<section id="prices">
<h2>What inference costs today</h2>
<p>In-plus-out price for {esc(data['matched']['label'])}, as a multiple of OpenRouter's. Rates as listed by each router, read {day(stamp)}.</p>
<div class="scroll"><table class="bars"><caption class="sr">In-plus-out price as a multiple of OpenRouter</caption><thead><tr><th scope="col">Router</th><th scope="col">Multiple of OpenRouter</th></tr></thead>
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
<p>A batch of {m['batchSize']} vouchers uses {lo:.0f}% to {hi:.0f}% of the gas of {m['batchSize']} single claims. Local Anvil chain, {day(m['date'])}. Sequential and random are voucher nonce layouts.</p>
<div class="scroll"><table class="bars"><caption class="sr">Batch gas as a share of single-claim gas</caption><thead><tr><th scope="col">Method</th><th scope="col">Batch gas, % of singles</th></tr></thead>
<tbody>
{bars}</tbody></table></div>
</section>"""


BLOCKS = {'table': block_table, 'chart': block_chart, 'gas': block_gas}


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


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--check', action='store_true')
args = parser.parse_args()
repo = ROOT.parents[1]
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
