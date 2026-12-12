"""Rebuild the generated blocks of research/meshproof/index.html from data.json.
Run with --check to detect drift."""
import argparse
from collections import Counter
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


def of_kind(kind):
    return [p for p in data['projects'] if p['kind'] == kind]


def project_rows():
    projects = sorted(of_kind('router'), key=lambda p: p['name'].lower())
    base = basket(next(p for p in projects if p['name'] == 'OpenRouter'))
    seen = set()
    for p in data['projects']:
        if p['name'] in seen or not p['sources'] or p['checked'] > data['checked']:
            raise ValueError(f"Check name, sources and date for {p['name']}")
        seen.add(p['name'])
        if p['kind'] != 'router':
            continue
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
        if p.get('unverified'):
            srcs += ' <strong>Unverified: no primary page read.</strong>'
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
    rs = of_kind('router')
    n = len(rs)
    c = sum(p['crypto'] for p in rs)
    heads = ''.join(f'<th scope="col"{" data-num" if i in NUMERIC else ""}>{h}</th>' for i, h in enumerate(COLS))
    m = data['matched']
    orb = basket(next(p for p in data['projects'] if p['name'] == 'OpenRouter'))
    yield f"""<section id="compare-table" class="wide">
<h2>Every router in one table</h2>
<p>{n} routers: {c} crypto-native, {n - c} not. A router puts many models or sellers behind one API. Each row shows its fee and how MeshProof compares. Pure inference providers are in a <a href="#side-by-side">separate table</a>. Prices are for one matched model, {esc(m['label'])}, in USD per million tokens, read on the date shown. "In+out vs OpenRouter" divides input plus output by OpenRouter's ({money(orb)}); below 1 is cheaper. "Not listed" means no public rate for that model.</p>
<p>Click a column heading to sort. Use Show to filter by crypto. A project counts as crypto when it has its own token or buyers pay per call on-chain or by Lightning. A router that only accepts crypto top-ups beside cards counts as non-crypto. Complaints and the MeshProof column are our reading of public pages.</p>
<form class="ctl" hidden aria-label="Filter the table"><fieldset><legend>Show</legend>
<label><input type="radio" name="kind" value="all" checked> All</label>
<label><input type="radio" name="kind" value="1"> Crypto</label>
<label><input type="radio" name="kind" value="0"> Non-crypto</label></fieldset>
<p role="status" aria-live="polite" class="count"></p></form>
<div class="scroll wide-scroll" tabindex="0" role="region" aria-label="Router comparison, scrolls sideways"><table id="cmp"><caption class="sr">Routers by type, token, price and trade-offs</caption>
<thead><tr>{heads}</tr></thead>
<tbody>
{''.join(project_rows())}</tbody></table></div>\n<p class="small">{link('data.json', 'Download the data')}. Price sources: {link(m['source'], 'LLMSCAPE gateway directory')}, the {link(data['market'], 'Surplus market')} and the Venice model API.</p>
</section>"""


def block_measure():
    d, m, a, t = data, data['mesh'], data['settlements'], data['traffic']
    quotes = d['prices']
    opus = next(r for r in quotes if r['model'] == 'anthropic/claude-opus-5.5')
    listed, best = sum(opus['listUSD']), sum(opus['offerUSD'])
    stamp = f"{day(d['checked'])} · {d['catalogUTC']} UTC"
    lower = all(x < y for r in quotes for x, y in zip(r['offerUSD'], r['listUSD'], strict=True))
    verdict = (f"Surplus quoted less than OpenRouter for input and output on all {len(quotes)} models we rechecked. On other routes the cheaper side depends on the mix of input and output tokens."
               if lower else 'Compare input and output separately for each model.')
    yield f"""<section id="verdict"><h2>Price verdict</h2>
<p>{verdict} We did not test answer quality.</p>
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
    gas = [(k.title(), f'{x:,}', f'{y:,}', f'{100*x/y:.2f}%') for k, (x, y) in m['gas'].items()]
    yield f"""<section id="gas"><h2>MeshProof settlement test</h2>
<p>{esc(m['receiptSource'])} · {day(m['date'])}. We compared batches of {m['batchSize']} against single settlements. Sequential and random describe voucher nonce layouts. The last column divides batch gas by the gas for all single transactions.</p>
{table('Recorded gas units', ['Method', 'Batch', 'Singles', 'Share'], gas)}</section>"""


def block_coverage():
    notyet = ''.join(f'<li><strong>{esc(k)}</strong> — {esc(v)}</li>' for k, v in data['notYet'].items())
    todo = ''.join(f'<li><strong>{esc(k)}</strong> — {esc(v)}</li>' for k, v in data['todo'].items())
    yield f"""<section id="coverage"><h2>Coverage</h2>
<p>We track {len(of_kind('router'))} routers and {len(of_kind('provider'))} providers in the table and <a href="data.json">data file</a>.</p>
<p><strong>Not yet researched.</strong></p><ul>{notyet}</ul>
<p><strong>Open checks on tracked projects.</strong></p><ul>{todo}</ul></section>"""


def priced(kind='router'):
    return [p for p in of_kind(kind) if p.get('price')]


def ratio(p):
    return basket(p) / basket(next(q for q in data['projects'] if q['name'] == 'OpenRouter'))


def names(ps):
    ps = [esc(p['name']) for p in ps]
    return ps[0] if len(ps) == 1 else ', '.join(ps[:-1]) + ' and ' + ps[-1]


def block_lead():
    rows = sorted(priced(), key=ratio)
    below = [p for p in rows if ratio(p) < 1]
    rates = Counter((p['price']['in'], p['price']['out']) for p in rows)
    (rin, rout), k = rates.most_common(1)[0]
    m = data['matched']['label']
    yield f"""<ul class="lead-list">
<li><strong>Price.</strong> {len(rows)} of {len(of_kind('router'))} routers list a rate for {esc(m)}. {k} of them quote the same USD {rin:.2f} in and {rout:.2f} out. {names(below)} quote less than OpenRouter, from {ratio(rows[0]):.2f}× to {ratio(below[-1]):.2f}× its in-plus-out price.</li>
<li><strong>Who competes.</strong> Hosted routers fix a price list. Crypto routers add wallet payment and, on some, proof of hardware. <a href="#groups">Takeaways by group</a>. Providers have <a href="#side-by-side">their own table</a>.</li>
<li><strong>MeshProof.</strong> It caps each job's price and ties an output hash to the payment. It has no live sellers, hosted catalog or provider-signed receipts. <a href="#compare">Where it leads and trails</a>.</li>
</ul>"""


def block_groups():
    ps = of_kind('router')
    rows = ''
    texts = ''
    for c in data['classes']:
        members = [p for p in ps if p['class'] == c['name']]
        pr = [p for p in members if p.get('price')]
        below = [p for p in pr if ratio(p) < 1]
        verb = 'quotes' if len(below) == 1 else 'quote'
        cheaper = f"{names(below)} {verb}" if below else 'no priced row quotes'
        rows += f"<tr><th scope=\"row\">{esc(c['name'])}</th><td>{len(members)}</td><td>{sum(p['crypto'] for p in members)}</td><td>{len(pr)}</td></tr>\n"
        texts += f"<h3>{esc(c['name'])}</h3>\n<p>{esc(c['text']).replace('{cheaper}', cheaper)}</p>\n"
    top = max(ratio(p) for p in priced())
    bars = ''.join(f'<tr><th scope="row">{esc(p["name"])}</th><td><span class="bar" style="width:{100 * ratio(p) / top:.1f}%"></span> {ratio(p):.2f}×</td></tr>\n'
                   for p in sorted(priced(), key=ratio))
    yield f"""<section id="groups">
<h2>What each router group shows</h2>
<p>We sort the routers into two groups. Counts come from the same data.</p>
<div class="scroll"><table class="groups"><caption class="sr">Routers per group</caption><thead><tr><th scope="col">Group</th><th scope="col">Routers</th><th scope="col">Crypto</th><th scope="col">With matched price</th></tr></thead>
<tbody>
{rows}</tbody></table></div>
{texts}<h3>Price against OpenRouter</h3>
<p>In-plus-out price for {esc(data['matched']['label'])}, as a multiple of OpenRouter's. {esc(min(priced(), key=ratio)['name'])} is lowest. {esc(max(priced(), key=ratio)['name'])} is highest.</p>
<div class="scroll"><table class="bars"><caption class="sr">In-plus-out price as a multiple of OpenRouter</caption><thead><tr><th scope="col">Router</th><th scope="col">Multiple of OpenRouter</th></tr></thead>
<tbody>
{bars}</tbody></table></div>
</section>"""


def usd(p, side):
    return money(p['price'][side]) if p.get('price') else 'not listed'


def block_side():
    pv, rt = sorted(of_kind('provider'), key=lambda p: p['name'].lower()), sorted(priced(), key=ratio)
    pp = priced('provider')
    low = [p for p in pp if ratio(p) < 1]
    cheaper_pv = f"{names(low)} {'quotes' if len(low) == 1 else 'quote'} less than OpenRouter." if low else 'None quotes less than OpenRouter.'
    pcols = ['Provider', 'Type', 'Crypto', 'Input $/1M', 'Output $/1M', 'What it offers']
    prow = [(p['name'], p['group'], 'Yes' if p['crypto'] else 'No', usd(p, 'in'), usd(p, 'out'), p['benefit']) for p in pv]
    rcols = ['Router', 'Crypto', 'Input $/1M', 'Output $/1M', 'In+out vs OpenRouter', 'Fee model']
    rrow = [(p['name'], 'Yes' if p['crypto'] else 'No', usd(p, 'in'), usd(p, 'out'), f'{ratio(p):.2f}×', p['fee']) for p in rt]
    yield f"""<section id="side-by-side">
<h2>Providers and routers, side by side</h2>
<p>A provider runs or resells its own capacity and bills for it. A router sends one API call to many models or sellers. Prices are for {esc(data['matched']['label'])}, USD per million tokens, read on the dates in the data file.</p>
<h3>Providers ({len(pv)}, {sum(p['crypto'] for p in pv)} crypto, {len(pp)} with a matched price)</h3>
<p>Most providers publish no rate for this model. {names(pp)} do. {cheaper_pv}</p>
{table('Providers', pcols, prow)}
<h3>Routers with a matched price ({len(rt)} of {len(of_kind('router'))})</h3>
<p>Routers add a fee or a discount to provider rates. {len([p for p in rt if ratio(p) < 1])} of {len(rt)} quote less than OpenRouter. The full router table has fees, complaints and sources.</p>
{table('Routers with a matched price', rcols, rrow)}
</section>"""


BLOCKS = {'lead': block_lead, 'table': block_table, 'groups': block_groups, 'side': block_side, 'measure': block_measure, 'coverage': block_coverage}


def build(text):
    for name, fn in BLOCKS.items():
        pat = re.compile(rf'(<!-- generated:{name} -->\n).*?(<!-- /generated:{name} -->)', re.S)
        if not pat.search(text):
            raise SystemExit(f'missing marker {name}')
        text = pat.sub(lambda mo: mo.group(1) + '\n'.join(fn()) + '\n' + mo.group(2), text)
    return text


COUNT = re.compile(r'One (?:sortable )?table of \d+ inference')


def synced(text):
    return COUNT.sub(lambda m: m.group(0).replace(re.search(r'\d+', m.group(0)).group(0), str(len(of_kind('router')))), text)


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
