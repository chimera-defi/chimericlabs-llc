// Regression for demos/whale-cloud/scene.js: film URL size and spp are clamped to safe values.
// Run: node scripts/test_scene_params.mjs
import {registerHooks} from 'node:module';
import assert from 'node:assert/strict';

const vec = (x = 0, y = 0, z = 0) => ({
  x, y, z, w: 0,
  set(a, b, c) { if (Array.isArray(a)) [this.x, this.y, this.z] = a; else { this.x = a; this.y = b; this.z = c; } return this; },
  copy(v) { this.x = v.x; this.y = v.y; this.z = v.z; return this; },
  transformDirection() { return this; }, applyMatrix4() { return this; }, toArray() { return [this.x, this.y, this.z]; },
});
const unif = v => ({value: v});
class Cam {
  constructor() { this.fov = 40; this.aspect = 1; this.position = vec(); this.matrixWorldInverse = {}; }
  lookAt() {} updateProjectionMatrix() {} updateMatrixWorld() {}
}
class Obj {
  constructor() { this.position = vec(); this.rotation = {set() {}}; this.scale = {setScalar() {}}; this.attributes = {}; }
  add() {} updateMatrixWorld() {} setAttribute(k, v) { this.attributes[k] = v; }
}
class Renderer {
  constructor() { Renderer.instances.push(this); }
  setPixelRatio() {} setSize(w, h, update) { this.sizes = [w, h, update]; }
  getDrawingBufferSize(v) { v.set(...(this.sizes || [4, 4])); }
  setRenderTarget() {} setClearColor() {} clear() {} render() {}
}
Renderer.instances = [];
const THREE = {
  ColorManagement: {}, LinearSRGBColorSpace: 1, DoubleSide: 1,
  WebGLRenderer: Renderer, PerspectiveCamera: Cam, WebGLRenderTarget: class { constructor() { this.width = 4; this.height = 4; this.texture = {}; } setSize(w, h) { this.width = w; this.height = h; } },
  Vector3: function (x, y, z) { return vec(x, y, z); }, Vector2: class { set(x, y) { this.x = x; this.y = y; return this; } },
  Quaternion: class { setFromEuler() { return this; } }, Euler: class { set() { return this; } }, Matrix4: class { compose() { return this; } },
  Scene: Obj, Points: Obj, MeshBasicMaterial: class {}, ShaderMaterial: class {}, BufferGeometry: Obj,
  BufferAttribute: class { constructor(array) { this.array = array; this.needsUpdate = false; } },
};
const cloudsRuns = [];
const createClouds = () => {
  const cu = {};
  for (const k of ['sunDir', 'sunCol', 'hor', 'zen', 'hazeCol', 'discCol', 'haloTint', 'glowCol', 'glowPos']) cu[k] = unif(vec());
  for (const k of ['sunR', 'expo', 'night', 'aur', 'cut', 'covK', 'time', 'clock', 'steps', 'slabTop']) cu[k] = unif(0);
  cu.hfP = unif(vec()); cu.holes = {value: [vec(), vec()]};
  return {
    uniforms: cu, samples: 1,
    setBlobs() {}, whaleDistance() {}, render(cam, w, h, o) { cloudsRuns.push([w, h, o]); }, composite() {},
  };
};
const makeWhale = () => ({
  root: new Obj(), meshes: [], blowholeRest: [0, 1, 0], blowholeU: .664, blowholePhi: Math.PI / 2,
  pose() {}, mapRest(rest) { return rest; }, surfacePoint() { return [0, 1, 0]; },
});
const makeRide = () => ({enter() {}, exit() {}, setInput() {}, jump() {}, tick() { return 0; }, state() { return {}; }});
const stubs = {
  three: Object.keys(THREE).map(k => `export const ${k} = globalThis.__THREE.${k};`).join('\n'),
  whale: 'export const makeWhale = globalThis.__makeWhale;',
  clouds: 'export const createClouds = globalThis.__createClouds;',
  ride: 'export const makeRide = globalThis.__makeRide;',
};
registerHooks({
  resolve(specifier, context, next) {
    if (specifier === 'three') return {url: 'stub:three', shortCircuit: true};
    if (context.parentURL?.endsWith('/demos/whale-cloud/scene.js') && specifier.startsWith('./')) {
      const name = specifier.slice(2, -3);
      if (name in stubs && name !== 'ui') return {url: `stub:${name}`, shortCircuit: true};
    }
    return next(specifier, context);
  },
  load(url, context, next) {
    if (url.startsWith('stub:')) return {format: 'module', source: stubs[url.slice(5)], shortCircuit: true};
    return next(url, context);
  },
});
globalThis.window = globalThis;
globalThis.__THREE = THREE; globalThis.__makeWhale = makeWhale; globalThis.__createClouds = createClouds; globalThis.__makeRide = makeRide;
const canvas = {width: 0, height: 0, toDataURL: () => 'data:image/jpeg;base64,AA'};
const msg = {textContent: '', remove() {}};
globalThis.location = {search: '?film=1&w=-100&h=-5&spp=-4'};
globalThis.matchMedia = () => ({matches: false});
globalThis.document = {
  getElementById: id => id === 'out' ? canvas : msg,
  createElement: () => ({getContext: () => ({})}),
};
await import('../demos/whale-cloud/scene.js');
const renderer = THREE.WebGLRenderer.instances[0];
assert.ok(window.ready, 'film scene did not become ready');
assert.throws(() => window.drawAt(NaN), /finite film seconds/);
assert.throws(() => window.drawAt(), /finite film seconds/);
assert.equal(cloudsRuns.length, 0, 'invalid film seconds must not render');
window.drawAt(2);
assert.deepEqual(renderer.sizes, [1280, 720, false], 'film render size must fall back/clamp to valid pixels');
assert.ok(cloudsRuns.length >= 1 && cloudsRuns.length <= 64, `cloud passes must be clamped, got ${cloudsRuns.length}`);
console.log('scene film params clamped', renderer.sizes, cloudsRuns.length);
