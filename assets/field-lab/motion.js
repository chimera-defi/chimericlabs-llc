/* Field Lab v3 telemetry band */
const root = document.documentElement;
const reduce = matchMedia('(prefers-reduced-motion: reduce)');

// Particle field: mint squares drift right; ~14% are hot accent squares with a pulsing ring.
const cv = document.querySelector('.site-band canvas');
const cx = cv?.getContext('2d');
if (cv && cx && cv.parentElement) {
  const token = (name) => getComputedStyle(root).getPropertyValue(name).trim();
  let ps, W, H, col, last = 0, raf = 0, timer, paused = false;

  const size = () => {
    const ratio = Number.isFinite(devicePixelRatio) && devicePixelRatio > 0 ? devicePixelRatio : 1;
    const dpr = Math.min(ratio, 2), r = cv.getBoundingClientRect();
    const w = Number.isFinite(r.width) && r.width > 0 ? r.width : 0;
    const h = Number.isFinite(r.height) && r.height > 0 ? r.height : 0;
    if (w <= 0 || h <= 0) return;
    W = w; H = h;
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    cx.setTransform(dpr, 0, 0, dpr, 0, 0);
    col = { mint: token('--band-mint'), acc: token('--accent'), line: token('--band-line') };
    ps = Array.from({ length: Math.max(40, Math.min(150, Math.round(W * H / 7000))) }, () => ({
      x: Math.random() * W, y: Math.random() * H, vx: 12 + Math.random() * 38,
      s: 2 + Math.floor(Math.random() * 3), hot: Math.random() < .14, ph: Math.random() * 6,
    }));
  };

  const draw = (t) => {
    if (!ps) return;
    cx.clearRect(0, 0, W, H);
    cx.globalAlpha = .28; cx.fillStyle = col.line;
    for (let x = 0; x < W; x += 80) cx.fillRect(x, 0, 1, H);
    for (const { x, y, s, hot, ph } of ps) {
      cx.fillStyle = hot ? col.acc : col.mint; cx.globalAlpha = hot ? 1 : .75;
      cx.fillRect(x, y, s, s);
      if (!hot) continue;
      const k = (Math.sin(t / 500 + ph) + 1) / 2, r = 4 + k * 10;
      cx.globalAlpha = .55 * (1 - k); cx.strokeStyle = col.acc;
      cx.strokeRect(x + s / 2 - r, y + s / 2 - r, r * 2, r * 2);
    }
    cx.globalAlpha = 1;
  };

  const step = (t) => {
    const dt = Math.min(.05, (t - last) / 1000);
    last = t;
    for (const p of ps) if ((p.x += p.vx * dt) > W + 60) [p.x, p.y] = [-10, Math.random() * H];
    draw(t); raf = requestAnimationFrame(step);
  };

  let armed = false;
  const arm = () => {
    if (armed || !ps) return;
    armed = true;
    // The control exists only with the canvas: without JS there is no motion to pause.
    const control = document.createElement('button');
    control.type = 'button';
    control.className = 'band-motion';
    control.hidden = reduce.matches;
    control.setAttribute('aria-label', 'Pause motion');
    cv.parentElement.append(control);

    draw(0);
    const sync = () => {
      cancelAnimationFrame(raf);
      control.hidden = reduce.matches;
      if (!visible || document.hidden || !ps) return;
      if (dirty) { dirty = false; draw(performance.now()); }
      if (reduce.matches || paused) return;
      last = performance.now();
      raf = requestAnimationFrame(step);
    };
    control.addEventListener('click', () => {
      paused = !paused;
      control.classList.toggle('paused', paused);
      control.setAttribute('aria-label', paused ? 'Play motion' : 'Pause motion');
      sync();
    });
    new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      sync();
    }).observe(cv.parentElement);
    document.addEventListener('visibilitychange', sync);
    reduce.addEventListener('change', sync);
  };
  let visible = false, dirty = false;
  size(); arm();
  addEventListener('resize', () => { clearTimeout(timer); timer = setTimeout(() => { size(); arm(); draw(performance.now()); }, 150); });
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
    col = { mint: token('--band-mint'), acc: token('--accent'), line: token('--band-line') };
    if (visible && !document.hidden) draw(performance.now());
    else dirty = true;
  });
}
