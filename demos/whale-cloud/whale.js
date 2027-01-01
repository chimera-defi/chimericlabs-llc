// Procedural humpback (no downloaded model): lofted body, pleats, pectorals, fluke; rest pose nose +x, back +y, length 1; pose() bends it in place.
import * as THREE from 'three';
const fin = v => typeof v === 'number' && Number.isFinite(v);
const sm = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
// body half-girth along the length (u: 0 tail tip .. 1 nose), smooth via Catmull-Rom through hand-set points
const PROF = [[0, .004], [.05, .016], [.16, .034], [.34, .075], [.52, .108], [.64, .118], [.76, .108], [.88, .087], [.955, .068], [.99, .043], [1, 0]];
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
  g.userData.rest = g.attributes.rp.array; return g;
}
const DARK = [.038, .052, .078], MID = [.115, .15, .205], CREAM = [.88, .82, .73], GREY = [.27, .30, .37];
const mix = (a, b, t) => a.map((x, i) => x + (b[i] - x) * t);
const PLEAT = 34;                                                  // pleat periods round the girth (about 17 on the belly)
const pleatZone = (u, s) => sm(-.12, -.48, s) * sm(.32, .46, u) * (1 - sm(.94, .99, u));
const pleatV = phi => Math.pow(.5 - .5 * Math.cos(phi * PLEAT), 3);       // 0 on a ridge, 1 in a groove
const BLOW_U = .664, BLOW_PHI = Math.PI / 2;
const blowD = (u, phi) => Math.hypot((u - BLOW_U) / .022, (phi - BLOW_PHI) / .13);
const mouthV = (u, s) => sm(.735, .79, u) * Math.exp(-(((s + .30 - .34 * sm(.76, .99, u)) / .075) ** 2));
const knobRow = (u, s, level, count, offset) => {
  const t = u * count + offset;
  return Math.exp(-(((s - level) / .16) ** 2 + ((t - Math.round(t)) / .21) ** 2));
};
let knobU = NaN, knobPhi = NaN, knobVal = 0;
function rostrumKnob(u, phi) {                                      // staggered callosity rows along the upper jaw
  if (u === knobU && phi === knobPhi) return knobVal;
  knobU = u; knobPhi = phi;
  if (u < .785) return (knobVal = 0);
  const s = Math.sin(phi);
  return (knobVal = sm(.785, .88, u) * (knobRow(u, s, .30, 38, .4) + knobRow(u, s, .78, 29, 0) + knobRow(u, s, 1, 34, .6) * .64));
}
function bodySec(u, phi) {                                          // same cross-section as bodyGeo's sec()
  const r = girth(u), s = Math.sin(phi), c = Math.cos(phi), head = sm(.73, .98, u);
  const h = r * s * (s > 0 ? .92 - .48 * head : 1 - .24 * head);
  const w = r * c * (.72 + .3 * sm(.12, .49, u) + .27 * head);
  const knobs = rostrumKnob(u, phi), bd = blowD(u, phi), hole = Math.exp(-bd * bd * 1.6), lip = Math.exp(-(((bd - 1.35) / .52) ** 2));
  const chin = sm(.78, .86, u) * sm(.12, -.32, s) * (.5 + .5 * Math.sin(u * 140 + phi * 11));
  const k = 1 + .088 * knobs + .014 * chin - .058 * mouthV(u, s) - .026 * pleatZone(u, s) * pleatV(phi) + .026 * lip - .08 * hole;
  return [h * k, w * k];
}
function bodySection(u, phi) {                                      // rest-space surface point (before pose bend)
  if (!fin(u) || !fin(phi) || u < 0 || u > 1) throw Error('Pass finite surface coordinates with u in [0, 1]');
  const [h, w] = bodySec(u, phi);
  return [u - .5, h, w];
}
function bodyGeo() {
  const NU = 181, NP = 180;
  const col = (u, phi) => {
    const s = Math.sin(phi), z = pleatZone(u, s), bd = blowD(u, phi);
    const belly = sm(.02, -.62, s) * sm(.28, .44, u) * (1 - sm(.95, 1, u));
    const flank = sm(.58, -.02, s);
    let c = mix(DARK, MID, flank * .88);
    c = mix(c, CREAM, belly * .93);
    c = mix(c, GREY, z * pleatV(phi) * .7);
    c = mix(c, [.93, .87, .80], .26 * sm(-.45, -.15, s) * sm(-.9, -.25, s) * sm(.4, .55, u) * (1 - sm(.9, .99, u)));   // pale chin and belly
    const kn = rostrumKnob(u, phi);
    if (kn > .01) c = mix(c, [.66, .63, .58], Math.min(.72, kn * .8));                                                  // pale callosities
    const barn = sm(.74, .84, u) * sm(.05, -.3, s) * (.5 + .5 * Math.sin(u * 110 + phi * 9)) ** 2;
    c = mix(c, [.72, .69, .64], barn * .45);                                                                          // barnacle flecks on the chin
    const eye = Math.exp(-(((u - .752) / .0072) ** 2 + ((s + .165) / .05) ** 2)), eyeR = Math.exp(-(((u - .752) / .015) ** 2 + ((s + .165) / .105) ** 2));
    const lip = mouthV(u, s + .13), ring = Math.exp(-bd * bd * .35), hole = Math.exp(-bd * bd * 1.6), rim = Math.exp(-(((bd - 1.35) / .52) ** 2));
    c = mix(c, CREAM, .34 * lip + .22 * eyeR + .8 * rim);
    c = mix(c, [.018, .015, .014], Math.max(eye * 1.15, mouthV(u, s) * .92, hole * .95));
    return mix(c, [.9, .84, .78], .2 * ring * (1 - hole));
  };
  return loft(NU, NP, u => ({ p: [u - .5, 0, 0], a: [0, 1, 0], b: [0, 0, 1] }), bodySec, col);
}
function flukeGeo() {                                   // horizontal, swept, upturned tips, deep median notch, serrated trailing edge, thick root ridge
  const sec = (u, phi) => {
    const w = 2 * u - 1, aw = Math.abs(w), cs = Math.cos(phi);
    const taper = Math.sqrt(1 - aw ** 4);
    const notch = .076 * Math.exp(-aw * 12);
    const chord = .077 - .032 * aw + .0046 * Math.sin(w * 39 + .5);
    const t = (.023 - .018 * aw) * (.8 + .2 * cs);
    return [taper * (cs * chord + .5 * (1 - cs) * notch), taper * Math.sin(phi) * t];
  };
  return loft(121, 40, u => {
    const w = 2 * u - 1, aw = Math.abs(w);
    return { p: [-.485 - .142 * aw ** 1.8, .046 * aw ** 2.2 + .006 * Math.sin(u * 21), w * .214], a: [1, 0, 0], b: [0, 1, 0] };
  }, sec,
    (u, phi) => { const w = Math.abs(2 * u - 1), cs = Math.cos(phi), te = sm(-.2, 1, -cs);        // underside paler with a dark rim and a ragged dark trailing edge
    const ragged = Math.sin(w * 31 + .7) > .15 ? .32 : 0, barn = (Math.sin(u * 93 + phi * 7) * Math.sin(u * 47 - phi * 3));
    const under = Math.sin(phi) < 0, base = under ? Math.max(0, .66 * (1 - .5 * sm(.72, 1, w)) * (.28 + .72 * sm(-1, .3, -cs)) - te * ragged) : .06 * te;
    return mix(mix(DARK, CREAM, base), [.72, .69, .64], Math.max(0, barn) * .38 * (1 - te * .7)); });
}
function dorsalGeo() {
  return loft(14, 14, u => ({ p: [-.12 - .028 * u * u, .056 + u * .065, 0], a: [1, 0, 0], b: [0, 0, 1] }),
    (u, phi) => [Math.cos(phi) * .038 * (1 - u) ** .8, Math.sin(phi) * .007 * (1 - u)], () => DARK);
}
const FIN_LENGTH = .305;
const span = u => -.054 + u * (FIN_LENGTH + .054);
function pecGeo(side) {
  // Build once, in hinge coordinates. The first rings sit inside the shoulder.
  return loft(65, 24, u => {
    const s = span(u), r = Math.max(0, s) / FIN_LENGTH;
    return { p: [-.105 * r * r - .024 * r ** 3, -.032 * r * r + .018 * Math.sin(r * Math.PI * .85), side * s], a: [1, 0, 0], b: [0, side, 0] };
  },
  (u, phi) => {
    const s = span(u), r = Math.max(0, s) / FIN_LENGTH, root = 1 - sm(0, .55, r);
    const taper = Math.sqrt(Math.max(0, 1 - r ** 5));
    const c = .061 * (1 - .27 * sm(.05, .95, r)) * taper;        // broad root, sweeping wing, rounded tip
    const knob = Math.pow(Math.max(0, Math.sin(s * 124)), .8) * sm(.045, .22, r) * (1 - sm(.78, 1, r));
    const lead = Math.cos(phi) > 0 ? 1 + .055 * Math.sin(s * 124) * sm(.05, .3, r) + .032 * knob : 1;          // gentle knuckled leading edge
    const t = (.02 * root + .008) * taper * (1 + .12 * knob);
    return [Math.cos(phi) * c * lead + .008, Math.sin(phi) * t * (.6 + .4 * (1 + Math.cos(phi)) / 2)];
  }, (u, phi) => {                                                                                       // dark back, pale mottled underside, barnacle patches, bone ridges
    const r = Math.max(0, span(u)) / FIN_LENGTH, te = sm(-.3, 1, -Math.cos(phi)), under = Math.sin(phi) * side < 0;
    const tone = (under ? .74 : .12 + .3 * sm(.15, 1, r)) * (.32 + .85 * te) * (1 + .12 * Math.sin(u * 95 + Math.cos(phi) * 6));
    let c = mix(DARK, [.56, .52, .5], Math.min(1, tone));
    const patch = Math.max(0, Math.sin(u * 71 + phi * 4) * Math.sin(u * 29 - phi * 5));
    return mix(c, [.78, .74, .68], patch * .45 * (under ? 1 : .55)); });
}
const VERT = `attribute vec3 rp; varying vec3 vN, vP, vC, vR, vW; varying float vA;
void main(){ vec4 mv = modelViewMatrix * vec4(position,1.); vP = mv.xyz; vW = (modelMatrix * vec4(position,1.)).xyz; vN = normalize(normalMatrix * normal); vC = color; vR = rp; gl_Position = projectionMatrix * mv;
  vA = smoothstep(.015,.135,abs(rp.z)); }`;
const FRAG = `varying vec3 vN, vP, vC, vR, vW; varying float vA; uniform vec3 sunDir, sunCol, skyCol, bounceCol, hazeCol, upV; uniform vec3 glowCol, glowCol2; uniform float night, clock, glowAmt; uniform float thin, bumpAmt, objScale, deckY, deckSoft, H, deckW, deckWY, deckWSoft;
float h31(vec3 p){ p = fract(p*.3183099+.1); p *= 17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i = floor(x), f = fract(x); f = f*f*(3.-2.*f);
  return mix(mix(mix(h31(i),h31(i+vec3(1,0,0)),f.x), mix(h31(i+vec3(0,1,0)),h31(i+vec3(1,1,0)),f.x), f.y),
             mix(mix(h31(i+vec3(0,0,1)),h31(i+vec3(1,0,1)),f.x), mix(h31(i+vec3(0,1,1)),h31(i+vec3(1,1,1)),f.x), f.y), f.z); }
vec3 shoulder(vec3 c){ vec3 k = max(c-.78, 0.); return min(c, .78) + .3*(1.-exp(-k/.3)); }   // soft roll-off so the hot rim never clips to flat white
void main(){
  vec3 N0 = normalize(vN); if(!gl_FrontFacing) N0 = -N0; vec3 N = N0;
  vec3 grain = vR*vec3(240.,720.,720.);
  float fine = 1.-smoothstep(.35,1.3,length(fwidth(grain)));
  float hh = (vn(vR*vec3(48.,145.,145.))*.75 + fine*.25*vn(grain)) * bumpAmt;
  float mottle = .65*vn(vR*vec3(11.,29.,29.)) + .35*vn(vR*vec3(50.,89.,89.));
  float wet = smoothstep(.2,.8,mottle);
  vec3 P = vP/objScale, dpx = dFdx(P), dpy = dFdy(P); float dhx = dFdx(hh), dhy = dFdy(hh);
  vec3 r1 = cross(dpy,N), r2 = cross(N,dpx); float det = dot(dpx,r1);
  if(abs(det) > 1e-14){ vec3 gr = sign(det)*(dhx*r1 + dhy*r2); N = normalize(abs(det)*N - gr); }
  vec3 V = normalize(-vP), L = normalize(sunDir);
  float ndl = dot(N,L), ndv = clamp(dot(N,V),0.,1.), f1 = 1.-clamp(dot(N0,V),0.,1.), up = dot(N,upV)*.5+.5;
  float back = pow(max(dot(L,-V),0.), 1.3);                                                    // 1 when the sun sits behind the whale
  vec3 projected = L - dot(L,V)*V;
  float facing = dot(N0,projected)/max(.001,length(projected));
  float dirf = mix(.65, smoothstep(-.55,.65,facing), smoothstep(.0,.32,length(projected)));
  // form: warm cloud bounce from below, cool sky above, key with a soft wrap
  vec3 amb = mix(bounceCol*1.05, skyCol*.62, smoothstep(.15,.85,up));
  vec3 key = sunCol * (max(ndl,0.)*.85 + max((ndl+.35)/1.35,0.)*.18);
  // backlight: a broad glow that reaches in from the silhouette plus a hot line on it, strongest on the edges facing the sun
  vec3 rim = sunCol * (pow(f1,2.4)*.68*back + pow(f1,5.)*1.65*(.25+.75*back) + pow(f1,2.2)*max(ndl,0.)*.9) * dirf;
  vec3 trans = sunCol * thin * vA * back * (.23 + .45*f1) * (.7 + .6*wet);                                         // fins and fluke glow through when backlit
  // wet skin: sky/cloud reflection by fresnel and a sun glint
  vec3 R = reflect(-V,N); float ry = dot(R,upV), F = .065 + .76*pow(1.-ndv,5.);
  vec3 env = mix(bounceCol*1.2, skyCol*1.32, smoothstep(-.25,.35,ry));
  vec3 hv = L+V; vec3 H2 = length(hv) > 1e-4 ? normalize(hv) : N; float spec = (pow(max(dot(N,H2),0.), mix(48.,130.,wet))*.9 + pow(max(dot(N,H2),0.), 16.)*.1) * smoothstep(-.2,.5,ndl) + pow(max(dot(R,L),0.),160.)*1.6;
  float ao = mix(.75, 1., smoothstep(.05, .5, dot(vC, vec3(.33))));
  vec3 skin = vC*(.68 + .64*mottle) + vec3(.17,.24,.34)*smoothstep(.55,.82,mottle);
  vec3 c = skin*(amb*ao + key) + env*(F + wet*.055) + rim*(.55 + vC)
         + trans*(.5 + vC) + spec*sunCol*(.35+.65*wet);
  if(night > 0.){   // bioluminescence: freckles on the back, lit pleats, a pulse that runs nose to tail, a glowing rim
    float spot = smoothstep(.8, .9, vn(vR*vec3(40., 120., 120.)));
    float pleat = pow(.5 - .5*cos(atan(vR.y, vR.z)*${PLEAT}.), 6.)*step(vR.y, -.03);
    float wave = .55 + .45*sin(vR.x*14. - clock*2.6);
    vec3 g = mix(glowCol, glowCol2, .5 + .5*sin(vR.x*7. + clock*.7));
    c += night*g*(glowAmt*(spot*2.4 + pleat*.64 + .12)*wave + pow(f1, 2.2)*1.3 + thin*vA*.68*(.4 + .6*wave));
  }
  c = shoulder(mix(c, hazeCol, .05));
  float below = gl_FragCoord.y;                            // screen px from bottom; whale dissolves into the cloud deck
  float a = smoothstep(H - deckY - deckSoft, H - deckY + deckSoft, below);
  if(deckW > .5) a = smoothstep(deckWY - deckWSoft, deckWY + deckWSoft, vW.y);   // moving camera: the deck is a height in the scene, not a screen row
  gl_FragColor = vec4(c, a);
}`;
export function makeWhale(uniforms) {
  const mat = (thin, bump) => new THREE.ShaderMaterial({ vertexShader: VERT, fragmentShader: FRAG, vertexColors: true, side: THREE.DoubleSide, transparent: true, uniforms: { ...uniforms, thin: { value: thin }, bumpAmt: { value: bump }, glowAmt: { value: thin ? 0 : 1 } } });
  const body = bodyGeo(), fluke = flukeGeo(), dorsal = dorsalGeo(), pecs = [pecGeo(1), pecGeo(-1)];
  const mB = mat(0, .0011), mF = mat(.45, .0005), mT = mat(.35, .0005), mE = mat(0, .0003), root = new THREE.Group();
  const parts = [[body, mB], [fluke, mF], [dorsal, mB], [pecs[0], mT], [pecs[1], mT]].map(([g, m]) => { const me = new THREE.Mesh(g, m); me.frustumCulled = false; root.add(me); return me; });
  // Glossy dark eyes set into the head sides (updated with the posed surface).
  const eyeGeo = new THREE.SphereGeometry(.0082, 12, 8), eyeN = eyeGeo.attributes.position.count;
  eyeGeo.setAttribute('color', new THREE.BufferAttribute(new Float32Array(eyeN * 3).map((_, i) => [.012, .011, .012][i % 3]), 3));
  eyeGeo.setAttribute('rp', new THREE.BufferAttribute(eyeGeo.attributes.position.array.slice(), 3));
  const EYE_U = .752, EYE_PHI = .165;
  const eyeRest = [bodySection(EYE_U, -EYE_PHI), bodySection(EYE_U, Math.PI + EYE_PHI)].map(p => [p[0], p[1], p[2] * 1.008 + Math.sign(p[2]) * .0015]);
  const eyeMeshes = eyeRest.map(r => { const me = new THREE.Mesh(eyeGeo, mE); me.frustumCulled = false; me.scale.set(1.0, .85, .55); root.add(me); parts.push(me); return me; });
  // Bend each cross-section in its own vertical plane before rolling the animal.
  // The tail stock and both flukes share the final tangent at the hinge.
  const hinge = -.48, waveStart = -.1, waveLength = waveStart - hinge;
  function bendAt(anchor, q, time, isFluke) {
    const k = Math.abs(q.kappa) < 1e-3 ? 1e-3 : q.kappa, R = 1 / k;
    const u = Math.max(0, (waveStart - anchor) / waveLength), phase = time * 2.45 - 2.6 * u;
    const lift = .055 * u * u * Math.sin(phase);
    // Differentiate the displacement along x to keep the fluke tangent continuous.
    const slope = .055 / waveLength * u * (2.6 * u * Math.cos(phase) - 2 * Math.sin(phase));
    const tilt = Math.atan(slope) + (isFluke ? q.flap : 0), rho = q.roll + q.tau * anchor;
    return { R, lift, ct: Math.cos(tilt), st: Math.sin(tilt), cs: Math.cos(rho), sn: Math.sin(rho), ca: Math.cos(k * anchor), sa: Math.sin(k * anchor) };
  }
  function apply(geo, q, time, side = 0) {
    const r = geo.userData.rest, p = geo.attributes.position.array;
    const spread = side > 0 ? q.finR : q.finL, recovery = time * 1.85;
    let lastX, B;
    for (let o = 0; o < r.length; o += 3) {
      let x = r[o], y = r[o + 1], z = r[o + 2];
      if (side) {
        const reach = side * z / FIN_LENGTH;
        const pitch = .91 - .21 * spread + .23 * Math.sin(recovery - reach)
          + .5 * spread - .33 * q.roll;
        const c = Math.cos(pitch), s = side * Math.sin(pitch);
        x += .154 - side * z * (.45 - .21 * spread);
        const dy = y * c - z * s;
        z = side * .08 + z * c + y * s;
        y = dy - .042;
      }
      const anchor = geo === fluke ? hinge : Math.max(hinge, x);
      if (anchor !== lastX) { lastX = anchor; B = bendAt(anchor, q, time, geo === fluke); }
      if (anchor < waveStart) {
        const dx = x - anchor;
        x = anchor + dx * B.ct - y * B.st;
        y = B.lift + dx * B.st + y * B.ct;
      }
      const radius = B.R - (y * B.cs - z * B.sn), dx = x - anchor;
      p[o] = radius * B.sa + dx * B.ca;
      p[o + 1] = B.R - radius * B.ca + dx * B.sa;
      p[o + 2] = y * B.sn + z * B.cs + q.lat * (x + .5) ** 2;
    }
    geo.attributes.position.needsUpdate = true;
    geo.computeVertexNormals();
  }
  let lastQ = null, lastTime = 0;
  const poseFields = ['kappa', 'roll', 'tau', 'lat', 'flap', 'finL', 'finR'];
  function mapRest(rest, q = lastQ, time = lastTime) {
    if (!q || !poseFields.every(k => fin(q[k])) || !fin(time) || !fin(rest?.[0]) || !fin(rest?.[1]) || !fin(rest?.[2])) throw Error('Pass finite pose parameters and rest point');
    let x = rest[0], y = rest[1], z = rest[2];
    const anchor = Math.max(hinge, x), B = bendAt(anchor, q, time, false);
    if (anchor < waveStart) {
      const dx = x - anchor;
      x = anchor + dx * B.ct - y * B.st;
      y = B.lift + dx * B.st + y * B.ct;
    }
    const radius = B.R - (y * B.cs - z * B.sn), dx = x - anchor;
    return [radius * B.sa + dx * B.ca, B.R - radius * B.ca + dx * B.sa, y * B.sn + z * B.cs + q.lat * (x + .5) ** 2];
  }
  function pose(q) {
    const time = uniforms?.clock?.value;
    if (!q || !poseFields.every(k => fin(q[k])) || !fin(time)) throw Error('Pass finite pose parameters and a finite clock');
    lastQ = { ...q }; lastTime = time;
    apply(body, q, time); apply(dorsal, q, time); apply(fluke, q, time);
    apply(pecs[0], q, time, 1); apply(pecs[1], q, time, -1);
    eyeRest.forEach((r, i) => { const p = mapRest(r, q, time); eyeMeshes[i].position.set(p[0], p[1], p[2]); });
  }
  const blowholeRest = bodySection(BLOW_U, BLOW_PHI);
  return { root, pose, meshes: parts, uniforms, mapRest, blowholeRest, blowholeU: BLOW_U, blowholePhi: BLOW_PHI, surfacePoint: bodySection };
}
