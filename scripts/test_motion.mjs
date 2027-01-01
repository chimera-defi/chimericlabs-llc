// Lifecycle regression for assets/field-lab/motion.js: animate only on screen, in a visible tab and when motion is allowed.
// Run: node scripts/test_motion.mjs
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const source = readFileSync(new URL('../assets/field-lab/motion.js', import.meta.url), 'utf8');

function load({reduced = false, hidden = false, width = 400, height = 200, canvas = true, dpr = 2, hasContext = true} = {}) {
  const handlers = {window: new Map(), document: new Map(), reduce: [], scheme: [], observer: null};
  const timers = new Map(), frames = new Map();
  let nextId = 1, now = 1000, rect = {width, height}, drawn = 0, transforms = 0, control;
  const parent = {append(el) { control = el; }};
  const cx = {
    fillStyle: '', strokeStyle: '', globalAlpha: 1,
    setTransform() { transforms++; },
    clearRect() { drawn++; },
    fillRect() {},
    strokeRect() {},
  };
  const cv = canvas ? {
    width: 0, height: 0, parentElement: parent,
    getContext: () => (hasContext ? cx : null),
    getBoundingClientRect: () => ({...rect}),
  } : null;
  const reduce = {
    matches: reduced,
    addEventListener(type, fn) { if (type === 'change') handlers.reduce.push(fn); },
  };
  const document = {
    documentElement: {}, hidden,
    querySelector: (sel) => (sel === '.site-band canvas' ? cv : null),
    createElement: () => {
      const el = {
        type: '', className: '', hidden: false, attrs: {}, events: {}, classes: new Set(),
        setAttribute(name, value) { el.attrs[name] = String(value); },
        getAttribute(name) { return el.attrs[name]; },
        addEventListener(type, fn) { el.events[type] = fn; },
        click() { el.events.click(); },
        classList: {toggle(name, on) { el.classes[on ? 'add' : 'delete'](name); }},
      };
      return el;
    },
    addEventListener(type, fn) { handlers.document.set(type, fn); },
  };
  const ctx = {
    document, devicePixelRatio: dpr,
    matchMedia: (q) => (q.includes('prefers-reduced-motion') ? reduce : {matches: false, addEventListener(type, fn) { if (type === 'change') handlers.scheme.push(fn); }}),
    getComputedStyle: () => ({
      getPropertyValue: (name) => (['--band-mint', '--accent', '--band-line'].includes(name) ? `var(${name})` : ''),
    }),
    addEventListener(type, fn) { handlers.window.set(type, fn); },
    IntersectionObserver: class {
      constructor(cb) { this.cb = cb; handlers.observer = this; }
      observe(target) { this.target = target; }
    },
    requestAnimationFrame(cb) { const id = nextId++; frames.set(id, cb); return id; },
    cancelAnimationFrame(id) { frames.delete(id); },
    performance: {now: () => now},
    setTimeout(fn, ms) { const id = nextId++; timers.set(id, {fn, ms}); return id; },
    clearTimeout(id) { timers.delete(id); },
  };
  vm.createContext(ctx);
  vm.runInContext(source, ctx);
  return {
    handlers,
    control: () => control ?? null,
    get drawn() { return drawn; },
    get transforms() { return transforms; },
    canvasWidth: () => cv.width,
    canvasHeight: () => cv.height,
    setRect(w, h) { rect = {width: w, height: h}; },
    setHidden(v) { document.hidden = v; },
    setReduced(v) { reduce.matches = v; for (const fn of handlers.reduce) fn({matches: v}); },
    colorScheme() { for (const fn of handlers.scheme) fn({matches: true}); },
    observer(isIntersecting) { handlers.observer.cb([{isIntersecting}]); },
    resize() { handlers.window.get('resize')(); },
    runTimers() { const pending = [...timers.values()]; timers.clear(); for (const t of pending) t.fn(); },
    visibility() { handlers.document.get('visibilitychange')(); },
    frame(t) { const [[id, cb]] = [...frames.entries()]; frames.delete(id); now = t; cb(t); },
    pendingFrames: () => frames.size,
  };
}

const m = load({reduced: true});
assert.equal(m.canvasWidth(), 800, 'canvas backing store uses devicePixelRatio');
assert.equal(m.canvasHeight(), 400);
assert.equal(m.transforms, 1);
assert.equal(m.drawn, 1, 'static frame draws immediately');
assert.equal(m.control().hidden, true, 'reduced motion hides the pause control');
assert.equal(m.pendingFrames(), 0, 'no animation starts before the section is observed');
m.observer(true);
assert.equal(m.pendingFrames(), 0, 'reduced motion stays static when visible');
m.setReduced(false);
assert.equal(m.control().hidden, false, 'the pause control appears when motion is allowed');
assert.equal(m.control().getAttribute('aria-label'), 'Pause motion');
assert.equal(m.pendingFrames(), 1, 'leaving reduced motion starts animation when visible');
m.frame(1016);
assert.equal(m.drawn, 2, 'animation redraws on each frame');
assert.equal(m.pendingFrames(), 1, 'animation schedules the next frame');
m.observer(false);
assert.equal(m.pendingFrames(), 0, 'leaving the viewport cancels animation');
m.observer(true);
assert.equal(m.pendingFrames(), 1, 'entering the viewport resumes animation');
m.setHidden(true);
m.visibility();
assert.equal(m.pendingFrames(), 0, 'hidden tab pauses animation');
m.setHidden(false);
m.visibility();
assert.equal(m.pendingFrames(), 1, 'visible tab resumes animation');
m.control().click();
assert.equal(m.pendingFrames(), 0, 'the pause control stops animation');
assert.equal(m.control().getAttribute('aria-label'), 'Play motion');
m.control().click();
assert.equal(m.pendingFrames(), 1, 'the play control resumes animation');
assert.equal(m.control().getAttribute('aria-label'), 'Pause motion');
m.setRect(500, 300);
m.resize();
assert.equal(m.canvasWidth(), 800, 'resize is debounced');
m.runTimers();
assert.equal(m.canvasWidth(), 1000, 'resize updates the backing store');
assert.equal(m.canvasHeight(), 600);
assert.equal(m.transforms, 2);
assert.equal(m.drawn, 3, 'resize redraws the static frame');

const theme = load({reduced: true});
assert.equal(theme.drawn, 1);
theme.colorScheme();
assert.equal(theme.drawn, 1, 'off-screen color-scheme change waits until the canvas is visible');
theme.observer(true);
assert.equal(theme.drawn, 2, 'showing a reduced-motion canvas applies the pending theme change');

const empty = load({canvas: false});
assert.equal(empty.pendingFrames(), 0);
assert.equal(empty.handlers.observer, null, 'no canvas means no animation setup');

const badDpr = load({dpr: 0});
assert.equal(badDpr.canvasWidth(), 400, 'non-positive devicePixelRatio falls back to 1');
assert.equal(badDpr.canvasHeight(), 200);

const noContext = load({hasContext: false});
assert.equal(noContext.control(), null, 'no 2d context means no animation setup');
assert.equal(noContext.pendingFrames(), 0);

const noLayout = load({width: 0, height: 0});
assert.equal(noLayout.control(), null, 'zero-size rect means no animation setup');
assert.equal(noLayout.handlers.observer, null, 'zero-size rect means no observer');
assert.equal(noLayout.pendingFrames(), 0, 'zero-size rect means no frames');
assert.equal(noLayout.canvasWidth(), 0, 'zero-size rect leaves the backing store alone');
console.log('ok');
