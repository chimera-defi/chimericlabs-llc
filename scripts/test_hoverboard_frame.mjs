// Regression for demos/whale-cloud/hoverboard.js: surfaceFrame rejects out-of-domain u instead of returning NaN.
// Run: node scripts/test_hoverboard_frame.mjs
import assert from 'node:assert/strict';
import { surfaceFrame, makeHoverboard } from '../demos/whale-cloud/hoverboard.js';

class V {
  constructor(x = 0, y = 0, z = 0) { this.x = x; this.y = y; this.z = z; }
  fromArray(a) { this.x = a[0]; this.y = a[1]; this.z = a[2]; return this; }
  sub(v) { this.x -= v.x; this.y -= v.y; this.z -= v.z; return this; }
  clone() { return new V(this.x, this.y, this.z); }
  cross(v) { return new V(this.y * v.z - this.z * v.y, this.z * v.x - this.x * v.z, this.x * v.y - this.y * v.x); }
  normalize() { const l = Math.hypot(this.x, this.y, this.z) || 1; this.x /= l; this.y /= l; this.z /= l; return this; }
  negate() { this.x = -this.x; this.y = -this.y; this.z = -this.z; return this; }
}
const THREE = { Vector3: V, Quaternion: class { setFromRotationMatrix() { return this; } }, Matrix4: class { makeBasis() { return this; } } };
const whale = { surfacePoint: (u, phi) => [u * 1e200, Math.sin(phi), Math.cos(phi)] };
const pointAt = (tm, rest) => rest;

for (const u of [1e300, -1, 1.01]) {
  assert.throws(() => surfaceFrame(THREE, whale, pointAt, 0, u, 1), /u in \[0, 1\]/);
}
const f = surfaceFrame(THREE, whale, pointAt, 0, .5, 1);
assert.ok([f.surface.x, f.front.x, f.normal.x].every(Number.isFinite));
const bounded = { surfacePoint: (u, phi) => {
  if (u < 0 || u > 1) throw Error('Pass finite surface coordinates with u in [0, 1]');
  return [u, Math.sin(phi), Math.cos(phi)];
} };
for (const u of [0, 1]) {
  const edge = surfaceFrame(THREE, bounded, pointAt, 0, u, 1);
  assert.ok([edge.surface.x, edge.front.x, edge.normal.x, edge.cross.x].every(Number.isFinite));
}
assert.throws(() => makeHoverboard({ Group: class {} }, {}, pointAt), /Pass THREE, a whale/);
assert.throws(() => makeHoverboard({ Group: class {} }, whale, null), /Pass THREE, a whale/);
console.log('hoverboard surfaceFrame rejects out-of-range u and frames both edges');
