// Regression for games/play/night-ferry/index.html: a valid roof file keeps its custom id through the route map.
// Run: node scripts/test_night_ferry_route.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const html = fs.readFileSync('games/play/night-ferry/index.html', 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];

const makeNode = (id) => ({
  id, textContent: '', hidden: false, inert: false, title: '', src: '',
  style: {}, dataset: {},
  classList: { toggle() {} },
  setAttribute() {}, replaceChildren(child) { this.child = child; },
  focus() {}, remove() { this.removed = true; },
  querySelector() { return makeNode(); },
  contentWindow: { postMessage() {} },
});
const nodes = new Map();
const get = (id) => {
  if (!nodes.has(id)) nodes.set(id, makeNode(id));
  return nodes.get(id);
};
const stops = ['The-Pileup', 'Undertow', 'Tin-Circus'].map((name) => {
  const button = makeNode(name);
  button.dataset.stop = name;
  button.querySelector = () => makeNode(name + '-em');
  return button;
});

globalThis.document = {
  title: '',
  getElementById: get,
  createElement: (tag) => makeNode(tag),
  querySelectorAll: (sel) => sel === '[data-stop]' ? stops : [],
};
const hash = '#Undertow&roof=' + encodeURIComponent(JSON.stringify({
  v: 1, id: 'custom-roof', roof_mm: [100, 200, 300, 400, 500, 600, 700, 800, 900],
}));
globalThis.location = {
  protocol: 'https:', origin: 'https://example.test', hash,
  href: 'https://example.test/games/play/night-ferry/' + hash,
};
globalThis.history = {
  replaceState(_state, _title, url) {
    location.hash = url.startsWith('#') ? url : '';
    location.href = 'https://example.test/games/play/night-ferry/' + location.hash;
  },
};
globalThis.window = { scrollTo() {} };
globalThis.addEventListener = () => {};

vm.runInThisContext(script);

assert.equal(get('warning').textContent, '');
assert.equal(get('berth').child?.src.startsWith('games/Undertow.html#roof='), true);
