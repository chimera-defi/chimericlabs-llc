// The scene owns the breach clock and camera. The dock owns the visible daylight clock.
const $ = id => document.getElementById(id);
const modes = ['orbit', 'sun', 'fly'];
const keyed = { azimuth: null, elevation: null };
const wrap = a => a - 360 * Math.floor((a + 180) / 360);
const smooth = t => t * t * (3 - 2 * t);

// Mirror scene.js TOD directions while the renderer is following its colour keys.
const directions = [[0, -70, 5], [.33, -105, 22], [.67, 0, 7], [1, 0, 13], [4 / 3, -70, 5]];
function angles({ tod, bearing, azimuth, elevation }) {
  const i = tod <= .33 ? 0 : tod <= .67 ? 1 : tod <= 1 ? 2 : 3;
  const [a, x, y] = directions[i], [b, u, v] = directions[i + 1];
  const k = smooth((tod - a) / (b - a));
  return [azimuth ?? wrap(x + (u - x) * k + (bearing ?? 0)), elevation ?? (y + (v - y) * k)];
}

export const mountUI = live => {
  const p = live.params, canvas = $('out'), time = $('time'), play = $('play'), more = $('more'), panel = $('panel');
  const defaults = { ...keyed, tod: p.tod, cover: p.cover, wind: p.wind, bearing: p.bearing ?? 0,
    cam: 'orbit', cut: 0, nightBlend: null, auroraGain: null };
  let sun = false, cycling = false, last = null;
  time.max = live.T;
  const setPanel = open => { panel.hidden = !open; more.setAttribute('aria-expanded', open); };
  setPanel(false);

  function sync() {
    play.textContent = live.playing ? 'Pause' : 'Play';
    play.setAttribute('aria-pressed', live.playing);
    $('cycle').setAttribute('aria-pressed', cycling);
    const mode = sun ? 'sun' : p.cam;
    for (const id of modes) $(id).setAttribute('aria-pressed', mode === id);
    $('hint').textContent = sun ? 'Drag to move the sun · pinch or scroll to zoom' : 'Drag to orbit · pinch or scroll to zoom · G flies';
    for (const id of ['cover', 'wind', 'cut']) $(id).value = p[id] ?? 0;
    $('section').value = Math.round((p.cut ?? 0) * 100) + '%';
    syncLight();
  }
  function syncLight() {
    $('tod').value = Math.min(1, p.tod);
    const [az, el] = angles(p);
    for (const [id, out, value] of [['azimuth', 'az', az], ['elevation', 'el', el]]) {
      $(id).value = value;
      const degrees = $(id).value + '°';
      if ($(out).value !== degrees) {
        $(out).value = degrees;
        $(id).setAttribute('aria-valuetext', degrees);
      }
    }
  }

  // 48 seconds to night, then 16 seconds back to dawn. The breach may wrap or seek independently.
  function daylight(tod) {
    const nightBlend = tod > 1 ? 1 - smooth((tod - 1) * 3) : smooth(Math.max(0, (tod - .67) / .33));
    live.update({ ...keyed, tod, nightBlend, auroraGain: 1 + 1.5 * nightBlend });
  }
  function advance(now) {
    if (cycling && live.playing && !document.hidden) {
      if (last !== null) {
        daylight((p.tod + (now - last) / 48000) % (4 / 3));
      }
      last = now;
    } else last = null;
  }
  document.addEventListener('visibilitychange', () => { last = null; });
  $('cycle').onclick = () => {
    cycling = !cycling;
    if (cycling) {
      daylight(p.tod);
      live.setPlay(true);
    }
    last = cycling ? performance.now() : null;
    sync();
  };
  function manual() { cycling = false; last = null; }
  $('tod').oninput = e => { manual(); daylight(+e.target.value); sync(); };
  for (const id of ['azimuth', 'elevation', 'cover', 'wind', 'cut']) {
    $(id).oninput = e => {
      if (id in keyed) manual();
      live.update({ [id]: +e.target.value });
      sync();
    };
  }

  // Let the scene capture and release pointers and handle pinch. Intercept only single-finger travel.
  const points = new Map();
  canvas.addEventListener('pointerdown', e => points.set(e.pointerId, e), true);
  for (const type of ['pointerup', 'pointercancel', 'lostpointercapture'])
    canvas.addEventListener(type, e => points.delete(e.pointerId), true);
  canvas.addEventListener('pointermove', e => {
    const prev = points.get(e.pointerId);
    if (!prev) return;
    points.set(e.pointerId, e);
    if (!sun || points.size !== 1) return;
    e.stopImmediatePropagation();
    const dx = e.clientX - prev.clientX, dy = prev.clientY - e.clientY;
    if (!dx && !dy) return;
    manual();
    const [az, el] = angles(p);
    live.update({ azimuth: wrap(az + dx * 360 / canvas.clientWidth),
      elevation: Math.max(-35, Math.min(89, el + dy * 124 / canvas.clientHeight)) });
    sync();
  }, true);

  const setCam = mode => {
    sun = mode === 'sun';
    live.update({ cam: sun ? 'orbit' : mode });
    sync();
  };
  for (const id of modes) $(id).onclick = () => setCam(id);
  play.onclick = () => { live.setPlay(!live.playing); last = live.playing ? performance.now() : null; sync(); };
  time.oninput = () => { live.setT(+time.value); last = null; sync(); };
  more.onclick = () => setPanel(panel.hidden);
  $('reset').onclick = () => {
    manual(); sun = false;
    live.resetView();
    live.update({ ...defaults });
    sync();
  };
  addEventListener('keydown', e => {
    if (e.key === 'Escape' && !panel.hidden) { setPanel(false); more.focus(); }
    if (e.target !== document.body) return;
    if (e.key === ' ') { e.preventDefault(); play.click(); }
    if (e.key === 'g' || e.key === 'G') setCam(p.cam === 'fly' ? 'orbit' : 'fly');
  });

  let lastStats = 0, shown = '', light = '';
  live.onFrame = (t, s) => {
    const now = performance.now();
    advance(now);
    if (live.playing || document.activeElement !== time) time.value = t;
    const state = [live.playing, p.cam, p.cut, p.cover, p.wind].join();
    const current = [p.tod, p.azimuth, p.elevation, p.bearing].join();
    if (current !== light) { light = current; syncLight(); }
    if (state !== shown) { shown = state; sync(); }
    if (now - lastStats < 500) return;
    lastStats = now;
    $('stats').textContent = `Quality auto · ${Math.round(s.fps)} fps · ${Math.round(s.scale * 100)}%`;
  };
  sync();
};
