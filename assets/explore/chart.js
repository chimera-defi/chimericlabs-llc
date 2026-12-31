// Draw the cut: sorted bars (HTML, so they reflow at 390) for ranked rows, an SVG line chart when rows are days.
export const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const color = i => `var(--chart-${(i % 4) + 1})`;

export function formatValue(v, fmt) {
  if (v == null) return fmt === 'usd' ? 'not recorded' : '—';
  switch (fmt) {
    case 'int': return Math.round(v).toLocaleString('en-US');
    case 'pct': return (v * 100).toFixed(1) + '%';
    case 'usd': return '$' + v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    case 'compact': return v >= 1e9 ? (v / 1e9).toFixed(2) + 'B' : v >= 1e6 ? (v / 1e6).toFixed(1) + 'M' : v >= 1e3 ? (v / 1e3).toFixed(1) + 'K' : String(Math.round(v));
    case 'hours': return v.toFixed(1) + ' h';
    case 'tps': return v.toFixed(1) + ' tok/s';
    case 'price': return '$' + v.toFixed(2);
    default: return String(v);
  }
}

// items: [{label, value, parts: [{name, value}]}]; parts stack in order, scaled to the largest value (shares use 0-100%).
export function drawBars(el, items, fmt, stacked, names) {
  const max = fmt === 'pct' ? 1 : Math.max(0, ...items.map(i => i.value ?? 0));
  const scale = v => (max && v != null ? Math.max(0, v / max) * 100 : 0);
  const legend = stacked && names.length ? `<ul class="xb-legend">${names.map((n, i) => `<li><i style="background:${color(i)}"></i>${esc(n)}</li>`).join('')}</ul>` : '';
  el.innerHTML = `<ol class="xb" aria-label="Chart">${items.map(i => {
    const segs = stacked ? i.parts.map((p, k) => `<span class="xb-seg" style="width:${scale(p.value)}%;background:${color(k)}" title="${esc(i.label)} · ${esc(p.name)}: ${formatValue(p.value, fmt)}"></span>`).join('') : `<span class="xb-seg" style="width:${scale(i.value)}%" title="${esc(i.label)}: ${formatValue(i.value, fmt)}"></span>`;
    return `<li class="xb-row"><span class="xb-label">${esc(i.label)}</span><span class="xb-track">${segs}</span><span class="xb-val">${formatValue(i.value, fmt)}</span></li>`;
  }).join('')}</ol>${legend}`;
}

// series: [{name, points: [{x, value}]}] with x a day, in order.
export function drawLines(el, xs, series, fmt) {
  const w = Math.max(300, el.clientWidth || 600), h = 260, m = { l: 56, r: 24, t: 12, b: 30 };
  const all = series.flatMap(s => s.points.map(p => p.value).filter(v => v != null));
  const top = Math.max(0, ...all) || 1;
  const x = i => m.l + (xs.length > 1 ? (i / (xs.length - 1)) * (w - m.l - m.r) : (w - m.l - m.r) / 2);
  const y = v => h - m.b - ((v ?? 0) / top) * (h - m.t - m.b);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map(f => f * top);
  const idx = new Map(xs.map((d, i) => [d, i]));
  const every = Math.ceil(xs.length / 6);
  const grid = ticks.map(t => `<line x1="${m.l}" x2="${w - m.r}" y1="${y(t)}" y2="${y(t)}" class="ln-grid"/><text x="${m.l - 6}" y="${y(t) + 4}" text-anchor="end" class="ln-tick">${esc(formatValue(t, fmt))}</text>`).join('');
  const dates = xs.map((d, i) => (i % every === 0 || i === xs.length - 1 ? `<text x="${x(i)}" y="${h - 8}" text-anchor="middle" class="ln-tick">${esc(d.slice(5))}</text>` : '')).join('');
  const lines = series.map((s, k) => {
    const pts = s.points.filter(p => p.value != null).map(p => ({ ...p, px: x(idx.get(p.x)), py: y(p.value) }));
    const path = pts.length > 1 ? `<polyline points="${pts.map(p => `${p.px},${p.py}`).join(' ')}" fill="none" style="stroke:${color(k)}" stroke-width="2"/>` : '';
    const dots = pts.map(p => `<circle cx="${p.px}" cy="${p.py}" r="4" style="fill:${color(k)}"><title>${esc(p.x)} · ${esc(s.name)}: ${esc(formatValue(p.value, fmt))}</title></circle>`).join('');
    return path + dots;
  }).join('');
  const names = series.map((s, k) => `<li><i style="background:${color(k)}"></i>${esc(s.name)}</li>`).join('');
  el.innerHTML = `<svg viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="Line chart by day">${grid}${dates}${lines}</svg><ul class="xb-legend">${names}</ul>`;
}
