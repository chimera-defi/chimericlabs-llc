// Regression for games/play/refunds/index.html: caller-supplied gameCode/roundNo
// are validated before they become the receipt id written into the SVG.
// Run: node scripts/test_refunds_slip.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const html = fs.readFileSync(new URL('../games/play/refunds/index.html', import.meta.url), 'utf8');
const src = [...html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)].map(m => m[1]).filter(s => s.trim()).at(-1);

function context() {
  const state = {}, grad = { addColorStop() {} };
  const fns = {
    createLinearGradient: () => grad,
    createRadialGradient: () => grad,
    createImageData: (w, h) => ({ width: w, height: h, data: new Uint8ClampedArray(w * h * 4) }),
  };
  return new Proxy(state, {
    get(t, p) { return p in t ? t[p] : p in fns ? fns[p] : () => {}; },
    set(t, p, v) { t[p] = v; return true; },
  });
}

function canvas() {
  const cx = context();
  return {
    width: 0, height: 0, style: {}, clientWidth: 650, getContext: () => cx,
    getBoundingClientRect: () => ({ width: 650, height: 400, left: 0, top: 0 }),
    setPointerCapture() {},
  };
}

function receipt(gameCode, roundNo, focus) {
  return receiptFrom({ gameCode, roundNo, focus });
}

function receiptFrom(globals) {
  const els = new Map();
  const el = id => {
    if (!els.has(id)) {
      const cx = context();
      els.set(id, {
        id, value: '0', checked: false, hidden: false, open: false, textContent: '', style: {},
        width: 0, height: 0, clientWidth: 650, getContext: () => cx,
        getBoundingClientRect: () => ({ width: 650, height: 400, left: 0, top: 0 }),
        setPointerCapture() {},
      });
    }
    return els.get(id);
  };
  const sandbox = {
    console, Math, Number, String, Array, Int32Array, Float32Array, Uint8ClampedArray, Int16Array, Uint8Array,
    document: {
      getElementById: el,
      createElement: tag => tag === 'canvas' ? canvas() : { href: '', download: '', click() {} },
    },
    ResizeObserver: class { observe() {} },
    matchMedia: () => ({ matches: false }),
    devicePixelRatio: 1,
    performance: { now: () => 0 },
    requestAnimationFrame: () => 0, cancelAnimationFrame() {},
    setTimeout, clearTimeout,
  };
  for (const [name, desc] of Object.entries(Object.getOwnPropertyDescriptors(globals))) {
    Object.defineProperty(sandbox, name, { ...desc, configurable: true });
  }
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(src, sandbox);
  vm.runInContext('prepareSlip()', sandbox);
  return vm.runInContext('sheetSVG()', sandbox);
}

const hostile = receipt(1, '<script>alert(1)</script>');
assert.ok(!hostile.includes('<script>'));
assert.match(hostile, /RECEIPT 00008/);
const normal = receipt(7, 2);
assert.match(normal, /RECEIPT 00007-3/);

let reads = 0;
const toctou = {
  get gameCode() { return reads++ < 2 ? 1 : '<script>alert(2)</script>'; },
  roundNo: 2,
};
const racing = receiptFrom(toctou);
assert.ok(!racing.includes('<script>'));
assert.match(racing, /RECEIPT 00001-3/);

console.log('refunds receipt id validation ok');
