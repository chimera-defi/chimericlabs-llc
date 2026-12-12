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
    if not url.startswith(('https://', '../', '#', 'data.json', '/dispatchbench/')):
        raise ValueError(url)
    return f'<a href="{esc(url)}">{esc(label)}</a>'


def table(title, cols, rows):
    heads = ''.join(f'<th scope="col">{c}</th>' for c in cols)
    body = ''.join('<tr>' + ''.join(f'<td>{esc(v)}</td>' for v in row) + '</tr>\n' for row in rows)
    return f'<div class="scroll"><table aria-label="{title}"><thead><tr>{heads}</tr></thead><tbody>{body}</tbody></table></div>'


def host(url):
    return urlparse(url).hostname.removeprefix('www.')


def basket(p):
    return p['price']['in'] + p['price']['out'] if p.get('price') else None


def money(x):
    return f'{x:,.2f}' if x >= 0.1 else f'{x:.3f}'


def project_rows():
    projects = sorted(data['projects'], key=lambda p: p['name'].lower())
    base = basket(next(p for p in projects if p['name'] == 'OpenRouter'))
    seen = set()
    for p in projects:
        if p['name'] in seen or not p['sources'] or p['checked'] > data['checked']:
            raise ValueError(f"Check name, sources and date for {p['name']}")
        seen.add(p['name'])
        pr = p.get('price')
        kind = 'Crypto' if p['crypto'] else 'Non-crypto'
        if pr:
            pin, pout = money(pr['in']), money(pr['out'])
            ratio = f"{basket(p) / base:.2f}×"
            stamp = f"{day(pr['date'])} {pr['time']} UTC"
            sort_in, sort_out, sort_ratio = pr['in'], pr['out'], basket(p) / base
            src = f'<a href="{esc(pr["src"])}">{esc(host(pr["src"]))}</a>'
        else:
            pin = pout = ratio = stamp = 'not listed'
            sort_in = sort_out = sort_ratio = ''
            src = ''
        srcs = ' '.join(link(u, f'{host(u)} [{i}]') for i, u in enumerate(p['sources'], 1))
        if src:
            srcs += ' ' + src.replace('>', '>price: ', 1)
        cells = [
            (f'<th scope="row">{esc(p["name"])}</th>', p['name'].lower()),
            (esc(p['group']), p['group'].lower()),
            (kind, kind),
            (esc(p['token'] or 'None'), (p['token'] or '').lower()),
            (pin, sort_in), (pout, sort_out), (ratio, sort_ratio),
            (esc(stamp), pr['date'] + pr['time'] if pr else ''),
            (esc(p['fee']), p['fee'].lower()),
            (esc(p['benefit']), p['benefit'].lower()),
            (esc(p['complaint']), p['complaint'].lower()),
            (esc(p['mesh']), p['mesh'].lower()),
            (srcs, ''),
            (f'<time datetime="{p["checked"]}">{day(p["checked"])}</time>', p['checked']),
        ]
        out = ''
        for html, key in cells:
            if html.startswith('<th'):
                out += html.replace('<th ', f'<th data-v="{esc(str(key))}" ', 1)
            else:
                out += f'<td data-v="{esc(str(key))}">{html}</td>'
        yield f'<tr data-crypto="{int(p["crypto"])}">{out}</tr>\n'


COLS = ['Project', 'Type', 'Crypto', 'Token · chain', 'Input $/1M', 'Output $/1M', 'In+out vs OpenRouter',
        'Price read', 'Fee model', 'Benefits', 'Complaints', 'MeshProof advantage or gap', 'Sources', 'Last checked']
NUMERIC = {4, 5, 6}


def block_table():
    n = len(data['projects'])
    c = sum(p['crypto'] for p in data['projects'])
    heads = ''.join(f'<th scope="col"{" data-num" if i in NUMERIC else ""}>{h}</th>' for i, h in enumerate(COLS))
    m = data['matched']
    orb = basket(next(p for p in data['projects'] if p['name'] == 'OpenRouter'))
    yield f"""<section id="compare-table" class="wide">
<h2>Every competitor in one table</h2>
<p>{n} projects: {c} crypto-native, {n - c} not. Prices are for one matched model, {esc(m['label'])}, in USD per million tokens, read on the date shown. The last price column divides input plus output by OpenRouter's ({money(orb)}). Rows marked "not listed" had no public rate for that model. Click a column to sort. Complaints are our assessment.</p>
<form class="ctl" hidden aria-label="Filter the table"><fieldset><legend>Show</legend>
<label><input type="radio" name="kind" value="all" checked> All</label>
<label><input type="radio" name="kind" value="1"> Crypto</label>
<label><input type="radio" name="kind" value="0"> Non-crypto</label></fieldset>
<p role="status" aria-live="polite" class="count"></p></form>
<div class="scroll wide-scroll" tabindex="0" role="region" aria-label="Competitor comparison, scrolls sideways"><table id="cmp"><caption class="sr">Competitors by type, token, price and trade-offs</caption>
<thead><tr>{heads}</tr></thead>
<tbody>
{''.join(project_rows())}</tbody></table></div>
<p class="small">{link('data.json', 'Download the data')}. Price sources: {link(m['source'], 'LLMSCAPE gateway directory')}, the {link(data['market'], 'Surplus market')} and the Venice model API.</p>
</section>"""


def block_notes():
    yield '<h2>How the longest-tracked projects route and price</h2>'
    yield '<p>Open a row for routing and sources. Each date marks our last review of the evidence.</p>'
    for p in sorted(data['projects'], key=lambda p: p['name'].lower()):
        if 'routing' not in p:
            continue
        fields = [('Routing', p['routing']), ('Price and fees', p['fee']), ('Benefit', p['benefit']),
                  ('Risk', p['complaint']), ('MeshProof', p['mesh'])]
        body = ''.join(f'<dt>{k}</dt><dd>{esc(v)}</dd>' for k, v in fields)
        ev = f' {link("#" + p["evidence"], "Measurements")}' if 'evidence' in p else ''
        yield (f'<details><summary>{esc(p["name"])} <time datetime="{p["checked"]}">{day(p["checked"])}</time></summary>'
               f'<dl>{body}</dl></details>' if not ev else
               f'<details><summary>{esc(p["name"])} <time datetime="{p["checked"]}">{day(p["checked"])}</time></summary>'
               f'<dl>{body}</dl><p>{ev}</p></details>')


def block_measure():
    d, m, a, t = data, data['mesh'], data['settlements'], data['traffic']
    quotes = d['prices']
    opus = next(r for r in quotes if r['model'] == 'anthropic/claude-opus-5.5')
    listed, best = sum(opus['listUSD']), sum(opus['offerUSD'])
    stamp = f"{day(d['checked'])} · {d['catalogUTC']} UTC"
    lower = all(x < y for r in quotes for x, y in zip(r['offerUSD'], r['listUSD'], strict=True))
    verdict = (f"The claim that every alternative costs more and performs worse fails on price. Surplus quoted less than OpenRouter for both input and output on the {len(quotes)} models we rechecked. Elsewhere, the cheaper route depends on the token mix."
               if lower else 'Compare input and output separately for each model.')
    yield f"""<section id="verdict"><h2>Price verdict</h2>
<p>{verdict} Answer quality across routers remains untested.</p>
<p>Claude Opus 5.5, 1M input plus 1M output, USD before fees: OpenRouter list <strong>${listed:.2f}</strong>, Surplus best offer <strong>${best:.2f}</strong> ({stamp}). The {link('../inference-prices/', 'earlier offer')} was ${sum(d['earlierOpusUSD']):.2f} at {d['earlierUTC']} UTC.</p>
<p>The {link(m['source'], 'local prototype')} lets buyers pick a seller by price or speed, cap each job and check the output hash against a payment receipt. Redemption costs {m['feePct']}%. A registered model hash alone cannot tell you which model wrote the answer.</p>
<p>OpenRouter has a live catalog. AntSeed records live USDC settlements. Venice offers encrypted inference on selected models. MeshProof runs one small local model alongside simulated listings, so it has no market price or live quality ranking.</p>
</section>"""
    pairs = [(r['model'].split('/')[1], ' / '.join(f'{x:g}' for x in r['listUSD']),
              ' / '.join(f'{x:.3f}' for x in r['offerUSD'])) for r in quotes + d['crossovers']]
    yield f"""<section id="quotes"><h2>Matched prices</h2>
<p>{stamp}. USD per million uncached input / output tokens, before fees. We matched model IDs after removing the vendor prefix in the {link(d['catalog'], 'OpenRouter catalog')} and the {link(d['market'], 'Surplus market')}. These are quotes before fulfillment.</p>
<p>The final rows show exceptions from the wider catalog. OpenRouter quoted less for Kimi and GLM input and for Qwen output.</p>
<p>For Opus, the best offer was {100*(1-best/listed):.1f}% below list. Surplus reported a median discount of {opus['medianDiscountPct']}%.</p>
{table('Input and output quotes', ['Model', 'OpenRouter', 'Surplus'], pairs)}</section>"""
    yield f"""<section id="settlements"><h2>Who got paid?</h2>
<p>{link(a['source'], 'AntSeed settlement logs')} for the 24 hours to {day(a['date'])} showed US${a['volumeUSD']:,} across {a['settlements']:,} settlements. Of {a['sellers']} sellers, the top three received {a['topThreePct']}%. Buyers who sent at least {a['thresholdPct']}% of their spending to one seller accounted for {a['loyalPct']}% of volume. We estimate Super Seeder buyers paid {esc(a['estimatedRange'])} of Venice list prices by model, based on inferred log fields.</p>
<h3>Whose traffic?</h3><p>On {day(t['date'])}, {link(t['source'], 'Surplus estimated')} it handled about one in {t['oneIn']} tokens worldwide ({100/t['oneIn']:.2f}%). Its share relative to OpenRouter remains unknown. That calculation requires both volumes over the same period.</p></section>"""
    quota = []
    for r in d['quota']:
        before, after = r['weeklyPct']
        cost = d['monthlyCAD'] * 12 / 52 * (before - after) / 100
        quota.append((r['model'].split('-')[0].title(), day(r['date']), f"{before}→{after}%", f"{r['tokens']:,}", f"{cost*1e6/r['tokens']:.2f}"))
    attempts = [(r['model'], day(r['date']), f"{r['passed']}/{r['tried']}", f"{r['totalUSD']/r['tried']:.4f}",
                 f"{r['medianSeconds']:.1f} s") for r in d['attempts']]
    gas = [(k.title(), f'{x:,}', f'{y:,}', f'{100*x/y:.2f}%') for k, (x, y) in m['gas'].items()]
    yield f"""<section id="subscription"><h2>Subscription value</h2>
<p>We converted CA${d['monthlyCAD']} per month for Google AI Pro to a weekly price, multiplied by the share of weekly quota used and divided by input plus output tokens in millions. Both Gemini 4 runs used medium effort on a shared account. Quota readings are approximate. {link('/dispatchbench/ergo.html#price-sources','Quota notes')}</p>
{table('Estimated subscription costs', ['Gemini', 'Run', 'Quota', 'Tokens', 'CA$/1M'], quota)}</section>
<section id="speed"><h2>Speed and correctness</h2>
<p>{link(d['bench'], 'DispatchBench')} first attempts on the same Python problems. The rows compare pass rates, mean API cost equivalents in USD and median elapsed time. SubQ matched the other models on passes but took longer. Router quality would require sending the same prompts through each route.</p>
{table('First attempts', ['Model', 'Run', 'Pass', '$/try', 'Median'], attempts)}</section>
<section id="gas"><h2>MeshProof settlement test</h2>
<p>{esc(m['receiptSource'])} · {day(m['date'])}. We compared batches of {m['batchSize']} against single settlements. Sequential and random describe voucher nonce layouts. The last column divides batch gas by the gas for all single transactions.</p>
{table('Recorded gas units', ['Method', 'Batch', 'Singles', 'Share'], gas)}</section>"""


def block_coverage():
    names = sorted((p['name'] for p in data['projects']), key=str.lower)
    tracked = ', '.join(esc(n) for n in names)
    notyet = ''.join(f'<li><strong>{esc(k)}</strong> — {esc(v)}</li>' for k, v in data['notYet'].items())
    todo = ''.join(f'<li><strong>{esc(k)}</strong> — {esc(v)}</li>' for k, v in data['todo'].items())
    yield f"""<section id="coverage"><h2>Coverage</h2>
<p><strong>Tracked ({len(names)}).</strong> {tracked}.</p>
<p><strong>Not yet researched.</strong></p><ul>{notyet}</ul>
<p><strong>Open checks on tracked projects.</strong></p><ul>{todo}</ul></section>"""


BLOCKS = {'table': block_table, 'notes': block_notes, 'measure': block_measure, 'coverage': block_coverage}


def build(text):
    for name, fn in BLOCKS.items():
        pat = re.compile(rf'(<!-- generated:{name} -->\n).*?(<!-- /generated:{name} -->)', re.S)
        if not pat.search(text):
            raise SystemExit(f'missing marker {name}')
        text = pat.sub(lambda mo: mo.group(1) + '\n'.join(fn()) + '\n' + mo.group(2), text)
    return text


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--check', action='store_true')
args = parser.parse_args()
before = page.read_text()
after = build(before)
if args.check:
    if before != after:
        raise SystemExit('Run python3 scripts/build_meshproof.py')
else:
    page.write_text(after)
