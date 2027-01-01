#!/usr/bin/env python3 -I
"""Read today's public model prices into research/data/prices.csv, the one price table every page reads.

usage: prices.py read            fetch every source once and append one dated row per price
       prices.py apply           copy the latest prices into research/meshproof/data.json (routers and MeshProof pages)
Rows are only appended, so the file is also the price history. USD per 1M tokens.
Market pages need a browser: they are read with the host's blood-read command."""
import csv
import datetime as dt
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from safe_write import check_input, read_rows, write_text  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
CSV, PAGE = REPO / 'research/data/prices.csv', REPO / 'research/meshproof/data.json'
COLS = ['read_utc', 'service', 'model', 'kind', 'in_usd', 'out_usd', 'cached_in_usd', 'median_discount_pct', 'offers', 'sellers', 'source']
KIMI = 'moonshotai/kimi-k3.1-pro'
# models followed on both OpenRouter (list price) and the Surplus market (best offer)
MODELS = [KIMI, 'anthropic/claude-opus-5.6', 'anthropic/claude-opus-5.5', 'anthropic/claude-sonnet-5.6', 'anthropic/claude-sonnet-5.5', 'anthropic/claude-haiku-5.5',
          'openai/gpt-6.3-astra', 'openai/gpt-6.2-sol', 'google/gemini-4-neon', 'google/gemini-4-argon',
          'qwen/qwen4-35b-a3b', 'z-ai/glm-5.2', 'deepseek/deepseek-v4.1-flash-1214']
SCAPE = 'https://llmscape.com/models/moonshotai/kimi-k3.1-pro/'
# LLMSCAPE's name for a gateway -> the name on our pages, for services whose own price page is not read below
FROM_SCAPE = {'Requesty': 'Requesty', 'Together AI': 'Together AI', 'SayGM': 'SayGM', 'Cheaper Inference': 'Cheaper Inference', 'NanoGPT': 'NanoGPT',
              'RouterPlus': 'RouterPlus', 'Inference.net': 'Inference.net / Kuzco', 'Baseten': 'Baseten', 'Architect': 'Architect Inference',
              'OrcaRouter': 'OrcaRouter', 'Hopscotch': 'Hopscotch', 'Ramp Router': 'Ramp Router', 'OpenGateway': 'OpenGateway', 'Prime Intellect': 'Prime Intellect'}


def get(url):
    time.sleep(1)
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60) as r:
        return r.read().decode('utf-8', 'replace')


def browse(url):
    time.sleep(1)
    return subprocess.run(['blood-read', url], capture_output=True, text=True, timeout=180, check=True).stdout


def words(text):
    text = re.sub(r'<(script|style).*?</\1>', ' ', text, flags=re.S)
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>|\*\*', ' ', text))


def now():
    return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')


def one(pattern, text, what):
    m = re.search(pattern, text, re.S)
    if not m:
        raise ValueError(f'{what}: price not found, the page changed')
    return m.groups()


def openrouter():
    url = 'https://openrouter.ai/api/v1/models'
    by = {m['id']: m['pricing'] for m in json.loads(get(url))['data']}
    for model in MODELS:
        p = by.get(model)
        if p:
            yield 'OpenRouter', model, 'list', *(round(float(p[k]) * 1e6, 6) if p.get(k) else '' for k in ('prompt', 'completion', 'input_cache_read')), '', '', '', url


def surplus(page=browse):
    for model in MODELS:
        url = 'https://www.surplusintelligence.ai/markets/' + model.split('/')[1]
        t = words(page(url))
        i, o, c = one(r'Best price now \$([\d.]+) / \$([\d.]+)(?: \$([\d.]+) cached)?', t, url)
        med, offers, sellers = one(r'Median live (\d+)%.*? (\d+) offers from (\d+) sellers', t, url)
        yield 'Surplus', model, 'best offer', i, o, c or '', med, offers, sellers, url


def scape(page=browse):
    rows = dict((name, (i, o)) for name, i, o in re.findall(r'^\| \[([^\]]+)\][^|]*\|[^|]*\|[^|]*\|[^|]*\| \$([\d.]+) \| \$([\d.]+) \|', page(SCAPE), re.M))
    for theirs, ours in FROM_SCAPE.items():
        if theirs in rows:
            yield ours, KIMI, 'list', *rows[theirs], '', '', '', '', SCAPE


def own_pages():
    """Services that publish their own price for the matched model."""
    url = 'https://api.venice.ai/api/v1/models'
    p = next(m for m in json.loads(get(url))['data'] if m['id'] == 'kimi-k3-1-pro')['model_spec']['pricing']
    yield 'Venice', KIMI, 'list', p['input']['usd'], p['output']['usd'], p['cache_input']['usd'], '', '', '', url
    url = 'https://ai-gateway.vercel.sh/v1/models'
    p = next(m for m in json.loads(get(url))['data'] if m['id'] == KIMI)['pricing']
    yield 'Vercel AI Gateway', KIMI, 'list', *(round(float(p[k]) * 1e6, 6) for k in ('input', 'output', 'input_cache_read')), '', '', '', url
    for name, url, pattern in [
            ('ClawRouter', 'https://blockrun.ai/api/v1/models', r'"id":"moonshot/kimi-k3\.1-pro".*?"pricing":\{"input":([\d.]+),"output":([\d.]+),.*?"cache_read":([\d.]+)'),
            ('OpenCheap', 'https://opencheap.si/llms.txt', r'\[Kimi K3\.1 Pro\]\([^)]*\): \$([\d.]+) / \$([\d.]+) per 1M()'),
            ('LLM Gateway', 'https://llmgateway.io/models/kimi-k3.1-pro', r'starts at \$([\d.]+) per 1M input tokens and \$([\d.]+) per 1M output tokens.*?Cached input starts at \$([\d.]+)'),
            ('Morph', 'https://www.morphllm.com/pricing.md', r'`morph-kimik31` \| ([\d.]+) \| ([\d.]+) \|.*?Kimi K3\.1 Pro cached input: \$([\d.]+)'),
            ('Lyber', 'https://www.lyber.ai/', r'kimi-k31-pro-abliterated \$ ([\d.]+) / \$ ([\d.]+)()'),
            ('Sail', 'https://docs.sailresearch.com/pricing', r'moonshotai/Kimi-K3\.1-Pro\s+Default \(ASAP\)\s+\$ ([\d.]+)\s+\$ ([\d.]+)\s+\$ ([\d.]+)'),
    ]:
        t = get(url)
        a, b, c = one(pattern, words(t) if name in ('LLM Gateway', 'Lyber', 'Sail') else t, url)
        yield name, KIMI, 'list', a, *((c, b) if name == 'Sail' else (b, c)), '', '', '', url   # Sail lists input, cached, output


def read():
    rows, failed = [], []
    for source in (openrouter, scape, own_pages, surplus):
        try:
            for r in source():
                rows.append([now(), *r])
        except Exception as e:   # one changed page must not lose the others' prices
            failed.append(f'{source.__name__}: {e}')
    old = read_rows(CSV) if CSV.exists() else []
    lines = [COLS] + [[r[c] for c in COLS] for r in old] + [[str(x) for x in r] for r in rows]
    write_text(CSV, ''.join(','.join(line) + '\n' for line in lines))
    print(f'{len(rows)} prices added')
    for f in failed:
        print('FAILED', f)
    return 1 if failed else 0


def latest():
    out = {}
    for r in read_rows(CSV):
        k = r['service'], r['model']
        if k not in out or r['read_utc'] >= out[k]['read_utc']:
            out[k] = r
    return out


def apply():
    data, last = json.loads(check_input(PAGE).read_text()), latest()
    pair = lambda r: [float(r['in_usd']), float(r['out_usd'])]
    for p in data['projects']:
        r = last.get((p['name'], KIMI))
        if r:
            i, o = pair(r)
            p['price'] = {**{k: v for k, v in (p.get('price') or {}).items() if k == 'variant'}, 'in': i, 'out': o,
                          'date': r['read_utc'][:10], 'time': r['read_utc'][11:16], 'src': r['source'], 'currency': 'USD'}
    known = {row['model'] for key in ('prices', 'crossovers') for row in data[key]}
    data['prices'] += [{'model': m} for m in MODELS if m not in known and ('OpenRouter', m) in last and ('Surplus', m) in last]
    for key in ('prices', 'crossovers'):
        for row in data[key]:
            if ('OpenRouter', row['model']) not in last or ('Surplus', row['model']) not in last:
                continue
            a, b = last[('OpenRouter', row['model'])], last[('Surplus', row['model'])]
            row.update(listUSD=pair(a), offerUSD=pair(b), medianDiscountPct=float(b['median_discount_pct']), offers=int(b['offers']), sellers=int(b['sellers']))
    data['catalogUTC'] = last[('Surplus', KIMI)]['read_utc'].replace('T', ' ').rstrip('Z')
    offers = [r for r in read_rows(CSV) if r['service'] == 'Surplus']
    today = max(r['read_utc'] for r in offers)[:10]
    before = max((r for r in offers if r['model'] == 'anthropic/claude-opus-5.5' and r['read_utc'][:10] < today), key=lambda r: r['read_utc'])
    data['earlierUTC'], data['earlierOpusUSD'] = before['read_utc'].replace('T', ' ').rstrip('Z'), pair(before)
    # offers move within minutes, so the page shows the range over the last seven days of reads
    week = (dt.date.fromisoformat(today) - dt.timedelta(days=6)).isoformat()
    data['matched']['reads'] = [{'utc': r['read_utc'], 'usd': pair(r)} for r in offers if r['model'] == KIMI and r['read_utc'][:10] >= week]
    write_text(PAGE, json.dumps(data, indent=1, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    if sys.argv[1:] == ['read']:
        sys.exit(read())
    if sys.argv[1:] == ['apply']:
        sys.exit(apply())
    sys.exit(__doc__)
