// Volumetric cloud sea, our own code: raymarched cumulus heaps eroded by 3D noise, lit toward the sun, crisped by blue-noise jitter and accumulation.
import * as THREE from 'three';

const HF = 256, HP = 24, NN = 64, BN = 64, MAXB = 32;  // heightfield texels and period (units), noise voxels, blue-noise size, splash blobs

function rng(s) { return () => (s = (s * 16807) % 2147483647) / 2147483647; }
function bakeHeight(seed = 7) {               // union of spherical caps: rounded heaps with sharp valleys between them, tileable
  const r = rng(seed), h = new Float32Array(HF * HF), k = HF / HP;
  for (let i = 0; i < 420; i++) {
    const cx = r() * HF, cy = r() * HF, rad = (.3 + 2.8 * r() ** 3.2) * k, top = rad * (.5 + .25 * r()) / k, R = Math.ceil(rad);
    for (let y = -R; y <= R; y++) for (let x = -R; x <= R; x++) {
      const q = 1 - (x * x + y * y) / (rad * rad); if (q <= 0) continue;
      const o = ((Math.floor(cy) + y + HF) % HF) * HF + (Math.floor(cx) + x + HF) % HF; h[o] = Math.max(h[o], top * Math.sqrt(q));
    }
  }
  let mx = 0; for (const v of h) mx = Math.max(mx, v);
  const d = new Uint8Array(HF * HF); for (let i = 0; i < d.length; i++) d[i] = Math.round(h[i] / mx * 255);
  const t = new THREE.DataTexture(d, HF, HF, THREE.RedFormat); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.magFilter = t.minFilter = THREE.LinearFilter; t.needsUpdate = true;
  return { tex: t, data: d };
}
function bakeNoise(seed = 3) {                // billows: inverted Worley at 8 and 16 cells per side, tileable
  const r = rng(seed), d = new Uint8Array(NN ** 3), lay = [[8, .65], [16, .35]].map(([c, w]) => ({ c, w, f: Float32Array.from({ length: c ** 3 * 3 }, r) }));
  for (let z = 0; z < NN; z++) for (let y = 0; y < NN; y++) for (let x = 0; x < NN; x++) {
    let v = 0;
    for (const { c, w, f } of lay) {
      const s = NN / c, px = x / s, py = y / s, pz = z / s, ix = Math.floor(px), iy = Math.floor(py), iz = Math.floor(pz); let m = 9;
      for (let k = -1; k <= 1; k++) for (let j = -1; j <= 1; j++) for (let i = -1; i <= 1; i++) {
        const cx = ix + i, cy = iy + j, cz = iz + k, o = ((((cz + c) % c) * c + (cy + c) % c) * c + (cx + c) % c) * 3;
        m = Math.min(m, (cx + f[o] - px) ** 2 + (cy + f[o + 1] - py) ** 2 + (cz + f[o + 2] - pz) ** 2);
      }
      v += w * (1 - Math.min(1, Math.sqrt(m)));
    }
    d[(z * NN + y) * NN + x] = Math.round(v * 255);
  }
  const t = new THREE.Data3DTexture(d, NN, NN, NN); t.format = THREE.RedFormat; t.wrapS = t.wrapT = t.wrapR = THREE.RepeatWrapping; t.magFilter = t.minFilter = THREE.LinearFilter; t.needsUpdate = true; return t;
}
function bakeBlueNoise(seed = 5) {            // void-and-cluster ranks on a torus: jitter that never clumps, so few frames converge
  const n = BN * BN, sg = 1.9, K = new Float32Array(n), r = rng(seed), on = new Uint8Array(n), E = new Float32Array(n), rank = new Uint16Array(n);
  for (let y = 0; y < BN; y++) for (let x = 0; x < BN; x++) { const dx = Math.min(x, BN - x), dy = Math.min(y, BN - y); K[y * BN + x] = Math.exp(-(dx * dx + dy * dy) / (2 * sg * sg)); }
  const splat = (i, s) => { const ix = i % BN, iy = (i / BN) | 0; for (let y = 0; y < BN; y++) { const ky = ((y - iy + BN) % BN) * BN, ey = y * BN; for (let x = 0; x < BN; x++) E[ey + x] += s * K[ky + (x - ix + BN) % BN]; } };
  const pick = (want, best) => { let b = -1, bv = best ? -1e9 : 1e9; for (let i = 0; i < n; i++) if (on[i] === want && (best ? E[i] > bv : E[i] < bv)) { bv = E[i]; b = i; } return b; };
  for (let i = 0, m = n / 10; i < m; i++) { const j = (r() * n) | 0; if (!on[j]) { on[j] = 1; splat(j, 1); } }
  for (let it = 0; it < 400; it++) { const c = pick(1, true); on[c] = 0; splat(c, -1); const v = pick(0, false); on[v] = 1; splat(v, 1); if (v === c) break; }
  const on0 = on.slice(), E0 = E.slice(), ones = on.reduce((a, b) => a + b, 0);
  for (let k = ones - 1; k >= 0; k--) { const c = pick(1, true); on[c] = 0; splat(c, -1); rank[c] = k; }
  on.set(on0); E.set(E0);
  for (let k = ones; k < n; k++) { const v = pick(0, false); on[v] = 1; splat(v, 1); rank[v] = k; }
  const d = new Uint8Array(n); for (let i = 0; i < n; i++) d[i] = Math.floor(rank[i] / n * 256);
  const t = new THREE.DataTexture(d, BN, BN, THREE.RedFormat); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.needsUpdate = true; return t;
}

const FRAG = `precision highp float; precision highp sampler3D;
uniform sampler3D nTex; uniform sampler2D bnTex, histA, histB, hfTex, wDist;
uniform mat4 projInv, camW; uniform vec3 camPos, sunDir, sunCol, zen, hor, hazeCol;
uniform vec2 res, jit; uniform float frame, blend, splashBlend, whaleBlend, steps, time, sunR, slabTop, covK, night, expo, clock;
uniform vec3 discCol, haloTint, glowCol; uniform vec4 glowPos;
uniform vec4 hfP, holes[2], blobA[${MAXB}], blobB[${MAXB}], bound[2]; uniform int nBlob;
in vec2 vUv; layout(location = 0) out vec4 oFull; layout(location = 1) out vec4 oFront;
const float SE = 14.;
float deckTop(vec2 xz){
  float hv = texture(hfTex, (xz + vec2(hfP.w, 0.)) * hfP.x).r;
  hv = covK >= 0. ? mix(hv, sqrt(hv), covK) + .12*covK : (hv + .4*covK) / (1. + .4*covK);   // cover: fill the valleys, or sink them below the slab into gaps
  float t = hfP.y + hfP.z * hv + min(hv, 0.) * 2.5;
  for(int i = 0; i < 2; i++){ vec4 o = holes[i]; if(o.z > 0.){ float d = length(xz - o.xy) / o.z; t += o.w * (.45*exp(-(d-1.)*(d-1.)*5.) - exp(-d*d*2.2)); } }
  return t;
}
float billow(vec3 p){ return texture(nTex, p*.17).r*.5 + texture(nTex, p*.42 + .21).r*.33 + texture(nTex, p*1.3 + .37).r*.17; }   // big lobes carry smaller ones: cauliflower
float boundDist(vec3 p){ float d = 1e4; for(int r = 0; r < 2; r++) if(bound[r].w > 0.) d = min(d, length(p - bound[r].xyz) - bound[r].w); return d; }
float blobDist(vec3 p){   // conservative distance to any lobe (stretch lengthens a lobe by 1+s), so empty space inside a bound is skipped
  float d = 1e4;
  for(int i = 0; i < ${MAXB}; i++){ if(i >= nBlob) break; d = min(d, length(p - blobA[i].xyz) - blobA[i].w*(1. + length(blobB[i].xyz))); }
  return d;
}
float blobs(vec3 p){
  if(nBlob == 0 || boundDist(p) > 0.) return 0.;
  float f = 0.;
  for(int i = 0; i < ${MAXB}; i++){ if(i >= nBlob) break;
    vec4 A = blobA[i], B = blobB[i]; vec3 d = p - A.xyz; float s = length(B.xyz);
    if(s > 1e-3){ vec3 u = B.xyz/s; d += u*dot(d,u)*(1./(1.+s) - 1.); }
    float q = dot(d,d)/(A.w*A.w); f = max(f, B.w*max(0., 1.-q)*max(0., 1.-q));   // max, not sum: each lobe keeps its own round edge
  }
  return f;
}
float density(vec3 p, out float top){
  top = deckTop(p.xz);
  float h = top - p.y, b = blobs(p);
  if(h < -.45 && b <= 0.) return 0.;
  float n = billow(p + vec3(time*.03, 0., time*.012));
  float d = clamp((h + (n - .5)*.9)*7., 0., 1.);   // thin ramp: a crisp surface, displaced by the billows
  float e = b > 0. ? clamp((b - .3 + (billow(p*3.6 + 4.1) - .5)*1.3)*9., 0., 1.) : 0.;   // noise at the lobes' own scale (radius .3-1) breaks each outline, so lobes are not balls
  return max(d, e);
}
float hg(float c, float g){ float g2 = g*g; return (1.-g2) / pow(1. + g2 - 2.*g*c, 1.5); }
float h13(vec3 p){ p = fract(p*.1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y)*p.z); }
vec3 stars(vec3 rd){   // a star in some cells of a grid on the sky, sized to survive the low-res cloud pass, twinkling
  vec3 d = rd*90., id = floor(d), f = fract(d) - .5; float h = h13(id), o = h13(id + 7.1);
  float s = step(.86, h) * smoothstep(.2, .02, length(f - (vec3(o, h13(id + 3.3), h13(id + 5.9)) - .5)*.5));
  vec3 tint = mix(vec3(.75, .85, 1.3), vec3(1.3, .9, 1.2), o);
  return tint * s * (1. + 3.*step(.985, h)) * (.65 + .35*sin(clock*(2. + 3.*o) + o*40.)) * smoothstep(.0, .12, rd.y);
}
vec3 sky(vec3 rd){
  float e = rd.y, mu = dot(rd, sunDir);
  vec3 c = mix(hor, zen, smoothstep(-.02, .32, e)) + sunCol*haloTint*(.45*pow(max(mu,0.), 5.) + .7*pow(max(mu,0.), 40.));
  c = mix(c, hazeCol, exp(-max(e, 0.)*18.)*.35);
  if(night > 0.){   // night: stars and a slow ribbon of aurora over the horizon
    float band = exp(-pow((e - .26 - .07*sin(rd.x*3.1 + clock*.15) - .04*sin(rd.z*5.3 - clock*.1))/.07, 2.));
    c += night*(stars(rd)*3. + band*mix(vec3(.1, .9, .7), vec3(.8, .3, 1.), .5 + .5*sin(rd.x*2. + rd.z*1.7 + clock*.2))*.75);
  }
  return c + smoothstep(cos(sunR*1.03), cos(sunR*.97), mu)*discCol;
}
vec3 tm(vec3 x){ x *= expo; vec3 c = pow(clamp((x*(2.51*x + .03)) / (x*(2.43*x + .59) + .14), 0., 1.), vec3(1./2.2)); return clamp(mix(vec3(dot(c, vec3(.3, .55, .15))), c, 1.25), 0., 1.); }
void main(){
  vec2 px = gl_FragCoord.xy + jit, uv = px/res;
  vec4 v = projInv * vec4(uv*2. - 1., 1., 1.); vec3 rd = normalize((camW * vec4(normalize(v.xyz/v.w), 0.)).xyz), ro = camPos;
  float wi = texture(wDist, uv).r, zW = wi > 0. ? 1./wi : 1e4;
  float bn = fract(texture(bnTex, gl_FragCoord.xy/${BN}.).r + frame*.61803);
  float yBot = hfP.y - .6, t0 = 0., t1 = 140.;
  if(abs(rd.y) > 1e-5){ float a = (slabTop - ro.y)/rd.y, b = (yBot - ro.y)/rd.y; t0 = max(0., min(a,b)); t1 = min(t1, max(a,b)); }
  else if(ro.y > slabTop || ro.y < yBot) t1 = -1.;
  bool splash = false;
  for(int r = 0; r < 2; r++){ vec4 B = bound[r]; if(B.w > 0.){ vec3 oc = ro - B.xyz; float bb = dot(oc, rd), c = dot(oc,oc) - B.w*B.w; splash = splash || (bb*bb - c > 0. && -bb + sqrt(bb*bb - c) > 0.); } }
  vec3 col = vec3(0.), cF = vec3(0.); float T = 1., TF = 1., tw = 0., wsum = 0.; bool snap = false;
  float mu = dot(rd, sunDir), ph = mix(hg(mu, .6), hg(mu, -.25), .3);
  if(t1 > t0){
    float fine0 = max(.02, t0*.006), t = t0 + fine0*bn, last = 0., fineUntil = -1., ns = splash ? max(steps, 160.) : steps; bool coarse = false;   // splash rays keep the full budget while moving, or they run out inside the lobes and show flat haze
    for(int i = 0; i < 200; i++){
      if(float(i) >= ns || t > t1 || T < .01) break;
      if(!snap && t >= zW){ snap = true; cF = col; TF = T; }
      vec3 p = ro + rd*t; float top, s = density(p, top), fine = max(.02, t*.006);
      if(s > .002){
        if(coarse){ coarse = false; fineUntil = t + fine; t = max(t0, t - last) + fine*bn; continue; }   // overshot the surface: back up and walk in
        float od = 0., lt = 0., tp; int nl = t > 30. ? 3 : 5;
        for(int j = 0; j < 5; j++){ if(j >= nl) break; float l = .04*pow(2.4, float(j)); od += density(p + sunDir*(lt + l*.5), tp) * l; lt += l; }
        float beer = exp(-SE*od*.55), powder = 1. - exp(-SE*od*1.1 - s*2.), depth = clamp((top - p.y)/.7, 0., 1.);
        vec3 amb = mix(hor*.4, zen*1.1 + vec3(.04, .0, .07), .4 + .4*depth) * (1. - .7*depth);
        vec3 L = sunCol*ph*beer*mix(1., powder, .55)*1.5 + amb;
        if(night > 0.) L += night*mix(vec3(.15, .85, 1.), vec3(.85, .2, 1.15), depth)*(.45 + 1.3*depth);   // night: the deck glows from inside, teal at the top, violet deeper
        if(glowPos.w > 0.){ vec3 dw = p - glowPos.xyz; L += glowCol*glowPos.w*exp(-dot(dw, dw)*.3); }   // the whale's own light on the clouds around it
        float tr = exp(-SE*s*fine);
        col += T*L*(1. - tr); tw += T*(1.-tr)*t; wsum += T*(1.-tr); T *= tr;
        t += fine; last = fine;
      } else {
        float st = t < fineUntil ? fine : max(fine*1.5, t*.03), gap = p.y - top - .45, db = boundDist(p); if(db < 0.) db = blobDist(p);
        if(gap > 0. && t >= fineUntil) st = max(st, gap*.6);
        if(db < st) st = max(fine, db);
        coarse = st > fine*1.01; t += st; last = st;
      }
    }
  }
  if(!snap){ cF = col; TF = T; }
  vec3 fl = normalize(vec3(rd.x, .001, rd.z)), hz = mix(sky(fl), hazeCol, .5);
  float far = wsum > 0. ? tw/wsum : 140., fog = 1. - exp(-far/40.);
  col = mix(col, hz*(1. - T), fog); cF = mix(cF, hz*(1. - TF), fog);   // fog the front too, or a buried whale shows as an unfogged silhouette
  vec3 full = tm(col + T*(rd.y < 0. ? hz : sky(rd)));
  float fw = zW < 1e3 ? (1. - exp(-zW/32.))*.5 : fog;
  vec3 front = (TF < .999 ? tm(cF/(1. - TF))*(1. - TF) : vec3(0.)) + TF*fw*tm(hz); float TFo = TF*(1. - fw);   // display-space 'over': the whale is display-referred
  vec4 hA = texture(histA, gl_FragCoord.xy/res), hB = texture(histB, gl_FragCoord.xy/res);
  float b = blend; if(splash) b = max(b, splashBlend); if(zW < 1e3 || hB.a > .01) b = max(b, whaleBlend);
  oFull = vec4(mix(hA.rgb, full, b), mix(hA.a, TFo, b));
  oFront = vec4(mix(hB.rgb, front, b), mix(hB.a, zW < 1e3 ? 1. : 0., b));
}`;
const COMP = `uniform sampler2D A, B, W; varying vec2 vUv;
void main(){ vec4 a = texture2D(A, vUv), b = texture2D(B, vUv), w = texture2D(W, vUv); gl_FragColor = vec4(mix(a.rgb, b.rgb, w.a) + a.a*w.rgb, 1.); }   // w is premultiplied`;
const VQ = 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0., 1.); }';

export function createClouds(renderer) {
  const H = bakeHeight(), nt = bakeNoise(), bn = bakeBlueNoise(), ext = renderer.extensions;
  const float = ext.has('EXT_color_buffer_float') || ext.has('EXT_color_buffer_half_float'), type = float ? THREE.HalfFloatType : THREE.UnsignedByteType;
  const mk = () => new THREE.WebGLRenderTarget(4, 4, { count: 2, type, depthBuffer: false, magFilter: THREE.LinearFilter, minFilter: THREE.LinearFilter });
  const rt = [mk(), mk()]; let cur = 0, n = 0;
  const dist = new THREE.WebGLRenderTarget(4, 4, { type, magFilter: THREE.NearestFilter, minFilter: THREE.NearestFilter });   // 1/distance to the whale per pixel, 0 where none
  const v4 = k => Array.from({ length: k }, () => new THREE.Vector4());
  const u = { hfTex: { value: H.tex }, hfP: { value: new THREE.Vector4(1 / HP, 0, 1.7, 0) }, holes: { value: v4(2) }, nTex: { value: nt }, bnTex: { value: bn }, histA: { value: null }, histB: { value: null }, wDist: { value: dist.texture },
    projInv: { value: new THREE.Matrix4() }, camW: { value: new THREE.Matrix4() }, camPos: { value: new THREE.Vector3() },
    sunDir: { value: new THREE.Vector3(0, .2, -1).normalize() }, sunCol: { value: new THREE.Vector3(1.6, .95, .55) }, zen: { value: new THREE.Vector3(.16, .13, .3) }, hor: { value: new THREE.Vector3(1.05, .52, .36) },
    hazeCol: { value: new THREE.Vector3(.95, .55, .45) }, res: { value: new THREE.Vector2(4, 4) }, jit: { value: new THREE.Vector2() }, frame: { value: 0 }, blend: { value: 1 }, splashBlend: { value: 0 }, whaleBlend: { value: 0 },
    steps: { value: 160 }, time: { value: 0 }, sunR: { value: .07 }, covK: { value: 0 }, night: { value: 0 }, expo: { value: .62 }, clock: { value: 0 },
    discCol: { value: new THREE.Vector3(3.6, 2.6, 1.6) }, haloTint: { value: new THREE.Vector3(1, .62, .4) }, glowCol: { value: new THREE.Vector3() }, glowPos: { value: new THREE.Vector4() }, slabTop: { value: 2 }, blobA: { value: v4(MAXB) }, blobB: { value: v4(MAXB) }, bound: { value: v4(2) }, nBlob: { value: 0 } };
  const quad = m => { const q = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), m), s = new THREE.Scene(); q.frustumCulled = false; s.add(q); return s; };
  const march = quad(new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, uniforms: u, depthTest: false, depthWrite: false, fragmentShader: FRAG,
    vertexShader: 'out vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0., 1.); }' }));
  const cu = { A: { value: null }, B: { value: null }, W: { value: null } }, comp = quad(new THREE.ShaderMaterial({ uniforms: cu, vertexShader: VQ, fragmentShader: COMP, depthTest: false, depthWrite: false }));
  const distMat = new THREE.ShaderMaterial({ side: THREE.DoubleSide, vertexShader: 'varying float vD; void main(){ vec4 mv = modelViewMatrix*vec4(position,1.); vD = length(mv.xyz); gl_Position = projectionMatrix*mv; }',
    fragmentShader: 'varying float vD; void main(){ gl_FragColor = vec4(1./vD); }' });
  const oc = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1), R2 = i => [(i * .7548776662) % 1 - .5, (i * .5698402910) % 1 - .5], cc = new THREE.Color(), deckData = H.data;
  return {
    uniforms: u,
    get samples() { return n; },
    deckTopAt(x, z) {                              // CPU copy of the deck height (no holes, no noise), for camera limits and drops
      const p = u.hfP.value, fx = ((((x + p.w) * p.x) % 1) + 1) % 1 * HF - .5, fz = (((z * p.x) % 1) + 1) % 1 * HF - .5, ix = Math.floor(fx), iz = Math.floor(fz), ax = fx - ix, az = fz - iz;
      const g = (i, j) => deckData[((iz + j + HF) % HF) * HF + (ix + i + HF) % HF] / 255;
      return p.y + p.z * ((g(0, 0) * (1 - ax) + g(1, 0) * ax) * (1 - az) + (g(0, 1) * (1 - ax) + g(1, 1) * ax) * az);
    },
    whaleDistance(scene, cam, w, h) {             // the march reads this to stop at the whale's surface
      if (dist.width !== w || dist.height !== h) dist.setSize(w, h);
      const ov = scene.overrideMaterial; renderer.getClearColor(cc); const ca = renderer.getClearAlpha();
      scene.overrideMaterial = distMat; renderer.setRenderTarget(dist); renderer.setClearColor(0, 0); renderer.clear(); renderer.render(scene, cam);
      scene.overrideMaterial = ov; renderer.setRenderTarget(null); renderer.setClearColor(cc, ca);
    },
    // one jittered pass at w x h into the history. reset: drop the history (camera or light moved). minBlend > 0 lets slow drift through.
    render(cam, w, h, { reset = false, minBlend = 0, splashBlend = 0, whaleBlend = 0 } = {}) {
      for (const r of rt) if (r.width !== w || r.height !== h) { r.setSize(w, h); reset = true; }
      if (reset) n = 0; else if (!float && n > 16) n = 16;
      u.res.value.set(w, h); u.projInv.value.copy(cam.projectionMatrixInverse); u.camW.value.copy(cam.matrixWorld); u.camPos.value.setFromMatrixPosition(cam.matrixWorld);
      u.jit.value.set(...(n ? R2(n) : [0, 0])); u.frame.value = n % 64; u.blend.value = Math.max(1 / (n + 1), minBlend);
      u.splashBlend.value = n ? splashBlend : 1; u.whaleBlend.value = n ? whaleBlend : 1;
      u.histA.value = rt[cur].textures[0]; u.histB.value = rt[cur].textures[1]; cur ^= 1;
      renderer.setRenderTarget(rt[cur]); renderer.render(march, oc); renderer.setRenderTarget(null); n++;
    },
    composite(whaleTex) { cu.A.value = rt[cur].textures[0]; cu.B.value = rt[cur].textures[1]; cu.W.value = whaleTex; renderer.render(comp, oc); },   // cloud in front, whale, cloud and sky behind
    setBlobs(list, bounds) {                       // list: [{p:[x,y,z], r, v:[x,y,z] stretch, a}], bounds: up to 2 [x,y,z,r]
      const k = Math.min(MAXB, list.length); u.nBlob.value = k;
      for (let i = 0; i < k; i++) { const b = list[i]; u.blobA.value[i].set(...b.p, b.r); u.blobB.value[i].set(...b.v, b.a); }
      for (let i = 0; i < 2; i++) u.bound.value[i].set(...(bounds[i] || [0, 0, 0, 0]));
    },
  };
}
export const MAX_BLOBS = MAXB;
