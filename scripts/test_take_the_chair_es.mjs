// Regression for games/es/take-the-chair.js: Spanish mode left runtime/UI strings in English.
// Run: node scripts/test_take_the_chair_es.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';

const read = p => fs.readFileSync(new URL(`../${p}`, import.meta.url), 'utf8');

const nodes = [];
const makeNode = value => ({ nodeType: 3, nodeValue: value, parentNode: { nodeName: 'P' } });
for (const s of [
  'Take the chair · Exit Strategy',
  'Series B',
  'Demo Day',
  'Unmute',
  'Steer into the crew. Smash cars for fuel.',
  'Stay center · Hold boost',
  '← Left · Hold boost',
  'Demo Day · Ring 4 gongs',
  'Series B · Catch the last cable car',
  'Open the JPG in Exit Strategy → More → Race a ghost → Load JPG.',
  'Wait for the film to load, then pick the frame again.',
  'Undertow',
  'Lantern Fair',
  'West · Castro',
]) nodes.push(makeNode(s));

let onLoad;
const canvas = {
  style: {}, setAttribute() {}, remove() {},
  getContext: () => ({ clearRect() {}, beginPath() {}, arc() {}, fill() {} }),
};
globalThis.self = globalThis;
globalThis.top = {};
globalThis.location = { search: '?lang=es' };
globalThis.sessionStorage = { getItem: () => null, setItem() {} };
globalThis.innerWidth = 390;
globalThis.innerHeight = 844;
globalThis.requestAnimationFrame = () => {};
globalThis.addEventListener = (type, fn) => { if (type === 'load') onLoad = fn; };
globalThis.MutationObserver = class { observe() {} };
globalThis.document = {
  title: 'Take the chair · Exit Strategy',
  documentElement: { nodeType: 1, nodeName: 'HTML', lang: 'en', childNodes: nodes, getAttribute: () => null },
  body: { appendChild() {} },
  createElement: () => canvas,
};

(0, eval)(read('games/es/take-the-chair.js'));
(0, eval)(read('games/es.js'));
onLoad();

assert.equal(document.title, 'Toma la silla · Exit Strategy');
assert.deepEqual(nodes.map(n => n.nodeValue), [
  'Toma la silla · Exit Strategy',
  'Serie B',
  'Día de demostración',
  'Activar sonido',
  'Dirige hacia el equipo. Rompe autos para recargar.',
  'Mantén el centro · Mantén el impulso',
  '← Izquierda · Mantén el impulso',
  'Día de demostración · Haz sonar 4 gongs',
  'Serie B · Alcanza el último cable carro',
  'Abre el JPG en Exit Strategy → Más → Corre contra un fantasma → Cargar JPG.',
  'Espera a que cargue el video y elige el cuadro otra vez.',
  'Resaca',
  'Feria de los Faroles',
  'Oeste · Castro',
]);
console.log('take-the-chair Spanish strings OK');
