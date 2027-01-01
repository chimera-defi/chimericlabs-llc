// The children's course of Exit Strategy. Spanish mode plays it; its replay codes (ES0, ES8) work in any language.
// games/split.py puts this file at the top of game.js and adds the calls into it.
const kidMode = {
  on: document.documentElement.lang === 'es',
  clock: 90,      // seconds on the watch; afterwards the ferry still waits
  limit: 150,     // the longest run a replay code may hold
  reach: 3.4,     // how far to the side a friend can be and still hop on
  world: null,    // street measurements, set by the game
  seen: false,

  // Free turbo once the watch is empty and on the last stretch, so every run reaches the ferry.
  rush: t => t.time > kidMode.clock || t.lead.s > kidMode.world().ramp - 110,

  // A gentle pull toward the next friend; over the water, toward the deck.
  help(t) {
    const {ramp, deck, height, ferry, dt, friends} = kidMode.world(), pip = t.lead;
    if (pip.s > ramp && pip.air) {
      const left = (pip.vy + Math.sqrt(Math.max(0, pip.vy ** 2 + 35.8 * (pip.y - height())))) / 17.9;
      if (left < .05) return;
      pip.v += (Math.max(8, (deck.front + deck.length / 2 - pip.s) / left) - pip.v) * .12;
      pip.vx += ((ferry(t.time + left) - pip.x) / left - pip.vx) * .25;
      return;
    }
    const next = friends.findIndex(([x, s], i) => s > pip.s && s < pip.s + 45 && !t.line.some(f => f.index === i + 1));
    if (next < 0) return;
    const off = friends[next][0] - pip.x;
    if (Math.abs(off) > 1 && Math.abs(off) < 8 && t.steer * off > -.5) pip.vx += Math.sign(off) * 14 * dt;
  },

  // Title and line of the last screen: every ending is a good one.
  ending(t) {
    const n = t.line.length;
    if (t.outcome !== 'landed') return ['Good ride!', 'The ferry waited for Pip.'];
    return [n === 5 ? 'All aboard!' : 'You made it!', n === 5 ? 'All five friends are on the ferry!' : n ? 'You are on the ferry. Can you bring all 5 friends?' : 'You are on the ferry. Pick up your friends next time!'];
  },
  tally: t => t.score.toLocaleString('en-US') + ' coins  ·  ' + t.line.length + ' / 5 friends',

  // The big arrow: it sits over the next friend, then over the ferry, and waits at the edge when that is out of view.
  hud(t, camera) {
    const mine = t.course === 'kid';
    document.body.classList.toggle('kid', mine);
    if (!mine) return;
    const {ramp, deck, height, ferry, ground, friends, names} = kidMode.world(), pip = t.lead;
    if (!kidMode.arrow) {
      kidMode.arrow = document.createElement('div');
      kidMode.arrow.id = 'kidArrow';
      kidMode.arrow.innerHTML = '<b></b><svg viewBox="0 0 100 100" aria-hidden="true"><path d="M35 6h30v40h25L50 94 10 46h25z"/></svg>';
      document.getElementById('hud').append(kidMode.arrow);
    }
    const next = friends.findIndex(([, s], i) => s > pip.s - 1 && !t.line.some(f => f.index === i + 1));
    const boat = next < 0 || pip.s > ramp - 90;
    const [x, s] = boat ? [ferry(t.time), deck.front + deck.length / 2] : friends[next];
    const y = boat ? height() + 7 : ground(s) + 3.2, far = Math.max(0, Math.round(s - pip.s));
    const spot = (m, [a, b, c, w]) => [0, 1, 2, 3].map(i => m[i] * a + m[i + 4] * b + m[i + 8] * c + m[i + 12] * w);
    const p = spot(camera.projectionMatrix.elements, spot(camera.matrixWorldInverse.elements, [x, y, -s, 1]));
    const w = innerWidth, h = innerHeight, size = Math.min(w, h) * .19, top = Math.min(190, h * .3) + size;
    let px = p[3] > 0 ? (p[0] / p[3] + 1) / 2 * w : w / 2 + Math.sign(x - pip.x) * w, py = p[3] > 0 ? (1 - p[1] / p[3]) / 2 * h : h * .5;
    const turn = px < size * .6 ? 90 : px > w - size * .6 ? -90 : 0;
    px = Math.min(w - size * .6, Math.max(size * .6, px));
    py = Math.min(h * .62, Math.max(top, py));
    const near = Math.abs(x - pip.x) < (boat ? 6 : kidMode.reach);
    kidMode.arrow.classList.toggle('good', near);
    kidMode.arrow.style.cssText = `width:${size}px;transform:translate(${px - size / 2}px,${py - size}px)`;
    kidMode.arrow.lastChild.style.transform = `rotate(${turn}deg)`;
    const label = (boat ? t.time > kidMode.clock ? 'The ferry is waiting for you!' : 'To the ferry!' : names[next + 1]) + (boat ? '' : '  ·  ' + far + ' m');
    if (kidMode.label !== label) kidMode.arrow.firstChild.textContent = kidMode.label = label;
  },

  // One picture of how to play (how.webp: two moments of a real run), before the first drive after the page opens.
  how(play) {
    if (!kidMode.on || kidMode.seen) return false;
    kidMode.seen = true;
    const card = document.createElement('button');
    card.id = 'kidHow';
    const arrow = '<svg viewBox="0 0 100 100" aria-hidden="true"><path d="M35 6h30v40h25L50 94 10 46h25z"/></svg>';
    card.innerHTML = '<div style="background-image:url(how.webp)"><p class="friend"><b>Pick up your friends</b>' + arrow + '</p><p class="ferry"><b>To the ferry!</b>' + arrow + '</p></div>'
      + '<em class="touch-only"><i>‹</i><i class="knob"></i><i>›</i> <b>Drag to steer</b></em><em class="key-only"><b>← → to steer · Space: turbo</b></em>'
      + '<span class="cta">Let’s go! <svg viewBox="0 0 30 24" aria-hidden="true"><path d="M2 8.5h13V2l13 10-13 10v-6.5H2z" fill="currentColor"/></svg></span>';
    const go = e => {
      if (e.type === 'keydown' && !['Enter', 'Space'].includes(e.code)) return;
      e.preventDefault(); e.stopPropagation();
      removeEventListener('keydown', go, true);
      card.remove(); play();
    };
    card.onclick = go;
    addEventListener('keydown', go, true);
    document.body.append(card);
    return true;
  },
};
if (kidMode.on) {
  document.documentElement.classList.add('kids');
  new Image().src = 'how.webp';
}
document.head.append(Object.assign(document.createElement('style'), {textContent: `
#kidArrow{position:absolute;left:0;top:0;display:none;pointer-events:none;z-index:2;text-align:center}
.kid #kidArrow{display:block}
#kidArrow svg{display:block;width:100%!important;height:auto!important;overflow:visible;animation:kidBob .7s ease-in-out infinite alternate}
#kidArrow path{fill:#ffca47;stroke:#071a2a;stroke-width:7;stroke-linejoin:round;paint-order:stroke}
#kidArrow.good path{fill:#5dffae}
#kidArrow b{position:absolute;bottom:calc(100% + 6px);left:50%;transform:translateX(-50%);white-space:nowrap;background:#071a2aee;color:#fff;border-radius:99px;padding:.28em .8em;font:800 clamp(15px,4.4vw,24px)/1.1 Barlow,Arial,sans-serif}
#kidArrow.good b{background:#0c6a45}
@keyframes kidBob{from{margin-top:-6px}to{margin-top:6px}}
.kids .od-dollar{display:none}
.kids #brake{font-size:13px}
.kid #mission,.kid #tip,.kid #brake,.kid #gap,.kid #lesson,.kid #playFrame{display:none!important}
#kidHow{position:fixed;inset:0;z-index:60;border:0;padding:max(14px,env(safe-area-inset-top)) 14px max(14px,env(safe-area-inset-bottom));background:#071a2af2;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;cursor:pointer;font-family:Barlow,Arial,sans-serif}
#kidHow div{position:relative;height:min(calc(100dvh - 210px),calc((100vw - 28px)*1.5));aspect-ratio:2/3;border-radius:22px;overflow:hidden;border:4px solid #fff;box-sizing:border-box;background-size:cover;container-type:size}
#kidHow p{position:absolute;left:50%;transform:translateX(-50%);margin:0;width:100%}
#kidHow .friend{top:1.5%}
#kidHow .ferry{top:52%}
#kidHow b{background:#071a2aee;color:#fff;border-radius:99px;padding:.3em .8em;font:800 clamp(15px,7cqw,26px)/1.1 Barlow,Arial,sans-serif;white-space:nowrap}
#kidHow p svg{display:block;width:17cqw;margin:2cqw auto 0;animation:kidBob .7s ease-in-out infinite alternate}
#kidHow p path{fill:#ffca47;stroke:#071a2a;stroke-width:7;stroke-linejoin:round;paint-order:stroke}
#kidHow em{display:flex;align-items:center;gap:10px;color:#fff;font:800 30px/1 Arial,sans-serif}
#kidHow em b{background:none;padding:0;font-size:20px}
#kidHow .knob{width:34px;height:34px;border-radius:50%;background:#fff;animation:kidDrag 1.2s ease-in-out infinite alternate}
@keyframes kidDrag{from{transform:translateX(-7px)}to{transform:translateX(7px)}}
#kidHow .key-only{display:none}
@media (hover:hover) and (pointer:fine){#kidHow .touch-only{display:none}#kidHow .key-only{display:flex}}
#kidHow .cta{font-size:34px;padding:.45em 1.1em;gap:.5em;min-height:64px}
#kidHow .cta svg{width:1.3em;height:1.05em}
@media (max-height:510px){#kidHow{display:grid;grid-template-columns:auto auto;gap:10px 26px;align-content:center}#kidHow div{height:calc(100dvh - 30px);grid-row:1/3}#kidHow em{align-self:end}#kidHow .cta{align-self:start}}
@media (prefers-reduced-motion:reduce){#kidArrow svg,#kidHow svg,#kidHow .knob{animation:none}}
`}));
