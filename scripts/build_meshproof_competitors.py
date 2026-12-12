"""Rebuild the comparison in place from data.json. Run with --check to detect drift."""
import argparse
import json
from datetime import date
from html import escape as esc
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1] / "research/meshproof-competitors"
page = ROOT / "index.html"
data = json.loads((ROOT / "data.json").read_text())


def day(iso):
    return date.fromisoformat(iso).strftime("%-d %b %Y")


def link(url, label):
    if not url.startswith(('https://', '../', '/dispatchbench/', '#')):
        raise ValueError(url)
    return f'<a href="{esc(url)}">{esc(label)}</a>'


def table(title, cols, rows):
    heads = ''.join(f'<th scope="col"><strong>{col}</strong></th>' for col in cols)
    body = ''.join('<tr>' + ''.join(f'<td>{esc(v)}</td>' for v in row) + '</tr>\n' for row in rows)
    return f'<table class="table" aria-label="{title}"><thead><tr>{heads}</tr></thead><tbody>{body}</tbody></table>'


def tracker():
    seen = set(data['todo'])
    for title, items in data['groups'].items():
        yield f'<section class="group"><h3 class="ds-kicker">{esc(title)}</h3>'
        for row in items:
            name = row['name']
            if name in seen or not row['sources'] or row['checked'] > data['checked']:
                raise ValueError(f'Check name, sources and date for {name}')
            seen.add(name)
            sources = [link(url, urlparse(url).hostname.removeprefix('www.') + f' [{i}]')
                       for i, url in enumerate(row['sources'], 1)]
            if 'evidence' in row:
                sources.append(link('#' + row['evidence'], 'Measurements'))
            fields = [('Routing', 'routing'), ('Price & fees', 'pricing'), ('Benefit', 'benefit'),
                      ('Risk', 'risk'), ('MeshProof', 'mesh')]
            body = ''.join(f'<div><dt>{esc(k)}</dt><dd>{esc(row[v])}</dd></div>' for k, v in fields)
            opened = ' open' if name == 'AntSeed' else ''
            yield f"""<details{opened}><summary><span>{esc(name)}</span><time datetime="{row['checked']}">{day(row['checked'])}</time></summary>
<dl>{body}</dl><nav class="ds-row" aria-label="{esc(name)} sources">{' '.join(sources)}</nav></details>"""
        yield '</section>'


def render():
    d, m, a, t = data, data['mesh'], data['settlements'], data['traffic']
    quotes = d['prices']
    opus = next(r for r in quotes if r['model'] == 'anthropic/claude-opus-5.5')
    listed, best = sum(opus['listUSD']), sum(opus['offerUSD'])
    stamp = f"{day(d['checked'])} · {d['catalogUTC']} UTC"
    lower = all(x < y for r in quotes for x, y in zip(r['offerUSD'], r['listUSD'], strict=True))
    verdict = (f"The claim that every alternative costs more and performs worse fails on price. Surplus quoted less than OpenRouter for both input and output on the {len(quotes)} models we rechecked. Elsewhere, the cheaper route depends on the token mix."
               if lower else 'Compare input and output separately for each model.')
    yield f"""<header class="ds-split ds-hero"><div>
<span class="ds-kicker">Research · {day(d['checked'])}</span>
<h1 class="ds-h1">MeshProof vs. inference routers</h1>
<p class="ds-lede">{verdict} Answer quality across routers remains untested.</p>
<nav class="ds-row"><a href="#tracked">Competitors</a><a href="#quotes">Prices</a><a href="#todo">To research</a></nav></div>
<figure><figcaption class="card-title">Claude Opus 5.5</figcaption>
<p class="ds-muted">1M input + 1M output · USD before fees</p>
<p>OpenRouter list <strong>${listed:.2f}</strong></p><i aria-hidden="true"></i>
<p>Surplus best offer <strong>${best:.2f}</strong></p><i aria-hidden="true" style="width:{100*best/listed:.3f}%"></i>
<p class="ds-muted">{stamp}</p>
<p><a href="../inference-prices/">Earlier offer</a> · ${sum(d['earlierOpusUSD']):.2f} at {d['earlierUTC']} UTC</p></figure></header>
<section class="ds-split ds-section"><div><h2 class="ds-title">What MeshProof checks</h2>
<p class="ds-lede">The {link(m['source'], 'local prototype')} lets buyers pick a seller by price or speed, cap each job and check the output hash against a payment receipt. Redemption costs {m['feePct']}%. A registered model hash alone cannot tell you which model wrote the answer.</p></div>
<div><h2 class="ds-title">Where live services lead</h2>
<p class="ds-lede">OpenRouter has a live catalog. AntSeed records live USDC settlements. Venice offers encrypted inference on selected models. MeshProof runs one small local model alongside simulated listings, so it has no market price or live quality ranking.</p></div></section>
<section class="ds-section" id="tracked"><div class="ds-split"><div><h2 class="ds-title">Tracked competitors</h2>
<p>Each date marks our last review of the evidence. Open a row for fees, benefits, risks and sources. Risks are our assessment.</p></div>
<label hidden>Find a provider or feature<input class="input" type="search" placeholder="Try AntSeed or caching"></label></div>
<p role="status" hidden>No matches. Clear the search to see every project.</p>"""
    yield from tracker()
    yield '</section>'
    pairs = [(r['model'].split('/')[1], ' / '.join(f'{x:g}' for x in r['listUSD']),
              ' / '.join(f'{x:.3f}' for x in r['offerUSD'])) for r in quotes + d['crossovers']]
    yield f"""<section class="ds-section ds-split" id="quotes"><div><h2 class="ds-title">Matched prices</h2>
<p class="ds-lede">{stamp}. USD per million uncached input / output tokens, before fees. We matched model IDs after removing the vendor prefix in the {link(d['catalog'], 'OpenRouter catalog')} and the {link(d['market'], 'Surplus market')}. These are quotes before fulfillment.</p>
<p class="ds-lede">The final rows show exceptions from the wider catalog. OpenRouter quoted less for Kimi and GLM input and for Qwen output.</p>
<p class="ds-lede">For Opus, the best offer was {100*(1-best/listed):.1f}% below list. Surplus reported a median discount of {opus['medianDiscountPct']}%.</p></div>
{table('Input and output quotes', ['Model','OpenRouter','Surplus'], pairs)}</section>
<section class="ds-section ds-split" id="settlements"><div><h2 class="ds-title">Who got paid?</h2>
<p class="ds-lede">{link(a['source'], 'AntSeed settlement logs')} for the 24 hours to {day(a['date'])} showed US${a['volumeUSD']:,} across {a['settlements']:,} settlements. Of {a['sellers']} sellers, the top three received {a['topThreePct']}%. Buyers who sent at least {a['thresholdPct']}% of their spending to one seller accounted for {a['loyalPct']}% of volume. We estimate Super Seeder buyers paid {esc(a['estimatedRange'])} of Venice list prices by model, based on inferred log fields.</p></div>
<div><h2 class="ds-title">Whose traffic?</h2><p class="ds-lede">On {day(t['date'])}, {link(t['source'], 'Surplus estimated')} it handled about one in {t['oneIn']} tokens worldwide ({100/t['oneIn']:.2f}%). Its share relative to OpenRouter remains unknown. That calculation requires both volumes over the same period.</p></div></section>"""
    quota = []
    for r in d['quota']:
        before, after = r['weeklyPct']
        cost = d['monthlyCAD'] * 12 / 52 * (before - after) / 100
        quota.append((r['model'].split('-')[0].title(), day(r['date']), f"{before}→{after}%", f"{r['tokens']:,}", f"{cost*1e6/r['tokens']:.2f}"))
    attempts = [(r['model'], day(r['date']), f"{r['passed']}/{r['tried']}", f"{r['totalUSD']/r['tried']:.4f}",
                 f"{r['medianSeconds']:.1f} s") for r in d['attempts']]
    yield f"""<section class="ds-section ds-split"><div><h2 class="ds-title">Subscription value</h2>
<p class="ds-lede">We converted CA${d['monthlyCAD']} per month for Google AI Pro to a weekly price, multiplied by the share of weekly quota used and divided by input plus output tokens in millions. Both Gemini 4 runs used medium effort on a shared account. Quota readings are approximate. {link('/dispatchbench/ergo.html#price-sources','Quota notes')}</p></div>
{table('Estimated subscription costs', ['Gemini','Run','Quota','Tokens','CA$/1M'], quota)}</section>
<section class="ds-section ds-split"><div><h2 class="ds-title">Speed and correctness</h2>
<p class="ds-lede">{link(d['bench'],'DispatchBench')} first attempts on the same Python problems. The rows compare pass rates, mean API cost equivalents in USD and median elapsed time. SubQ matched the other models on passes but took longer. Router quality would require sending the same prompts through each route.</p></div>
{table('First attempts', ['Model','Run','Pass','$/try','Median'], attempts)}</section>"""
    gas = [(k.title(), f'{x:,}', f'{y:,}', f'{100*x/y:.2f}%') for k,(x,y) in m['gas'].items()]
    tasks = ''.join(f'<li><strong>{esc(k)}</strong> — {esc(v)}</li>' for k,v in d['todo'].items())
    yield f"""<section class="ds-section ds-split" id="todo"><div><h2 class="ds-title">Still to research</h2>
<p class="ds-lede">These leads await a full comparison. <a href="data.json">Download the data</a></p></div><ul>{tasks}</ul></section>
<details><summary>MeshProof settlement test</summary>
<p>{esc(m['receiptSource'])} · {day(m['date'])}. We compared batches of {m['batchSize']} against single settlements. Sequential and random describe voucher nonce layouts. The last column divides batch gas by the gas for all single transactions.</p>
{table('Recorded gas units', ['Method','Batch','Singles','Share'], gas)}</details>"""


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--check', action='store_true')
args = parser.parse_args()
before = page.read_text()
head, rest = before.split('<!-- generated -->')
_, tail = rest.split('<!-- /generated -->')
after = head + '<!-- generated -->\n' + '\n'.join(render()) + '\n<!-- /generated -->' + tail
if args.check:
    if before != after:
        raise SystemExit('Run python3 scripts/build_meshproof_competitors.py')
else:
    page.write_text(after)
