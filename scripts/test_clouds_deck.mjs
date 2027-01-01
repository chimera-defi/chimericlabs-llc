// Regression for demos/whale-cloud/clouds.js: the CPU deck height (ride hover) must follow the shader's cover remap.
// Run: node scripts/test_clouds_deck.mjs
import {registerHooks} from 'node:module';
import assert from 'node:assert/strict';

class Vec4 { constructor(x = 0, y = 0, z = 0, w = 0) { this.x = x; this.y = y; this.z = z; this.w = w; } set(x, y, z, w) { this.x = x; this.y = y; this.z = z; this.w = w; return this; } }
class Vec3 { constructor(x = 0, y = 0, z = 0) { this.x = x; this.y = y; this.z = z; } set(x, y, z) { this.x = x; this.y = y; this.z = z; return this; } normalize() { return this; } }
class Vec2 { set(x, y) { this.x = x; this.y = y; return this; } }
class Mat4 { copy() { return this; } }
class Color {}
class Tex { constructor() { this.textures = [{}, {}]; } }
class Tex3D { constructor() {} }
class RT { constructor() { this.width = 4; this.height = 4; this.textures = [{}, {}]; } setSize(w, h) { this.width = w; this.height = h; } }
const noop = class { constructor() {} add() {} };
const THREE = {
  DataTexture: Tex, Data3DTexture: Tex3D, WebGLRenderTarget: RT, Vector4: Vec4, Vector3: Vec3, Vector2: Vec2, Matrix4: Mat4, Color,
  PlaneGeometry: noop, Mesh: noop, Scene: noop, ShaderMaterial: noop, OrthographicCamera: noop,
  RepeatWrapping: 1, LinearFilter: 1, NearestFilter: 1, RedFormat: 1, HalfFloatType: 1, UnsignedByteType: 1, GLSL3: 1,
};
registerHooks({
  resolve(specifier, context, next) {
    if (specifier === 'three') return {url: 'stub:three', shortCircuit: true};
    return next(specifier, context);
  },
  load(url, context, next) {
    if (url === 'stub:three') return {format: 'module', source: Object.keys(THREE).map(k => `export const ${k} = globalThis.__THREE.${k};`).join('\n'), shortCircuit: true};
    return next(url, context);
  },
});
globalThis.__THREE = THREE;
const {createClouds} = await import('../demos/whale-cloud/clouds.js');
const renderer = {extensions: {has: () => false}};
const clouds = createClouds(renderer);
const u = clouds.uniforms;
assert.equal(u.hfP.value.y, 0);
const base = [];
for (const [x, z] of [[0, 0], [1.3, -2.1], [-7.7, 5.4], [30, 12]]) base.push(clouds.deckTopAt(x, z));
for (const k of [1, .5, -1]) {
  u.covK.value = k;
  for (const [i, [x, z]] of [[0, 0], [1.3, -2.1], [-7.7, 5.4], [30, 12]].entries()) {
    const hv = base[i] / 1.7;
    const remap = k >= 0 ? hv + (Math.sqrt(hv) - hv) * k + .12 * k : (hv + .4 * k) / (1 + .4 * k);
    const want = 1.7 * remap + Math.min(remap, 0) * 2.5;
    assert.ok(Math.abs(clouds.deckTopAt(x, z) - want) < 1e-9, `covK=${k} at ${x},${z}: ${clouds.deckTopAt(x, z)} != ${want}`);
  }
}
for (const bad of [NaN, Infinity, -Infinity, -2.5]) {
  u.covK.value = bad;
  const v = clouds.deckTopAt(0, 0);
  assert.ok(Number.isFinite(v), `covK=${bad} leaked into deckTopAt: ${v}`);
}
console.log('clouds deckTopAt follows covK and ignores an invalid cover');
// setBlobs read a non-array list with for..of and threw before validating any blob.
for (const bad of [7, {a: 1}, 'x', null, undefined, 0]) {
  clouds.setBlobs(bad, [[0, 0, 0, 0]]);
  assert.equal(u.nBlob.value, 0, `setBlobs(${JSON.stringify(bad)}) must leave no blobs`);
}
clouds.setBlobs([{p: [1, 2, 3], r: 2, a: 1}, null, 'x'], null);
assert.equal(u.nBlob.value, 1, 'one well-formed blob survives a mixed list');
assert.deepEqual([u.blobA.value[0].x, u.blobA.value[0].y, u.blobA.value[0].z, u.blobA.value[0].w], [1, 2, 3, 2]);
console.log('clouds setBlobs ignores a non-array list');
