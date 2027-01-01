// The scene owns the breach clock and camera. The dock owns the visible daylight clock.
const $ = id => document.getElementById(id);
const modes = ['orbit', 'sun', 'fly', 'ride'];
const keyed = { azimuth: null, elevation: null };
const wrap = a => a - 360 * Math.floor((a + 180) / 360);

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
    $('hint').textContent = p.cam === 'ride' ? 'Steer ← → · W speeds up · Space jumps' : p.cam === 'fly' ? 'Drag to steer · pinch or scroll to zoom · G orbits' : sun ? 'Drag to move the sun · pinch or scroll to zoom' : 'Drag to orbit · pinch or scroll to zoom · G flies';
    $('touch').hidden = p.cam !== 'ride';
    $('time').disabled = p.cam === 'ride';
    for (const id of ['cover', 'wind', 'cut']) $(id).value = p[id] ?? 0;
    $('section').value = Math.round((p.cut ?? 0) * 100) + '%';
    syncLight();
  }
  function syncLight() {
    $('tod').value = Math.min(1, p.tod);
    for (const [id, out, value] of [['azimuth', 'az', live.azimuth], ['elevation', 'el', live.elevation]]) {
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
    live.update({ ...keyed, tod, nightBlend: null, auroraGain: null });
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
  let sunDrag = false;
  canvas.addEventListener('pointerdown', e => { points.set(e.pointerId, e); sunDrag = sun && points.size === 1; }, true);
  for (const type of ['pointerup', 'pointercancel', 'lostpointercapture'])
    canvas.addEventListener(type, e => { points.delete(e.pointerId); sunDrag = sun && points.size === 1; }, true);
  canvas.addEventListener('pointermove', e => {
    const prev = points.get(e.pointerId);
    if (!prev) return;
    points.set(e.pointerId, e);
    if (!sun || !sunDrag || points.size !== 1) return;
    e.preventDefault();
    const dx = e.clientX - prev.clientX, dy = prev.clientY - e.clientY;
    if (!dx && !dy) return;
    manual();
    live.update({ azimuth: wrap(live.azimuth + dx * 360 / canvas.clientWidth),
      elevation: Math.max(-35, Math.min(89, live.elevation + dy * 124 / canvas.clientHeight)) });
    sync();
  }, true);

  const setCam = mode => {
    if (mode === 'ride' && p.cam === 'ride') mode = 'orbit';
    sun = mode === 'sun';
    if (mode === 'ride') setPanel(false);
    live.update({ cam: sun ? 'orbit' : mode });
    if (mode === 'ride') $('ride').blur();
    sync();
  };
  for (const id of modes) $(id).onclick = () => setCam(id);
  play.onclick = () => {
    if (p.cam === 'ride') return;
    live.setPlay(!live.playing); last = live.playing ? performance.now() : null; sync();
  };
  time.oninput = () => { live.setT(+time.value); last = null; sync(); };
  more.onclick = () => setPanel(panel.hidden);
  $('reset').onclick = () => {
    manual(); sun = false;
    live.resetView();
    live.update({ ...defaults });
    sync();
  };
  addEventListener('keydown', e => {
    if (e.key === ' ' && p.cam !== 'ride' && e.target === document.body) e.preventDefault();
    if (e.repeat) return;
    if (e.key === 'Escape' && !panel.hidden) { setPanel(false); more.focus(); }
    const fly = e.key === 'g' || e.key === 'G';
    if (e.target !== document.body && !(fly && e.target.closest('button'))) return;
    if (e.key === ' ' && p.cam !== 'ride') play.click();
    if (fly) setCam(p.cam === 'fly' ? 'orbit' : 'fly');
  });

  const hold = (id, name) => {
    const b = $(id), release = e => { live.ride.setInput(name, false); e.preventDefault(); };
    b.addEventListener('pointerdown', e => { e.preventDefault(); try { b.setPointerCapture(e.pointerId); } catch {} live.ride.setInput(name, true); });
    for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) b.addEventListener(type, release);
  };
  hold('tleft', 'left'); hold('tright', 'right');
  $('tjump').addEventListener('pointerdown', e => { e.preventDefault(); live.ride.jump(); });
  $('tjump').addEventListener('click', e => { if (!e.detail) live.ride.jump(); });   // keyboard activation

  let lastStats = 0, shown = '', light = '';
  // The only instructions a player sees: the panel is closed during a ride.
  const touchOnly = matchMedia('(max-width: 699px), (pointer: coarse)');
  const rideHint = () => {
    const el = $('ridehint'), on = p.cam === 'ride';
    el.hidden = !on;
    if (!on) return;
    const r = live.ride.state(), touch = touchOnly.matches;
    const text = r.mode === 'ride' ? (touch ? 'Riding! Jump to leave' : 'Riding! Space jumps off · Esc exits')
      : r.mode === 'air' ? 'Hang on…'
      : r.hot && r.mode === 'cruise' ? (touch ? 'Jump now!' : 'Press Space now!')
      : r.cueOn && r.mode === 'cruise' ? 'Steer toward the ring' : touch ? 'Find the whale, then Jump onto its back' : '← → steer · W faster · Space jumps onto the whale';
    if (el.textContent !== text) el.textContent = text;
  };

  live.onFrame = (t, s) => {
    const now = performance.now();
    rideHint();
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
