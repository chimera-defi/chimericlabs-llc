// Procedural humpback (no downloaded model): lofted body, pleats, pectorals, fluke; rest pose nose +x, back +y, length 1; pose() bends it in place.
import * as THREE from 'three';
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
const DARK = [.075, .095, .125], CREAM = [.86, .8, .72], GREY = [.34, .35, .42];
const mix = (a, b, t) => a.map((x, i) => x + (b[i] - x) * t);
const PLEAT = 36;                                                  // pleat periods round the girth (about 16 on the belly)
const pleatZone = (u, s) => sm(-.15, -.5, s) * sm(.36, .48, u) * (1 - sm(.94, .99, u));
const pleatV = phi => Math.pow(.5 - .5 * Math.cos(phi * PLEAT), 2);       // 0 on a ridge, 1 in a groove
function bodyGeo() {
  const NU = 181, NP = 180;
  // The mouth drops at the corner and wraps around the flattened snout.
  const mouth = (u, s) => sm(.754, .8, u) * Math.exp(-(((s + .29 - .32 * sm(.78, .99, u)) / .085) ** 2));
  const sec = (u, phi) => {
    const r = girth(u), s = Math.sin(phi), c = Math.cos(phi), head = sm(.73, .98, u);
    const h = r * s * (s > 0 ? .92 - .48 * head : 1 - .24 * head);
    const w = r * c * (.72 + .3 * sm(.12, .49, u) + .27 * head);
    // Stagger the median and lateral rows of knuckles along the upper jaw.
    const row = (level, count, offset) => {
      const t = u * count + offset;
      return Math.exp(-(((s - level) / .16) ** 2 + ((t - Math.round(t)) / .21) ** 2));
    };
    const knobs = u < .79 ? 0 : sm(.79, .88, u) * (row(.32, 38, .4) + row(.79, 29, 0) + row(1, 34, .6) * .64);
    const k = 1 + .074 * knobs - .045 * mouth(u, s) - .018 * pleatZone(u, s) * pleatV(phi);
    return [h * k, w * k];
  };
  const col = (u, phi) => {
    const s = Math.sin(phi), z = pleatZone(u, s);
    const belly = sm(-.19, -.58, s) * sm(.34, .47, u) * (1 - sm(.96, 1, u));
    let c = mix(DARK, CREAM, belly * .94);
    c = mix(c, GREY, z * pleatV(phi) * .94);
    const eye = Math.exp(-(((u - .75) / .009) ** 2 + ((s + .18) / .065) ** 2));
    const lip = mouth(u, s + .14);
    c = mix(c, CREAM, .46 * lip + .4 * Math.sqrt(eye));
    return mix(c, [.01, .01, .012], Math.max(eye, mouth(u, s)));
  };
  return loft(NU, NP, u => ({ p: [u - .5, 0, 0], a: [0, 1, 0], b: [0, 0, 1] }), sec, col);
}
function flukeGeo() {                                   // horizontal, swept, upturned tips, notch, scalloped trailing edge, thick root ridge
  const sec = (u, phi) => {
    const w = 2 * u - 1, aw = Math.abs(w), cs = Math.cos(phi);
    const taper = Math.sqrt(1 - aw ** 4);
    const notch = .062 * Math.exp(-aw * 14);
    const chord = .074 - .031 * aw + .004 * Math.sin(w * 39);
    const t = (.022 - .017 * aw) * (.8 + .2 * cs);
    return [taper * (cs * chord + .5 * (1 - cs) * notch), taper * Math.sin(phi) * t];
  };
  return loft(121, 40, u => {
    const w = 2 * u - 1, aw = Math.abs(w);
    return { p: [-.485 - .14 * aw ** 1.8, .048 * aw ** 2.2, w * .211], a: [1, 0, 0], b: [0, 1, 0] };
  }, sec,
    (u, phi) => { const w = Math.abs(2 * u - 1), cs = Math.cos(phi), te = sm(-.2, 1, -cs);        // underside paler with a dark rim and a ragged dark trailing edge
    const ragged = Math.sin(w * 26 + 1) > .2 ? .25 : 0;
    return mix(DARK, CREAM, Math.sin(phi) < 0 ? Math.max(0, .62 * (1 - .55 * sm(.75, 1, w)) * (.3 + .7 * sm(-1, .3, -cs)) - te * ragged) : .06 * te); });
}
function dorsalGeo() {
  return loft(14, 14, u => ({ p: [-.12 - .028 * u * u, .056 + u * .065, 0], a: [1, 0, 0], b: [0, 0, 1] }),
    (u, phi) => [Math.cos(phi) * .038 * (1 - u) ** .8, Math.sin(phi) * .007 * (1 - u)], () => DARK);
}
const FIN_LENGTH = .29;
const span = u => -.052 + u * (FIN_LENGTH + .052);
function pecGeo(side) {
  // Build once, in hinge coordinates. The first rings sit inside the shoulder.
  return loft(65, 24, u => {
    const s = span(u), r = Math.max(0, s) / FIN_LENGTH;
    return { p: [-.11 * r * r, -.025 * r * r, side * s], a: [1, 0, 0], b: [0, side, 0] };
  },
  (u, phi) => {
    const s = span(u), r = Math.max(0, s) / FIN_LENGTH, root = 1 - sm(0, .55, r);
    const taper = Math.sqrt(Math.max(0, 1 - r ** 7));
    const c = .059 * (1 - .52 * sm(0, .9, r)) * taper;           // broad base, tapering, rounded tip
    const lead = Math.cos(phi) > 0 ? 1 + .13 * Math.sin(s * 155) * sm(.05, .3, r) : 1;                        // scalloped leading edge
    const t = (.019 * root + .0075) * taper;
    return [Math.cos(phi) * c * lead + .008, Math.sin(phi) * t * (.6 + .4 * (1 + Math.cos(phi)) / 2)];
  }, (u, phi) => {                                                                                       // dark leading edge, paler trailing edge, bone ridges
    const r = Math.max(0, span(u)) / FIN_LENGTH, te = sm(-.3, 1, -Math.cos(phi)), under = Math.sin(phi) * side < 0;
    const tone = (under ? .62 : .14 + .26 * sm(.2, 1, r)) * (.35 + .8 * te) * (1 + .1 * Math.sin(u * 95 + Math.cos(phi) * 6));
    return mix(DARK, [.52, .5, .5], Math.min(1, tone)); });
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
  const mB = mat(0, .0011), mF = mat(.45, .0005), mT = mat(.35, .0005), root = new THREE.Group();
  const parts = [[body, mB], [fluke, mF], [dorsal, mB], [pecs[0], mT], [pecs[1], mT]].map(([g, m]) => { const me = new THREE.Mesh(g, m); me.frustumCulled = false; root.add(me); return me; });
  // Bend each cross-section in its own vertical plane before rolling the animal.
  // The tail stock and both flukes share the final tangent at the hinge.
  const hinge = -.48, waveStart = -.1, waveLength = waveStart - hinge;
  function apply(geo, q, time, side = 0) {
    const r = geo.userData.rest, p = geo.attributes.position.array;
    const spread = side > 0 ? q.finR : q.finL;
    const recovery = time * 1.85 + side * .56;
    const k = Math.abs(q.kappa) < 1e-3 ? 1e-3 : q.kappa, R = 1 / k;
    let lastX, lift, ct, st, cs, sn, ca, sa;
    for (let o = 0; o < r.length; o += 3) {
      let x = r[o], y = r[o + 1], z = r[o + 2];
      if (side) {
        const reach = side * z / FIN_LENGTH;
        const pitch = .91 - .21 * spread + .23 * Math.sin(recovery - reach)
          + side * (.5 * spread - .33 * q.roll);
        const c = Math.cos(pitch), s = side * Math.sin(pitch);
        x += .154 - side * z * (.45 - .21 * spread + .29 * side);
        const dy = y * c - z * s;
        z = side * .08 + z * c + y * s;
        y = dy - .042;
      }
      const anchor = geo === fluke ? hinge : Math.max(hinge, x);
      if (anchor !== lastX) {
        lastX = anchor;
        const u = Math.max(0, (waveStart - anchor) / waveLength);
        const phase = time * 2.45 - 2.6 * u;
        lift = .055 * u * u * Math.sin(phase);
        // Differentiate the displacement along x to keep the fluke tangent continuous.
        const slope = .055 / waveLength * u * (2.6 * u * Math.cos(phase) - 2 * Math.sin(phase));
        const tilt = Math.atan(slope) + (geo === fluke ? q.flap : 0);
        ct = Math.cos(tilt); st = Math.sin(tilt);
        const rho = q.roll + q.tau * anchor;
        cs = Math.cos(rho); sn = Math.sin(rho);
        ca = Math.cos(k * anchor); sa = Math.sin(k * anchor);
      }
      if (anchor < waveStart) {
        const dx = x - anchor;
        x = anchor + dx * ct - y * st;
        y = lift + dx * st + y * ct;
      }
      const radius = R - (y * cs - z * sn);
      const dx = x - anchor;
      p[o] = radius * sa + dx * ca;
      p[o + 1] = R - radius * ca + dx * sa;
      p[o + 2] = y * sn + z * cs + q.lat * (x + .5) ** 2;
    }
    geo.attributes.position.needsUpdate = true;
    geo.computeVertexNormals();
  }
  function pose(q) {
    const time = uniforms.clock.value;
    apply(body, q, time); apply(dorsal, q, time); apply(fluke, q, time);
    apply(pecs[0], q, time, 1); apply(pecs[1], q, time, -1);
  }
  return { root, pose, meshes: parts, uniforms };
}
