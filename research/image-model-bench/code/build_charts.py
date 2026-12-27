"""Builds the charts for both bench pages (inline SVG with hover tooltips) and models.json/csv.
Run: python3 build_charts.py  -> writes charts.fragment.txt here (image charts), ../../video-model-bench/code/charts.fragment.txt (video charts),
and models.json, models.csv here (image and video rows in one file, the format film-kit reads)."""
import json, csv, html, io, os, re, sys
here = os.path.dirname(os.path.abspath(__file__))
vhere = os.path.join(here, '..', '..', 'video-model-bench', 'code')
sys.path.insert(0, os.path.abspath(os.path.join(here, '..', '..', '..', 'scripts')))
from safe_write import check_input, write_text  # noqa: E402
S = json.load(check_input(os.path.join(here, 'scores.json')).open())
R = json.load(check_input(os.path.join(here, 'results2.json')).open())
R3 = [r for fn in ('results3.json', 'results4.json', 'results5.json', 'results6.json') for r in json.load(check_input(os.path.join(here, fn)).open())]
import collections
cost = collections.defaultdict(list)
for r in R + R3:
    if r.get('cost'): cost[r['model']].append(r['cost'])
import statistics
secs = collections.defaultdict(list)
for fn in ('results.json', 'results2.json', 'results3.json', 'results4.json', 'results5.json', 'results6.json'):
    for r in json.load(check_input(os.path.join(here, fn)).open()):
        if r.get('status') == 'completed' and r.get('seconds'): secs[r['model']].append(r['seconds'])
VR = collections.defaultdict(list)
for r in json.load(check_input(os.path.join(vhere, 'video_results.json')).open()):
    if r.get('status') == 'completed': VR[r['model']].append(r['latency_s'])
cols = S['pass2_score_columns']
img = []
for m, sc in S['pass2_scores'].items():
    c = cost[m]; q = sum(sc) / len(sc)
    rep = [v for p in S['repeat'].values() for k, v in p.items() if k == m]
    extra = [S['single'][k][m] for k in ('cine', 'pair') if m in S['single'][k]]
    img.append(dict(kind='image', model=m, secs=round(statistics.median(secs[m]), 1), secs_n=len(secs[m]), cost=round(sum(c) / len(c), 4), unit='per image', quality=round(q, 2),
                    detail={k: v for k, v in zip(cols, sc)}, pass3=(dict(repeat_runs=rep, cine_pair=extra) if rep else None)))
# ChatGPT Instant: plan-priced browser lane, speed measured (13 keyframes, median 70 s), cost = $20/(n*30) at n=50/day, never scored
instant = dict(kind='image', model='ChatGPT Instant', secs=70.0, secs_n=13, cost=round(20 / (50 * 30), 4), unit='per image (model: $20 / (50 per day x 30))', quality=None, detail={}, unscored=True)
# video: scores 0-5 in half steps by one reviewer from the 4-frame strips and the clips; see the video bench verdict
V = json.load(check_input(os.path.join(vhere, 'video_scores.json')).open())['models']
vid = []
for v in V:
    t = VR[v.get('results_name', v['model'])]
    vid.append(dict(kind='video', model=v['model'], secs=round(statistics.median(t), 1), secs_n=len(t), cost=round(v['usd_per_clip'] / v['clip_seconds'], 4), unit='per second',
                    cost_per_clip=v['usd_per_clip'], seconds=v['clip_seconds'], quality=round((v['identity'] + v['motion'] + v['clean']) / 3, 2),
                    detail=dict(identity=v['identity'], motion=v['motion'], clean=v['clean']), note=v['note']))
write_text(os.path.join(here, 'models.json'), json.dumps(dict(image=img + [instant], video=vid), indent=1))
buf = io.StringIO()
w = csv.writer(buf); w.writerow(['kind', 'model', 'usd_per_unit', 'unit', 'quality_0_5', 'median_seconds', 'runs_timed', 'detail'])
for d in img + [instant] + vid: w.writerow([d['kind'], d['model'], d['cost'], d['unit'], '' if d['quality'] is None else d['quality'], d['secs'], d['secs_n'], json.dumps(d['detail'])])
write_text(os.path.join(here, 'models.csv'), buf.getvalue())

import math
# maker, for the explorer's "Colour by" select
def family(m):
    for k, f in (('gpt-', 'openai'), ('ChatGPT', 'openai'), ('flux', 'bfl'), ('kling', 'kling'), ('wan', 'alibaba'), ('qwen', 'alibaba'), ('seed', 'bytedance'), ('veo', 'google'), ('Hailuo', 'minimax'), ('hy-', 'tencent')):
        if k in m: return f
    return 'other'

def frontier2(pts, xk, yk, ylog):
    if not ylog: 
        pts = sorted(pts, key=lambda p: (p[xk], -p[yk])); best = -1; out = []; lastx = None
        for p in pts:
            if p[yk] > best or (p[yk] == best and p[xk] == lastx): out.append(p['model']); lastx = p[xk]
            best = max(best, p[yk])
        return set(out)
    # both lower-is-better (cost vs seconds): keep points no other point beats on both
    return {p['model'] for p in pts if not any(q is not p and q[xk] <= p[xk] and q[yk] <= p[yk] and (q[xk] < p[xk] or q[yk] < p[yk]) for q in pts)}

PLAIN = {'emotion_faces': 'faces', 'text_free': 'no stray text', 'edge_alpha': 'clean edges'}  # reader-facing names for the score columns

def chart(pts, cid, xlab, ylab, xt, ylo, yhi, title, desc, xk='cost', yk='quality', xf=lambda t: f'${t:g}', ylog=False, yt=None, size=(900, 540, 70), cls='', near=15, radii=(9, 7), step=False):
    (W, H, L), Rr, T, B = size, 24, 24, 64
    xs = [p[xk] for p in pts]; lo, hi = min(xs) * .8, max(xs) * 1.25
    X = lambda v: L + (math.log(v) - math.log(lo)) / (math.log(hi) - math.log(lo)) * (W - L - Rr)
    Y = (lambda v: T + (math.log(yhi) - math.log(v)) / (math.log(yhi) - math.log(ylo)) * (H - T - B)) if ylog else (lambda v: T + (yhi - v) / (yhi - ylo) * (H - T - B))
    fr = frontier2(pts, xk, yk, ylog)
    o = [f'<svg{cls} viewBox="0 0 {W} {H}" role="img" aria-labelledby="{cid}t {cid}d" id="{cid}"><title id="{cid}t">{html.escape(title)}</title><desc id="{cid}d">{html.escape(desc)}</desc>']
    yvals = yt or [ylo + .5 * i for i in range(int((yhi - ylo) / .5) + 1)]
    for v in yvals:
        o.append(f'<line class="pg" x1="{L}" x2="{W-Rr}" y1="{Y(v):.1f}" y2="{Y(v):.1f}"/><text class="pa2" x="{L-10}" y="{Y(v)+5:.1f}" text-anchor="end">{xf(v) if ylog else format(v, "g")}</text>')
    for t in xt:
        o.append(f'<line class="pg" x1="{X(t):.1f}" x2="{X(t):.1f}" y1="{T}" y2="{H-B}"/><text class="pa2" x="{X(t):.1f}" y="{H-B+22}" text-anchor="middle">{xf(t)}</text>')
    o.append(f'<text class="pa2" x="{(L+W-Rr)/2}" y="{H-12}" text-anchor="middle">{xlab}</text><text class="pa2" transform="translate({13 if cls else 18} {(T+H-B)/2}) rotate(-90)" text-anchor="middle">{ylab}</text>')
    fp = sorted([p for p in pts if p['model'] in fr], key=lambda p: p[xk])
    # nudge points that would overlap
    pos = {}
    for p in pts:
        x, y = X(p[xk]), Y(p[yk])
        while any(abs(x - a) < near and abs(y - b) < near for a, b in pos.values()): x += near
        pos[p['model']] = (x, y)
    line = [pos[p['model']] for p in fp]
    if step:  # a staircase from the baseline to the right edge, so a one-model frontier still draws
        line = [(line[0][0], T if ylog else H - B)] + [c for i, (x, y) in enumerate(line) for c in ((x, y), (line[i + 1][0] if i + 1 < len(line) else W - Rr, y))]
    o.append('<polyline class="pf" points="' + ' '.join(f'{x:.1f},{y:.1f}' for x, y in line) + '"/>')
    placed = [(pos[p['model']][0]-11, pos[p['model']][1]-11, pos[p['model']][0]+11, pos[p['model']][1]+11) for p in pts]
    for p in sorted(pts, key=lambda p: p['model'] not in fr):
        x, y = pos[p['model']]; on = p['model'] in fr
        tip = p.get('tip') or f"{p['model']}\n${p['cost']:.4f} {p['unit']}\n{p['secs']:g} s median to finish ({p['secs_n']} runs)\n" + ('quality unscored' if p.get('unscored') else f"quality {p['quality']:.2f} of 5\n" + ', '.join(f'{PLAIN.get(k, k)} {v}' for k, v in p['detail'].items()))
        if p.get('pass3'):
            tip += '\nfirst and second run: ' + ', '.join(f'{a} then {b}' for a, b in p['pass3']['repeat_runs'])
            tip += ''.join(f'\n{k} {v}' for k, v in zip(('wide wolf plate', 'same character'), p['pass3']['cine_pair']))
        if p.get('note'): tip += '\n' + p['note']
        tip += '\n' + ('on the frontier' if on else 'beaten on this chart')
        o.append(f'<circle class="{"pb" if on else "pd"}" cx="{x:.1f}" cy="{y:.1f}" r="{radii[not on]}" tabindex="0" data-model="{html.escape(p["model"])}" data-family="{family(p["model"])}" data-x="{p[xk]:g}" data-y="{p[yk]:g}" data-tip="{html.escape(tip)}" aria-label="{html.escape(tip.replace(chr(10), ", "))}"/>')
        name = p.get('label') or p['model'].replace('gpt-image-', 'gpt-img-') + (' (unscored)' if p.get('unscored') else '')
        w = 7.2 * len(name)
        for dx, dy, anc in ([(12, -10, 'start'), (12, 22, 'start')] if step else []) + [(14, 5, 'start'), (-14, 5, 'end'), (0, -16, 'middle'), (0, 28, 'middle'), (14, -14, 'start'), (-14, 22, 'end'), (14, 22, 'start'), (-14, -14, 'end')] + ([(14, -6, 'start'), (0, 30, 'middle'), (14, 18, 'start'), (14, 34, 'start'), (-14, 34, 'end')] if cls else []):
            lx = x + dx; x0 = lx if anc == 'start' else lx - w if anc == 'end' else lx - w / 2
            box = (x0, y + dy - 12, x0 + w, y + dy + 4)
            if x0 < (L if cls else 4) or x0 + w > W - 4 or box[1] < 2: continue
            if any(not (box[2] < b[0] or box[0] > b[2] or box[3] < b[1] or box[1] > b[3]) for b in placed): continue
            placed.append(box); o.append(f'<text class="{"pl" if on else "pl2"}" data-model="{html.escape(p["model"])}" x="{lx:.1f}" y="{y+dy:.1f}" text-anchor="{anc}">{html.escape(name)}</text>'); break
        else:
            if cls:  # a crowded phone chart: a shorter name, left of the dot, into the tick margin
                short = name.replace('gemini-', '')
                o.append(f'<text class="{"pl" if on else "pl2"}" data-model="{html.escape(p["model"])}" x="{x-10:.1f}" y="{y+22:.1f}" text-anchor="end">{html.escape(short)}</text>')
    o.append('</svg>')
    return '\n'.join(o), len(fr)

fr_img = sorted((p for p in img if p['model'] in frontier2(img, 'cost', 'quality', False)), key=lambda p: (p['cost'], p['model']))
ic, nf = chart(img, 'ci', 'Cost per image (log scale)', 'Quality (mean of 4 scores, 0 to 5)', [.01, .02, .05, .1], 2, 5,
               f'Quality against cost per image for {len(img)} image models',
               'Scored models. Frontier, cheapest first: ' + ', '.join(f"{p['model']} at ${p['cost']:g} scoring {p['quality']:g}" for p in fr_img) + ' (a tie at one price is drawn side by side).')
vc, nv = chart(vid, 'cv', 'Cost per second of video (log scale)', 'Quality (mean of identity, motion, clean; 0 to 5)', [.02, .05, .1], 2, 5,
               f'Quality against cost per second for {len(vid)} video models',
               'Image-to-video test with two start frames. Frontier models are cheapest or best at their price.')
sec_t = lambda t: f'{t:g} s'
isq, n1 = chart(img, 'cis', 'Median seconds to finish (log scale)', 'Quality (mean of 4 scores, 0 to 5)', [10, 20, 40, 60], 2, 5,
                'Quality against seconds per image', 'Quality and median time from submission to task completion for scored image models.', xk='secs', xf=sec_t)
isc, n2 = chart(img + [instant], 'cic', 'Median seconds to finish (log scale)', 'Cost per image', [10, 20, 40, 70], .008, .1,
                'Cost against seconds per image', 'Scored image models plus ChatGPT Instant (unscored, plan-priced cost model at 50 images a day): cost against median time. Lower left is better.', xk='secs', yk='cost', xf=lambda t: f'{t:g}' if t >= 1 else f'${t:g}', ylog=True, yt=[.01, .02, .05, .1])
vsq, n3 = chart(vid, 'cvs', 'Median seconds to finish (log scale)', 'Quality (mean of identity, motion, clean; 0 to 5)', [50, 70, 100, 150, 200], 2, 5,
                'Quality against seconds per clip', 'Video models: median generation time against quality.', xk='secs', xf=sec_t)
vsc, n4 = chart(vid, 'cvc', 'Median seconds to finish (log scale)', 'Cost per second of video', [50, 70, 100, 150, 200], .015, .2,
                'Cost against seconds per clip', 'Video models: cost per second of video against generation time. Lower left is better.', xk='secs', yk='cost', xf=lambda t: f'{t:g}', ylog=True, yt=[.02, .05, .1, .2], step=True)
# second test (25 Nov): score against API cost per usable image, drawn wide and narrow so phone text stays readable
RC = [dict(model=m['model'], label=m['label'], cost=m['usd_per_usable'], quality=m['score'],
           tip=f"{m['model']}\nscore {m['score']:.2f} of 5\n{m['usable']} of {m['images']} images usable\n${m['usd_per_usable']:.4f} per usable image")
      for m in json.load(check_input(os.path.join(here, 'recheck.json')).open())['models'] if m['usd_per_usable']]
rc = [chart(RC, cid, 'API cost per usable image (log scale)', 'Average score (1 to 5)', ticks, 2.5, 4.5, 'Average score against API cost per usable image',
            'Second test. Highest score first: ' + ', '.join(f"{p['model']} {p['quality']:.2f} at ${p['cost']:.4f}" for p in RC) + '.', size=size, cls=f' class="{cls}"', near=near, radii=(8, 6), step=True)[0]
      for cid, cls, size, ticks, near in (('cr', 'wide', (900, 480, 70), [.01, .03, .1, .3, 1], 12), ('crn', 'narrow', (320, 590, 50), [.01, .1, 1], 5))]
write_text(os.path.join(here, 'charts.fragment.txt'), f'<!--image {nf}-->\n{ic}\n<!--image speed-->\n{isq}\n<!--image cost speed-->\n{isc}\n<!--second test, wide then narrow-->\n{rc[0]}\n{rc[1]}\n')
# the video blind test has no data file of its own, so read the ranked table the page shows
page = open(os.path.join(vhere, '..', 'index.html'), encoding='utf-8').read()
ranked = page.split('<table class="table rank">', 1)[1].split('</table>', 1)[0]
BT = []
for row in re.findall(r'<tr[^>]*><th scope="row".*?</tr>', ranked):
    cells = [re.sub(r'<[^>]+>', '', c).strip() for c in re.findall(r'<t[hd][ >].*?</t[hd]>', row)]
    if cells[4].startswith('$'):
        name, score, usable, cost = re.sub(r' (Led the test|Current default)$', '', cells[0]), float(cells[1]), cells[2], float(cells[4].split()[0][1:])
        BT.append(dict(model=name, label=name.replace('-1.2-flash', ''), cost=cost, quality=score, tip=f'{name}\nscore {score:.2f} of 5\n{usable} clips usable\n${cost:.2f} per usable clip'))
bt = [chart(BT, cid, 'API cost per usable clip (log scale)', 'Average score (1 to 5)', [1, 1.5, 2], 2.5, 4, 'Average score against API cost per usable clip',
            'Blind test. ' + ', '.join(f"{p['model']} {p['quality']:.2f} at ${p['cost']:.2f}" for p in BT) + '.', size=size, cls=f' class="{cls}"', near=near, radii=(8, 6), step=True)[0]
      for cid, cls, size, near in (('cb', 'wide', (900, 480, 70), 12), ('cbn', 'narrow', (320, 480, 50), 5))]
write_text(os.path.join(vhere, 'charts.fragment.txt'), f'<!--video {nv}-->\n{vc}\n<!--video speed-->\n{vsq}\n<!--video cost speed-->\n{vsc}\n<!--blind test, wide then narrow-->\n{bt[0]}\n{bt[1]}\n')
print('image frontier', nf, 'video frontier', nv)
