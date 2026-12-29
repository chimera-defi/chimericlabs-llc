// Whale breach over a cloud sea: one world-space scene (whale length 3, deck at y 0..1.25) for the live page and the film (?film=1, window.drawAt).
import * as THREE from 'three';
import { makeWhale } from './whale.js';
import { createClouds } from './clouds.js';
import { makeRide } from './ride.js';
THREE.ColorManagement.enabled = false;

const q = new URLSearchParams(location.search), film = q.get('film') === '1', msg = document.getElementById('msg');
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), sm = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); }, lerp = (a, b, t) => a + (b - a) * t;
const mixv = (a, b, k) => a.map((x, i) => lerp(x, b[i], k)), rad = Math.PI / 180;
const dim = (v, d, max = 4096) => { const n = Math.round(+v); return Number.isFinite(n) && n > 0 ? Math.min(n, max) : d; };
if (!document.createElement('canvas').getContext('webgl2')) msg.textContent = 'This scene needs WebGL2, which this browser does not offer.';
else {
await new Promise(r => setTimeout(r, 30));          // let the loading line paint before the bake

const canvas = document.getElementById('out');
const R = new THREE.WebGLRenderer({ canvas, antialias: false, preserveDrawingBuffer: film, powerPreference: 'high-performance' });
R.outputColorSpace = THREE.LinearSRGBColorSpace; R.autoClear = false;
const clouds = createClouds(R), cu = clouds.uniforms;
const cam = new THREE.PerspectiveCamera(40, 1, .05, 400);

// ---- light: one sun direction; colours follow its height (ember at the horizon, paler higher up)
const uni = { sunDir: { value: new THREE.Vector3() }, sunCol: { value: new THREE.Vector3() }, skyCol: { value: new THREE.Vector3() }, bounceCol: { value: new THREE.Vector3() }, hazeCol: { value: new THREE.Vector3() },
  upV: { value: new THREE.Vector3() }, night: { value: 0 }, clock: { value: 0 }, glowCol: { value: new THREE.Vector3() }, glowCol2: { value: new THREE.Vector3() }, objScale: { value: 1 }, deckY: { value: 0 }, deckSoft: { value: 1 }, H: { value: 1 }, deckW: { value: 1 }, deckWY: { value: -1e3 }, deckWSoft: { value: 1 } };
const SUN = new THREE.Vector3();
function direction(b, e) {
  SUN.set(Math.sin(b * rad) * Math.cos(e * rad), Math.sin(e * rad), -Math.cos(b * rad) * Math.cos(e * rad));
  cu.sunDir.value.copy(SUN);
}
function setSun(b, e) {
  direction(b, e);
  const k = sm(3, 40, e);
  cu.sunCol.value.set(...mixv([1.9, .72, .32], [1.6, 1.32, 1.05], k)); cu.hor.value.set(...mixv([1.15, .4, .18], [.86, .76, .72], k));
  cu.zen.value.set(...mixv([.14, .07, .24], [.2, .3, .55], k)); cu.hazeCol.value.set(...mixv([.9, .4, .28], [.8, .74, .72], k));
  uni.sunCol.value.set(...mixv([1.5, 1, .6], [1.4, 1.25, 1.05], k)); uni.skyCol.value.set(...mixv([.3, .22, .36], [.45, .52, .68], k));
  uni.bounceCol.value.set(...mixv([.62, .42, .4], [.8, .74, .72], k)); uni.hazeCol.value.set(...mixv([.8, .5, .4], [.75, .7, .7], k));
}
// time of day 0 dawn, .33 day, .67 sunset (the setSun(0, 7) look above), 1 night. Night swaps the sun for a silver moon and turns the glow on: brighter, not darker.
const sunsetKey = () => { setSun(0, 7); return [cu.sunCol, cu.hor, cu.zen, cu.hazeCol, uni.sunCol, uni.skyCol, uni.bounceCol, uni.hazeCol].map(u => u.value.toArray()).concat([[3.6, 2.6, 1.6], [1, .62, .4]]); };
const TOD = [
  { at: 0, e: 5, b: -70, r: .07, expo: .62, night: 0, c: [[2.3, 1.15, .95], [1.15, .66, .7], [.17, .22, .46], [.95, .64, .7], [1.5, 1.05, .9], [.36, .34, .52], [.72, .52, .58], [.85, .62, .66], [3.4, 2.4, 2], [1, .7, .62]] },
  { at: .33, e: 22, b: -105, r: .07, expo: .52, night: 0, c: [[1.9, 1.75, 1.55], [.68, .82, 1.02], [.1, .28, .78], [.74, .83, .98], [1.4, 1.32, 1.18], [.46, .56, .82], [.86, .86, .9], [.75, .8, .9], [3.5, 3.3, 3], [1, .9, .8]] },
  { at: .67, e: 7, b: 0, r: .07, expo: .62, night: 0, c: null },
  { at: 1, e: 9, b: 3, r: .038, expo: .75, night: 1, c: [[.34, .40, .64], [.045, .035, .11], [.0015, .003, .022], [.015, .065, .10], [1.05, 1.15, 1.45], [.08, .11, .28], [.1, .14, .32], [.06, .1, .24], [2.4, 2.7, 3.3], [.35, .55, .95]] }];
TOD[2].c = sunsetKey();
TOD.push({ ...TOD[0], at: 4 / 3 });  // final quarter of the cycle returns to dawn
const GLOW = [[.25, 1, 1.1], [.95, .35, 1.1]];   // teal and magenta, the whale's bioluminescence
const wrap = a => a - 360 * Math.floor((a + 180) / 360);
function sunAngles(tod = P.tod ?? TOD[2].at, bearing = P.bearing ?? 0) {
  let i = 0; while (i < TOD.length - 2 && tod > TOD[i + 1].at) i++;
  const A = TOD[i], B = TOD[i + 1], u = sm(A.at, B.at, tod);
  const delta = (B.b - A.b + 540) % 360 - 180;
  const b = P.tod == null ? view.sunB : A.b + delta * u + bearing;
  return [P.azimuth ?? wrap(b), P.elevation ?? (P.tod == null ? view.sunE : lerp(A.e, B.e, u))];
}
function setTod(tod, bearing) {
  let i = 0; while (i < TOD.length - 2 && tod > TOD[i + 1].at) i++;
  const A = TOD[i], B = TOD[i + 1], u = sm(A.at, B.at, tod), f = x => lerp(A[x], B[x], u);
  const c = A.c.map((x, j) => mixv(x, B.c[j], u)), set = [cu.sunCol, cu.hor, cu.zen, cu.hazeCol, uni.sunCol, uni.skyCol, uni.bounceCol, uni.hazeCol, cu.discCol, cu.haloTint];
  set.forEach((un, j) => un.value.set(...c[j]));
  cu.sunR.value = f('r'); cu.expo.value = f('expo'); const n = P.nightBlend ?? f('night'); cu.night.value = n; uni.night.value = n;
  const [az, el] = sunAngles(tod, bearing); direction(az, el);
  cu.aur.value = P.auroraGain ?? (film ? 1 + 1.5 * clamp(tod * 3 - 2) : 1 + 1.5 * n);
  uni.glowCol.value.set(...GLOW[0]); uni.glowCol2.value.set(...GLOW[1]); cu.glowCol.value.set(...mixv(GLOW[0], GLOW[1], .35));
}

// ---- camera: orbit about a pivot over the deck; the home view puts the sun behind the whale at the top of its leap
const P0 = new THREE.Vector3(0, 3.3, 0), HOME = { yaw: 0, pitch: .07, r: 8.5 }, SUN0 = { b: 0, e: 7 };
const view = { ...HOME, sunB: SUN0.b, sunE: SUN0.e };
// live controls; tod null = the film's fixed sun (view.sunB/sunE). WIND: drift in units per second at wind 1, deck, splash and drops alike
const P = { tod: null, azimuth: null, elevation: null, cut: 0, nightBlend: null, auroraGain: null, cover: .5, wind: 1, bearing: 0, cam: 'orbit' }, WIND = .04;
let phase = 0, phaseT = 0;
function place(v) {
  const r = cam.aspect < 1 ? v.r * Math.min(1.65, (Math.tan(20 * rad) * 1.778) / (Math.tan(cam.fov * rad / 2) * cam.aspect)) : v.r;
  const ry = cam.aspect < 1 ? v.r : r;
  const cp = Math.cos(v.pitch); cam.position.set(P0.x + r * Math.sin(v.yaw) * cp, P0.y + ry * Math.sin(v.pitch), P0.z + r * Math.cos(v.yaw) * cp);
  cam.lookAt(P0); cam.updateMatrixWorld();
}
function setAspect(w, h) { const a = w / h; cam.aspect = a; cam.fov = a < 1 ? Math.min(82, 2 * Math.atan(Math.tan(28 * rad) / a) / rad) : 40; cam.updateProjectionMatrix(); }   // portrait: keep the leap's width in frame

// ---- timeline (s): the whale leaves the deck, hangs on the sun at TM, and re-enters
const T = 10, TM = 3.5, HALF = 3.35, L = 3, X1 = -3.4, X2 = 3.4, Y0 = -.4;
place(HOME); setSun(SUN0.b, SUN0.e);
const sunYAt = z => cam.position.y + SUN.y * (cam.position.z - z) / -SUN.z;
const YA = sunYAt(0) - .3;   // the arched body at the apex covers the sun from the home view
function path(t) {
  const tau = (t - TM) / HALF, s = .5 + .5 * Math.sign(tau) * Math.abs(tau) ** 3, calm = 1 - sm(0, .5, Math.abs(tau));
  return { x: lerp(X1, X2, s) + .08 * Math.sin(t * 1.3) * calm, y: Y0 + (YA - Y0) * 4 * s * (1 - s) + .03 * Math.sin(t * 1.9) * calm, z: .7 * Math.sin(Math.PI * clamp((t - 1) / 6)),
    heading: Math.atan2((YA - Y0) * 4 * (1 - 2 * s), X2 - X1), s, tau };
}
const nose = t => { const p = path(t); return [p.x + Math.cos(p.heading) * L / 2, p.y + Math.sin(p.heading) * L / 2]; };
const tail = t => { const p = path(t); return [p.x - Math.cos(p.heading) * L / 2, p.y - Math.sin(p.heading) * L / 2, p.z]; };
const firstT = (hit, a, b, none) => { for (let t = a; t < b; t += .01) if (hit(t)) return t; return none; };
const DECK = 1.1, tA = firstT(t => tail(t)[1] > DECK, 0, TM, 1), tHit = firstT(t => nose(t)[1] < DECK, TM, T, 7.2);
const xA = tail(tA)[0], xB = nose(tHit)[0];

const whale = makeWhale(uni), wScene = new THREE.Scene(); wScene.add(whale.root);
function poseParams(t) {
  const p = path(t), a = Math.abs(p.tau), hang = 1 - clamp(a * 1.4);
  const kappa = -(.5 + .75 * hang * hang) + .08 * Math.sin(t * 2.1);
  const roll = lerp(.2, -.35, sm(-1, 0, p.tau)) + (p.tau > 0 ? -.9 * sm(0, 1, p.tau) : 0), tau = -.5 * hang + .25 * Math.sin(t * .9);
  const flap = (p.tau < -.2 ? .5 * Math.sin(t * 4.2) * (1 - sm(-1, -.2, p.tau)) : .18 * Math.sin(t * 1.6) * hang) - .35 * sm(.3, .95, p.tau);
  const fin = clamp(.15 + .55 * sm(-.9, -.1, p.tau) - .6 * sm(.3, .9, p.tau));
  return { p, q: { kappa, roll, tau, lat: .06 * Math.sin(t * 1.4), flap, finL: fin, finR: clamp(fin * .85 + .1) }, yaw: -.5 + .25 * (p.tau > 0 ? sm(0, 1, p.tau) : 0) };
}
function poseAt(t) {
  const { p, q, yaw } = poseParams(t);
  whale.pose(q);
  const g = whale.root; g.position.set(p.x, p.y, p.z); g.rotation.set(0, yaw, p.heading, 'ZYX');
  g.scale.setScalar(L); uni.objScale.value = L; g.updateMatrixWorld(true);
}
const _ptV = new THREE.Vector3(), _ptQ = new THREE.Quaternion(), _ptE = new THREE.Euler(), _ptM = new THREE.Matrix4();
function pointAt(t, rest) {                          // world position of a rest-space whale point at time t, without deforming the meshes
  const { p, q, yaw } = poseParams(t), l = whale.mapRest(rest, q, t);
  _ptE.set(0, yaw, p.heading, 'ZYX');
  _ptM.compose(_ptV.set(p.x, p.y, p.z), _ptQ.setFromEuler(_ptE), new THREE.Vector3(L, L, L));
  return new THREE.Vector3(l[0], l[1], l[2]).applyMatrix4(_ptM).toArray();
}
function blowAt(t) {                                 // blowhole world position and the velocity it carries at time t
  const p0 = pointAt(t, whale.blowholeRest), p1 = pointAt(t + .01, whale.blowholeRest);
  return { p: p0, v: [(p1[0] - p0[0]) / .01, (p1[1] - p0[1]) / .01, (p1[2] - p0[2]) / .01] };
}

// ---- splash: cloud blobs torn up by the breach, same density and light as the deck; sizes follow a power law so a few big heaps lead
let seed = 11; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647, rr = (a, b) => a + (b - a) * rnd();
const blobs = [];
function crown(ev, n, x, t0, up, out, rmax) { for (let i = 0; i < n; i++) { const a = rnd() * 6.283; blobs.push({ ev, t0: t0 + rr(-.1, .45), life: rr(1.3, 2.4), p: [x + .5 * Math.cos(a), .9, .5 * Math.sin(a)], v: [Math.cos(a) * rr(out * .4, out), rr(up * .45, up), Math.sin(a) * rr(out * .4, out)], g: 3.2, r: .16 + rmax * rnd() ** 3, a: 1 }); } }
crown(0, 12, xA, tA - .2, 1.5, 1.6, .55);   // a collar at the deck: rising at the whale's own speed made the lumps ride up its tail
crown(1, 14, xB, tHit, 4.2, 2.4, .7);
for (let i = 0; i < 4; i++) blobs.push({ ev: 1, t0: tHit + rr(.1, .5), life: rr(1.6, 2.2), p: [xB + rr(-.2, .2), .9, rr(-.2, .2)], v: [rr(-.3, .3), rr(3.5, 5.5), rr(-.3, .3)], g: 4.5, r: rr(.28, .55), a: 1 });
for (let i = 0; i < 3; i++) blobs.push({ ev: 1, t0: tHit + rr(0, .3), life: rr(2.2, 2.8), p: [xB + rr(-.8, .8), .9, rr(-.6, .6)], v: [rr(-.3, .3), rr(.3, .6), rr(-.3, .3)], g: .2, r: rr(.85, 1.25), a: .8 });
function splashAt(t) {
  const list = [], ev = [[], []];
  for (const b of blobs) {
    const age = t - b.t0, pr = age / b.life; if (age < 0 || pr > 1) continue;
    const k = 1 - .35 * pr, p = [b.p[0] + b.v[0] * age * k - WIND * P.wind * age, Math.max(.4, b.p[1] + b.v[1] * age * k - .5 * b.g * age * age), b.p[2] + b.v[2] * age * k];
    const vel = [b.v[0] * (1 - .7 * pr), b.v[1] * (1 - .7 * pr) - b.g * age, b.v[2] * (1 - .7 * pr)], sp = Math.hypot(...vel), st = Math.min(1.5, sp * .12) / Math.max(sp, 1e-6);
    const e = { p, r: b.r * (1 + .6 * Math.sqrt(pr)), v: vel.map(x => x * st), a: b.a * sm(0, .08, pr) * (1 - pr) ** .7 };
    list.push(e); ev[b.ev].push(e);
  }
  const bounds = ev.map(l => { if (!l.length) return [0, 0, 0, 0]; const c = [0, 1, 2].map(i => l.reduce((s, e) => s + e.p[i], 0) / l.length); return [...c, Math.max(...l.map(e => Math.hypot(...e.p.map((x, i) => x - c[i])) + e.r * (1 + Math.hypot(...e.v))))]; });
  clouds.setBlobs(list.sort((a, b) => b.a * b.r - a.a * a.r), bounds);
  const cv = cu.covK.value, cf = Math.fround(cv); const ck = (cf > Math.fround(-1e38) && cf < Math.fround(1e38)) ? cv : 0;
  const top = Math.max(2.2 + .3 * Math.max(0, ck), ...bounds.filter(b => b[3] > 0).map(b => b[1] + b[3])); cu.slabTop.value = top;
  const hole = (x, t0, dur, r0, r1, d) => { const pr = (t - t0) / dur; return pr < 0 || pr > 1 ? [0, 0, 0, 0] : [x, 0, r0 + (r1 - r0) * Math.sqrt(pr), d * sm(0, .1, pr) * (1 - sm(.4, 1, pr))]; };
  cu.holes.value[0].set(...hole(xA + .4, tA - .4, 3, .6, 1.9, .8)); cu.holes.value[1].set(...hole(xB, tHit - .1, 3.2, .8, 2.4, 1));
}

// ---- drops: a few hundred ballistic sprites, sized by distance so near ones read as drops, far ones as glints
const drops = [], mist = [], G = 5;
const fling = (n, x, t0, t1, up, out, s0, s1) => { for (let i = 0; i < n; i++) { const a = rnd() * 6.283, o = rr(out * .3, out); drops.push({ t0: rr(t0, t1), p: [x + rr(-.5, .5), .9, rr(-.4, .4)], v: [Math.cos(a) * o, rr(up * .4, up), Math.sin(a) * o], life: rr(1, 1.8), s: rr(s0, s1) }); } };
fling(110, xA, tA - .3, tA + .6, 6, 2.2, .02, .045); fling(170, xB, tHit - .05, tHit + .5, 7.5, 3, .02, .05);
for (let i = 0; i < 140; i++) { const t0 = rr(.2, 3.2), p = path(t0), f = rr(-.5, .5); drops.push({ t0, p: [p.x + Math.cos(p.heading) * f * L * .9, p.y + Math.sin(p.heading) * f * L * .9 - .3, p.z + rr(-.25, .25)], v: [rr(-.4, .4), rr(-.6, 0), rr(-.3, .3)], life: rr(1, 2), s: rr(.015, .04) }); }
// ---- blowhole spout: on surfacing and at the apex, a sunlit V-shaped plume rises, spreads and falls back as droplets, with a small foam ring at the hole
let sseed = 97; const srnd = () => (sseed = (sseed * 16807) % 2147483647) / 2147483647, sr = (a, b) => a + (b - a) * srnd();
const SPOUT = [{ t: tA + .12, pow: .86 }, { t: TM - .38, pow: 1 }];
for (const ev of SPOUT) {
  for (let i = 0; i < 110; i++) {                   // two misty plumes leaning apart into a V, expanding as they climb
    const side = srnd() < .5 ? -1 : 1, p0 = sr(0, .22), t0 = ev.t + p0, b = blowAt(t0);
    mist.push({ t0, p: [b.p[0] + side * sr(.01, .045), b.p[1] + .02, b.p[2] + sr(-.04, .04)],
      v: [b.v[0] + side * sr(.28, 1.0) * (.4 + .6 * ev.pow) + sr(-.08, .08), b.v[1] + sr(1.55, 3.1) * ev.pow, b.v[2] + sr(-.32, .32) * ev.pow],
      g: sr(1.35, 2.3), life: sr(.7, 1.18), s0: sr(.065, .115), s1: sr(.24, .46), a: sr(.38, .62) });
  }
  for (let i = 0; i < 30; i++) {                    // a looser central veil joining the V
    const t0 = ev.t + sr(0, .26), b = blowAt(t0);
    mist.push({ t0, p: [b.p[0] + sr(-.03, .03), b.p[1] + .02, b.p[2] + sr(-.03, .03)],
      v: [b.v[0] + sr(-.2, .2), b.v[1] + sr(1.0, 2.2) * ev.pow, b.v[2] + sr(-.24, .24)], g: sr(1.45, 2.4), life: sr(.6, 1), s0: sr(.055, .095), s1: sr(.18, .32), a: sr(.3, .5) });
  }
  for (let i = 0; i < 95; i++) {                    // droplets thrown up along the V, then pulled back down
    const side = srnd() < .5 ? -1 : 1, t0 = ev.t + sr(0, .3), b = blowAt(t0);
    drops.push({ t0, p: [b.p[0] + side * sr(0, .04), b.p[1] + .015, b.p[2] + sr(-.045, .045)],
      v: [b.v[0] + side * sr(.2, .75) * (.4 + .6 * ev.pow) + sr(-.14, .14), b.v[1] + sr(1.15, 3.25) * ev.pow, b.v[2] + sr(-.4, .4) * ev.pow],
      life: sr(.82, 1.5), s: sr(.018, .05), a: .92, g: 5, wind: 1 });
  }
  for (let i = 0; i < 10; i++) {                    // small ring of foam around the blowhole, hugging the head top
    const a = srnd() * 6.283, rad = sr(.9, 1.65), t0 = ev.t + sr(0, .1), b = blowAt(t0);
    const p0 = pointAt(t0, whale.surfacePoint(whale.blowholeU + Math.cos(a) * .022 * rad, whale.blowholePhi + Math.sin(a) * .13 * rad));
    drops.push({ t0, p: [p0[0], p0[1] + .006, p0[2]],
      v: [b.v[0] + Math.cos(a) * sr(.02, .11), b.v[1] + sr(.03, .14), b.v[2] + Math.sin(a) * sr(.02, .11)], life: sr(1.1, 1.75), s: sr(.02, .044), a: 1, g: .12, wind: 0 });
  }
}
// ---- water sheeting off the body during the breach
for (let i = 0; i < 20; i++) {
  const t0 = sr(.42, 5.7), u = sr(.17, .93), phi = sr(0, 6.283), p0 = pointAt(t0, whale.surfacePoint(u, phi)), c = path(t0);
  const dx = p0[0] - c.x, dy = p0[1] - c.y, dz = p0[2] - c.z, dn = Math.hypot(dx, dy, dz) || 1;
  drops.push({ t0, p: p0, v: [dx / dn * sr(.15, .55) + sr(-.22, .22), dy / dn * sr(.1, .38) - sr(.08, .32), dz / dn * sr(.15, .55) + sr(-.18, .18)],
    life: sr(.85, 1.6), s: sr(.014, .036), a: .84, g: 5, wind: 1 });
}
const DN = drops.length, dpos = new Float32Array(DN * 3), dal = new Float32Array(DN), dsz = new Float32Array(DN), dg = new THREE.BufferGeometry();
dg.setAttribute('position', new THREE.BufferAttribute(dpos, 3)); dg.setAttribute('alpha', new THREE.BufferAttribute(dal, 1)); dg.setAttribute('size', new THREE.BufferAttribute(dsz, 1));
const dU = { px: { value: 500 }, sunCol: uni.sunCol, night: uni.night, glowCol: uni.glowCol };
const dScene = new THREE.Scene(), dPts = new THREE.Points(dg, new THREE.ShaderMaterial({ transparent: true, depthTest: true, depthWrite: false, uniforms: dU,
  vertexShader: 'attribute float alpha, size; varying float vA; uniform float px; void main(){ vec4 mv = modelViewMatrix*vec4(position,1.); float s = size*px/-mv.z; vA = alpha*clamp(s/1.5, .25, 1.); gl_PointSize = max(s, 1.); gl_Position = projectionMatrix*mv; }',
  fragmentShader: 'varying float vA; uniform vec3 sunCol, glowCol; uniform float night; void main(){ float d = length(gl_PointCoord - .5)*2.; gl_FragColor = vec4(mix(mix(vec3(1., .93, .85), sunCol*.5, d*d), glowCol*1.4, night), smoothstep(1., .4, d)*vA*(1. + night)); }' }));
dPts.frustumCulled = false; dScene.add(dPts);
function dropsAt(t) {
  for (let i = 0; i < DN; i++) {
    const d = drops[i], age = t - d.t0, pr = age / d.life, g = d.g ?? G; dal[i] = 0; if (age < 0 || pr > 1) continue;
    const y = d.p[1] + d.v[1] * age - .5 * g * age * age, fall = d.v[1] - g * age; if (fall < 0 && y < DECK + .2) continue;   // back into the cloud
    dpos.set([d.p[0] + d.v[0] * age - WIND * P.wind * age * (d.wind ?? 1), y, d.p[2] + d.v[2] * age], i * 3);
    dal[i] = (d.a ?? .6) * (1 - sm(.6, 1, pr)) * Math.min(1, age * 10); dsz[i] = d.s;
  }
  for (const k of ['position', 'alpha', 'size']) dg.attributes[k].needsUpdate = true;
}
// ---- spout mist: soft expanding lit puffs, separate from the hard droplets so they stay hazy
const MN = mist.length, mpos = new Float32Array(MN * 3), mal = new Float32Array(MN), msz = new Float32Array(MN), mg = new THREE.BufferGeometry();
mg.setAttribute('position', new THREE.BufferAttribute(mpos, 3)); mg.setAttribute('alpha', new THREE.BufferAttribute(mal, 1)); mg.setAttribute('size', new THREE.BufferAttribute(msz, 1));
const mU = { px: dU.px, sunCol: uni.sunCol, night: uni.night, glowCol: uni.glowCol };
const mPts = new THREE.Points(mg, new THREE.ShaderMaterial({ transparent: true, depthTest: true, depthWrite: false, uniforms: mU,
  vertexShader: 'attribute float alpha, size; varying float vA; uniform float px; void main(){ vec4 mv = modelViewMatrix*vec4(position,1.); float s = size*px/-mv.z; vA = alpha*clamp(s/6., .25, 1.); gl_PointSize = max(s, 2.); gl_Position = projectionMatrix*mv; }',
  fragmentShader: 'varying float vA; uniform vec3 sunCol, glowCol; uniform float night; void main(){ float d = length(gl_PointCoord - .5)*2.; vec3 lit = mix(vec3(1.28, 1.17, 1.02), sunCol, .22); gl_FragColor = vec4(mix(lit, glowCol*1.3, night*.75), smoothstep(1., .12, d)*vA); }' }));
mPts.frustumCulled = false; mPts.renderOrder = 2; dScene.add(mPts);
const ride = makeRide(THREE, { whale, pointAt, clouds, wScene, fxScene: dScene, camera: cam, T, tHit });
function spoutAt(t) {
  for (let i = 0; i < MN; i++) {
    const m = mist[i], age = t - m.t0, pr = age / m.life; mal[i] = 0; if (age < 0 || pr > 1) continue;
    const k = 1 - .34 * pr;
    mpos.set([m.p[0] + m.v[0] * age * k - WIND * P.wind * age * .35, m.p[1] + m.v[1] * age * k - .5 * m.g * age * age, m.p[2] + m.v[2] * age * k], i * 3);
    mal[i] = m.a * sm(0, .12, pr) * (1 - pr) ** 1.35; msz[i] = m.s0 + (m.s1 - m.s0) * Math.sqrt(pr);
  }
  for (const k of ['position', 'alpha', 'size']) mg.attributes[k].needsUpdate = true;
}

// ---- one frame. passes > 1 accumulates jittered passes at a fixed time (film stills); the live page adds one pass per frame.
const wRT = new THREE.WebGLRenderTarget(4, 4, { samples: 4 }), size = new THREE.Vector2(), depthOnly = new THREE.MeshBasicMaterial({ colorWrite: false, side: THREE.DoubleSide });
const LV = [.3, .4, .5, .65, .8, 1]; const mobile = matchMedia('(pointer: coarse), (max-width: 700px)').matches;
let lv = !film && mobile ? 2 : 3, scale = LV[lv], sceneT = -1, sunKey = '', prevTod = null;   // fixed steps: a size change drops the history
function frame(t, { reset = false, passes = 1, live = false, moving = false } = {}) {
  R.getDrawingBufferSize(size); const w = size.x, h = size.y;
  if (wRT.width !== w || wRT.height !== h) { wRT.setSize(w, h); reset = true; }
  const key = [P.azimuth, P.elevation, P.cut, P.nightBlend, P.auroraGain, P.bearing, P.cover, view.sunB, view.sunE].join();
  const tod = P.tod ?? TOD[2].at;
  let todChanged = false;
  if (key !== sunKey || tod !== prevTod) {
    const todJump = prevTod == null || key !== sunKey || Math.min(Math.abs(tod - prevTod), Math.abs(Math.abs(tod - prevTod) - 4 / 3)) > .02;
    sunKey = key; prevTod = tod; setTod(tod, P.bearing);
    cu.cut.value = P.cut; cu.covK.value = (P.cover - .5) * 2;
    if (todJump) reset = true; else todChanged = true;
  }
  const timeMoved = t !== sceneT; sceneT = t;
  let dt = t - phaseT; if (dt < -T / 2) dt += T; phaseT = t; phase = live ? phase + dt * P.wind : t * P.wind;   // a wind change never jumps the clouds; the loop wrap neither
  cu.time.value = phase; cu.hfP.value.w = phase * WIND; cu.clock.value = uni.clock.value = t; poseAt(t); splashAt(t); dropsAt(t); spoutAt(t);
  const wp = path(t); cu.glowPos.value.set(wp.x, wp.y, wp.z, .55 * cu.night.value);
  uni.sunDir.value.copy(SUN).transformDirection(cam.matrixWorldInverse); uni.upV.value.set(0, 1, 0).transformDirection(cam.matrixWorldInverse);
  dU.px.value = h / (2 * Math.tan(cam.fov * rad / 2));
  clouds.whaleDistance(wScene, cam, w, h);
  R.setRenderTarget(wRT); R.setClearColor(0, 0); R.clear(); R.render(wScene, cam); R.setRenderTarget(null);
  const cw = Math.max(64, Math.round(w * scale)), ch = Math.max(64, Math.round(h * scale));
  cu.steps.value = moving && P.cam !== 'ride' ? 90 : 160;   // Ride flies low: fewer steps cut hard edges in the clouds
  for (let i = 0; i < passes; i++) clouds.render(cam, cw, ch, { reset: reset && i === 0, minBlend: live && (timeMoved || todChanged) ? .06 : 0, splashBlend: live && timeMoved ? .6 : 0, whaleBlend: live && timeMoved ? .75 : 0 });
  R.setRenderTarget(null); R.clear(); clouds.composite(wRT.texture);
  wScene.overrideMaterial = depthOnly; R.render(wScene, cam); wScene.overrideMaterial = null; R.render(dScene, cam);   // whale depth first, so drops behind the body stay hidden
}

const report = () => {                                // Live measures the home apex. Film measures the last rendered frame.
  if (!film) { place(HOME); uni.clock.value = TM; poseAt(TM); }
  const v = new THREE.Vector3(), b = [1e9, 1e9, -1e9, -1e9];
  for (const m of whale.meshes) { const a = m.geometry.attributes.position.array; for (let o = 0; o < a.length; o += 3) { v.set(a[o], a[o + 1], a[o + 2]).applyMatrix4(m.matrixWorld).project(cam); b[0] = Math.min(b[0], v.x); b[1] = Math.min(b[1], v.y); b[2] = Math.max(b[2], v.x); b[3] = Math.max(b[3], v.y); } }
  const s = v.copy(SUN).add(cam.position).project(cam);
  return { bboxNdc: b.map(x => +x.toFixed(3)), sunNdc: [+s.x.toFixed(3), +s.y.toFixed(3)], sunInside: s.x > b[0] && s.x < b[2] && s.y > b[1] && s.y < b[3], tA: +tA.toFixed(2), tHit: +tHit.toFixed(2), apexY: +YA.toFixed(2) };
};

if (film) {
  const W = dim(q.get('w'), 1280), H = dim(q.get('h'), 720), SPP = dim(q.get('spp'), 8, 64);   // URL numbers are untrusted: bounded pixels and passes
  R.setPixelRatio(1); R.setSize(W, H, false); setAspect(W, H);
  // film clock: the breach slows into the hang (the sun and the whale lock together), then the sky turns to night; film seconds map to scene seconds
  const FT = 14, spd = s => 1 - .62 * Math.exp(-(((s - TM) / 1.3) ** 2)), tab = [0]; for (let s = 0; s < T; s += .005) tab.push(tab[tab.length - 1] + .005 / spd(s));
  const sceneAt = t => { const x = clamp(t / FT) * tab[tab.length - 1]; let i = 0, j = tab.length - 1; while (j - i > 1) { const m = (i + j) >> 1; tab[m] < x ? (i = m) : (j = m); } return (i + (x - tab[i]) / (tab[j] - tab[i])) * .005; };
  const todAt = s => lerp(TOD[2].at, 1, sm(2.6, 4.2, s)), filmCam = s => { const u = (s - TM) / (s < TM ? TM : T - TM), k = 1 - Math.abs(u), n = sm(2.6, TM + 1.6, s), e = sm(7, 9.6, s); return { yaw: HOME.yaw - .36 * u * (1 - .2 * Math.abs(u)), pitch: HOME.pitch + .04 * Math.sin(u * 1.6) + .08 * n , r: HOME.r * (1 - .16 * sm(.2, 1, k)) }; };
  window.drawAt = (t, fmt = 'jpeg') => {
    if (!Number.isFinite(t)) throw Error('Pass finite film seconds');
    const s = sceneAt(t); P.tod = todAt(s); Object.assign(view, filmCam(s)); place(view); cam.lookAt(P0.x, P0.y + 3.6 * sm(6.6, 9.4, s), P0.z); cam.updateMatrixWorld(); frame(s, { reset: true, passes: SPP }); return fmt === 'png' ? canvas.toDataURL('image/png').slice(22) : canvas.toDataURL('image/jpeg', .93).slice(23);
  };
  window.filmSeconds = FT; window.sceneAt = sceneAt;
  window.report = report; msg.remove(); window.ready = true;
} else startLive();

function startLive() {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches, ui = document.getElementById('ui'), DPRS = mobile ? [1, .75] : [1.5, 1.25, 1, .75].filter(d => d <= Math.max(1, devicePixelRatio || 1));
  Object.assign(P, { tod: TOD[2].at });
  const DEF = { ...P };
  let t = reduce ? TM : 0, play = !reduce, last = performance.now(), camMoved = true, dragging = false, ft = 16, raf = 0, tick = 0, lastIn = -1e9, wasStill = false, drawnT = -1, di = 0, slow = 0, fly = 0;
  const poke = () => { lastIn = performance.now(); };   // any input counts as moving for 300 ms, so a paused slider drag stays cheap
  const resize = () => { R.setPixelRatio(DPRS[di]); R.setSize(innerWidth, innerHeight, false); setAspect(innerWidth, innerHeight); camMoved = true; };
  addEventListener('resize', resize); resize();
  // one finger or mouse orbits, two fingers pinch to zoom, the wheel zooms; the camera stays above the cloud tops. In flight, drag steers relative to the tangent.
  const pts = new Map(); let pinch0 = 0;
  const lim = () => { view.r = clamp(view.r, 4, 40); view.pitch = clamp(view.pitch, Math.asin(clamp((2.5 - P0.y) / view.r, -1, 1)), 1.35); camMoved = true; poke(); };
  const takeOver = () => { if (P.cam === 'fly') P.cam = 'orbit'; };
  canvas.addEventListener('pointerdown', e => { if (P.cam === 'ride') return; canvas.setPointerCapture(e.pointerId); pts.set(e.pointerId, [e.clientX, e.clientY]); dragging = true; if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch0 = Math.hypot(a[0] - b[0], a[1] - b[1]); } });
  canvas.addEventListener('pointermove', e => {
    if (!pts.has(e.pointerId)) return; const p = pts.get(e.pointerId), dx = e.clientX - p[0], dy = e.clientY - p[1]; pts.set(e.pointerId, [e.clientX, e.clientY]);
    if (e.defaultPrevented) return;
    if (pts.size === 1 && P.cam === 'fly') {
      steer.x = clamp(steer.x - dx*.004, -.7, .7); steer.y = clamp(steer.y - dy*.004, -.45, .45);
      camMoved = true; poke();
    } else if (pts.size === 1) { view.yaw -= dx * .005; view.pitch += dy * .004; lim(); }
    else if (pts.size === 2) { const [a, b] = [...pts.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]); if (pinch0 > 0) { takeOver(); view.r *= pinch0 / d; lim(); } pinch0 = d; }
  });
  const up = e => { pts.delete(e.pointerId); pinch0 = 0; if (!pts.size) dragging = false; };
  canvas.addEventListener('pointerup', up); canvas.addEventListener('pointercancel', up);
  canvas.addEventListener('wheel', e => { e.preventDefault(); if (P.cam === 'ride') return; takeOver(); view.r *= Math.exp(e.deltaY * (e.deltaMode === 1 ? 33 : 1) * .001); lim(); }, { passive: false });   // line-mode wheels (Firefox) report lines, not pixels
  const rideKeys = { ArrowLeft: 'left', a: 'left', A: 'left', ArrowRight: 'right', d: 'right', D: 'right', ArrowUp: 'up', w: 'up', W: 'up', ArrowDown: 'down', s: 'down', S: 'down' };
  addEventListener('keydown', e => {
    if (P.cam !== 'ride' || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target?.tagName || '')) return;
    if (e.key === 'Escape' && document.getElementById('panel')?.hidden === false) return;   // the panel closes first
    if (e.key === ' ' && e.target?.tagName === 'BUTTON') return;                             // a focused button keeps Space
    const k = rideKeys[e.key];
    if (k) { ride.setInput(k, true); e.preventDefault(); }
    if (e.key === ' ') { if (!e.repeat) ride.jump(); e.preventDefault(); }
    if (e.key === 'Escape') { live.update({ cam: 'orbit' }); e.preventDefault(); }
  });
  addEventListener('keyup', e => {
    const k = rideKeys[e.key];
    if (k) { ride.setInput(k, false); if (P.cam === 'ride') e.preventDefault(); }
  });
  addEventListener('blur', () => { for (const k of Object.values(rideKeys)) ride.setInput(k, false); });   // a key released elsewhere sends no keyup
  // Closed centripetal spline. Skim the near lip, cross the window and climb out behind it.
  const rail = new THREE.CatmullRomCurve3([
    [-2,4.4,9], [-5.25,3.8,4], [-6.1,3.15,-1], [-6.1,3.6,-5], [-6.1,3.8,-9],
    [-3,5,-13], [4,5.6,-11], [8,3.1,-3], [7,3.8,6], [3,5,10]
  ].map(p => new THREE.Vector3(...p)), true);
  const steer = new THREE.Vector2(), ahead = new THREE.Vector3();
  function placeFlight() {
    const u = (fly / 36) % 1;
    rail.getPointAt(u, cam.position);
    cam.lookAt(rail.getPointAt((u + .045) % 1, ahead));
    cam.rotateY(steer.x); cam.rotateX(steer.y); cam.updateMatrixWorld();
  }
  // adaptive cost: the cloud pass resolution follows the frame time; once nothing moves it climbs to full and the image settles. If the lowest level still runs slow, the pixel ratio drops too.
  function loop(now) {
    const raw = Math.min(1000, now - last), dt = Math.min(.1, raw / 1000); last = now; ft = lerp(ft, raw, .25);
    if (play) { t += dt; if (t >= T) t -= T; }
    if (P.cam === 'fly' && play) { fly += dt; camMoved = true; }
    const moving = dragging || now - lastIn < 300, still = !play && !camMoved && !moving;
    if (still || !tick) tick = now; else if (now - tick > 400) {
      tick = now; lv = ft > 34 ? Math.max(0, lv - 1) : ft < 20 ? Math.min(LV.length - 1, lv + 1) : lv;
      slow = lv === 0 && ft > 40 ? slow + 1 : 0;
      if (slow > 4 && di < DPRS.length - 1) { di++; slow = 0; resize(); }
    }
    if (di && (still || (lv === LV.length - 1 && ft < 20))) { di--; resize(); }
    scale = still ? 1 : LV[lv];
    // settling restarts the history when motion stops or the time jumps while still, so a pause or scrub sharpens at full scale with no trails
    const settle = still && (!wasStill || t !== drawnT); wasStill = still;
    const riding = P.cam === 'ride';
    if (riding) camMoved = true;
    if (settle || riding || !(still && clouds.samples >= 48)) {
      let sceneNow = t;
      if (riding) t = sceneNow = ride.tick(play ? dt : 0);   // the slider follows the ride's clock
      else if (P.cam === 'fly') placeFlight(); else place(view);
      frame(sceneNow, { reset: camMoved || settle, live: true, moving: riding || !still }); drawnT = t;
    }
    camMoved = false; live.onFrame?.(t, { fps: 1000 / ft, scale: scale * DPRS[di] / DPRS[0], level: lv });
    raf = requestAnimationFrame(loop);
  }
  document.addEventListener('visibilitychange', () => { cancelAnimationFrame(raf); if (!document.hidden) { last = performance.now(); raf = requestAnimationFrame(loop); } });
  const live = window.live = {
    T, view, home: HOME, params: P, report, ride,
    get t() { return t; }, setT: v => { t = v; play = false; camMoved = true; poke(); },
    get playing() { return play; }, setPlay: p => { play = p; },
    update: v => {
      if (v.cam && v.cam !== P.cam) {
        camMoved = true; fly = 0; steer.set(0, 0);
        if (v.cam === 'ride') { ride.enter(); play = true; }   // a paused or scrubbed page must not give a frozen ride
        else if (P.cam === 'ride') { ride.exit(); setAspect(innerWidth, innerHeight); }
      }
      Object.assign(P, v);
      for (const [k, lo, hi] of [['azimuth', -180, 180], ['elevation', -35, 89], ['cut', 0, 1], ['nightBlend', 0, 1]]) {
        if (P[k] != null) P[k] = clamp(P[k], lo, hi);
      }
      poke();
    },
    resetView: () => { if (P.cam === 'ride') { ride.exit(); setAspect(innerWidth, innerHeight); } Object.assign(view, HOME); P.cam = 'orbit'; camMoved = true; },
    setTod: v => live.update({ tod: v }), defaults: DEF,
    get azimuth() { return sunAngles()[0]; }, get elevation() { return sunAngles()[1]; },
    get samples() { return clouds.samples; }, get scale() { return scale; }, get ft() { return ft; }, get dpr() { return DPRS[di]; },
    set: v => { Object.assign(view, v); lim(); },
    setLevel: v => { lv = clamp(Math.round(v), 0, LV.length - 1); scale = LV[lv]; camMoved = true; },
  };
  import('./ui.js').then(({ mountUI }) => { mountUI(live); ui.hidden = false; });
  msg.remove(); window.ready = true; raf = requestAnimationFrame(loop);
}
}
