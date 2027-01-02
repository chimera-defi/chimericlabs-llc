// Regression for Soundings Spanish mode: the WebGL2 fallback notice must translate.
// Run: node scripts/test_soundings_es.mjs
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';

globalThis.self = globalThis;
globalThis.top = {};
globalThis.location = {search: '?lang=es', pathname: '/games/play/soundings/index.html', hash: ''};
globalThis.sessionStorage = {getItem: () => null, setItem() {}};
globalThis.addEventListener = () => {};
globalThis.MutationObserver = class { observe() {} };
globalThis.document = {
  title: '',
  documentElement: {nodeType: 1, nodeName: 'HTML', getAttribute: () => null, childNodes: [], setAttribute() {}},
};
const proto = {fillText(s) { this.last = s; }, strokeText() {}, measureText() { return {width: 0}; }};
globalThis.CanvasRenderingContext2D = function CanvasRenderingContext2D() {};
globalThis.CanvasRenderingContext2D.prototype = proto;

(0, eval)(readFileSync(new URL('../games/es/soundings.js', import.meta.url), 'utf8'));
(0, eval)(readFileSync(new URL('../games/es.js', import.meta.url), 'utf8'));

const ctx = new globalThis.CanvasRenderingContext2D();
ctx.fillText('Live 3D needs WebGL 2. The pixel view uses the same throw.', 0, 0);
assert.equal(ctx.last, 'El 3D en vivo necesita WebGL 2. La vista pixelada usa el mismo lanzamiento.');
ctx.fillText('Aim right for the paw.', 0, 0);
assert.equal(ctx.last, 'Apunta a la derecha, hacia la huella.');
ctx.fillText('Off the rail. Aim higher for G2.', 0, 0);
assert.equal(ctx.last, 'Fuera del riel. Apunta más alto para G2.');

console.log('ok');
