// Headless regression for demos/whale-cloud/whale.js: pose() keeps every part finite and the two pecs mirror across the body plane.
// Run: node scripts/test_whale_pose.mjs
import {registerHooks} from 'node:module';
import assert from 'node:assert/strict';

class BA { constructor(arr, size) { this.array = arr; this.itemSize = size; } }
class BG {
  constructor() { this.attributes = {}; this.index = null; this.userData = {}; this.nc = 0; }
  setAttribute(k, a) { this.attributes[k] = a; return this; }
  setIndex(a) { this.index = a; return this; }
  computeVertexNormals() { this.nc++; }
}
const noop = class { constructor() { this.children = []; } add(m) { this.children.push(m); return m; } };
const THREE = {
  BufferAttribute: BA, BufferGeometry: BG, DoubleSide: 1, Group: noop,
  Mesh: class { constructor(g, m) { this.geometry = g; this.material = m; this.frustumCulled = false; this.scale = {set() {}}; this.position = {x: 0, y: 0, z: 0, set(a, b, c) { this.x = a; this.y = b; this.z = c; }}; } },
  SphereGeometry: class { constructor() { this.attributes = {position: {array: new Float32Array(12 * 8 * 3), count: 12 * 8}}; this.setAttribute = (k, a) => { this.attributes[k] = a; return this; }; this.setIndex = () => this; this.userData = {}; this.computeVertexNormals = () => {}; } },
  ShaderMaterial: class { constructor(o) { this.uniforms = o.uniforms; } },
};
registerHooks({
  resolve(s, c, n) { if (s === 'three') return {url: 'stub:three', shortCircuit: true}; return n(s, c); },
  load(u, c, n) {
    if (u === 'stub:three') return {format: 'module', source: Object.keys(THREE).map(k => `export const ${k} = globalThis.__THREE.${k};`).join('\n'), shortCircuit: true};
    return n(u, c);
  },
});
globalThis.__THREE = THREE;
const {makeWhale} = await import('../demos/whale-cloud/whale.js');

const poses = [
  {kappa: -.5, roll: .2, tau: -.5, lat: .06, flap: .18, finL: .5, finR: .5},
  {kappa: 0, roll: 0, tau: 0, lat: 0, flap: 0, finL: 0, finR: 0},
  {kappa: .3, roll: -.4, tau: .25, lat: -.05, flap: -.3, finL: .9, finR: .2},
  {kappa: .4, roll: 0, tau: 0, lat: 0, flap: .2, finL: .6, finR: .6},
];
for (const [ti, q] of poses.entries()) {
  const whale = makeWhale({clock: {value: ti * 2.1}});
  whale.pose(q);
  for (const m of whale.meshes) {
    const p = m.geometry.attributes.position.array;
    for (let i = 0; i < p.length; i++) assert.ok(Number.isFinite(p[i]), `pose ${ti} vertex ${i}`);
  }
  for (const m of whale.meshes.slice(5)) {
    assert.ok(Number.isFinite(m.position.x) && Number.isFinite(m.position.y) && Number.isFinite(m.position.z), `pose ${ti} eye`);
  }
  const pec0 = whale.meshes[3].geometry.userData.rest, pec1 = whale.meshes[4].geometry.userData.rest;
  const cloud = [];
  for (let o = 0; o < pec1.length; o += 3) cloud.push([pec1[o], pec1[o + 1], pec1[o + 2]]);
  const mirror = [];
  for (let o = 0; o < pec0.length; o += 3) {
    let best = 1e9, bi = 0;
    for (const [qi, q2] of cloud.entries()) {
      const d = Math.hypot(pec0[o] - q2[0], pec0[o + 1] - q2[1], -pec0[o + 2] - q2[2]);
      if (d < best) { best = d; bi = qi * 3; }
    }
    assert.ok(best < 1e-9, `pec mirror pose ${ti} gap ${best}`);
    mirror.push(bi);
  }
  if (!q.roll && !q.tau && !q.lat && q.finL === q.finR) {
    const pos0 = whale.meshes[3].geometry.attributes.position.array, pos1 = whale.meshes[4].geometry.attributes.position.array;
    for (let o = 0, k = 0; o < pos0.length; o += 3, k++) {
      const bi = mirror[k];
      assert.ok(Math.hypot(pos0[o] - pos1[bi], pos0[o + 1] - pos1[bi + 1], pos0[o + 2] + pos1[bi + 2]) < 1e-6, `posed pec mirror pose ${ti} vertex ${k}`);
    }
  }
  assert.ok(whale.meshes.slice(0, 5).every(m => m.geometry.nc > 0), `pose ${ti} normals`);
}
console.log('whale pose ok');
