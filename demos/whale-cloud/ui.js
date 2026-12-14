// Dock wiring for window.live (contract: scene.js calls mountUI(window.live) once the loop runs).
const $ = id => document.getElementById(id);
const PARAMS = ['tod', 'cover', 'wind', 'bearing'];

export const mountUI = live => {
  const defaults = Object.fromEntries(PARAMS.map(k => [k, live.params[k]]));
  const time = $('time'), play = $('play'), more = $('more'), panel = $('panel'), stats = $('stats');
  time.max = live.T;

  const setPanel = open => { panel.hidden = !open; more.setAttribute('aria-expanded', String(open)); };
  setPanel(!(matchMedia('(max-width: 699px)').matches || matchMedia('(pointer: coarse)').matches));

  const syncPlay = () => {
    play.textContent = live.playing ? 'Pause' : 'Play';
    play.setAttribute('aria-pressed', String(live.playing));
  };
  const syncCam = () => {
    for (const cam of ['orbit', 'fly']) $(cam).setAttribute('aria-pressed', String(live.params.cam === cam));
  };
  const setCam = cam => { live.update({ cam }); syncCam(); };
  const togglePlay = () => { live.setPlay(!live.playing); syncPlay(); };

  for (const k of PARAMS) {
    $(k).value = defaults[k];
    $(k).addEventListener('input', e => live.update({ [k]: +e.target.value }));
  }
  time.addEventListener('input', () => { live.setT(+time.value); syncPlay(); });
  play.addEventListener('click', togglePlay);
  $('orbit').addEventListener('click', () => setCam('orbit'));
  $('fly').addEventListener('click', () => setCam('fly'));
  more.addEventListener('click', () => setPanel(panel.hidden));
  $('reset').addEventListener('click', () => {
    live.resetView();
    live.update({ ...defaults });
    for (const k of PARAMS) $(k).value = defaults[k];
  });

  addEventListener('keydown', e => {
    if (e.key === 'Escape') setPanel(false);
    if (e.target !== document.body) return;
    if (e.key === ' ') { e.preventDefault(); togglePlay(); }
    if (e.key === 'g' || e.key === 'G') setCam(live.params.cam === 'fly' ? 'orbit' : 'fly');
  });

  let lastStats = 0;
  let shown = '';
  live.onFrame = (t, s) => {
    if (document.activeElement !== time) time.value = t;
    const state = [live.playing, live.params.cam, ...PARAMS.map(k => live.params[k])].join();   // a drag in Fly or a live.update() elsewhere moves the scene, so the controls follow it
    if (state !== shown) {
      shown = state; syncPlay(); syncCam();
      for (const k of PARAMS) if (document.activeElement !== $(k)) $(k).value = live.params[k];
    }
    const now = performance.now();
    if (now - lastStats < 500) return;
    lastStats = now;
    stats.textContent = `Quality auto · ${Math.round(s.fps)} fps · ${Math.round(s.scale * 100)}%`;
  };
  syncPlay(); syncCam();
};
