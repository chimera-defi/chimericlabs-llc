// The same Serve label is used for tea and Nightball, so its hint must name the label players see.
// Run: node scripts/test_es_a_light_for_you.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const text = value => ({nodeType: 3, nodeValue: value, parentNode: null, childNodes: []});
const root = {
  nodeType: 1, nodeName: 'HTML', childNodes: [], attrs: {},
  getAttribute(name) { return this.attrs[name] ?? null; },
  setAttribute(name, value) { this.attrs[name] = String(value); },
};
const button = text('Serve');
const hint = text('Press Serve when the pearl climbs into the glow.');
for (const node of [button, hint]) {
  node.parentNode = root;
  root.childNodes.push(node);
}

const canvasContext = {clearRect() {}, beginPath() {}, arc() {}, fill() {}};
const document = {
  documentElement: root,
  title: '',
  head: {append() {}},
  body: {append() {}, appendChild() {}},
  createElement: () => ({
    style: {}, setAttribute() {}, width: 0, height: 0,
    getContext: () => canvasContext,
  }),
};
const listeners = {};
class MutationObserver {
  constructor() {}
  observe() {}
}
const sandbox = {
  console, URLSearchParams, performance, MutationObserver, document,
  location: {search: '?lang=es', pathname: '/games/play/a-light-for-you/'},
  innerWidth: 800, innerHeight: 600,
  addEventListener(type, fn) { (listeners[type] ??= []).push(fn); },
  requestAnimationFrame() {},
};
sandbox.self = sandbox;
sandbox.top = {};
sandbox.window = sandbox;
vm.createContext(sandbox);
for (const file of ['games/es/a-light-for-you.js', 'games/es.js']) {
  vm.runInContext(fs.readFileSync(file, 'utf8'), sandbox, {filename: file});
}
for (const fn of listeners.load ?? []) fn();

assert.equal(button.nodeValue, 'Sirve');
assert.equal(hint.nodeValue, 'Pulsa Sirve cuando la perla suba al brillo.');
console.log('a-light-for-you Spanish Serve label matches its hint');
