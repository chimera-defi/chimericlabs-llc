// Regression for demos/whale-cloud/ui.js: the control hint follows the active camera mode.
// Run: node scripts/test_ui.mjs
import assert from 'node:assert/strict';

const els = {};
const makeEl = id => {
  const el = {
    id, hidden: false, value: '', textContent: '', disabled: false, attrs: {}, listeners: {},
    addEventListener(type, fn) { (this.listeners[type] ??= []).push(fn); },
    setAttribute(name, value) { this.attrs[name] = String(value); },
    getAttribute(name) { return this.attrs[name]; },
    focus() { document.activeElement = this; },
    click() { this.onclick?.(); },
    blur() { document.activeElement = document.body; },
    setPointerCapture() {},
    closest() { return null; },
  };
  return (els[id] = el);
};
for (const id of ['out', 'time', 'play', 'more', 'panel', 'cycle', 'hint', 'touch', 'cover', 'wind', 'cut',
  'section', 'tod', 'azimuth', 'az', 'elevation', 'el', 'ride', 'reset', 'stats', 'tleft', 'tright', 'tjump',
  'ridehint', 'orbit', 'sun', 'fly']) makeEl(id);
globalThis.document = {
  body: makeEl('body'), activeElement: null, hidden: false,
  getElementById: id => els[id] ?? null,
  addEventListener() {},
};
document.activeElement = document.body;
globalThis.matchMedia = () => ({matches: false});
let onKeydown;
globalThis.addEventListener = (type, fn) => { if (type === 'keydown') onKeydown = fn; };

const params = {tod: .67, azimuth: null, elevation: null, cover: .5, wind: 1, bearing: 0, cam: 'orbit', cut: 0, nightBlend: null, auroraGain: null};
const live = {
  T: 10, params, playing: true, azimuth: 0, elevation: 7,
  update(v) { Object.assign(params, v); },
  setPlay(v) { this.playing = v; }, setT() { this.playing = false; },
  resetView() { params.cam = 'orbit'; },
  ride: {state: () => ({mode: 'cruise', hot: false, cueOn: false}), setInput() {}, jump() {}},
};
els.out.clientWidth = 360; els.out.clientHeight = 248;
const {mountUI} = await import('../demos/whale-cloud/ui.js');
mountUI(live);
const hint = () => els.hint.textContent;
assert.match(hint(), /Drag to orbit/, 'orbit hint starts as orbit controls');
els.fly.onclick();
assert.equal(params.cam, 'fly', 'Fly enters flight');
assert.match(hint(), /Drag to steer/, 'Fly tells the player that dragging steers');
assert.doesNotMatch(hint(), /Drag to orbit/, 'Fly does not claim dragging orbits');
els.orbit.onclick();
assert.match(hint(), /Drag to orbit/, 'Orbit restores the orbit hint');
els.sun.onclick();
assert.match(hint(), /Drag to move the sun/, 'Sun explains sun drag');
els.ride.onclick();
assert.match(hint(), /Steer/, 'Ride explains steering');
els.orbit.onclick();
const key = (k, repeat = false) => onKeydown({ key: k, repeat, target: document.body, preventDefault() {} });
key(' ');
assert.equal(live.playing, false, 'Space pauses playback');
key(' ', true);
assert.equal(live.playing, false, 'holding Space does not toggle playback again');
key('g');
assert.equal(params.cam, 'fly', 'G enters Fly');
key('g', true);
assert.equal(params.cam, 'fly', 'holding G does not toggle Fly again');
els.sun.onclick();
const ptr = (type, id, x, y) => {
  let prevented = false;
  for (const fn of els.out.listeners[type] ?? []) fn({ pointerId: id, clientX: x, clientY: y, preventDefault() { prevented = true; } });
  return prevented;
};
ptr('pointerdown', 1, 100, 100);
ptr('pointerdown', 2, 180, 100);
ptr('pointerup', 2, 180, 100);
assert.equal(ptr('pointermove', 1, 110, 100), true, 'the remaining finger still drags the sun after a pinch');
assert.equal(params.azimuth, 10, 'the remaining finger moves the sun after a pinch');
ptr('pointerup', 1, 110, 100);
console.log('ui hint follows the active camera mode, shortcuts ignore key repeat, and sun drag survives a pinch');
