// Draw the cut: sorted bars (HTML, so they reflow at 390) for ranked rows, an SVG line chart when rows are days.
export const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const color = i => `var(--series-${i + 1})`; // 1 to 4, and 5 for Other
const legend = names => (names.length > 1 ? `<ul class="xb-legend">${names.map((n, k) => `<li><i style="background:${color(n === 'Other' ? 4 : k)}"></i>${esc(n || '(none)')}</li>`).join('')}</ul>` : '');

export function formatValue(v, fmt) {
  if (v == null) return '—';
  switch (fmt) {
    case 'int': return Math.round(v).toLocaleString('en-US');
    case 'pct': return (v * 100).toFixed(1) + '%';
    case 'usd': return '$' + v.toLocaleString('en-US', v && v < 0.1 ? { maximumSignificantDigits: 2 } : { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    case 'compact': return v >= 1e9 ? (v / 1e9).toFixed(2) + 'B' : v >= 1e6 ? (v / 1e6).toFixed(1) + 'M' : v >= 1e3 ? (v / 1e3).toFixed(1) + 'K' : String(Math.round(v));
    case 'hours': return v.toFixed(1) + ' h';
    case 'tps': return v.toFixed(1) + ' tok/s';
    case 'price': return '$' + v.toFixed(2);
    default: return String(v);
  }
}

// items: [{label, value, n, parts}]; parts follow the order of names, scaled to the largest value (shares use 0-100%).
export function drawBars(el, items, { fmt, of, names }) {
  const max = fmt === 'pct' ? 1 : Math.max(0, ...items.map(i => i.value ?? 0));
  const seg = (v, k, title) => (max && v > 0 ? `<span class="xb-seg" style="width:${(v / max) * 100}%;background:${color(k)}" title="${esc(title)}: ${formatValue(v, fmt)}"></span>` : '');
  const bars = i => (names.length ? i.parts.map((v, k) => seg(v, names[k] === 'Other' ? 4 : k, `${i.label} · ${names[k] || '(none)'}`)).join('') : seg(i.value, 0, of ? `${i.label}, ${formatValue(i.n, 'int')} ${of.toLowerCase()}` : i.label));
  el.innerHTML = legend(names) + `<ol class="xb" aria-label="Chart">${items.map(i => `<li class="xb-row"><span class="xb-label">${esc(i.label)}</span><span class="xb-track">${bars(i)}</span><span class="xb-val">${formatValue(i.value, fmt)}</span></li>`).join('')}</ol>`;
}

// A round step that gives three to five gridlines; whole numbers for counts.
const niceStep = (max, fmt) => {
  const raw = max / 4, p = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].find(s => s * p >= raw * (1 - 1e-9)) * p;
  return fmt === 'int' ? Math.max(1, Math.ceil(step)) : step;
};

// series: [{name, points: [{x, value}]}] with x a day, in order.
export function drawLines(el, xs, series, fmt) {
  const w = Math.max(300, el.clientWidth || 600), h = 260, m = { l: 56, r: 24, t: 12, b: 30 };
  const all = series.flatMap(s => s.points.map(p => p.value).filter(v => v != null));
  const step = niceStep(Math.max(0, ...all) || 1, fmt), top = step * Math.ceil((Math.max(0, ...all) || 1) / step - 1e-9);
  const x = i => m.l + (xs.length > 1 ? (i / (xs.length - 1)) * (w - m.l - m.r) : (w - m.l - m.r) / 2);
  const y = v => h - m.b - ((v ?? 0) / top) * (h - m.t - m.b);
  const ticks = Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step);
  const idx = new Map(xs.map((d, i) => [d, i]));
  const every = Math.ceil(xs.length / 6);
  const grid = ticks.map(t => `<line x1="${m.l}" x2="${w - m.r}" y1="${y(t)}" y2="${y(t)}" class="ln-grid"/><text x="${m.l - 6}" y="${y(t) + 4}" text-anchor="end" class="ln-tick">${esc(formatValue(t, fmt))}</text>`).join('');
  const dates = xs.map((d, i) => ((i % every === 0 && xs.length - 1 - i >= every / 2) || i === xs.length - 1 ? `<text x="${x(i)}" y="${h - 8}" text-anchor="middle" class="ln-tick">${esc(d.slice(5))}</text>` : '')).join('');
  const lines = series.map((s, k) => {
    const pts = s.points.filter(p => p.value != null).map(p => ({ ...p, px: x(idx.get(p.x)), py: y(p.value) }));
    const path = pts.length > 1 ? `<polyline points="${pts.map(p => `${p.px},${p.py}`).join(' ')}" fill="none" style="stroke:${color(k)}" stroke-width="2"/>` : '';
    const dots = pts.map(p => `<circle cx="${p.px}" cy="${p.py}" r="4" style="fill:${color(k)}"><title>${esc(p.x)} · ${esc(s.name)}: ${esc(formatValue(p.value, fmt))}</title></circle>`).join('');
    return path + dots;
  }).join('');
  el.innerHTML = `${legend(series.map(s => s.name))}<svg viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="Line chart by day">${grid}${dates}${lines}</svg>`;
}
