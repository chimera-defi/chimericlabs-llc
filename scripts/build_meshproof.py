"""Rebuild the generated blocks of research/meshproof/ and research/routers/ from data.json.
Run with --check to detect drift and dropped names, keys or fields (checklist.json)."""
import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from html import escape as esc
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

from share import write_inside
from safe_write import check_input
import swarm_window as sw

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


def short_day(iso):
    return date.fromisoformat(iso).strftime("%-d %b")


def link(url, label):
    if not url.startswith(('https://', '../', '#', 'data.json')):
        raise ValueError(url)
    if url in data.get('dead_links', []):  # dead with no verified replacement: keep the text
        return esc(label)
    return f'<a href="{esc(url)}">{esc(label)}</a>'


def host(url):
    return urlparse(url).hostname.removeprefix('www.')


def basket(p):
    return p['price']['in'] + p['price']['out'] if p.get('price') else None


TABLES = ('router', 'provider')  # the kinds that get a table; any other kind would vanish from the page


def of_kind(k):
    return [p for p in data['projects'] if p['kind'] == k]


def routers():
    return of_kind('router')


def base():
    return basket(next(p for p in routers() if p['name'] == 'OpenRouter'))


def ratio(p):
    return basket(p) / base()


FIELDS = {'routing': 'How it routes', 'trust': 'Trust and checks', 'mesh': 'Next to MeshProof'}
NOTHING = {'Multiple routes.', 'No complaint recorded.'}  # filler the page leaves blank
WORDS = 'zero one two three four five six seven eight nine ten eleven twelve'.split()


def count_word(n, title=False):
    word = WORDS[n] if 0 <= n < len(WORDS) else str(n)
    return word.capitalize() if title else word


def price_model():
    return data['matched']['label'].split(' (')[0]


def price_value(x):
    # two decimals for 8.1, but keep 2, 0.228 and 0.825 as listed
    return f'{x:.2f}' if round(x * 10, 6) == int(round(x * 10, 6)) and x != int(x) else f'{x:g}'


def rates(x, y):
    return f'${price_value(x)} / ${price_value(y)}'


def price_cell(p):
    pr = p.get('price')
    if not pr:
        return '', ''
    unit = '' if pr.get('currency', 'USD') == 'USD' else f' {esc(pr["currency"])}'
    variant = f' ({esc(pr["variant"])})' if pr.get('variant') else ''
    return f'${price_value(pr["in"])} in / ${price_value(pr["out"])} out{unit}{variant}', f'{basket(p):.6f}'


def price_date(p):
    pr = p.get('price')
    if not pr:
        return '', ''
    return f'{day(pr["date"])}, {esc(pr["time"])}', f'{pr["date"]}T{pr["time"]}'


def details(p):
    # one closed disclosure per row keeps the table short
    parts = [f'<p><b>{label}:</b> {esc(str(p[k]))}</p>' for k, label in FIELDS.items() if p.get(k)]
    hosts = [host(u) for u in p['sources']]
    srcs = [link(u, h if hosts.count(h) == 1 else f'{h} [{i}]') for i, (u, h) in enumerate(zip(p['sources'], hosts), 1)]
    parts.append(f'<p><b>Sources:</b> {", ".join(srcs)}, checked {day(p["checked"])}.</p>')
    pr = p.get('price')
    if pr:
        parts.append(f'<p><b>Price:</b> {link(pr["src"], host(pr["src"]))}, {price_date(p)[0]}.</p>')
    label = 'Routing and sources' if p.get('routing') else 'Sources'
    return f'<details><summary>{label}</summary>{"".join(parts)}</details>'


def check_projects():
    seen = set()
    for p in data['projects']:
        if p['name'] in seen or not p['sources'] or p['checked'] > data['checked']:
            raise ValueError(f"Check name, sources and date for {p['name']}")
        seen.add(p['name'])
        if p.get('price') and not str(p['price'].get('src')).startswith('https://'):
            raise ValueError(f"price source must be https: {p['name']}")


COLS = ['Project', 'Type', 'What it costs', 'What you get', 'Main risk']


def project_rows(projects):
    for p in projects:
        benefit, risk = ('' if p.get(k) in NOTHING else p.get(k) or '' for k in ('benefit', 'complaint'))
        price_html, price_key = price_cell(p)
        cost = (f'<b>{price_html}</b><br>' if price_html else '') + esc(p['fee'])
        token = f'<span class="note">{esc(p["token"])}</span>' if p.get('token') else ''
        cells = [(esc(p['group']), p['group']), (cost, price_key or p['fee']),
                 (esc(benefit) + details(p), benefit), (esc(risk), risk)]
        tds = ''.join(f'<td data-v="{esc(key.lower())}">{html}</td>' for html, key in cells)
        yield f'<tr data-crypto="{int(p["crypto"])}"><th data-v="{esc(p["name"].lower())}" scope="row">{esc(p["name"])}{token}</th>{tds}</tr>\n'


def project_table(caption, projects):
    heads = ''.join(f'<th scope="col">{h}</th>' for h in COLS)
    return f"""<table class="cmp"><caption class="sr">{caption}</caption>
<thead><tr>{heads}</tr></thead>
<tbody>
{''.join(project_rows(projects))}</tbody></table>"""


def table_block(kind, sid, title, intro):
    check_projects()
    name = title.lower()
    ps = sorted(of_kind(kind), key=lambda p: (basket(p) or 0, p['name'].lower()))
    shown, rest = [p for p in ps if p.get('price')], [p for p in ps if not p.get('price')]
    yield f"""<section id="{sid}" class="wide tbl">
<h2>{title}</h2>
<p>{intro}</p>
<div class="chips" role="group" aria-label="Filter by type" hidden>
<button type="button" class="chip" data-kind="all" aria-pressed="true">All</button>
<button type="button" class="chip" data-kind="1" aria-pressed="false">Crypto</button>
<button type="button" class="chip" data-kind="0" aria-pressed="false">Non-crypto</button>
</div>
{project_table(f'{title} with a {esc(price_model())} price: type, cost, features and main risk', shown)}
<details class="more"><summary>{len(rest)} more {name}, not in the {esc(price_model())} price chart</summary>
{project_table(f'Other {name}: type, cost, features and main risk', rest)}
</details>
</section>"""


def block_table():
    yield from table_block('router', 'compare-table', 'Inference routers',
        f"The cheapest routers carry supply risk: a Surplus offer can vanish before a job runs, and OpenCheap can change hosts between requests. Bold rates are for {esc(price_model())}, in USD per 1M tokens. Crypto projects have their own token, or take payment per call on-chain or by Lightning.")


def names(items):
    items = list(items)
    return items[0] if len(items) == 1 else f'{", ".join(items[:-1])} and {items[-1]}'


def block_providers():
    ps = sorted((p for p in of_kind('provider') if p.get('price')), key=ratio)
    under, rest = [p for p in ps if ratio(p) < 1], [p for p in ps if ratio(p) >= 1]
    yield from table_block('provider', 'providers', 'Inference providers',
        "Providers run or resell their own capacity. " + ' '.join(
            f"{names(f'{esc(p["name"])} ({times(ratio(p))})' for p in group)} priced {esc(price_model())} {side} OpenRouter."
            for side, group in (('below', under), ('at or above', rest)) if group))


def times(x):
    return f'{x:.2f}×' if x >= 0.1 else f'{x:.2g}×'


def bar(x, top, cls='bar'):
    return f'<span class="{cls}" style="width:{60 * x / top:.1f}%"></span> {times(x)}'


def block_answer():
    ps = sorted((p for p in data['projects'] if p.get('price')), key=ratio)
    lo, hi = ps[0], ps[-1]
    variant = f', for an {esc(hi["price"]["variant"])}' if hi['price'].get('variant') else ''
    def long_ratio(p):
        cost = [q['price']['in'] * LONG + q['price']['out'] for q in (p, next(q for q in ps if q['name'] == 'OpenRouter'))]
        return cost[0] / cost[1]
    long = sorted((p for p in ps if long_ratio(p) < 1), key=long_ratio)
    beat = f'only {names(f'{esc(p["name"])} ({times(long_ratio(p))})' for p in long)} beat' if long else 'none beat'
    yield f"""<p class="art-lede">For anyone choosing where to buy AI model calls.</p>
<p class="art-answer">{esc(lo['name'])} was the cheapest of {len(ps)} services we priced, at {times(ratio(lo))} OpenRouter's rate for {esc(price_model())}.</p>
<ul>
<li><b>Dearest:</b> {esc(hi['name'])} at {times(ratio(hi))}{variant}.</li>
<li><b>Long prompts:</b> at {count_word(LONG)} input tokens per output token, {beat} OpenRouter.</li>
<li><b>Router or provider:</b> a router puts one API in front of many models and hosts; a provider runs the models.</li>
</ul>"""


def surplus_range():
    """The cheapest and dearest recent Surplus offer for the matched model, or None when they agree."""
    reads = sorted(data['matched'].get('reads') or [], key=lambda r: sum(r['usd']))
    if not reads or reads[0]['usd'] == reads[-1]['usd']:
        return None
    return ' and '.join(f"{rates(*r['usd'])} ({short_day(r['utc'][:10])}, {r['utc'][11:16]} UTC)" for r in (reads[0], reads[-1]))


LONG = 10  # input tokens per output token in the long-prompt comparison


def block_chart():
    ps = sorted((p for p in data['projects'] if p.get('price')), key=lambda p: (ratio(p), p['name'].lower()))
    top = max(ratio(p) for p in ps)
    def long_ratio(p):
        cost = [q['price']['in'] * LONG + q['price']['out'] for q in (p, next(q for q in ps if q['name'] == 'OpenRouter'))]
        return cost[0] / cost[1]
    def row(p):
        pr = p['price']
        notes = [n for n in ('provider' if p['kind'] == 'provider' else '', pr.get('variant')) if n]
        kind = f' <span class="note">{esc(", ".join(notes))}</span>' if notes else ''
        cls = 'bar base' if p['name'] == 'OpenRouter' else 'bar'
        return f'<tr><th scope="row">{esc(p["name"])}{kind}</th><td>{bar(ratio(p), top, cls)}</td><td>{link(pr["src"], rates(pr["in"], pr["out"]))}</td></tr>\n'
    long = sorted((p for p in ps if long_ratio(p) < 1), key=long_ratio)
    beat = f'only {names(f'{esc(p["name"])} ({times(long_ratio(p))})' for p in long)} beat' if long else 'none beat'
    pairs = [(p['price']['in'], p['price']['out']) for p in ps]
    common = max(pairs, key=pairs.count)
    group = [p for p in ps if (p['price']['in'], p['price']['out']) == common]
    spread = surplus_range()
    moved = f"""
<li><b>Surplus offers move by the minute:</b> between {spread}.</li>""" if spread else ''
    yield f"""<section id="prices">
<h2>What inference costs today</h2>
<ul>
<li><b>Cheapest:</b> {names(f'{esc(p["name"])} at {times(ratio(p))}' for p in ps[:3])}.</li>
<li><b>Long prompts:</b> at {count_word(LONG)} input tokens per output token, {beat} OpenRouter.</li>{moved}
</ul>
<p>{count_word(len(group), True)} services charge the same {rates(*common)}, which is {times(ratio(group[0]))} OpenRouter's rate.</p>
<table class="bars"><caption>{esc(price_model())} price as a multiple of OpenRouter's. Each multiple adds one input rate and one output rate. OpenRouter's rate is the one on its model list, from its host with the lowest input price. Read {day(max(p['price']['date'] for p in ps))}.</caption><thead><tr><th scope="col">Service</th><th scope="col">Multiple of OpenRouter</th><th scope="col">In / out, USD per 1M</th></tr></thead>
<tbody>
{''.join(row(p) for p in ps)}</tbody></table>
</section>"""


def table(name):
    with check_input(repo / 'research/data' / name).open(newline='') as f:
        return list(csv.DictReader(f))


def swarm_week():
    """Our own agent jobs over the pages' shared window: each provider's numbers, and failures by cause."""
    daily = table('swarm_daily.csv')
    first, last = sw.window(daily)
    causes = Counter()
    for r in table('swarm_failures.csv'):
        if first <= r['date'] <= last:
            causes[r['cause']] += int(r['jobs'])
    return first, last, sw.provider_rows(daily, [], first, last), causes


BUSY = 100  # jobs in the week for a provider to be in the open table


def block_swarm():
    first, last, by, causes = swarm_week()
    # each provider's busiest route, the same rows the lane bench draws
    speeds = {s['provider']: s for s in sw.speed_rows(table('swarm_speed.csv'), first, last) if s['main']}
    landed = lambda t: t['build_lands'] / t['build_briefs'] if t['build_briefs'] else 0
    def money(t):
        cents = t['cents_per_landed_build']
        return f"${cents / 100:.3f}" if cents else 'free'
    def cost(t):
        if t['cents_per_landed_build'] is None or t['priced_lands'] < 5:  # one or two landed builds do not make a price
            return ''
        return ('at least ' if t['cost_basis'] == 'floor' else '') + money(t)
    def rows(items):
        for name, t in items:
            s = speeds.get(name, {})
            write, whole = (f"{s[k]:.0f}" if s.get(k) else '' for k in ('write_tps', 'median_tps'))
            share = f'<span class="bar" style="width:{60 * landed(t):.1f}%"></span> {100 * landed(t):.0f}%' if t['build_briefs'] else ''
            yield (f'<tr><th scope="row">{esc(name)} <span class="note">{esc(t['kind'])}</span></th><td>{share}</td><td>{t["jobs"]:,}</td>'
                   f'<td>{t["success_pct"]:.0f}%</td><td>{cost(t)}</td><td>{write}</td><td>{whole}</td></tr>\n')
    def lanes(caption, items):
        heads = ''.join(f'<th scope="col">{h}</th>' for h in ('Provider', 'Builds landed', 'Jobs', 'Jobs that worked', 'Cost per landed build', 'Writing tok/s', 'Whole-reply tok/s'))
        return f"""<div class="scroll"><table class="bars four"><caption class="sr">{caption}</caption><thead><tr>{heads}</tr></thead>
<tbody>
{''.join(rows(items))}</tbody></table></div>"""
    ranked = sorted(by.items(), key=lambda kv: (-landed(kv[1]), -kv[1]['jobs']))
    busy = [kv for kv in ranked if kv[1]['jobs'] >= BUSY]
    rest = [kv for kv in ranked if kv[1]['jobs'] < BUSY]
    jobs, good, failed = sum(t['jobs'] for t in by.values()), sum(t['good_jobs'] for t in by.values()), sum(causes.values())
    # the lane bench's pick: several names when the gap between them is within chance
    lowest = sorted((kv for kv in by.items() if kv[1]['about_lowest']), key=lambda kv: kv[1]['cents_per_landed_build'])
    names = ' and '.join(esc(name) for name, _ in lowest)
    if len(lowest) == 1:
        cheap = f" {names} was the cheapest paid route we keep, at {money(lowest[0][1])} per landed build."
    elif lowest:
        cheap = f" {names} were the cheapest paid routes we keep, too close to rank, at {money(lowest[0][1])} to {money(lowest[-1][1])} per landed build."
    else:
        cheap = ''
    floor = ' “At least” means our usage readings do not cover every day, so the real cost is higher.' if any(cost(t).startswith('at least') for t in by.values()) else ''
    top = max(causes.values())
    why = ''.join(f'<tr><th scope="row">{esc(c[0].upper() + c[1:])}</th><td><span class="bar" style="width:{60 * n / top:.1f}%"></span> {n:,}</td><td>{f"{100 * n / failed:.0f}%" if n / failed >= .005 else "under 1%"}</td></tr>\n' for c, n in causes.most_common())
    more = f"""
<details><summary>{len(rest)} providers with under {BUSY} jobs</summary>
{lanes('Providers with few jobs', rest)}
</details>""" if rest else ''
    yield f"""<section id="swarm">
<h2>How they did on our own jobs</h2>
<p>Our agents ran {jobs:,} coding, review and reading jobs through these providers from {short_day(first)} to {day(last)}, and {100 * good / jobs:.0f}% worked. {esc(busy[0][0])} landed the largest share of its builds, {100 * landed(busy[0][1]):.0f}%.{cheap}</p>
{lanes('Our agent jobs by provider: builds landed, jobs, jobs that worked, cost and speed', busy)}{more}
<h3>Why jobs failed</h3>
<table class="bars four"><caption class="sr">Failed jobs by cause</caption><thead><tr><th scope="col">Cause</th><th scope="col">Jobs</th><th scope="col">Share of failures</th></tr></thead>
<tbody>
{why}</tbody></table>
<p>A build has landed when its code was merged. Both speeds are medians over the last week on each provider's busiest route. Writing speed is output and reasoning tokens over the time the model spent writing them, in replies with no tool call. Whole-reply speed also counts the wait for the first token and tool runs. A blank cell has too little data to measure.{floor} <a href="../lane-bench/">Lane bench</a> has every model and job type.</p>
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
    rows = data['copyFeatures']
    feats = ''.join(f'<tr><th scope="row">{esc(c["feature"])}</th><td>{esc(c["who"])}</td></tr>\n' for c in rows)
    mesh = ''.join(f'<tr><th scope="row">{esc(c["feature"])}</th><td><span class="chip-s{" ok" if c["status"] == "Built" else ""}">{esc(c["status"])}</span> {esc(c["mesh"])}</td></tr>\n' for c in rows)
    yield f"""<section id="features">
<h2>What the main routers offer</h2>
<p>All four routers here accept OpenAI-style calls. Only AntSeed and OpenRouter showed key budgets. From each router's docs, read 2 Dec 2026.</p>
<table class="stage"><caption class="sr">Router features and who has them</caption>
<thead><tr><th scope="col">Feature</th><th scope="col">Who has it</th></tr></thead>
<tbody>
{feats}</tbody></table>
<details><summary>The same features in MeshProof</summary>
<table class="stage"><caption class="sr">Router features and where MeshProof stands</caption>
<thead><tr><th scope="col">Feature</th><th scope="col">MeshProof</th></tr></thead>
<tbody>
{mesh}</tbody></table>
</details>
</section>"""


def usd(x):
    return f'{x:,.2f}' if x >= 1 else f'{x:.4g}'


def block_matched():
    rows = data['prices'] + data['crossovers']
    name = lambda r: esc(r['model'].split('/')[1])
    beats = lambda r: r['offerUSD'][0] < r['listUSD'][0] and r['offerUSD'][1] < r['listUSD'][1]
    multiple = lambda r: sum(r['offerUSD']) / sum(r['listUSD'])
    dearer = [name(r) for r in rows if not beats(r)]
    ranked = sorted(rows, key=multiple)
    top = max(1, *map(multiple, rows))
    read = day(data['catalogUTC'][:10])
    pair = lambda xy: f'{usd(xy[0])} / {usd(xy[1])}'
    dollars = lambda xy: f'${usd(xy[0])} / ${usd(xy[1])}'
    earlier = data['earlierOpusUSD']
    then = short_day(data['catalogUTC'][:10])
    chart = ''.join(f'<tr><th scope="row">{name(r)}</th><td>{bar(multiple(r), top)}</td><td>{pair(r["offerUSD"])}</td><td>{pair(r["listUSD"])}</td></tr>\n' for r in ranked)
    offers = ''.join(f'<tr><th scope="row">{name(r)}</th><td>{r["medianDiscountPct"]:g}%</td><td>{esc(str(r["offers"]))}</td><td>{esc(str(r["sellers"]))}</td></tr>\n' for r in ranked)
    opus = next(r for r in rows if r['model'].endswith('opus-5.5'))
    spread = surplus_range()
    moved = f"{esc(price_model())}'s best offer was between {spread}. " if spread else ''
    yield f"""<section id="matched">
<h2>Discounts on the Surplus market</h2>
<p>On {read} the best Surplus offer beat OpenRouter's list price, in and out, on {len(rows) - len(dearer)} of {len(rows)} models.{f' The exception was {names(dearer)}.' if dearer else ''}</p>
<table class="bars four"><caption>Best Surplus offer as a multiple of OpenRouter's list price, input plus output. Rates are USD per 1M uncached tokens, in / out, before fees.</caption>
<thead><tr><th scope="col">Model</th><th scope="col">Multiple of OpenRouter</th><th scope="col">Surplus best</th><th scope="col">OpenRouter list</th></tr></thead>
<tbody>
{chart}</tbody></table>
<p><b>Quotes move.</b> {moved}Opus 5.5 went from {dollars(earlier)} on {short_day(data['earlierUTC'][:10])} to {dollars(opus['offerUSD'])} on {then}.</p>
<details><summary>Offers, sellers and median discounts</summary>
<table class="stage"><caption class="sr">Surplus median discount, offers and sellers per model, {read}</caption>
<thead><tr><th scope="col">Model</th><th scope="col">Median discount</th><th scope="col">Offers</th><th scope="col">Sellers</th></tr></thead>
<tbody>
{offers}</tbody></table>
<p>{link(data['catalog'], 'OpenRouter catalog')} and {link(data['market'], 'Surplus market')}, read {read}, {read_times()}. The earlier Opus 5.5 quote was read at {esc(data['earlierUTC'][11:])} UTC.</p>
</details>
</section>"""


def block_paid():
    s, ss, t = data['settlements'], data['settlements']['superSeeder'], data['traffic']
    yield f"""<section id="paid">
<h2>Who got paid on AntSeed</h2>
<p>Three sellers took {esc(str(s['topThreePct']))}% of a day's settled value. These are Base logs for the 24 hours to {day(s['date'])}.</p>
<div class="stats" role="list">
<div class="stat" role="listitem"><b>${s['volumeUSD']:,}</b><span>settled in USDC</span></div>
<div class="stat" role="listitem"><b>{s['settlements']:,}</b><span>settlements</span></div>
<div class="stat" role="listitem"><b>{esc(str(s['sellers']))} / {esc(str(s['buyers']))}</b><span>sellers / buyers</span></div>
<div class="stat" role="listitem"><b>{esc(str(s['topThreePct']))}%</b><span>to the top three sellers</span></div>
</div>
<p>Most buyers' money stayed with one seller. Those who sent at least {esc(str(s['thresholdPct']))}% of their spend to a single seller made up {esc(str(s['loyalPct']))}% of volume.</p>
<details open><summary>Buyers, rewards and the dashboard</summary>
<ul>
<li>The top three buyers made up {esc(str(s['topThreeBuyersPct']))}% of volume.</li>
<li>No settlement had the same buyer and seller address.</li>
<li>AntSeed's docs put the ANTS buyer reward pool at about ${s['emissions']['buyerPoolUSD']:,}, against about ${s['emissions']['weeklySpendUSD']:,} of weekly spend.</li>
<li>The AntSeed dashboard showed ${s['dashboardUSD']:,} and {s['dashboardSettlements']:,} settlements for the same day.</li>
<li>We read the logs through Base block {s['block']:,}.</li>
<li>For scale, Surplus said on {day(t['date'])} that it served about one in {esc(str(t['oneIn']))} tokens worldwide ({100 / t['oneIn']:.2f}%).</li>
</ul>
</details>
<details><summary>One seller up close: Super Seeder</summary>
<p>Super Seeder resells Venice capacity on AntSeed. It says it charges {esc(str(ss['statedPct']))}% of Venice's list price. We estimate {esc(s['estimatedRange'])}, depending on the model.</p>
<table class="stage"><caption class="sr">Super Seeder settlements, buyers and value by source</caption>
<thead><tr><th scope="col">Source</th><th scope="col">Settlements</th><th scope="col">Buyers</th><th scope="col">Value</th></tr></thead>
<tbody>
<tr><th scope="row">Base logs, part of {esc(str(ss['days']))} days</th><td>{ss['settlements']:,}</td><td>{esc(str(ss['buyers']))}</td><td>${ss['volumeUSD']:,}</td></tr>
<tr><th scope="row">Dashboard</th><td>{ss['dashboardSettlements']:,}</td><td>{esc(str(ss['dashboardBuyers']))}</td><td></td></tr>
<tr><th scope="row">Earlier report, full {esc(str(ss['days']))} days</th><td>{ss['reportedSettlements']:,}</td><td></td><td></td></tr>
</tbody></table>
<ul>
<li>The logs cover blocks {ss['fromBlock']:,} to {s['block']:,}, so their totals are lower.</li>
<li>Some Claude offers quoted {esc(ss['claudeOfferPct'])} of list.</li>
<li>It advertised a {esc(str(ss['yieldPct']))}% return in SEED.</li>
</ul>
</details>
</section>"""


def subscription_runs():
    """subscription_runs.csv with each run's quota used and its CA$ cost."""
    runs = table('subscription_runs.csv')
    for r in runs:
        for k in ('calls', 'input_tokens', 'output_tokens', 'weekly_pct_before', 'weekly_pct_after'):
            r[k] = int(r[k])
        r['points'] = r['weekly_pct_before'] - r['weekly_pct_after']
        r['tokens'] = r['input_tokens'] + r['output_tokens']
        r['cad'] = float(r['monthly_cad']) * 12 / 52 * r['points'] / 100
        r['name'] = model_name(r['model']).split()[-1]
    return runs


def attempts():
    rows = table('dispatchbench_attempts.csv')
    for a in rows:
        a['tried'] = int(a['tried'])
        a['per_try'] = f'${float(a["total_usd"]) / a["tried"]:.4f}'
        a['seconds'] = float(a['median_seconds'])
    return rows


def block_subscription():
    runs = subscription_runs()
    per_m = sum(r['cad'] / (r['tokens'] / 1e6) for r in runs) / len(runs)
    yield f"""<section id="subscription">
<h2>What a subscription works out to</h2>
<p>{esc(runs[0]['plan'])} costs CA${esc(runs[0]['monthly_cad'])} a month. {count_word(len(runs), True)} Gemini 4 runs put its tokens at about CA${per_m:.2f} per 1M. <a href="../inference-prices/">Runs and method</a>.</p>
</section>"""


def all_passed(rows):
    return all(str(a['passed']) == str(a['tried']) for a in rows)


def block_speed():
    tries = attempts()
    slow, fast = (pick(tries, key=lambda a: a['seconds']) for pick in (max, min))
    rest = ''.join(f' {esc(a["model"])} took {a["seconds"]:.1f} s at {a["per_try"]}.' for a in tries if a not in (slow, fast))
    solved = (f"All {count_word(len(tries))} models solved the same {slow['tried']} Python problems on the first try." if all_passed(tries) else
              names(f"{esc(a['model'])} solved {esc(a['passed'])} of {a['tried']}" for a in tries) + ' Python problems on the first try.')
    yield f"""<section id="speed">
<h2>Speed and correctness</h2>
<p>{solved} {esc(slow['model'])} took a median {slow['seconds']:.0f} s at {slow['per_try']} a try. {esc(fast['model'])} took {fast['seconds']:.1f} s at {fast['per_try']}.{rest} Costs are API-price equivalents. <a href="../inference-prices/">All {count_word(len(tries))} compared</a>, with {link(slow['source'], 'raw results')}.</p>
</section>"""


def block_subscription_value():
    runs = subscription_runs()
    plan, monthly = esc(runs[0]['plan']), esc(runs[0]['monthly_cad'])
    per_m = [r['cad'] / (r['tokens'] / 1e6) for r in runs]
    n = len(runs)
    same = len({r['points'] for r in runs}) == 1
    used = (f"Each used {count_word(runs[0]['points'])} percentage points" if same else
            f"They used {names(str(r['points']) for r in runs)} percentage points")
    worked = (f"× {runs[0]['points']}% gives about CA${runs[0]['cad']:.3f} per run." if same else
              f"× {names(f'{r['points']}%' for r in runs)} gives about {names(f'CA${r['cad']:.3f}' for r in runs)} per run.")
    rows = ''.join(f'<tr><td>{esc(r["name"])}</td><td>{r["calls"]}</td><td>{r["cad"] / r["calls"]:.4f}</td><td>{m:.2f}</td></tr>\n' for r, m in zip(runs, per_m))
    spent = ' '.join(
        f"{esc(r['name'])}'s run was on {day(r['date']) if i == 0 else short_day(r['date'])}. "
        f"The {esc(r['name'])} run used {r['input_tokens']:,} input tokens and {r['output_tokens']:,} output tokens."
        for i, r in enumerate(runs))
    efforts = {r['effort'] for r in runs}
    effort = (f"{'Both' if n == 2 else 'All'} ran at {esc(runs[0]['effort'])} effort." if len(efforts) == 1 else
              ' '.join(f"{esc(r['name'])} ran at {esc(r['effort'])} effort." for r in runs))
    first = {}
    for p in sorted(table('prices.csv'), key=lambda p: p['read_utc']):
        first.setdefault((p['service'], p['model']), p)
    def cost(r, service):
        p = first[service, r['model']]
        return (r['input_tokens'] * float(p['in_usd']) + r['output_tokens'] * float(p['out_usd'])) / 1e6
    at = first['Surplus', runs[0]['model']]['read_utc']
    quoted = f"The quotes are from {short_day(at[:10])} at {at[11:16]} UTC. We treated all input as uncached. " + ' '.join(
        f"The {esc(r['name'])} run would cost US${cost(r, 'Surplus'):.2f} on Surplus or US${cost(r, 'OpenRouter'):.2f} on OpenRouter."
        for r in runs)
    yield f"""<div>
<h2 class="ds-title">What does a subscription work out to?</h2>
<p class="ds-lede">{plan} is a subscription, a monthly plan instead of paying per call. The plan worked out to about CA${sum(per_m) / n:.2f} per million tokens on {count_word(n)} DispatchBench runs. DispatchBench is our benchmark of Python coding problems.</p>
<p class="ds-lede">Weekly quota is the allowance of use that resets each week. A percentage point is one hundredth of the weekly quota. {used} of weekly quota on a CA${monthly} monthly plan.</p>
</div>
<div>
<table class="table" aria-label="Estimated subscription cost in Canadian dollars">
<thead><tr><th><strong>Gemini 4</strong></th><th><strong>Calls</strong></th><th><strong>CA$/call</strong></th><th><strong>CA$/1M</strong></th></tr></thead>
<tbody>
{rows}</tbody>
</table>
<details>
<summary>How we valued the quota</summary>
<p>CA${monthly} × 12 months ÷ 52 weeks {worked}</p>
<p>We divided by the calls or the reported input plus output tokens. Each field was counted once.</p>
<p>{spent} Effort is the model's setting for how long it works on a reply. {effort}</p>
<p>{quoted}</p>
<p>The account was shared and quota readings vary by about a point. Unused quota raises the effective cost.</p>
<a href="{esc(runs[0]['source'])}">DispatchBench quota notes</a>
</details>
</div>"""


def block_tests():
    tries = attempts()
    cheap = min(tries, key=lambda a: float(a['total_usd']) / a['tried'])
    slow = max(tries, key=lambda a: a['seconds'])
    who = (f"{esc(cheap['short_name'])} cost the least per attempt and took the longest." if cheap is slow else
           f"{esc(cheap['short_name'])} cost the least per attempt and {esc(slow['short_name'])} took the longest.")
    n, problems = len(tries), tries[0]['tried']
    passed = (f"All {count_word(n)} models passed the same {problems} Python problems on the first attempt." if all_passed(tries) else
              names(f"{esc(a['model'])} passed {esc(a['passed'])} of {a['tried']}" for a in tries) + ' Python problems on the first attempt.')
    rows = ''.join(f'<tr><td>{esc(a["model"])}</td><td>{esc(a["passed"])}/{a["tried"]}</td><td>{a["per_try"][1:]}</td><td>{a["seconds"]:.1f} s</td></tr>\n' for a in tries)
    ran = ' '.join(f"{esc(a['short_name'])} ran on {short_day(a['date']) if i < n - 1 else day(a['date'])}." for i, a in enumerate(tries))
    by_effort = defaultdict(list)
    for a in tries:
        if a['effort']:
            by_effort[a['effort']].append(esc(a['short_name']))
    efforts = ''.join(f" {names(who_)} used {esc(e)} effort." for e, who_ in by_effort.items())
    yield f"""<div>
<h2 class="ds-title">What passed?</h2>
<p class="ds-lede">Price is only half the choice, so we also checked answers. These runs tested models independently of the two routers. An API cost equivalent is the API price for the tokens used.</p>
<p class="ds-lede">{passed} {who} A lower price alone tells us little about correctness or speed.</p>
</div>
<div class="ds-stack">
<table class="table" aria-label="First attempts on {problems} DispatchBench problems per model">
<thead><tr><th><strong>Model</strong></th><th><strong>Passed</strong></th><th><strong>USD/try</strong></th><th><strong>Median</strong></th></tr></thead>
<tbody>
{rows}</tbody>
</table>
<p class="ds-muted"><a href="{esc(tries[0]['source'])}">DispatchBench</a> mean API cost equivalents for problems 1–{problems}, repeat one. {ran}{efforts}</p>
</div>"""


def block_kinds():
    rows = ''.join(f'<tr><th scope="row">{esc(c["name"])}</th><td>{esc(c["text"])}</td><td>{esc(c.get("risk", ""))}</td></tr>\n' for c in data['classes'])
    yield f"""<section id="kinds">
<h2>{count_word(len(data['classes']), True)} kinds of seller</h2>
<p>The big gateways add 0% to 5.5% to provider rates. Each kind carries a different risk.</p>
<table class="stage stack"><caption class="sr">Kinds of inference seller, how each charges and the main risk</caption>
<thead><tr><th scope="col">Kind</th><th scope="col">How it sells</th><th scope="col">Main risk</th></tr></thead>
<tbody>
{rows}</tbody></table>
</section>"""


def block_tracked():
    items = ''.join(f'<li><b>{esc(t["name"])}</b>: {esc(t["why"])}{" " + link(t["url"], host(t["url"])) if t.get("url") else ""}</li>\n'
                    for t in sorted(data['tracked'], key=lambda t: t['name'].lower()))
    yield f"""<section id="tracked">
<h2>Tracked, not compared</h2>
<p>These sell compute, training, tokens or payment rails rather than inference per call. Some have moved, closed or post no price page.</p>
<details open><summary>All {len(data['tracked'])} projects, with the reason</summary>
<ul class="cols">
{items}</ul>
</details>
</section>"""


NAMES = {'gpt': 'GPT', 'glm': 'GLM', 'deepseek': 'DeepSeek', 'qwen4': 'Qwen4', 'v4.1': 'V4.1', '35b': '35B', 'a3b': 'A3B', '1214': '14 Dec'}


def model_name(model):
    """anthropic/claude-opus-5.6 -> Claude Opus 5.6; openai/gpt-6.3-astra -> GPT-6.3 Astra."""
    words = ' '.join(NAMES.get(w, w[0].upper() + w[1:]) for w in model.split('/')[1].split('-'))
    return re.sub(r'^(GPT|GLM) ', r'\1-', words)


def below(offer, listed):
    value = round(100 * (1 - sum(offer) / sum(listed)), 6)
    return value + 1e-9 if value else 0.0  # so 50.5 prints as 51; Python alone rounds a half to even


LEAD = 'anthropic/claude-opus-5.6'  # the model the inference-prices page opens with


def price_rows():
    return sorted(data['prices'] + data['crossovers'], key=lambda r: -below(r['offerUSD'], r['listUSD']))


def read_times():
    """When the current list and offer rows were read on the catalog day, as "07:40–07:42 UTC"."""
    on, models, last = data['catalogUTC'][:10], {r['model'] for r in price_rows()}, {}
    for r in sorted(table('prices.csv'), key=lambda r: r['read_utc']):
        if r['service'] in ('OpenRouter', 'Surplus') and r['model'] in models and r['read_utc'][:10] == on:
            last[r['service'], r['model']] = r['read_utc'][11:16]
    times = sorted(set(last.values())) or [data['catalogUTC'][11:]]
    return esc(times[0] if len(times) == 1 else f'{times[0]}–{times[-1]}') + ' UTC'


def block_price_lede():
    rows = price_rows()
    lead = next(r for r in rows if r['model'] == LEAD)
    off = below(lead['offerUSD'], lead['listUSD'])
    cheaper = [r for r in rows if below(r['offerUSD'], r['listUSD']) > 0]
    gap = f' The gap was {below(cheaper[-1]["offerUSD"], cheaper[-1]["listUSD"]):.0f}% to {below(cheaper[0]["offerUSD"], cheaper[0]["listUSD"]):.0f}%.' if cheaper else ''
    offer, listed = sum(lead['offerUSD']), sum(lead['listUSD'])
    yield f"""<div>
<span class="ds-kicker">Research · 12 Dec 2026 · updated {day(data['catalogUTC'][:10])}</span>
<h1 class="ds-h1">Inference prices</h1>
<p class="ds-lede">For anyone choosing where to buy AI model calls.</p>
<p class="ds-lede">The best Surplus offer for {model_name(LEAD)} was {off:.0f}% below OpenRouter’s list price on {day(data['catalogUTC'][:10])}.</p>
<ul class="lede-points">
<li>The best offer was cheaper on {len(cheaper)} of the {len(rows)} models we checked.{gap}</li>
<li>For {model_name(LEAD)} the median offer was {lead['medianDiscountPct']:.0f}% below list.</li>
<li>We have no head-to-head test of answer quality on these routes.</li>
</ul>
<p class="ds-muted">Surplus is a market where sellers compete. OpenRouter is a router that publishes model list prices. A router puts one API in front of many model sellers.</p>
<p class="ds-muted">The list price is OpenRouter's published rate. The best offer is the cheapest live quote on Surplus. The median offer is the middle quote among Surplus sellers.</p>
</div>
<figure aria-label="Cost of one million input tokens plus one million output tokens for {model_name(LEAD)}">
<h2 class="card-title">{model_name(LEAD)}</h2>
<p class="ds-muted">1M input + 1M output · USD · {day(data['catalogUTC'][:10])}</p>
<p class="ds-muted">A token is a small piece of text.</p>
<p>OpenRouter list <strong>${listed:.2f}</strong></p><i aria-hidden="true"></i>
<p>Surplus best offer <strong>${offer:.2f}</strong></p><i aria-hidden="true" style="width:{100 * offer / listed:.1f}%"></i>
</figure>"""


def offer_history():
    """Percent below list for the best Surplus offer, by model and read day (the last read of each day)."""
    table_rows, listed, seen = table('prices.csv'), {}, defaultdict(dict)
    for r in sorted(table_rows, key=lambda r: r['read_utc']):
        usd_pair = [float(r['in_usd']), float(r['out_usd'])]
        if r['service'] == 'OpenRouter':
            listed[r['model'], r['read_utc'][:10]] = usd_pair
        elif r['service'] == 'Surplus':
            seen[r['model']][r['read_utc'][:10]] = usd_pair
    return {m: {d: below(o, listed[m, d]) for d, o in days.items() if (m, d) in listed} for m, days in seen.items()}


def block_quotes():
    head = lambda *names: ''.join(f'<th><strong>{n}</strong></th>' for n in names)
    pct = lambda r: below(r['offerUSD'], r['listUSD'])
    rows = ''.join(f'<tr><td>{esc(model_name(r["model"]))}<span class="bar" style="width:{max(0, pct(r)):.0f}%" aria-hidden="true"></span></td><td>{pct(r):.0f}%</td>'
                   f'<td>{" / ".join(map(price_value, r["listUSD"]))}</td><td>{" / ".join(map(price_value, r["offerUSD"]))}</td></tr>\n' for r in price_rows())
    past = offer_history()
    start = min(d for v in past.values() for d in v)
    first = [m for m in past if start in past[m]]
    days = sorted({d for m in first for d in past[m]})
    days = days if len(days) <= 5 else [days[0], *days[-4:]]  # the first read and the latest four fit a phone
    share = lambda x: f'{x:.0f}%' if x < 99.5 else f'{x:.1f}%'
    moves = ''.join(f'<tr><td>{esc(model_name(m))}</td>' + ''.join(f'<td>{share(past[m][d])}</td>' if d in past[m] else '<td></td>' for d in days) + '</tr>\n'
                    for m in sorted(first, key=lambda m: -past[m][days[0]]))
    read_day = day(data['catalogUTC'][:10])
    read_clock = read_times()
    early = sorted((r for r in table('prices.csv') if r['service'] == 'Surplus' and r['model'] == 'anthropic/claude-opus-5.5'),
                   key=lambda r: r['read_utc'])[:2]
    short = lambda x: x if len(x) <= 5 else f'{float(x):.3g}'
    if len(early) >= 2:
        note = (f"On {short_day(early[0]['read_utc'][:10])} at {early[0]['read_utc'][11:16]} UTC the best Opus 5.5 offer was "
                f"{short(early[0]['in_usd'])} / {short(early[0]['out_usd'])}. By {early[1]['read_utc'][11:16]} UTC it was "
                f"{short(early[1]['in_usd'])} / {short(early[1]['out_usd'])}.")
    elif early:
        note = (f"On {short_day(early[0]['read_utc'][:10])} at {early[0]['read_utc'][11:16]} UTC the best Opus 5.5 offer was "
                f"{short(early[0]['in_usd'])} / {short(early[0]['out_usd'])}.")
    else:
        note = ''
    yield f"""<div>
<h2 class="ds-title">What do the routers charge?</h2>
<p class="ds-lede">Each pair shows the input rate and output rate in USD per million tokens. Input tokens are the prompt. Output tokens are the reply. We matched model names at the base rate for uncached text, before fees.</p>
<p class="ds-lede">Uncached text is input not stored from earlier calls. Fees are charges added on top of the quoted rate. We rounded after calculating totals.</p>
<p class="ds-lede"><a href="{esc(data['catalog'])}">OpenRouter list prices</a> and <a href="{esc(data['market'])}">Surplus best offers</a> were read on {read_day}. The read time was {read_clock}.</p>
</div>
<div class="ds-stack">
<table class="table quotes">
<caption class="ds-muted">Best Surplus offer, percent below OpenRouter list. Input plus output.</caption>
<thead><tr>{head('Model', 'Below', 'OpenRouter', 'Surplus')}</tr></thead>
<tbody>
{rows}</tbody>
</table>
<table class="table quotes">
<caption class="ds-muted">How far below list the best offer was at the last read of each day. The cheapest offer can change or sell out.</caption>
<thead><tr>{head('Model', *(short_day(d) for d in days))}</tr></thead>
<tbody>
{moves}</tbody>
</table>
<p class="ds-muted">{note}{' ' if note else ''}<a href="../data/prices.csv">Every price read</a> (CSV).</p>
</div>"""


def wren_prices():
    """The Claude API price lines on the Wren page, from the latest list row for each model."""
    latest = {}
    for r in table('prices.csv'):
        if (r.get('kind') or '').strip() != 'list':
            continue
        model = r['model']
        if model not in latest or r['read_utc'] >= latest[model]['read_utc']:
            latest[model] = r
    def usd(value):
        n = float(value)
        return f'{n:.2f}' if n < 1 else f'{n:g}'
    lines = []
    for label, model in (('Opus 5.5', 'anthropic/claude-opus-5.5'), ('Sonnet 5.5', 'anthropic/claude-sonnet-5.5'),
                         ('Haiku 5.5', 'anthropic/claude-haiku-5.5')):
        r = latest[model]
        lines.append(f'            <li>{esc(label)} · ${usd(r["in_usd"])} / ${usd(r["cached_in_usd"])} / ${usd(r["out_usd"])}</li>')
    return lines


LANE_LABELS = {'haiku': 'Haiku', 'savantgo': 'Savant Go', 'deepseek': 'DeepSeek', 'savant': 'Savant',
               'free': 'DeepSeek free', 'devin': 'Devin', 'hy4free': 'HY4 free', 'mimofree': 'MiMo free',
               'grok': 'Grok', 'duet-thread': 'Duet thread', 'subq': 'SubQ'}


def lane_bench_rows(kind):
    with check_input(repo / 'research/lane-bench/lane_bench.tsv').open(newline='', encoding='utf-8') as f:
        rows = list(csv.DictReader(f, delimiter='\t'))
    key = {'work': 'work', 'review': 'rv'}[kind]
    rows = [r for r in rows if (r.get('kind') or '').strip() == key]
    def order(r):
        done = (r.get('done_pct') or '').strip()
        missing = done in ('', '-')
        return (missing, 0.0 if missing else -float(done))
    rows.sort(key=order)
    def pct(value):
        value = (value or '').strip()
        return 'n/a' if value in ('', '-') else f'{value}%'
    def integer(value):
        value = (value or '').strip()
        return 'n/a' if value in ('', '-') else f'{int(value):,}'
    def minutes(value):
        value = (value or '').strip()
        if value in ('', '-'):
            return 'n/a'
        return f'{(Decimal(value) / Decimal(60)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP):.1f}'
    lines = []
    for r in rows:
        lane = (r.get('lane') or '').strip()
        label = esc(LANE_LABELS.get(lane, lane))
        starts_value = (r.get('starts') or '').strip()
        starts = None if starts_value in ('', '-') else int(starts_value)
        if starts is not None and starts < 20:
            label += ' <span class="small">n &lt; 20</span>'
        start_cell = f'{starts:,}' if starts is not None else 'n/a'
        lines.append(f'<tr><th scope="row">{label}</th><td>{start_cell}</td><td>{pct(r.get("done_pct"))}</td>'
                     f'<td>{pct(r.get("commit_pct"))}</td><td>{integer(r.get("landed"))}</td>'
                     f'<td>{minutes(r.get("median_s"))}</td><td>{minutes(r.get("p90_s"))}</td></tr>')
    return lines


def lane_findings():
    with check_input(repo / 'research/lane-bench/lane_bench.tsv').open(newline='', encoding='utf-8') as f:
        rows = list(csv.DictReader(f, delimiter='\t'))
    def num(row, key):
        value = (row.get(key) or '').strip()
        return 0 if value in ('', '-') else int(value)
    work = {(r.get('lane') or '').strip(): r for r in rows if (r.get('kind') or '').strip() == 'work'}
    review = {(r.get('lane') or '').strip(): r for r in rows if (r.get('kind') or '').strip() == 'rv'}
    lines = []
    if work:
        top_lane = max(work, key=lambda lane: num(work[lane], 'landed'))
        top = work[top_lane]
        done = (top.get("done_pct") or "").strip()
        finished = f' Of its runs that finished, failed or timed out, {done}% finished.' if done not in ('', '-') else ''
        lines.append(f'<li>{esc(LANE_LABELS.get(top_lane, top_lane))} landed the most work briefs, {num(top, "landed"):,}.{finished}</li>')
    free = [work[lane] for lane in ('free', 'hy4free', 'mimofree') if lane in work]
    timeouts = sum(num(r, 'timeouts') for r in free)
    starts = sum(num(r, 'starts') for r in free)
    if starts:
        lines.append(f'<li>The free lanes timed out on {100 * timeouts / starts:.1f}% of work starts. '
                     f'That was {timeouts:,} of {starts:,}.</li>')
    def quota(lane):
        w, r = work.get(lane, {}), review.get(lane, {})
        return (num(w, 'quota') + num(r, 'quota'), num(w, 'starts') + num(r, 'starts'),
                num(w, 'starts'), num(r, 'starts'))
    for lane in ('grok', 'devin'):
        q, total, ws, rs = quota(lane)
        if total:
            starts_text = f'all {q} starts' if q == total else f'{q} of {total:,} starts'
            lines.append(f'<li>{LANE_LABELS[lane]} bounced on quota on {starts_text} ({ws:,} work, {rs:,} review).</li>')
    return lines


def claudefolio_fleet():
    with check_input(repo / 'research/token-usage/daily.csv').open(newline='', encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    def total(column):
        return sum(int(float(r.get(column) or 0)) for r in rows if '2026-12-17' <= (r.get('date') or '').strip() <= '2026-12-23')
    deepseek, claude = total('tokens_deepseek') / 1e9, total('tokens_claude') / 1e9
    return [f'<p>This fleet table is as of 2 November 2026. Since then, Codex gpt-6.1-terra was last used on 12 December 2026. '
            f'Claude Opus 5.6 first appears on 21 December 2026. The <a href="../token-usage/data.html#model-weeks">token-usage data</a> '
            f'records that. In the seven days to 23 December, DeepSeek used {deepseek:.1f}B tokens. Claude used {claude:.1f}B.</p>']


prices_page = ROOT.parent / 'inference-prices/index.html'
wren_page = ROOT.parent / 'wren/index.html'
lane_bench_page = ROOT.parent / 'lane-bench/index.html'
claudefolio_page = ROOT.parent / 'claudefolio/index.html'
PAGE_BLOCKS = {
    prices_page: {'price-lede': block_price_lede, 'quotes': block_quotes, 'subscription': block_subscription_value, 'tests': block_tests},
    wren_page: {'wren-prices': wren_prices},
    lane_bench_page: {'lane-work': lambda: lane_bench_rows('work'), 'lane-review': lambda: lane_bench_rows('review'),
                      'lane-findings': lane_findings},
    claudefolio_page: {'claudefolio-fleet': claudefolio_fleet},
    page: {'gas': block_gas},
    routers_page: {'answer': block_answer, 'chart': block_chart, 'swarm': block_swarm, 'table': block_table, 'providers': block_providers,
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
            listed = (data.get('prices') or []) + (data.get('crossovers') or [])
            # The matched model is usually one of the listed ones: count only the rest, or the sentence adds one.
            counted = any(x.get('model') and x['model'] in model for x in listed)
            words = count_word(len(listed) - counted) + (' other' if counted else '')
            display = esc(model.split(' (')[0])
            text = re.sub(r'prices for .*? and (?:\w+|\d+)(?: other)? models on the Surplus market',
                          lambda m: f'prices for {display} and {words} models on the Surplus market', text)
    text = re.sub(r'(Surplus and OpenRouter prices for )(?:[a-z]+|\d+)( models)',
                  lambda m: m[1] + count_word(len(data['prices']) + len(data['crossovers'])) + m[2], text)
    if 'DispatchBench results on' in text:
        text = re.sub(r'(DispatchBench results on )\d+( Python problems)', lambda m: m[1] + str(attempts()[0]['tried']) + m[2], text)
    if 'kinds of seller' in text:
        kinds = count_word(len(data.get('classes') or []), True)
        text = re.sub(r'(?:[A-Za-z]+|\d+) kinds of seller', f'{kinds} kinds of seller', text)
    return text


def dated(text):
    """The routers page's update date and price read date follow the data."""
    read = data['catalogUTC'][:10]
    new = max(read, data['checked'])
    text = re.sub(r'updated <time datetime="[^"]*">[^<]*</time>', f'updated <time datetime="{new}">{day(new)}</time>', text)
    return re.sub(r'(each price link in the chart, read )\d+ \w+ \d{4}', lambda m: m[1] + day(read), text)


class PageMedia(HTMLParser):
    def __init__(self):
        super().__init__()
        self.figures = 0
        self.images = 0
        self.srcs = []

    def handle_starttag(self, tag, attrs):
        if tag == 'figure':
            self.figures += 1
        elif tag == 'img':
            self.images += 1
            for name, value in attrs:
                if name == 'src':
                    self.srcs.append(value or '')
                    break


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
            routers_text = re.sub(r'<!--.*?-->', '', routers_resolved.read_text(), flags=re.DOTALL)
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
        media = PageMedia()
        media.feed(text)
        media.close()
        if len(media.srcs) < media.images:
            gone.append(f'{rel} has an <img> without a src')
        for src in media.srcs:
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
        counts = {"figures": media.figures, "images": media.images}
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
        targets = {**{path: (lambda t, b=blocks: dated(synced(build(t, b)))) for path, blocks in PAGE_BLOCKS.items()},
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
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, ZeroDivisionError, StopIteration) as error:
        raise SystemExit(f"meshproof: {error}") from None


if __name__ == '__main__':
    main()
