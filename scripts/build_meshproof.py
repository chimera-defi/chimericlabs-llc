"""Rebuild the generated blocks of research/meshproof/ and research/routers/ from data.json.
Run with --check to detect drift and dropped names, keys or fields (checklist.json)."""
import argparse
import json
import re
from datetime import date
from html import escape as esc
from pathlib import Path
from urllib.parse import urlparse

from share import write_inside
from safe_write import check_input

ROOT = Path(__file__).resolve().parents[1] / "research/meshproof"
repo = ROOT.parents[1]
page = ROOT / "index.html"
routers_page = ROOT.parent / "routers/index.html"
try:
    data = json.loads(check_input(ROOT / "data.json").read_text())
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
except (OSError, ValueError) as error:
    raise SystemExit(f"meshproof: data.json: {error}") from None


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
    return of_kind('router')


def base():
    return basket(next(p for p in routers() if p['name'] == 'OpenRouter'))


def ratio(p):
    return basket(p) / base()


def priced():
    return [p for p in routers() if p.get('price')]


FIELDS = {'routing': 'How it routes', 'trust': 'Trust and checks', 'complaint': 'Risk', 'mesh': 'Next to MeshProof'}
UNSOURCED = 'Not listed (unsourced)'
WORDS = 'zero one two three four five six seven eight nine ten eleven twelve'.split()


def count_word(n, title=False):
    word = WORDS[n] if 0 <= n < len(WORDS) else str(n)
    return word.capitalize() if title else word


def price_model():
    return data['matched']['label'].split(' (')[0]


def price_value(x):
    return f'{x:g}'


def price_cell(p):
    pr = p.get('price')
    if not pr:
        return UNSOURCED, ''
    cur = pr.get('currency', 'USD')
    return f'{esc(price_model())}: ${price_value(pr["in"])} in / ${price_value(pr["out"])} out ({esc(cur)} per 1M)', f'{basket(p):.6f}'


def price_date(p):
    pr = p.get('price')
    if not pr:
        return 'Not listed', ''
    return f'{day(pr["date"])}, {esc(pr["time"])}', f'{pr["date"]}T{pr["time"]}'


def details(p):
    # one closed disclosure per row keeps the table narrow
    parts = []
    for k, label in FIELDS.items():
        if p.get(k):
            parts.append(f'<p><b>{label}:</b> {esc(str(p[k]))}</p>')
        elif k == 'routing':
            parts.append(f'<p><b>{label}:</b> {UNSOURCED}.</p>')
    return f'<details><summary>Routing and risk</summary>{"".join(parts)}</details>'


def project_rows(kind):
    seen = set()
    for p in data['projects']:
        if p['name'] in seen or not p['sources'] or p['checked'] > data['checked']:
            raise ValueError(f"Check name, sources and date for {p['name']}")
        seen.add(p['name'])
    for p in sorted(of_kind(kind), key=lambda p: p['name'].lower()):
        pr = p.get('price')
        crypto = 'Crypto' if p['crypto'] else 'Non-crypto'
        srcs_price = ''
        if pr:
            if not isinstance(pr.get('src'), str) or not pr['src'].startswith('https://'):
                raise ValueError(f"price source must be https: {p['name']}")
            srcs_price = ' ' + link(pr['src'], f'price: {host(pr["src"])}')
        srcs = ' '.join(link(u, f'{host(u)} [{i}]') for i, u in enumerate(p['sources'], 1)) + srcs_price
        srcs += f'<br><span class="note">Checked {day(p["checked"])}</span>'
        price_html, price_key = price_cell(p)
        date_html, date_key = price_date(p)
        token = esc(p['token']) if p.get('token') else UNSOURCED
        cells = [
            (f'<th scope="row">{esc(p["name"])}</th>', p['name'].lower()),
            (esc(p['group']), p['group'].lower()),
            (crypto, crypto),
            (token, (p['token'] or '').lower()),
        ]
        cells += [
            (price_html, price_key),
            (date_html, date_key),
            (esc(p['fee']), p['fee'].lower()),
            (esc(p['benefit']) + details(p), p['benefit'].lower()),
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
    def head(i, h):
        attrs = ' data-num' if i in num else ''
        if i == 0:
            attrs += ' aria-sort="ascending"'
        return f'<th scope="col"{attrs}>{h}</th>'
    heads = ''.join(head(i, h) for i, h in enumerate(cols))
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


def table_cols():
    return ['Project', 'Type', 'Crypto', 'Token · chain', f'Price: {esc(price_model())} (USD/1M in / out)', 'Price as of', 'Fee model and subscription', 'Features, routing and risk', 'Sources']


def block_table():
    yield from table_block('router', 'compare-table', 'Inference routers',
        f"One API in front of many models. The price column is for {esc(data['matched']['label'])} in USD per 1M input / output tokens where the project lists one; {UNSOURCED} means no public price. Price as-of is the quote time and Checked is the row's last read date. Crypto means the project has its own token or buyers pay per call on-chain or by Lightning.",
        table_cols(), {4})


def block_providers():
    yield from table_block('provider', 'providers', 'Inference providers',
        f"Projects that run or resell their own inference capacity. Prices are for {esc(data['matched']['label'])} in USD per 1M input / output tokens; {UNSOURCED} means no public price.",
        table_cols(), {4})


def block_chart():
    ps = sorted(priced(), key=ratio)
    top = max(ratio(p) for p in ps)
    bars = ''.join(f'<tr><th scope="row">{esc(p["name"])}</th><td><span class="bar" style="width:{80 * ratio(p) / top:.1f}%"></span> {ratio(p):.2f}×</td><td>${money(basket(p))} USD</td><td>{day(p["price"]["date"])}</td></tr>\n' for p in ps)
    stamp = max(p['price']['date'] for p in ps)
    listed = sum('llmscape.com' in p['price']['src'] for p in ps)
    yield f"""<section id="prices">
<h2>What inference costs today</h2>
<p>In-plus-out price for {esc(data['matched']['label'])}, in USD per 1M tokens, as a multiple of OpenRouter's. Rates read {day(stamp)}: {listed} of {len(ps)} from the LLMSCAPE directory, the rest from each router.</p>
<div class="scroll"><table class="bars"><caption class="sr">In-plus-out price in USD per 1M tokens as a multiple of OpenRouter</caption><thead><tr><th scope="col">Router</th><th scope="col">Multiple of OpenRouter</th><th scope="col">In+out, USD/1M</th><th scope="col">Read</th></tr></thead>
<tbody>
{bars}</tbody></table></div>
</section>"""


GAS = {'escrow': 'Escrow batch claim', 'sequential': 'Voucher batch, sequential nonces', 'random': 'Voucher batch, random nonces'}


def block_gas():
    m = data['mesh']
    n = esc(str(m['batchSize']))
    gas = [(GAS.get(k, k.title()), x, y) for k, (x, y) in m['gas'].items()]
    rows = ''.join(f'<tr><th scope="row">{esc(k)}</th><td>{x:,}</td><td>{y:,}</td><td><span class="bar" style="width:{100 * x / y:.1f}%"></span> {100 * x / y:.2f}%</td></tr>\n' for k, x, y in gas)
    lo, hi = min(100 * x / y for _, x, y in gas), max(100 * x / y for _, x, y in gas)
    yield f"""<section id="gas">
<h2>Batching cuts settlement gas</h2>
<p>Redeeming {n} vouchers in one batch uses {lo:.0f}% to {hi:.0f}% of the gas of {n} single claims. Gas from local test-chain receipts, {day(m['date'])}.</p>
<div class="scroll"><table class="bars"><caption class="sr">Gas for one batch of {n} against {n} single claims</caption><thead><tr><th scope="col">Method</th><th scope="col">Batch of {n}, gas</th><th scope="col">{n} singles, gas</th><th scope="col">Batch, % of singles</th></tr></thead>
<tbody>
{rows}</tbody></table></div>
</section>"""


def block_copy():
    feats = ''.join(f'<tr><th scope="row">{esc(c["feature"])}</th><td>{esc(c["who"])}</td><td><span class="chip-s{" ok" if c["status"] == "Built" else ""}">{esc(c["status"])}</span> {esc(c["mesh"])}</td></tr>\n'
                    for c in data['copyFeatures'])
    ideas = ''.join(f'<tr><th scope="row">{esc(c["from"])}</th><td>{esc(c["idea"])}</td></tr>\n' for c in data['copyIdeas'])
    yield f"""<section id="features">
<h2>Router features and design ideas</h2>
<p>Features live routers offer and where MeshProof stands on each. Who has what, from each router's docs, read 2 Dec 2026.</p>
<div class="scroll"><table class="stage"><caption class="sr">Router features, who has them and where MeshProof stands</caption>
<thead><tr><th scope="col">Feature</th><th scope="col">Who has it</th><th scope="col">MeshProof</th></tr></thead>
<tbody>
{feats}</tbody></table></div>
<h3>Design ideas from other projects</h3>
<div class="scroll"><table class="stage"><caption class="sr">Design ideas for MeshProof and the project each comes from</caption>
<thead><tr><th scope="col">From</th><th scope="col">Idea for MeshProof</th></tr></thead>
<tbody>
{ideas}</tbody></table></div>
</section>"""


def usd(x):
    return f'{x:,.2f}' if x >= 1 else f'{x:.4g}'


def block_matched():
    rows = data['prices'] + data['crossovers']
    below = sum(r['offerUSD'][0] < r['listUSD'][0] and r['offerUSD'][1] < r['listUSD'][1] for r in rows)
    def cell(x, other):
        return f'<b>{usd(x)}</b>' if x < other else usd(x)
    body = ''.join(
        f'<tr><th scope="row">{esc(r["model"].split("/")[1])}</th>'
        f'<td>{cell(r["listUSD"][0], r["offerUSD"][0])} / {cell(r["listUSD"][1], r["offerUSD"][1])}</td>'
        f'<td>{cell(r["offerUSD"][0], r["listUSD"][0])} / {cell(r["offerUSD"][1], r["listUSD"][1])}</td>'
        f'<td>{r["medianDiscountPct"]:g}%</td><td>{esc(str(r["offers"]))} from {esc(str(r["sellers"]))}</td></tr>\n' for r in rows)
    opus = next(r for r in rows if r['model'].endswith('opus-5.5'))
    was = data['earlierOpusUSD']
    yield f"""<section id="matched">
<h2>Discounts on the Surplus market</h2>
<p>The best Surplus offer is below the OpenRouter list price, in and out, for {below} of {len(rows)} models. The lower price in each pair is bold. Opus 5.5 was offered at {usd(was[0])} / {usd(was[1])} on {day(data['earlierUTC'][:10])} at {esc(data['earlierUTC'][11:])} UTC and {usd(opus['offerUSD'][0])} / {usd(opus['offerUSD'][1])} on {day(data['catalogUTC'][:10])}.</p>
<div class="scroll"><table class="stage"><caption class="sr">OpenRouter list price and best Surplus offer per model, USD per 1M input / output tokens, as of {day(data['catalogUTC'][:10])}</caption>
<thead><tr><th scope="col">Model</th><th scope="col">OpenRouter list, USD/1M</th><th scope="col">Surplus best, USD/1M</th><th scope="col">Surplus median discount</th><th scope="col">Offers</th></tr></thead>
<tbody>
{body}</tbody></table></div>
<p class="note">USD per 1M uncached input / output tokens, before fees. Quotes before a job runs. {link(data['catalog'], 'OpenRouter catalog')} and {link(data['market'], 'Surplus market')}, read {day(data['catalogUTC'][:10])}, {esc(data['catalogUTC'][11:])} UTC.</p>
</section>"""


def block_paid():
    s, ss, t = data['settlements'], data['settlements']['superSeeder'], data['traffic']
    yield f"""<section id="paid">
<h2>Who got paid</h2>
<p>On AntSeed, three sellers took {esc(str(s['topThreePct']))}% of a day's settled value. Base logs for the 24 hours to {day(s['date'])}:</p>
<div class="stats" role="list">
<div class="stat" role="listitem"><b>${s['volumeUSD']:,}</b><span>settled in USDC</span></div>
<div class="stat" role="listitem"><b>{s['settlements']:,}</b><span>settlements</span></div>
<div class="stat" role="listitem"><b>{esc(str(s['sellers']))} / {esc(str(s['buyers']))}</b><span>sellers / buyers</span></div>
<div class="stat" role="listitem"><b>{esc(str(s['topThreePct']))}%</b><span>to the top three sellers</span></div>
</div>
<ul>
<li>Buyers who sent at least {esc(str(s['thresholdPct']))}% of their spend to one seller made up {esc(str(s['loyalPct']))}% of volume. The top three buyers made up {esc(str(s['topThreeBuyersPct']))}%. No settlement had the same buyer and seller address.</li>
<li>The AntSeed dashboard showed ${s['dashboardUSD']:,} and {s['dashboardSettlements']:,} settlements for the same day. Logs read through Base block {s['block']:,}.</li>
<li>Super Seeder, an AntSeed seller: ${ss['volumeUSD']:,} across {ss['settlements']:,} settlements and {esc(str(ss['buyers']))} buyers in blocks {ss['fromBlock']:,} to {s['block']:,}, the part of its {esc(str(ss['days']))} days that was read ({ss['reportedSettlements']:,} settlements were reported earlier for the full {esc(str(ss['days']))} days; dashboard: {ss['dashboardSettlements']:,} settlements, {esc(str(ss['dashboardBuyers']))} buyers). Its prices, estimated from log fields, ran {esc(str(ss['priceMultiple'][0]))}–{esc(str(ss['priceMultiple'][1]))}× that day's base rates: {esc(s['estimatedRange'])} of Venice list prices by model, against a stated {esc(str(ss['statedPct']))}%. Some Claude offers quoted {esc(ss['claudeOfferPct'])} of list. It advertised a {esc(str(ss['yieldPct']))}% return in SEED.</li>
<li>AntSeed's documentation puts the ANTS buyer reward pool at about ${s['emissions']['buyerPoolUSD']:,}, against about ${s['emissions']['weeklySpendUSD']:,} of weekly spend.</li>
<li>Surplus said on {day(t['date'])} that it served about one in {esc(str(t['oneIn']))} tokens worldwide ({100 / t['oneIn']:.2f}%).</li>
</ul>
</section>"""


def block_subscription():
    cad = data['monthlyCAD']
    week = cad * 12 / 52
    prices, rows = [], []
    for q in data['quota']:
        price = week * (q["weeklyPct"][0] - q["weeklyPct"][1]) / 100 / (q["tokens"] / 1e6)
        prices.append(price)
        rows.append(
            f'<tr><th scope="row">{esc(q["model"].split("-")[0].title())}</th><td>{day(q["date"])}</td><td>{esc(str(q["weeklyPct"][0]))}→{esc(str(q["weeklyPct"][1]))}%</td><td>{q["tokens"]:,}</td>'
            f'<td>{price:.2f}</td></tr>\n')
    runs = count_word(len(data['quota']), True)
    about = sum(prices) / len(prices)
    yield f"""<section id="subscription">
<h2>What a subscription works out to</h2>
<p>Google AI Pro costs CA${esc(str(cad))} a month. {runs} Gemini 4 runs used a measured share of the weekly quota, which prices their tokens at about CA${about:.2f} per 1M.</p>
<div class="scroll"><table class="stage"><caption class="sr">Gemini 4 subscription runs: quota used, tokens and CA$ per 1M tokens</caption>
<thead><tr><th scope="col">Gemini 4</th><th scope="col">Run</th><th scope="col">Weekly quota left</th><th scope="col">Tokens in + out</th><th scope="col">CA$ per 1M</th></tr></thead>
<tbody>
{''.join(rows)}</tbody></table></div>
<p class="note">CA${esc(str(cad))} × 12 / 52 per week, times the quota share used, divided by tokens in millions. Medium effort on a shared account; quota readings are rounded.</p>
</section>"""


def block_speed():
    rows = ''.join(
        f'<tr><th scope="row">{esc(a["model"])}</th><td>{day(a["date"])}</td><td>{esc(str(a["passed"]))}/{esc(str(a["tried"]))}</td><td>{a["totalUSD"] / a["tried"]:.4f}</td><td>{a["medianSeconds"]:.1f} s</td></tr>\n'
        for a in data['attempts'])
    slow = max(data['attempts'], key=lambda a: a['medianSeconds'])
    yield f"""<section id="speed">
<h2>Speed and correctness</h2>
<p>All {count_word(len(data['attempts']))} models solved the same {esc(str(slow['tried']))} Python problems on the first try. {esc(slow['model'])} took longest, at a median of {slow['medianSeconds']:.0f} s.</p>
<div class="scroll"><table class="stage"><caption class="sr">DispatchBench first attempts: passes, USD per try and median time</caption>
<thead><tr><th scope="col">Model</th><th scope="col">Run</th><th scope="col">Passed</th><th scope="col">USD per try</th><th scope="col">Median time</th></tr></thead>
<tbody>
{rows}</tbody></table></div>
<p class="note">DispatchBench first attempts, API-price equivalents in USD. {link(data['bench'], 'Raw results')}.</p>
</section>"""


def block_kinds():
    rows = ''.join(f'<tr><th scope="row">{esc(c["name"])}</th><td>{esc(c["text"])}</td></tr>\n' for c in data['classes'])
    yield f"""<section id="kinds">
<h2>{count_word(len(data['classes']), True)} kinds of seller</h2>
<div class="scroll"><table class="stage"><caption class="sr">Kinds of inference seller and how each charges</caption>
<thead><tr><th scope="col">Kind</th><th scope="col">How it sells</th></tr></thead>
<tbody>
{rows}</tbody></table></div>
</section>"""


def block_tracked():
    items = ''.join(f'<li><b>{esc(t["name"])}</b>: {esc(t["why"])}{" " + link(t["url"], host(t["url"])) if t.get("url") else " No public link (unsourced)."}</li>\n'
                    for t in sorted(data['tracked'], key=lambda t: t['name'].lower()))
    yield f"""<section id="tracked">
<h2>Tracked, not compared</h2>
<p>These sell compute, training, tokens or payment rails rather than inference per call, have moved or closed, or have no public price page.</p>
<ul class="cols">
{items}</ul>
</section>"""


PAGE_BLOCKS = {
    page: {'gas': block_gas},
    routers_page: {'chart': block_chart, 'table': block_table, 'providers': block_providers,
                   'features': block_copy, 'kinds': block_kinds,
                   'matched': block_matched, 'paid': block_paid, 'subscription': block_subscription,
                   'speed': block_speed, 'tracked': block_tracked},
}


def build(text, blocks):
    for name, fn in blocks.items():
        pat = re.compile(rf'(<!-- generated:{name} -->\n).*?(<!-- /generated:{name} -->)', re.DOTALL)
        if not pat.search(text):
            raise SystemExit(f'missing marker {name}')
        text = pat.sub(lambda mo, fn=fn: mo.group(1) + '\n'.join(fn()) + '\n' + mo.group(2), text)
    return text


COUNTS = {'router': re.compile(r'(?:a )?(?:sortable )?table of \d+ inference routers|\d+ inference routers and'),
          'provider': re.compile(r'\d+ inference providers')}


def synced(text):
    for kind, pat in COUNTS.items():
        text = pat.sub(lambda m, kind=kind: re.sub(r'\d+', str(len(of_kind(kind))), m.group(0), count=1), text)
    if 'models on the Surplus market' in text:
        model = (data.get('matched') or {}).get('label')
        if isinstance(model, str):
            n = len(data.get('prices') or []) + len(data.get('crossovers') or [])
            words = count_word(n)
            display = esc(model.split(' (')[0])
            text = re.sub(r'prices for .*? and (?:\w+|\d+) models on the Surplus market',
                          lambda m: f'prices for {display} and {words} models on the Surplus market', text)
    if 'kinds of seller' in text:
        kinds = count_word(len(data.get('classes') or []), True)
        text = re.sub(r'(?:[A-Za-z]+|\d+) kinds of seller', f'{kinds} kinds of seller', text)
    return text


def check_checklist():
    """Names, keys and row details the pages ever carried must stay, or be retired with a reason."""
    lst = json.loads(check_input(ROOT / "checklist.json").read_text())
    retired = lst['retired']
    # tracked: names listed on the routers page outside the tables, each with a one-line reason
    tracked = data.get('tracked', [])
    have = {p['name'] for p in data['projects'] if p.get('kind') in TABLES} | {t['name'] for t in tracked}
    reasons = [*(('tracked name', t['name'], t.get('why')) for t in tracked),
               *((f'retired {kind[:-1]}', k, why) for kind in ('names', 'keys') for k, why in retired[kind].items())]
    gone = [f'{what} {k!r} needs a reason' for what, k, why in reasons if not (isinstance(why, str) and why.strip())]
    gone += [f'project {p["name"]!r} has kind {p.get("kind")!r}; no table shows it' for p in data['projects'] if p.get('kind') not in TABLES]
    gone += [f'project {p["name"]!r} needs at least one source link' for p in data['projects']
             if not isinstance(p.get('sources'), list) or not p['sources']]
    for p in data['projects']:
        pr = p.get('price')
        if pr is None:
            continue
        ok = (isinstance(pr, dict)
              and all(type(pr.get(k)) in (int, float) and pr[k] >= 0 for k in ('in', 'out'))
              and isinstance(pr.get('date'), str)
              and isinstance(pr.get('time'), str) and bool(re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', pr['time']))
              and isinstance(pr.get('src'), str) and pr['src'].startswith('https://')
              and pr.get('currency') == 'USD')
        if ok:
            try:
                date.fromisoformat(pr['date'])
            except ValueError:
                ok = False
        if not ok:
            gone.append(f'project {p["name"]!r} price needs in/out, currency, date, time and https src')
    routers = [p for p in data['projects'] if p.get('kind') == 'router']
    if routers and not (any(p.get('crypto') for p in routers) and any(not p.get('crypto') for p in routers)):
        gone.append('the router tables need both crypto and non-crypto rows')
    # anything new must be enrolled, or it could later vanish unnoticed
    gone += [f'add {n!r} to checklist.json names' for n in sorted(have - set(lst['names']))]
    gone += [f'add key {k!r} to checklist.json keys' for k in sorted(set(data) - set(lst['keys']))]
    for name in lst['names']:
        new = lst['renamed'].get(name)
        if name not in have and new not in have and name not in retired['names']:
            gone.append(f'project {name!r} dropped from data.json')
    gone += [f'data.json key {k!r} dropped' for k in lst['keys'] if k not in data and k not in retired['keys']]
    # row details only grow: each named row keeps its fee, benefit, price, routing, trust, risk and MeshProof notes
    rows = {p['name']: p for p in data['projects']}
    for field, names in lst['fields'].items():
        for name in names:
            p = rows.get(name) or rows.get(lst['renamed'].get(name))
            if p is None and name not in retired['names']:
                gone.append(f'{name!r} left the tables; retire it in checklist.json with a reason')
            elif p is not None and len(str(p.get(field) or '').strip()) < 12:
                gone.append(f'{name!r} lost its {field!r} text')
    # lists and maps behind the generated sections only grow
    gone += [f'data.json {k!r} has {len(data.get(k) or [])} entries, fewer than {n}' for k, n in lst['lengths'].items()
             if k not in retired['keys'] and len(data.get(k) or []) < n]
    mesh = data.get('mesh') or {}
    gas = mesh['gas'] if isinstance(mesh.get('gas'), dict) else {}
    gone += [f'mesh.gas missing key {k}' for k in GAS if k not in gas]
    gone += [f'mesh.gas unexpected key {k}' for k in gas if k not in GAS]
    for key, pair in gas.items():
        if not (isinstance(pair, list) and len(pair) == 2 and all(type(x) is int for x in pair) and 0 < pair[0] < pair[1]):
            gone.append(f'mesh.gas.{key} needs two positive integers with batch < singles')
    for key, field, others in [('copyFeatures', 'feature', {'who', 'status', 'mesh'}), ('copyIdeas', 'idea', {'from'})]:
        seen = set()
        for i, row in enumerate(data.get(key) or []):
            row = row if isinstance(row, dict) else {}
            gone += [f'{key}[{i}].{k} needs a non-empty string' for k in sorted(row.keys() | others | {field})
                     if not isinstance(row.get(k), str) or not row[k].strip()]
            name = row.get(field)
            if not isinstance(name, str):
                continue
            if name in seen:
                gone.append(f'duplicate {key}.{field}: {name!r}')
            seen.add(name)
    root = repo.resolve()
    routers_path = repo / 'research/routers/index.html'
    if routers_path.is_file():
        routers_resolved = routers_path.resolve()
        if not routers_resolved.is_relative_to(root):
            gone.append('research/routers/index.html is outside the repo')
        else:
            routers_text = routers_resolved.read_text()
            refs = {
                'matched.source': (data.get('matched') or {}).get('source'),
                'settlements.source': (data.get('settlements') or {}).get('source'),
                'traffic.source': (data.get('traffic') or {}).get('source'),
            }
            gone += [f'{key} {url!r} is not linked from the routers page'
                     for key, url in refs.items() if isinstance(url, str) and url not in routers_text]
    # Commented-out content no longer counts towards the page minimums.
    pages = lst.get('pages') or {}
    if str(page.relative_to(repo)) not in pages:
        gone.append('checklist.json needs pages with the MeshProof page')
    for rel, want in pages.items():
        path = (repo / rel).resolve()
        if not path.is_relative_to(root):
            gone.append(f'{rel} is outside the repo')
            continue
        text = re.sub(r'<!--.*?-->', '', path.read_text(), flags=re.DOTALL)
        for s in want['sections']:
            section = re.search(rf'<section id="{re.escape(s)}"[^>]*>(.*?)</section>', text, re.DOTALL)
            if not section or len(' '.join(re.sub(r'<[^>]*>', '', section[1]).split())) < 40:
                gone.append(f'{rel} section #{s} missing or under 40 characters')
        for s in want.get('forbidden', []):
            if re.search(rf'<section id="{re.escape(s)}"[^>]*>', text):
                gone.append(f'{rel} keeps comparison section #{s} that belongs on the routers page')
        srcs = re.findall(r"""<img\b[^>]*?\ssrc\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", text, re.IGNORECASE)
        img_n = len(re.findall(r'<img\b', text, re.IGNORECASE))
        if len(srcs) < img_n:
            gone.append(f'{rel} has an <img> without a src')
        for src in (''.join(m) for m in srcs):
            url = urlparse(src)
            # Remote and data: images are not files in the repo; /x paths start at the site root.
            local = repo / url.path.lstrip('/') if url.path.startswith('/') else path.parent / url.path
            if not (url.scheme or url.netloc):
                if not local.resolve().is_relative_to(root):
                    gone.append(f'{rel} image {src!r} is outside the repo')
                elif not local.is_file():
                    gone.append(f'{rel} missing image {src!r}')
        if path == page.resolve() and f'<b>{mesh.get("feePct")}%</b>' not in text:
            gone.append(f'{rel} missing mesh.feePct {mesh.get("feePct")}%')
        counts = {"figures": text.count('<figure'), "images": img_n}
        gone += [f'{rel} has {counts[kind]} {kind}, fewer than {want[kind]}' for kind in ("figures", "images")
                 if counts[kind] < want[kind]]
    return list(dict.fromkeys(gone))  # one line per problem, even when a row fails several fields


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    try:
        if args.check:
            missing = check_checklist()
            if missing:
                raise SystemExit('MeshProof checklist: ' + '; '.join(missing))
        targets = {**{path: (lambda t, b=blocks: synced(build(t, b))) for path, blocks in PAGE_BLOCKS.items()},
                   repo / 'index.html': synced, repo / 'research.html': synced, repo / 'llms.txt': synced}
        stale = []
        for path, fn in targets.items():
            before = check_input(path).read_text()
            after = fn(before)
            if before != after:
                stale.append(path.name)
                if not args.check and not write_inside(repo, path, after):
                    raise ValueError(f"refusing to write outside the repo: {path}")
        if args.check and stale:
            raise SystemExit(f'Run python3 scripts/build_meshproof.py ({", ".join(stale)})')
    except (OSError, ValueError, KeyError, TypeError, AttributeError, StopIteration) as error:
        raise SystemExit(f"meshproof: {error}") from None


if __name__ == '__main__':
    main()
