#!/usr/bin/env python3 -I
"""Write research/trading-bot-contract/data.json from the read-only on-chain sweep. No network, no model calls.
usage: trading_bot_export.py ONCHAIN_DIR      (ONCHAIN_DIR = the private research repo's onchain folder, after multiday.py and topfill.py)
Reads multiday.json (one row per 7,200-block window), topfill.json, flows.json, strategy.json and day.json (the studied day, 14 Nov), history.jsonl.
Every number the page shows comes out of this file: build.py renders the page from it and refuses a missing key.
Same shape as research/data/meta.json: top-level generated_at, and a meta block with rows, first, last, sources, method."""
import datetime as dt
import json
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from safe_write import check_input, load_json, refuse_symlinked_parent, write_text  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / 'research/trading-bot-contract/data.json'
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else sys.exit('usage: trading_bot_export.py ONCHAIN_DIR')
now = dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat()
md, top, flows = (load_json(check_input(SRC / n)) for n in ('multiday.json', 'topfill.json', 'flows.json'))
WIN = sorted(md['windows'], key=lambda r: r['blocks'][0])           # oldest first
LATEST = 14                                                          # the headline window: the last 14 days


def boot(xs, reps=100000, seed=1):
    random.seed(seed)
    b = sorted(statistics.mean(random.choices(xs, k=len(xs))) for _ in range(reps))
    return [round(b[int(reps * .025)]), round(b[int(reps * .975) - 1])]


def stats(xs):
    return {'n': len(xs), 'mean': round(statistics.mean(xs)), 'median': round(statistics.median(xs)), 'up': sum(x > 0 for x in xs),
                'total': round(sum(xs)), 'ci95': boot(xs)}


day = lambda r: dt.datetime.strptime(r['utc'][0][:10], '%Y-%m-%d').strftime('%-d %b')
fill = max((r['top_fill'] for r in WIN), key=lambda f: abs(f['gain_h300_detrended']))
assert fill['hash'] == top['hash'], 'topfill.json is for another fill: rerun topfill.py'
rows = []
for r in WIN:
    s = r['split_h300_detrended']
    row = {'day': day(r), 'start_utc': r['utc'][0], 'blocks': r['blocks'], 'all': r['net_detrended_usd']['h300'], 'own': round(s['own_swaps_net_usd']),
               'family': round(s['family_net_usd']), 'outside': round(s['outside_fills_usd']), 'trades': r['trades'], 'volume_usd': r['volume_usd'],
               'family_cost': round(r['family_cost_usd']), 'top_size': r['top_fill']['size_usd']}
    row['all_ex'] = row['all'] - (fill['gain_h300_detrended'] if r['top_fill']['hash'] == fill['hash'] else 0)
    row['outside_ex'] = row['outside'] - (fill['gain_h300_detrended'] if r['top_fill']['hash'] == fill['hash'] else 0)
    row['is_fill_day'] = r['top_fill']['hash'] == fill['hash']
    rows.append(row)


def block(rs):
    return {'days': len(rs), 'first': rs[0]['day'], 'last': rs[-1]['day'],
                'all': stats([r['all'] for r in rs]), 'all_ex': stats([r['all_ex'] for r in rs]),
                'own': stats([r['own'] for r in rs]), 'family': stats([r['family'] for r in rs]), 'family_cost': stats([r['family_cost'] for r in rs]),
                'outside': stats([r['outside'] for r in rs]), 'outside_ex': stats([r['outside_ex'] for r in rs]),
                'has_fill': any(r['is_fill_day'] for r in rs)}


sets = {'latest': block(rows[-LATEST:]), 'all': block(rows)}
sets['all']['top3_share'] = round(100 * sum(sorted((r['all'] for r in rows), reverse=True)[:3]) / sets['all']['all']['total'])
sd = flows
with check_input(SRC / 'history.jsonl').open() as f:
    hist = [json.loads(line) for line in f]
with check_input(SRC / 'raw/creator_txs.jsonl').open() as f:
    dep = json.loads(f.readline())['timestamp'][:10]   # the contract-creation transaction
usd = lambda h: h['tokens_usd'] + h['eth_usd']
lifetime = {'deployed': dt.date.fromisoformat(dep).strftime('%-d %b %Y'), 'first_label': dt.datetime.fromtimestamp(hist[0]['time'], dt.UTC).strftime('%b %Y'),
                'first_usd': round(usd(hist[0])), 'last_label': dt.datetime.fromtimestamp(hist[-1]['time'], dt.UTC).strftime('%-d %b %Y'), 'last_usd': round(usd(hist[-1])),
                'points': len(hist), 'years': round((dt.date.fromisoformat(WIN[0]['utc'][0][:10]) - dt.date.fromisoformat(dep)).days / 365.25, 1)}
curves = [{'min': p['h_min'], 'all': p['usd'], 'lo': p['ci95_hours_usd'][0], 'hi': p['ci95_hours_usd'][1]} for p in sd['net_after_costs_detrended']]
own_pts = sd['curves_detrended']['operator']['points']
own_cost = sd['curves_detrended']['operator']['cost_usd']
for c, o, t in zip(curves, own_pts, sd['net_after_costs']):
    c['own'] = round(o['markout_usd'] - own_cost)
    c['with_trend'] = t['usd']
p5 = next(p for p in own_pts if p['h_min'] == 5)           # its own swaps at 5 min, before tips and gas
own5 = {'gain': p5['markout_usd'], 'lo': p5['ci95_hours_usd'][0], 'hi': p5['ci95_hours_usd'][1], 'cost': own_cost, 'net': round(p5['markout_usd'] - own_cost)}
# the Binance check (strategy.json, 4_cex_lead): WETH/stable swaps only, Binance 1-second price at the trade, stable = 1 USDT
cx = load_json(check_input(SRC / 'strategy.json'))['4_cex_lead']
z = lambda b: b['markout_vs_binance']['+0s']
ow, fam, out = cx['WETH_vs_ETHUSDT_after_costs'], cx['family_WETH_vs_ETHUSDT_after_costs'], cx['outside_WETH_vs_ETHUSDT']
binance = {'own_n': ow['n'], 'own_bp': round(z(ow)['usd_weighted_bp'], 1), 'own_gain': round(z(ow)['usd_total']), 'own_net': round(z(ow)['after_costs_usd_total']),
               'own_cost': round(z(ow)['usd_total'] - z(ow)['after_costs_usd_total']), 'fam_n': fam['n'], 'fam_net': round(z(fam)['after_costs_usd_total']),
               'out_n': out['n'], 'out_share': round(100 * out['share_better_than_binance_at_block_time']), 'out_bp': round(out['gap_bp_usd_weighted'], 1), 'out_gain': round(z(out)['usd_total'])}
dt_ = load_json(check_input(SRC / 'day.json'))['trades']['operator']      # day table: every operator-sent swap, 15-minute prices allowed
daytab = {'txs': dt_['txs'], 'volume': dt_['volume_usd'], 'markout': round(dt_['markout_usd']), 'loss_bp': round(-dt_['markout_bps'], 1), 'ci': [round(x) for x in dt_['markout_ci95']],
              'cost': round(dt_['tips_usd'] + dt_['gas_usd']), 'net': round(dt_['markout_usd'] - dt_['tips_usd'] - dt_['gas_usd'])}
data = {
    'generated_at': now,
    'meta': {'generated_at': now, 'updated': dt.date.today().strftime("%-d %b %Y"), 'rows': len(rows), 'first': WIN[0]['utc'][0][:10], 'last': WIN[-1]['utc'][0][:10],
              'last_block': WIN[-1]['blocks'][1], 'window_blocks': 7200,
              'source': 'Ethereum logs and transactions via public RPC and Blockscout (read-only); prices from DefiLlama 5-minute charts; Binance ETHUSDT klines for the one-fill check',
              'scripts': 'the private research scripts multiday.py, family.py, flows.py, topfill.py; then scripts/data/trading_bot_export.py',
              'method': 'One window = 7,200 blocks (about one day) after the first. Net = value change of every token the bot moved, priced 5 minutes after each trade, '
                     'day trend removed, minus builder tips and gas of the bot and of the firm\'s other contracts. Ranges: bootstrap of days (100,000 resamples, seed 1).'},
    'sets': sets, 'rows': rows,
    'fill': dict(top, gain_share=round(top['gain_defillama_h300_detrended'] / sum(r['all'] for r in rows), 2), label_day=day(next(r for r in WIN if r['top_fill']['hash'] == fill['hash'])), day_all=next(r['all'] for r in rows if r['is_fill_day']), day_ex=next(r['all_ex'] for r in rows if r['is_fill_day'])),
    'lifetime': lifetime,
    'horizons': {h: {'mean': md['summary'][k]['mean'], 'ci95': [round(x) for x in md['summary'][k]['mean_ci95_days']], 'up': md['summary'][k]['days_positive']} for h, k in (('m0', 'net_h0'), ('m60', 'net_h3600'))},
    'studied_day': {'label': next(r['day'] for r in rows if r['blocks'][1] == 26416999), 'trades': sd['net_trades'], 'volume_usd': sd['net_volume_usd'], 'curves': curves, 'own5': own5, 'binance': binance, 'daytab': daytab,
                     'row': next(r for r in rows if r['blocks'][1] == 26416999)},
}
write_text(OUT, json.dumps(data, indent=1) + '\n')
# join the shared data layer (research/data/): one CSV of the daily rows, one "trading_bot" section in meta.json (read-modify-write)
SH = REPO / 'research/data'
if SH.is_dir():
    cols = ['day', 'start_utc', 'all', 'all_ex', 'own', 'family', 'outside', 'trades', 'volume_usd', 'family_cost', 'is_fill_day']
    write_text(SH / 'trading_bot_daily.csv', ','.join(cols) + '\n' + ''.join(','.join(str(r[c]) for c in cols) + '\n' for r in rows))
    mp = SH / 'meta.json'
    if mp.is_symlink():
        sys.exit(f'trading_bot_export: refusing symlinked meta file: {mp}')
    try:
        refuse_symlinked_parent(mp)
    except ValueError as error:
        sys.exit(f'trading_bot_export: {error}')
    meta = load_json(mp) if mp.exists() else {}
    meta['trading_bot'] = {'generated_at': now.replace('+00:00', 'Z'), 'method': data['meta']['method'], 'rows': len(rows), 'source': 'scripts/data/trading_bot_export.py (reads the private research onchain sweep)'}
    write_text(mp, json.dumps(meta, indent=1) + '\n')
print(len(rows), 'windows ->', OUT)
