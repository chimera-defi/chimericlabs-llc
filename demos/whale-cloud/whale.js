// Procedural humpback (no downloaded model): lofted body, pleats, pectorals, fluke; rest pose nose +x, back +y, length 1; pose() bends it in place.
import * as THREE from 'three';
const sm = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
// body half-girth along the length (u: 0 tail tip .. 1 nose), smooth via Catmull-Rom through hand-set points
const PROF = [[0, .004], [.05, .016], [.16, .034], [.34, .075], [.52, .108], [.64, .118], [.76, .108], [.88, .082], [.955, .05], [.99, .02], [1, 0]];
function girth(u) {
  let i = 0; while (i < PROF.length - 2 && u > PROF[i + 1][0]) i++;
  const p0 = PROF[Math.max(0, i - 1)][1], p1 = PROF[i][1], p2 = PROF[i + 1][1], p3 = PROF[Math.min(PROF.length - 1, i + 2)][1];
  const t = (u - PROF[i][0]) / (PROF[i + 1][0] - PROF[i][0]);
  return .5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t * t * t);
}
// generic loft: frame(u) -> {p, a, b} (centre and two unit axes), sec(u, phi) -> [da, db], col(u, phi) -> [r,g,b]
function loft(NU, NP, frame, sec, col) {
  const pos = new Float32Array(NU * NP * 3), rgb = new Float32Array(NU * NP * 3), idx = [];
  for (let i = 0; i < NU; i++) {
    const u = i / (NU - 1), f = frame(u);
    for (let j = 0; j < NP; j++) {
      const phi = j / NP * Math.PI * 2, [da, db] = sec(u, phi), o = (i * NP + j) * 3, c = col(u, phi);
      for (let k = 0; k < 3; k++) { pos[o + k] = f.p[k] + f.a[k] * da + f.b[k] * db; rgb[o + k] = c[k]; }
    }
  }
  for (let i = 0; i < NU - 1; i++) for (let j = 0; j < NP; j++) {
    const a = i * NP + j, b = i * NP + (j + 1) % NP, c = (i + 1) * NP + j, d = (i + 1) * NP + (j + 1) % NP;
    idx.push(a, c, b, b, c, d);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.BufferAttribute(rgb, 3));
  g.setAttribute('rp', new THREE.BufferAttribute(pos.slice(), 3)); g.setIndex(idx);          // rp: rest position, for the skin bump
  g.userData.rest = pos.slice(); return g;
}
const norm = v => { const l = Math.hypot(...v); return v.map(x => x / l); }, cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const DARK = [.075, .095, .125], CREAM = [.86, .8, .72], GREY = [.34, .35, .42];
const mix = (a, b, t) => a.map((x, i) => x + (b[i] - x) * t);
const PLEAT = 46;                                                  // pleat periods round the girth (about 20 on the belly)
const pleatZone = (u, s) => sm(-.08, -.5, s) * sm(.3, .38, u) * (1 - sm(.9, .95, u));
const pleatV = phi => Math.pow(.5 - .5 * Math.cos(phi * PLEAT), 2);       // 0 on a ridge, 1 in a groove
function bodyGeo() {
  const NU = 170, NP = 192;
  const sec = (u, phi) => {
    const r = girth(u), s = Math.sin(phi), c = Math.cos(phi);
    let h = r * (s > 0 ? .9 : 1.0) * s, w = r * 1.06 * c;
    const bump = u > .82 ? .01 * r * Math.sin(u * 140 + phi * 3) * Math.sin(phi * 5 + u * 60) : 0;   // head tubercles
    const k = (1 + bump * 5) * (1 - .095 * pleatZone(u, s) * pleatV(phi));                           // ventral pleats cut into the girth
    return [h * k, w * k];
  };
  const col = (u, phi) => {
    const s = Math.sin(phi), z = pleatZone(u, s), belly = sm(-.25, -.62, s) * sm(.3, .42, u) * (1 - sm(.93, .985, u));
    let c = mix(DARK, CREAM, belly * .92);
    c = mix(c, GREY, z * pleatV(phi) * .75);                                                         // dark grooves
    const jaw = Math.exp(-Math.pow((phi - 3.4) / .09, 2)) * sm(.8, .86, u); c = mix(c, [.02, .02, .03], jaw * .8);        // mouth line
    const eye = Math.exp(-(Math.pow((u - .86) / .012, 2) + Math.pow((Math.abs(Math.cos(phi) * 1) - .85) / .12, 2) * (Math.sin(phi) > -.7 && Math.sin(phi) < -.1 ? 1 : 9)));
    return mix(c, [.01, .01, .012], Math.min(1, eye * .9));
  };
  return loft(NU, NP, u => ({ p: [u - .5, 0, 0], a: [0, 1, 0], b: [0, 0, 1] }), sec, col);
}
function flukeGeo() {                                   // horizontal, swept, upturned tips, notch, scalloped trailing edge, thick root ridge
  const sec = (u, phi) => {
    const w = 2 * u - 1, aw = Math.abs(w), cs = Math.cos(phi), c = .066 * (1 - .6 * aw ** 1.2) + .006;
    let da = cs * c;
    if (da < 0) da *= (1 - .5 * Math.exp(-((w / .14) ** 2))) * (1 + .07 * Math.sin(w * 26) * -cs);       // notch and scallops on the trailing edge (x-)
    const t = (.017 * (1 - .72 * aw) + .003) * (1 + .8 * Math.exp(-((w / .07) ** 2))) * (.55 + .45 * (1 + cs) / 2 + .0);   // thicker at the root and leading edge
    return [da, Math.sin(phi) * t];
  };
  return loft(110, 40, u => { const w = 2 * u - 1, aw = Math.abs(w); return { p: [-.5 - .02 - .07 * aw ** 1.6, .036 * aw ** 2.2, w * .185], a: [1, 0, 0], b: [0, 1, 0] }; }, sec,
    (u, phi) => { const w = Math.abs(2 * u - 1), cs = Math.cos(phi), te = sm(-.2, 1, -cs);        // underside paler with a dark rim and a ragged dark trailing edge
    const ragged = Math.sin(w * 26 + 1) > .2 ? .25 : 0;
    return mix(DARK, CREAM, Math.sin(phi) < 0 ? Math.max(0, .62 * (1 - .55 * sm(.75, 1, w)) * (.3 + .7 * sm(-1, .3, -cs)) - te * ragged) : .06 * te); });
}
function dorsalGeo() {
  return loft(14, 14, u => ({ p: [-.12 - .028 * u * u, .082 + u * .036, 0], a: [1, 0, 0], b: [0, 0, 1] }),
    (u, phi) => [Math.cos(phi) * .038 * (1 - .8 * u) * (1 + .25 * u), Math.sin(phi) * .007 * (1 - .75 * u)], () => DARK);
}
function pecGeo(side, spread) {                         // long scalloped pectoral, spread 0 tucked .. 1 out; the root is buried in the flank
  const sp = .25 + .75 * spread, ROOT = [.19, -.062, side * .086], L = .23, S0 = -.06;
  const d = norm([-.28 * (1 - .3 * spread), -.62 * (1 - .55 * spread), side * (.55 + .9 * sp)]);
  const a0 = norm([1 - d[0] * d[0], -d[0] * d[1], -d[0] * d[2]]), b0 = norm(cross(d, a0));
  const at = u => S0 + u * (L - S0);                    // distance along the fin axis; negative = inside the body
  return loft(48, 24, u => { const s = at(u), r = Math.max(0, s) / L;
    return { p: ROOT.map((x, i) => x + d[i] * s + (i === 0 ? -.09 * r * r : i === 1 ? -.03 * r * r : 0) + b0[i] * -.03 * r * r), a: a0, b: b0 }; },
  (u, phi) => {
    const s = at(u), r = Math.max(0, s) / L, root = 1 - sm(0, .55, r);
    const c = .07 * (1 - .52 * sm(0, .9, r)) * Math.sqrt(Math.max(0, 1 - Math.pow(r, 7))) + .003;           // broad base, tapering, rounded tip
    const lead = Math.cos(phi) > 0 ? 1 + .1 * Math.sin(s * 80) * sm(.05, .3, r) : 1;                        // scalloped leading edge
    const t = (.019 * root + .006) * Math.sqrt(Math.max(0, 1 - Math.pow(r, 7))) + .0015;
    return [Math.cos(phi) * c * lead + .008, Math.sin(phi) * t * (.6 + .4 * (1 + Math.cos(phi)) / 2)];
  }, (u, phi) => {                                                                                       // dark leading edge, paler trailing edge, bone ridges
    const r = Math.max(0, at(u)) / L, te = sm(-.3, 1, -Math.cos(phi)), under = Math.sin(phi) * side < 0;
    const tone = (under ? .62 : .14 + .26 * sm(.2, 1, r)) * (.35 + .8 * te) * (1 + .1 * Math.sin(u * 95 + Math.cos(phi) * 6));
    return mix(DARK, [.52, .5, .5], Math.min(1, tone)); });
}
const VERT = `attribute vec3 rp; varying vec3 vN, vP, vC, vR, vW; varying float vA;
void main(){ vec4 mv = modelViewMatrix * vec4(position,1.); vP = mv.xyz; vW = (modelMatrix * vec4(position,1.)).xyz; vN = normalize(normalMatrix * normal); vC = color; vR = rp; gl_Position = projectionMatrix * mv;
  vA = 1.; }`;
const FRAG = `varying vec3 vN, vP, vC, vR, vW; varying float vA; uniform vec3 sunDir, sunCol, skyCol, bounceCol, hazeCol, upV; uniform vec3 glowCol, glowCol2; uniform float night, clock, glowAmt; uniform float thin, bumpAmt, objScale, deckY, deckSoft, H, deckW, deckWY, deckWSoft;
float h31(vec3 p){ p = fract(p*.3183099+.1); p *= 17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i = floor(x), f = fract(x); f = f*f*(3.-2.*f);
  return mix(mix(mix(h31(i),h31(i+vec3(1,0,0)),f.x), mix(h31(i+vec3(0,1,0)),h31(i+vec3(1,1,0)),f.x), f.y),
             mix(mix(h31(i+vec3(0,0,1)),h31(i+vec3(1,0,1)),f.x), mix(h31(i+vec3(0,1,1)),h31(i+vec3(1,1,1)),f.x), f.y), f.z); }
vec3 shoulder(vec3 c){ vec3 k = max(c-.78, 0.); return min(c, .78) + .3*(1.-exp(-k/.3)); }   // soft roll-off so the hot rim never clips to flat white
void main(){
  vec3 N0 = normalize(vN); if(!gl_FrontFacing) N0 = -N0; vec3 N = N0;
  float hh = (vn(vR*vec3(70.,260.,260.))*.6 + vn(vR*vec3(240.,720.,720.))*.4) * bumpAmt;        // skin grain, stretched along the body
  vec3 P = vP/objScale, dpx = dFdx(P), dpy = dFdy(P); float dhx = dFdx(hh), dhy = dFdy(hh);
  vec3 r1 = cross(dpy,N), r2 = cross(N,dpx); float det = dot(dpx,r1);
  if(abs(det) > 1e-14){ vec3 gr = sign(det)*(dhx*r1 + dhy*r2); N = normalize(abs(det)*N - gr); }
  vec3 V = normalize(-vP), L = normalize(sunDir);
  float ndl = dot(N,L), ndv = clamp(dot(N,V),0.,1.), f1 = 1.-clamp(dot(N0,V),0.,1.), up = dot(N,upV)*.5+.5;
  float back = pow(max(dot(L,-V),0.), 1.3);                                                    // 1 when the sun sits behind the whale
  vec2 ls = L.xy, ns = N0.xy; float dirf = mix(1., smoothstep(-.35,.75, dot(normalize(ns+1e-5), normalize(ls+1e-5))), clamp(length(ls)*2.5,0.,1.));
  // form: warm cloud bounce from below, cool sky above, key with a soft wrap
  vec3 amb = mix(bounceCol*1.05, skyCol*.62, smoothstep(.15,.85,up));
  vec3 key = sunCol * (max(ndl,0.)*.85 + max((ndl+.35)/1.35,0.)*.18);
  // backlight: a broad glow that reaches in from the silhouette plus a hot line on it, strongest on the edges facing the sun
  vec3 rim = sunCol * (pow(f1,1.7)*1.25*back + pow(f1,4.5)*2.8*(.25+.75*back) + pow(f1,2.2)*max(ndl,0.)*.9) * dirf;
  vec3 trans = sunCol * thin * back * (.45 + .8*f1) * 1.5;                                         // fins and fluke glow through when backlit
  // wet skin: sky/cloud reflection by fresnel and a sun glint
  vec3 R = reflect(-V,N); float ry = dot(R,upV), F = .04 + .96*pow(1.-ndv,5.);
  vec3 env = mix(bounceCol*1.2, skyCol*.9, smoothstep(-.25,.35,ry));
  vec3 hv = L+V; vec3 H2 = length(hv) > 1e-4 ? normalize(hv) : N; float spec = (pow(max(dot(N,H2),0.), 90.)*.9 + pow(max(dot(N,H2),0.), 16.)*.1) * smoothstep(-.2,.5,ndl) + pow(max(dot(R,L),0.),160.)*1.6;
  float mott = .9 + .2*vn(vR*vec3(9.,26.,26.)), ao = mix(.62, 1., smoothstep(.05, .5, dot(vC, vec3(.33))));   // grooves and dark skin hold less bounce
  vec3 c = vC*mott*(amb*ao + key) + env*F*.85 + rim*(.55 + vC) + trans*(.5 + vC) + spec*sunCol;
  if(night > 0.){   // bioluminescence: freckles on the back, lit pleats, a pulse that runs nose to tail, a glowing rim
    float spot = smoothstep(.8, .9, vn(vR*vec3(40., 120., 120.))), pleat = pow(.5 - .5*cos(atan(vR.y, vR.z)*46.), 6.)*step(vR.y, -.03);
    float wave = .55 + .45*sin(vR.x*14. - clock*2.6);
    vec3 g = mix(glowCol, glowCol2, .5 + .5*sin(vR.x*7. + clock*.7));
    c += night*g*(glowAmt*(spot*2.4 + pleat*1.4 + .12)*wave + pow(f1, 2.2)*1.3 + thin*1.4*(.4 + .6*wave));
  }
  c = shoulder(mix(c, hazeCol, .05));
  float below = gl_FragCoord.y;                            // screen px from bottom; whale dissolves into the cloud deck
  float a = smoothstep(H - deckY - deckSoft, H - deckY + deckSoft, below);
  if(deckW > .5) a = smoothstep(deckWY - deckWSoft, deckWY + deckWSoft, vW.y);   // moving camera: the deck is a height in the scene, not a screen row
  gl_FragColor = vec4(c, a);
}`;
export function makeWhale(uniforms) {
  const mat = (thin, bump) => new THREE.ShaderMaterial({ vertexShader: VERT, fragmentShader: FRAG, vertexColors: true, side: THREE.DoubleSide, transparent: true, uniforms: { ...uniforms, thin: { value: thin }, bumpAmt: { value: bump }, glowAmt: { value: thin ? 0 : 1 } } });
  const body = bodyGeo(), fluke = flukeGeo(), dorsal = dorsalGeo(), pecs = [pecGeo(1, .5), pecGeo(-1, .5)];
  const mB = mat(0, .0011), mF = mat(.6, .0005), mT = mat(.35, .0005), root = new THREE.Group();
  const parts = [[body, mB], [fluke, mF], [dorsal, mB], [pecs[0], mT], [pecs[1], mT]].map(([g, m]) => { const me = new THREE.Mesh(g, m); me.frustumCulled = false; root.add(me); return me; });
  function bend(P, o, r, q) {                          // rest point -> posed point (twist about the body axis, arch in the plane, lateral sway)
    const x = r[o], rho = q.roll + q.tau * x, cs = Math.cos(rho), sn = Math.sin(rho);
    let y = r[o + 1] * cs - r[o + 2] * sn, z = r[o + 1] * sn + r[o + 2] * cs;
    z += q.lat * (x + .5) * (x + .5);
    const k = Math.abs(q.kappa) < 1e-3 ? 1e-3 : q.kappa, R = 1 / k, al = k * x;
    P[o] = (R - y) * Math.sin(al); P[o + 1] = R - (R - y) * Math.cos(al); P[o + 2] = z;
  }
  function apply(geo, q, restOverride) {
    const r = restOverride || geo.userData.rest, p = geo.attributes.position.array;
    for (let o = 0; o < r.length; o += 3) bend(p, o, r, q);
    geo.attributes.position.needsUpdate = true; geo.computeVertexNormals();
  }
  // q: kappa (arch, neg = nose down), roll, tau (twist per length), lat, flap (fluke), finL/finR spread 0..1
  function pose(q) {
    apply(body, q); apply(dorsal, q);
    const fr = fluke.userData.rest.slice(), c = Math.cos(q.flap), s = Math.sin(q.flap);       // fluke pitches about its root
    for (let o = 0; o < fr.length; o += 3) { const dx = fr[o] + .5, dy = fr[o + 1]; fr[o] = -.5 + dx * c - dy * s; fr[o + 1] = dx * s + dy * c; }
    apply(fluke, q, fr);
    for (const [i, side, sp] of [[0, 1, q.finR], [1, -1, q.finL]]) {
      const g = pecGeo(side, sp), m = parts[3 + i]; m.geometry.attributes.position.array.set(g.attributes.position.array); m.geometry.userData.rest = g.userData.rest;
      apply(m.geometry, q); g.dispose();
    }
  }
  return { root, pose, meshes: parts, uniforms };
}
