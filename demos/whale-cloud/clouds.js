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
uniform vec2 res, jit; uniform float frame, blend, splashBlend, whaleBlend, steps, time, sunR, slabTop, covK, night, expo, clock, aur, cut;
uniform vec3 discCol, haloTint, glowCol; uniform vec4 glowPos;
uniform vec4 hfP, holes[2], blobA[${MAXB}], blobB[${MAXB}], bound[2]; uniform int nBlob;
in vec2 vUv; layout(location = 0) out vec4 oFull; layout(location = 1) out vec4 oFront;
const float SE = 14.;
float deckTop(vec2 xz){
  float hv = texture(hfTex, (xz + vec2(hfP.w, 0.)) * hfP.x).r;
  float c = (covK > -1e38 && covK < 1e38 && 1. + .4*covK > 1e-6) ? covK : 0.;
  hv = c >= 0. ? mix(hv, sqrt(hv), c) + .12*c : (hv + .4*c) / (1. + .4*c);   // cover: fill the valleys, or sink them below the slab into gaps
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
// A detached arch. Distances underestimate the gap on the long axes.
const vec3 centre = vec3(-6.1, 3.6, -5.), extent = vec3(5., 4., 4.);
float lobe(vec3 q, vec3 r){ return (length(q/r)-1.) * min(r.x,min(r.y,r.z)); }
float bank(vec3 p, float range, out float gap){
  vec3 q = p-centre;
  gap = max(max(abs(q.x)-extent.x,abs(q.y)-extent.y),abs(q.z)-extent.z);
  if(gap > 0.) return 0.;
  float d = lobe(q-vec3(-1.6,.15,0.), vec3(1.34,2.1,1.9));
  d = min(d,lobe(q-vec3(-.9,1.7,-.3),vec3(1.48,1.33,1.5)));
  d = min(d,lobe(q-vec3(.35,1.25,0.),vec3(1.15,.62,1.25)));
  d = min(d,lobe(q-vec3(1.25,-.2,-.55),vec3(.73,1.46,1.18)));
  d = min(d,lobe(q-vec3(-.2,-1.45,.2),vec3(2.85,.88,1.65)));
  d = min(d,lobe(q-vec3(-2.2,-.85,1.3),vec3(1.7,1.28,1.55)));
  d = min(d,lobe(q-vec3(2.03,-1.15,.5),vec3(1.16,.65,.95)));
  d = min(d,lobe(q-vec3(-.84,.24,1.35),vec3(.69,.78,.76)));
  d = min(d,lobe(q-vec3(-1.85,1.66,1.12),vec3(.83,.69,.66)));
  d = min(d,lobe(q-vec3(.44,-1.,1.4),vec3(1.,.51,.71)));
  d = min(d,lobe(q-vec3(2.95,-1.43,.2),vec3(.76,.42,.55)));
  gap = d-1.08;
  if(gap > 0.) return 0.;
  vec3 w = q + vec3(.025, -.009, .012)*time;
  float n = texture(nTex,w*.093).r;
  float detail = mix(billow(w*1.35),.47,smoothstep(18.,50.,range));
  float shell = d - (n-.56)*1.17 - (detail-.53)*1.21;
  // The straight middle span of the flight runs down local Z.
  if(cut > 0.){
    float slot = cut*4.4-abs(q.x)-.16;
    gap = max(gap,slot-.13);
    shell = max(shell,slot);
  }
  return smoothstep(-.13,.14,-shell);
}
float density(vec3 p, float range, out float top, out float gap){
  float cloud = bank(p,range,gap);
  top = deckTop(p.xz);
  float h = top - p.y, b = blobs(p);
  if(h < -.45 && b <= 0.) return cloud;
  float n = billow(p + vec3(time*.03, 0., time*.012));
  float d = clamp((h + (n - .5)*.9)*7., 0., 1.);
  float e = b > 0. ? clamp((b - .3 + (billow(p*3.6 + 4.1) - .5)*1.3)*9., 0., 1.) : 0.;
  return max(cloud,max(d,e));
}
float hg(float c, float g){ float g2 = g*g; return (1.-g2) / pow(1. + g2 - 2.*g*c, 1.5); }
float phase(float mu,float k){ return mix(hg(mu,.72*k),hg(mu,-.25*k),.25); }
float fog(float moment,float tr){
  float d = tr < .99999 ? moment/(1.-tr) : 140.;
  return 1.-exp(-d*(.005+.00019*d));
}
float h13(vec3 p){ p = fract(p*.1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y)*p.z); }
vec3 stars(vec3 rd){   // two-layer starfield: crisp hero stars with subtle halo + dense pinpoint stars, twinkling
  vec3 col = vec3(0.);
  vec3 d1 = rd*58., id1 = floor(d1), f1 = fract(d1) - .5; float h1 = h13(id1), o1 = h13(id1 + 7.1);
  float dist1 = length(f1 - (vec3(o1, h13(id1 + 3.3), h13(id1 + 5.9)) - .5)*.5);
  float s1 = step(.88, h1) * (smoothstep(.15, .01, dist1) + .28*exp(-dist1*dist1*85.));
  vec3 t1 = mix(vec3(.65, .85, 1.45), vec3(1.4, 1.08, .75), o1);
  col += t1 * s1 * (1.2 + 2.5*step(.98, h1)) * (.68 + .32*sin(clock*(1.8 + 2.6*o1) + o1*40.));

  vec3 d2 = rd*120., id2 = floor(d2), f2 = fract(d2) - .5; float h2 = h13(id2 + 13.7), o2 = h13(id2 + 2.9);
  float dist2 = length(f2 - (vec3(o2, h13(id2 + 4.1), h13(id2 + 8.3)) - .5)*.5);
  float s2 = step(.80, h2) * smoothstep(.16, .01, dist2);
  vec3 t2 = mix(vec3(.75, .88, 1.35), vec3(1.25, .88, 1.3), o2);
  col += t2 * s2 * (.7 + 1.4*step(.97, h2)) * (.65 + .35*sin(clock*(2.2 + 3.*o2) + o2*31.));
  return col * smoothstep(.01, .16, rd.y);
}
vec3 sky(vec3 rd){
  float e = rd.y, mu = dot(rd, sunDir);
  float ang = acos(clamp(mu, -1., 1.)), r = ang / max(sunR, 1e-4);
  vec3 c = mix(hor, zen, smoothstep(-.02, mix(.34, .18, night), e));
  c = mix(c, hazeCol, exp(-max(e, 0.)*16.)*.38);

  float limb = smoothstep(1.35, .45, r), core = smoothstep(.85, .15, r);
  float innerBloom = exp(-max(r - .4, 0.)*1.85) * (1. - .45*night);
  float midBloom = exp(-max(r - .2, 0.)*.55) * (.68 - .45*night);
  float wideHalo = (.45*pow(max(mu,0.), 5.) + .68*pow(max(mu,0.), 28.)) * (1. - .55*night);

  c += sunCol*haloTint*wideHalo;
  vec3 disc = mix(sunCol*haloTint*1.5, discCol, .32 + .68*core);
  c += disc*limb*(1. - .18*night) + sunCol*haloTint*(innerBloom*.95 + midBloom*.72);

  if(night > 0.){   // night: richer stars and two layered flowing aurora curtains
    float starMask = smoothstep(1.0, 2.4, r);
    float az = atan(rd.x, max(.15, -rd.z));
    float w1 = .042*sin(az*2.7 + clock*.11) + .024*sin(az*5.8 - clock*.08) + .011*sin(az*11.6 + 1.2*sin(az*3.2) - clock*.13);
    float ay1 = e - (.102 + w1);
    float fold1 = .40 + .60*smoothstep(-.5, .65, sin(az*4.5 + clock*.07));
    float sk1 = smoothstep(-.008, .004, ay1) * (.60*exp(-max(ay1, 0.)*9.5) + .62*exp(-max(ay1, 0.)*28.));
    float s1a = sin(az*56. + 2.8*sin(az*6.2 + clock*.12) - ay1*11. + clock*.20);
    float s1b = sin(az*124. - 1.9*cos(az*13.4 - clock*.16) + ay1*7. - clock*.14);
    float rays1 = (.14 + .76*pow(clamp(.5 + .36*s1a + .24*s1b, 0., 1.), 2.8) + .52*pow(max(s1a, 0.), 8.)) * fold1;
    vec3 col1 = mix(vec3(.06, .98, .66), vec3(.14, .72, 1.08), smoothstep(.003, .052, ay1));
    col1 = mix(col1, vec3(.72, .20, 1.20), smoothstep(.038, .13, ay1));

    float w2 = .048*sin(az*2.1 - clock*.09 + 1.7) + .022*cos(az*5.1 + clock*.11) + .010*sin(az*10.4 - clock*.10);
    float ay2 = e - (.150 + w2);
    float fold2 = .38 + .62*smoothstep(-.4, .6, cos(az*3.8 - clock*.06 + .9));
    float sk2 = smoothstep(-.012, .007, ay2) * exp(-max(ay2, 0.)*9.0);
    float s2a = sin(az*68. - 2.2*sin(az*7.6 - clock*.10) + ay2*9. - clock*.16);
    float s2b = sin(az*138. + 1.6*cos(az*14.8 - clock*.13) - clock*.11);
    float rays2 = (.12 + .78*pow(clamp(.5 + .34*s2a + .22*s2b, 0., 1.), 2.8)) * fold2;
    vec3 col2 = mix(vec3(.10, .86, .90), vec3(.48, .28, 1.16), smoothstep(.008, .082, ay2));
    col2 = mix(col2, vec3(.82, .22, 1.12), smoothstep(.062, .16, ay2));

    float aurFade = smoothstep(.85, 2.5, r);
    vec3 aurora = (sk1*rays1*col1*.30 + sk2*rays2*col2*.22) * aur * mix(.32, 1., aurFade);
    c += night*(stars(rd)*3.8*starMask + aurora);
  }
  return c;
}
vec3 tm(vec3 x){
  x *= expo;
  if(night > 0.){
    vec3 xn = x / (1. + .24*x);
    x = mix(x, xn, night);
  }
  vec3 c = pow(clamp((x*(2.51*x + .03)) / (x*(2.43*x + .59) + .14), 0., 1.), vec3(1./2.2));
  if(night > 0.){
    vec3 cn = c * .94 + vec3(.010, .009, .026) * (1. - c);
    c = mix(c, cn, night);
  }
  return clamp(mix(vec3(dot(c, vec3(.3, .55, .15))), c, 1.25), 0., 1.);
}
void main(){
  vec2 px = gl_FragCoord.xy + jit, uv = px/res;
  vec4 v = projInv * vec4(uv*2. - 1., 1., 1.); vec3 rd = normalize((camW * vec4(normalize(v.xyz/v.w), 0.)).xyz), ro = camPos;
  float wi = texture(wDist, uv).r, zW = wi > 0. ? 1./wi : 1e4;
  float bn = fract(texture(bnTex, gl_FragCoord.xy/${BN}.).r + frame*.61803);
  float yBot = hfP.y - .6, t0 = 0., t1 = 140.;
  if(abs(rd.y) > 1e-5){ float a = (slabTop - ro.y)/rd.y, b = (yBot - ro.y)/rd.y; t0 = max(0., min(a,b)); t1 = min(t1, max(a,b)); }
  else if(ro.y > slabTop || ro.y < yBot) t1 = -1.;
  float deckEntry = t0;
  // Slab intersection with finite bank, including parallel and inside rays.
  vec3 inv = mix(vec3(1.),vec3(-1.),lessThan(rd,vec3(0.)))/max(abs(rd),vec3(1e-8));
  vec3 mid = (centre-ro)*inv, halfSpan = extent*abs(inv);
  vec3 lo = mid-halfSpan, hi = mid+halfSpan;
  float enter = max(0.,max(lo.x,max(lo.y,lo.z))), leave = min(140.,min(hi.x,min(hi.y,hi.z)));
  bool throughBank = enter < leave;
  if(throughBank){
    if(t1 <= t0){ t0 = enter; t1 = leave; }
    else { t0 = min(t0,enter); t1 = max(t1,leave); }
  }
  bool splash = false;
  for(int r = 0; r < 2; r++){ vec4 B = bound[r]; if(B.w > 0.){ vec3 oc = ro - B.xyz; float bb = dot(oc, rd), c = dot(oc,oc) - B.w*B.w; splash = splash || (bb*bb - c > 0. && -bb + sqrt(bb*bb - c) > 0.); } }
  vec3 col = vec3(0.), cF = vec3(0.); float T = 1., TF = 1., tw = 0., twF = 0.; bool snap = false;
  float mu = dot(rd, sunDir);
  vec3 ph = vec3(phase(mu,1.),.5*phase(mu,.5),.25*phase(mu,.25));
  float forward = smoothstep(.2,.95,mu);
  if(t1 > t0){
    // Keep a reserve through the arch and splash so the deck behind them survives.
    float ns = throughBank ? steps * 1.25 : steps; if(splash) ns = max(ns, 160.);
    float t = t0 + max(.02,t0*.006)*bn, last = 0., fineUntil = -1.;
    bool coarse = false;
    for(int i = 0; i < 200; i++){
      if(float(i) >= ns || t > t1 || T < .01) break;
      vec3 p = ro + rd*t; float top, gapBank, s = density(p,t,top,gapBank), fine = max(.02, t*.006);
      if(s > .002){
        if(coarse){ coarse = false; fineUntil = t + fine; t = max(t0, t - last) + fine*bn; continue; }   // overshot the surface: back up and walk in
        float od = 0., lt = 0., tp, gb; int nl = t > 30. ? 3 : 5;
        for(int j = 0; j < 5; j++){
          if(j >= nl) break;
          float l = .04*pow(nl == 3 ? 3.8 : 2.4,float(j));
          od += density(p + sunDir*(lt + l*.5), t, tp, gb) * l; lt += l;
        }
        float tau = SE*od*.64, powder = 1.-exp(-2.*tau);
        float light = dot(ph,exp(-tau*vec3(1.,.5,.25))) * mix(.42+.58*powder,1.,forward);
        float depth = clamp((top-p.y)/.7,0.,1.);
        float up = smoothstep(1.,6.,p.y)*(1.-depth);
        vec3 dayAmb = mix(vec3(.085,.125,.23)+hor*.035, zen*.38+vec3(.05,.12,.19), up);
        vec3 nightAmb = mix(vec3(.036,.028,.092), vec3(.048,.062,.145), up);
        vec3 ambient = mix(dayAmb, nightAmb, night);
        if(gapBank <= 0.){
          float occ = bank(p+vec3(.04,.32,.1),t,gb);
          ambient *= mix(1.48,.5,occ);
        }
        vec3 rimCol = mix(sunCol, mix(discCol*.67, vec3(.78, .84, 1.04), .42*night), forward*(.39 + .25*night));
        float mLight = light * mix(.38, .92, forward);
        float moonRim = mix(light, mLight / (1. + .52 * mLight), night);
        vec3 L = rimCol*moonRim*(.74 - .16*night) + ambient*(1. - (.56 - .12*night)*depth)*(.55 + .45*exp(-tau*.16));
        if(night > 0.) L += night*mix(vec3(.024,.044,.115), vec3(.048,.024,.105), depth)*exp(-tau*.22);
        if(glowPos.w > 0.){ vec3 dw = p - glowPos.xyz; L += glowCol*glowPos.w*exp(-dot(dw, dw)*.16); }   // the whale's own light on the clouds around it
        float ds = min(fine,t1-t), tr = exp(-SE*s*ds);
        if(!snap && t+ds >= zW){
          TF = T*exp(-SE*s*max(0.,zW-t));
          cF = col + (T-TF)*L; twF = tw + (T-TF)*.5*(t+zW); snap = true;
        }
        float weight = T*(1.-tr);
        col += weight*L; tw += weight*(t+.5*ds); T *= tr;
        t += fine; last = fine;
      } else {
        float st = t < fineUntil ? fine : max(fine*1.5, t*.03), gap = p.y - top - .45, db = boundDist(p); if(db < 0.) db = blobDist(p);
        if(gap > 0. && t >= fineUntil) st = max(st, gap*.6);
        st = min(st,max(fine,db));
        if(throughBank && t < leave){
          // Coarse shell search with rewind. Never bridge the entrance from the deck.
          float search = t < fineUntil ? fine : max(.105,1.8*fine);
          st = min(st,max(search,max(enter-t,gapBank)));
        } else if(t < deckEntry) st = deckEntry-t;
        coarse = st > fine*1.01; t += st; last = st;
      }
    }
  }
  if(!snap){ cF = col; TF = T; twF = tw; }
  vec3 fl = normalize(vec3(rd.x, .001, rd.z)), hz = mix(sky(fl), hazeCol, .77);
  if(night > 0.) hz = mix(hz, sky(fl) + vec3(.018, .025, .055), .55 * night);
  float dEff = T < .99999 ? tw/(1.-T) : 140.;
  float haze = mix(fog(tw,T), 1. - exp(-dEff*(.012 + .00048*dEff)), night);
  col = mix(col,hz*(1.-T),haze); cF = mix(cF,hz*(1.-TF),fog(twF,TF));
  vec3 full = tm(col + T*mix(hz, sky(rd), smoothstep(mix(-.035, -.045, night), mix(.01, .065, night), rd.y)));
  float fw = zW < 1e3 ? (1. - exp(-zW/32.))*.5 : haze;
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
    cut: { value: 0 }, steps: { value: 160 }, time: { value: 0 }, sunR: { value: .07 }, covK: { value: 0 }, night: { value: 0 }, aur: { value: 1 }, expo: { value: .62 }, clock: { value: 0 },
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
      if (!Number.isFinite(x) || !Number.isFinite(z)) return u.hfP.value.y;
      const p = u.hfP.value, fx = ((((x + p.w) * p.x) % 1) + 1) % 1 * HF - .5, fz = (((z * p.x) % 1) + 1) % 1 * HF - .5, ix = Math.floor(fx), iz = Math.floor(fz), ax = fx - ix, az = fz - iz;
      const g = (i, j) => deckData[((iz + j + HF) % HF) * HF + (ix + i + HF) % HF] / 255;
      let hv = (g(0, 0) * (1 - ax) + g(1, 0) * ax) * (1 - az) + (g(0, 1) * (1 - ax) + g(1, 1) * ax) * az, k = u.covK.value;
      if (!(Math.fround(k) > Math.fround(-1e38) && Math.fround(k) < Math.fround(1e38) && 1 + .4 * k > 1e-6)) k = 0;
      hv = k >= 0 ? hv + (Math.sqrt(hv) - hv) * k + .12 * k : (hv + .4 * k) / (1 + .4 * k);
      return p.y + p.z * hv + Math.min(hv, 0) * 2.5;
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
      const fin = (v, d = 0) => { const n = Number(v); return Number.isFinite(n) ? n : d; }, vec = a => [fin(a?.[0]), fin(a?.[1]), fin(a?.[2])];
      const keep = [];
      for (const b of Array.isArray(list) ? list : []) {
        if (!b || typeof b !== 'object') continue;
        keep.push({ p: vec(b.p), v: vec(b.v), r: Math.max(0, fin(b.r)), a: Math.max(0, fin(b.a)) });
        if (keep.length >= MAXB) break;
      }
      u.nBlob.value = keep.length;
      keep.forEach((b, i) => { u.blobA.value[i].set(...b.p, b.r); u.blobB.value[i].set(...b.v, b.a); });
      for (let i = 0; i < 2; i++) { const q = bounds?.[i]; u.bound.value[i].set(fin(q?.[0]), fin(q?.[1]), fin(q?.[2]), Math.max(0, fin(q?.[3]))); }
    },
  };
}
