// Player-driven first-person hoverboard ride. Reuses the board mesh and whale surface frame.
import { makeHoverboard, surfaceFrame } from './hoverboard.js';

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const angleDelta = (a, b) => Math.atan2(Math.sin(a - b), Math.cos(a - b));

export function makeRide(THREE, { whale, pointAt, clouds, wScene, fxScene, camera, T, tHit }) {
  const V = THREE.Vector3;
  const kit = makeHoverboard(THREE, whale, pointAt), board = kit.deck;
  const strip = board.getObjectByName('Light strip');
  const BACK_END = .47;   // the dorsal fin stands at u .34-.42; riding further back puts it through the board
  const RATE = .55, GRAVITY = 5.4, JUMP = 4.35, MIN_SPEED = 1.65, CRUISE_SPEED = 2.9, MAX_SPEED = 4.6;

  const cueMat = new THREE.MeshBasicMaterial({ color: 0xffce29, transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending });
  const cueGeo = new THREE.TorusGeometry(.16, .009, 8, 40); cueGeo.rotateX(Math.PI / 2);
  const cue = new THREE.Mesh(cueGeo, cueMat); cue.name = 'jump cue'; cue.visible = false; cue.frustumCulled = false;

  const WN = 90, wpos = new Float32Array(WN * 3), wakeGeo = new THREE.BufferGeometry();
  for (let i = 0; i < WN; i++) wpos[i * 3 + 1] = -999;
  wakeGeo.setAttribute('position', new THREE.BufferAttribute(wpos, 3));
  const dot = document.createElement('canvas'); dot.width = dot.height = 32;
  const g = dot.getContext('2d'), glow = g.createRadialGradient(16, 16, 0, 16, 16, 16);
  glow.addColorStop(0, '#fff'); glow.addColorStop(1, 'rgba(255,255,255,0)'); g.fillStyle = glow; g.fillRect(0, 0, 32, 32);
  const wake = new THREE.Points(wakeGeo, new THREE.PointsMaterial({ map: new THREE.CanvasTexture(dot), color: 0xfff2e8, size: .035, transparent: true, opacity: .3, depthWrite: false, sizeAttenuation: true }));
  wake.name = 'hoverboard wake'; wake.frustumCulled = false;
  const parts = Array.from({ length: WN }, () => ({ age: 9, life: 1, x: 0, y: -999, z: 0, vx: 0, vy: 0, vz: 0 }));
  let wakeSlot = 0, wakeAcc = 0, wseed = 41;
  const rnd = () => (wseed = (wseed * 16807) % 2147483647) / 2147483647;

  const pos = new V(), vel = new V(), eye = new V(), look = new V(), fwd = new V(), f = new V(), n0 = new V(), z0 = new V(), nn = new V(), nb = new V(), zb = new V(), basis = new THREE.Matrix4();
  const input = { left: false, right: false, up: false, down: false };
  let active = false, mode = 'cruise', whaleT = 0, rideClock = 0, yaw = .68, speed = CRUISE_SPEED, bank = 0;
  let rideU = .55, ridePhi = Math.PI / 2, rideFrame = null, landAge = 0, landPulse = 0, landed = false;
  let clearance = 0, minClearance = Infinity, maxClearance = 0, hot = false, cueOn = false, lastNear = null, leap = null;

  const surfPoint = (time, u, phi) => new V().fromArray(pointAt(time, whale.surfacePoint(u, phi)));
  const lair = surfPoint(1.6, .6, Math.PI / 2);
  const camOff = new V(), lookOff = new V(), camUp = new V(0, 1, 0), tmp = new V(), UP = new V(0, 1, 0);
  const fromPos = new V(), fromQ = new THREE.Quaternion(), prevPos = new V(), prevQ = new THREE.Quaternion();
  let blend = 0, ridden = false, leftWhale = false, camFresh = true, baseFov = camera.fov;
  const US = []; for (let u = BACK_END; u <= .761; u += .022) US.push(u);
  const PHIS = [0, -.24, .24, -.48, .48];
  function nearestBack(p, time) {
    let u = .55, d = Infinity;
    for (const uu of US) {
      const dd = surfPoint(time, uu, Math.PI / 2).distanceToSquared(p);
      if (dd < d) { d = dd; u = uu; }
    }
    let phi = Math.PI / 2; d = Infinity;
    let best = null;
    for (const off of PHIS) {
      const pp = clamp(Math.PI / 2 + off, .2, Math.PI - .2), sp = surfPoint(time, u, pp), dd = sp.distanceToSquared(p);
      if (dd < d) { d = dd; phi = pp; best = sp; }
    }
    const frame = surfaceFrame(THREE, whale, pointAt, time, u, phi);
    const dx = frame.surface.x - p.x, dz = frame.surface.z - p.z;
    return { u, phi, point: frame.surface, front: frame.front, normal: frame.normal, distance: Math.sqrt(d), horizontal: Math.hypot(dx, dz), vertical: frame.surface.y - p.y };
  }
  function surfaceVelocity(time, u, phi) {
    const e = .025, a = surfPoint(time + e, u, phi), b = surfPoint(time - e, u, phi);
    return a.sub(b).multiplyScalar(RATE / (2 * e));
  }
  function forwardAt(y, pitch, out) {
    const c = Math.cos(pitch);
    return out.set(Math.cos(y) * c, Math.sin(pitch), -Math.sin(y) * c).normalize();
  }
  function desiredYawTo(x, z) { return Math.atan2(-(z - pos.z), x - pos.x); }
  function hoverHeight(x = pos.x, z = pos.z) {
    return clouds.deckTopAt(x, z) + .38 + .12 * Math.sin(rideClock * .7);
  }
  function orientBoard(front, normal, roll = 0) {
    f.copy(front).normalize(); n0.copy(normal).normalize();
    z0.crossVectors(f, n0);
    if (z0.lengthSq() < 1e-8) z0.set(0, 0, 1); else z0.normalize();
    nn.crossVectors(z0, f).normalize();
    const c = Math.cos(roll), s = Math.sin(roll);
    nb.copy(nn).multiplyScalar(c).addScaledVector(z0, s).normalize();
    zb.crossVectors(f, nb).normalize();
    basis.makeBasis(f, nb, zb);
    board.quaternion.setFromRotationMatrix(basis);
    board.updateMatrixWorld(true);
    return { front: f, normal: nb };
  }
  function resetRun() {
    // Starting just before the loop's end gives a few seconds to read the hint before the first breach.
    mode = 'cruise'; whaleT = T - 1.2; rideClock = 0; yaw = .68; speed = CRUISE_SPEED; bank = 0;
    pos.set(-5.8, 0, 4.7); pos.y = hoverHeight(); vel.set(0, 0, 0);
    rideU = .55; ridePhi = Math.PI / 2; rideFrame = null; landAge = 0; landPulse = 0; landed = false;
    clearance = 0; minClearance = Infinity; maxClearance = 0; hot = false; cueOn = false; lastNear = null; leftWhale = false; leap = null;
    wseed = 41; for (const p of parts) { p.age = 9; p.y = -999; }
    for (let i = 0; i < WN; i++) wpos[i * 3 + 1] = -999; wakeGeo.attributes.position.needsUpdate = true;
  }
  function enter() {
    if (!active) baseFov = camera.fov;
    resetRun(); active = true; blend = 0; ridden = false; camFresh = true;
    wScene.add(board); wScene.add(cue); fxScene.add(wake);
    board.visible = true;
  }
  function exit() {
    active = false; mode = 'cruise';
    for (const k in input) input[k] = false;
    board.removeFromParent(); cue.removeFromParent(); wake.removeFromParent();
    camera.up.set(0, 1, 0); camera.fov = baseFov; camera.updateProjectionMatrix();
  }
  function land(near) {
    mode = 'ride'; rideU = clamp(near.u, BACK_END, .76); ridePhi = near.phi; landAge = 0; landPulse = 1; landed = true;
    minClearance = Infinity; maxClearance = 0; vel.set(0, 0, 0);
  }
  function detach(manual = true) {
    if (!rideFrame) return;
    const sv = surfaceVelocity(whaleT, rideU, ridePhi);
    pos.copy(board.position).addScaledVector(rideFrame.normal, .025);
    vel.copy(sv).addScaledVector(rideFrame.normal, manual ? 1.8 : .9).addScaledVector(rideFrame.front, .35);
    speed = clamp(Math.hypot(vel.x, vel.z), MIN_SPEED, MAX_SPEED);
    yaw = Math.atan2(-vel.z, vel.x);
    mode = 'air'; rideFrame = null; hot = false; leftWhale = true;
  }
  function jump() {
    if (!active) return;
    if (mode === 'ride') return detach(true);
    if (mode !== 'cruise') return;
    // Jumping while the ring is hot is a guided leap: a person's reaction time must still land it.
    leap = hot && lastNear ? { u: clamp(lastNear.u, BACK_END, .76), phi: lastNear.phi, age: 0, length: clamp(lastNear.distance / 3.6, .7, 1.15), from: pos.clone() } : null;
    forwardAt(yaw, 0, fwd);
    vel.copy(fwd).multiplyScalar(speed); vel.y = JUMP;
    pos.y += .025; mode = 'air';
  }
  function stepCruise(dt) {
    // +yaw turns left (heading is cos, 0, -sin), so left is positive.
    const steer = (input.left ? 1 : 0) - (input.right ? 1 : 0), throttle = (input.up ? 1 : 0) - (input.down ? 1 : 0);
    yaw += steer * (1.25 - .18 * clamp((speed - MIN_SPEED) / (MAX_SPEED - MIN_SPEED))) * dt;
    // Hands off the steering while the back is up: the board drifts toward the whale.
    if (!steer && cueOn && lastNear) yaw += clamp(angleDelta(desiredYawTo(lastNear.point.x, lastNear.point.z), yaw), -1, 1) * 1.2 * dt;
    else if (!steer && Math.hypot(pos.x - lair.x, pos.z - lair.z) > 2) yaw += clamp(angleDelta(desiredYawTo(lair.x, lair.z), yaw), -1, 1) * 1.2 * dt;   // and waits where it will surface
    // Hands off near the whale the board idles, so its circle stays tight enough to be in reach next breach.
    const idle = !steer && !throttle && Math.hypot(pos.x - lair.x, pos.z - lair.z) < 4.5;
    if (throttle) speed += throttle * 1.8 * dt; else speed += ((idle ? MIN_SPEED : CRUISE_SPEED) - speed) * Math.min(1, dt * (idle ? 1 : .35));
    // Beside the whale a boost would only swing the board in circles around it.
    speed = clamp(speed, MIN_SPEED, cueOn ? Math.max(CRUISE_SPEED * .8, speed - 4 * dt) : MAX_SPEED);
    const r = Math.hypot(pos.x, pos.z);
    if (r > 8.5) yaw += angleDelta(desiredYawTo(0, 0), yaw) * Math.min(1, dt * (r > 11 ? 1.4 : .42));
    forwardAt(yaw, 0, fwd);
    pos.addScaledVector(fwd, speed * dt);
    const rr = Math.hypot(pos.x, pos.z);
    if (rr > 15) { pos.x *= 15 / rr; pos.z *= 15 / rr; }
    pos.y += (hoverHeight() - pos.y) * Math.min(1, dt * 7);
    bank += (steer * .32 - bank) * Math.min(1, dt * 8);
    const pitch = -.035 - .045 * clamp((speed - MIN_SPEED) / (MAX_SPEED - MIN_SPEED));
    forwardAt(yaw, pitch, fwd);
    board.position.copy(pos);
    orientBoard(fwd, n0.set(0, 1, 0), bank);
  }
  function stepLeap(dt) {
    leap.age += dt;
    const a = clamp(leap.age / leap.length), w = a * a * (3 - 2 * a);
    const target = surfaceFrame(THREE, whale, pointAt, whaleT, leap.u, leap.phi);
    tmp.copy(leap.from).lerp(target.surface, w).addScaledVector(UP, Math.sin(Math.PI * a) * .7);
    vel.copy(tmp).sub(pos).divideScalar(Math.max(dt, 1e-4)); pos.copy(tmp);
    yaw += angleDelta(desiredYawTo(target.surface.x, target.surface.z), yaw) * Math.min(1, dt * 2) * (1 - w);
    if (a >= 1) { const u = leap.u, phi = leap.phi; leap = null; return land({ u, phi }); }
    forwardAt(yaw, clamp(vel.y * .075, -.3, .38), fwd);
    board.position.copy(pos);
    orientBoard(fwd, n0.set(0, 1, 0), 0);
  }
  function stepAir(dt) {
    if (leap) return stepLeap(dt);
    const steer = (input.left ? 1 : 0) - (input.right ? 1 : 0), throttle = (input.up ? 1 : 0) - (input.down ? 1 : 0);
    yaw += steer * .82 * dt;
    speed = clamp(speed + throttle * 1.2 * dt, MIN_SPEED, MAX_SPEED);
    forwardAt(yaw, 0, fwd);
    const turn = Math.min(1, dt * 1.55);
    vel.x += (fwd.x * speed - vel.x) * turn; vel.z += (fwd.z * speed - vel.z) * turn;
    vel.y -= GRAVITY * dt;
    pos.addScaledVector(vel, dt);
    const near = nearestBack(pos, whaleT); lastNear = near;
    if (!leftWhale && vel.y < 2.2 && near.distance < 1.0) {
      const target = near.point.clone().addScaledVector(near.normal, .14);
      pos.lerp(target, clamp((1.0 - near.distance) / .55, 0, 1) * Math.min(1, dt * 12));
    }
    if (!leftWhale && (near.distance < .42 || (vel.y < 1.2 && near.distance < .56))) return land(near);
    const hy = hoverHeight();
    if (vel.y < 0 && pos.y <= hy) {
      pos.y = hy; vel.set(0, 0, 0); mode = 'cruise'; leftWhale = false; landPulse = Math.max(landPulse, .28);
    }
    const pitch = clamp(vel.y * .075, -.3, .38);
    forwardAt(yaw, pitch, fwd);
    board.position.copy(pos);
    orientBoard(fwd, n0.set(0, 1, 0), steer * .2);
  }
  function stepRide(dt) {
    landAge += dt;
    rideU = clamp(rideU + ((input.up ? 1 : 0) - (input.down ? 1 : 0)) * .045 * dt, BACK_END, .76);
    ridePhi = clamp(ridePhi + ((input.left ? 1 : 0) - (input.right ? 1 : 0)) * .34 * dt, Math.PI / 2 - .48, Math.PI / 2 + .48);
    const fr = surfaceFrame(THREE, whale, pointAt, whaleT, rideU, ridePhi); rideFrame = fr;
    clearance = .085 + .035 * Math.exp(-4 * landAge);
    pos.copy(fr.surface).addScaledVector(fr.normal, clearance);
    board.position.copy(pos);
    orientBoard(fr.front, fr.normal, ((input.left ? 1 : 0) - (input.right ? 1 : 0)) * .1);
    const sv = surfaceVelocity(whaleT, rideU, ridePhi); speed = sv.length();
    if (landAge > .35) { minClearance = Math.min(minClearance, clearance); maxClearance = Math.max(maxClearance, clearance); }
    if (whaleT > tHit + .35) detach(false);
  }
  function spawnWake(front, normal, strong) {
    const p = parts[wakeSlot]; wakeSlot = (wakeSlot + 1) % WN;
    const side = (rnd() - .5) * .07;
    p.age = 0; p.life = .45 + rnd() * .55;
    p.x = pos.x - front.x * .11 - normal.x * .015 + side * -front.z;
    p.y = pos.y - front.y * .11 - normal.y * .015 + (rnd() - .5) * .025;
    p.z = pos.z - front.z * .11 - normal.z * .015 + side * front.x;
    p.vx = -front.x * (.2 + rnd() * .28) + (rnd() - .5) * .06;
    p.vy = .04 + rnd() * .12 - strong * .05;
    p.vz = -front.z * (.2 + rnd() * .28) + (rnd() - .5) * .06;
  }
  function updateWake(dt, front, normal) {
    wakeAcc += dt * (3 + speed * (mode === 'cruise' ? 5.5 : 3.2));
    while (wakeAcc > 1) { wakeAcc -= 1; spawnWake(front, normal, mode === 'cruise' ? 1 : 0); }
    for (let i = 0; i < WN; i++) {
      const p = parts[i];
      if (p.age < p.life) {
        p.age += dt; p.x += p.vx * dt; p.y += p.vy * dt; p.z += p.vz * dt; p.vy -= .12 * dt;
        if (p.age >= p.life) p.y = -999;
      }
      wpos[i * 3] = p.x; wpos[i * 3 + 1] = p.y; wpos[i * 3 + 2] = p.z;
    }
    wakeGeo.attributes.position.needsUpdate = true;
    wake.material.opacity = mode === 'cruise' ? .32 : .22;
  }
  function updateCue(near) {
    cueOn = false; hot = false;
    // Offered only while the whale is rising: a leap started later is thrown off within seconds.
    if (mode !== 'ride' && near && near.point.y > 1.05 && near.horizontal < 6 && whaleT < tHit - 2.9) {
      cueOn = true;
      hot = near.horizontal < 4 && near.vertical > -1.4 && near.vertical < 5;
    }
    if (mode === 'ride' && rideFrame) {
      cue.visible = landPulse > .03;
      cue.position.copy(rideFrame.surface).addScaledVector(rideFrame.normal, .018);
      cue.quaternion.copy(board.quaternion);
      const s = 1 + (1 - landPulse) * 1.8; cue.scale.setScalar(s);
      cueMat.opacity = landPulse * .8; cueMat.color.setHex(0x7df9ff);
    } else if (cueOn && near) {
      cue.visible = true;
      cue.position.copy(near.point).addScaledVector(near.normal, .018);
      const fr = surfaceFrame(THREE, whale, pointAt, whaleT, near.u, near.phi);
      basis.makeBasis(fr.front, fr.normal, fr.cross); cue.quaternion.setFromRotationMatrix(basis);
      cue.scale.setScalar(1 + (hot ? .1 * Math.sin(rideClock * 10) : .04 * Math.sin(rideClock * 4)));
      cueMat.opacity = hot ? .95 : .52;
      cueMat.color.setHex(hot ? 0x7df9ff : 0xffce29);
    } else cue.visible = false;
  }
  function placeCamera(fr, dt) {
    const riding = mode === 'ride', tall = camera.aspect < 1, back = riding ? .55 : tall ? .62 : .3, high = riding ? .32 : tall ? .27 : .13;
    // Riding: pulled up and back so the whale's back and head stay in frame through the climb.
    const k = camFresh ? 1 : 1 - Math.exp(-7 * dt); camFresh = false;
    tmp.copy(fr.front).multiplyScalar(-back).addScaledVector(fr.normal, high); camOff.lerp(tmp, k);
    tmp.copy(fr.front).multiplyScalar(riding ? .6 : 1.3).addScaledVector(fr.normal, riding ? -.06 : tall ? -.36 : -.22); lookOff.lerp(tmp, k);
    tmp.copy(fr.normal); if (riding) tmp.multiplyScalar(.65).addScaledVector(UP, .35).normalize(); camUp.lerp(tmp, k).normalize();
    eye.copy(board.position).add(camOff); look.copy(board.position).add(lookOff);
    camera.position.copy(eye); camera.up.copy(camUp); camera.lookAt(look);
    const feel = clamp((speed - MIN_SPEED) / (MAX_SPEED - MIN_SPEED));
    const fov = riding ? (tall ? 80 : 68) + landPulse * 4 : 42 + feel * 10 + landPulse * 4;
    if (Math.abs(camera.fov - fov) > .02) { camera.fov += (fov - camera.fov) * k; camera.updateProjectionMatrix(); }
    camera.updateMatrixWorld(true);
  }
  // Ease the board across the jump onto or off the whale instead of snapping to the new frame.
  function easeBoard(dt, switched) {
    if (switched) { fromPos.copy(prevPos).sub(board.position); fromQ.copy(prevQ); blend = 1; }
    if (blend <= 0) return;
    const w = blend * blend * (3 - 2 * blend);
    board.position.addScaledVector(fromPos, w); board.quaternion.slerp(fromQ, w); board.updateMatrixWorld(true);
    blend -= dt / .45;
  }
  function tick(dt) {
    if (!active) return whaleT;
    dt = clamp(dt, 0, .1);
    rideClock += dt; whaleT = (whaleT + dt * RATE) % T;
    landPulse = Math.max(0, landPulse - dt * 1.25);
    prevPos.copy(board.position); prevQ.copy(board.quaternion);
    if (mode === 'cruise') stepCruise(dt);
    else if (mode === 'air') stepAir(dt);
    if (mode === 'ride') stepRide(dt);
    easeBoard(dt, ridden !== (mode === 'ride')); ridden = mode === 'ride';
    const near = mode === 'ride' ? null : (lastNear && mode === 'air' ? lastNear : nearestBack(pos, whaleT));
    lastNear = near;
    updateCue(near);
    if (strip) strip.material.color.setHex(landPulse > .25 || (hot && Math.sin(rideClock * 10) > 0) ? 0x7df9ff : 0xff257d);
    const fr = rideFrame || { front: f, normal: nb };
    updateWake(dt, fr.front, fr.normal);
    placeCamera(fr, dt);
    return whaleT;
  }
  function state() {
    const near = lastNear;
    return {
      active, mode, whaleT, pos: pos.toArray(), yaw, speed, hot, cueOn, landed, occludesClouds: board.parent === wScene,
      clearance, minClearance, maxClearance, view: camera.getWorldDirection(new V()).toArray(), fov: camera.fov, viewRight: new V(1, 0, 0).applyQuaternion(camera.quaternion).toArray(),
      target: near ? near.point.toArray() : null,
      distance: near ? near.distance : null,
      horizontal: near ? near.horizontal : null,
      vertical: near ? near.vertical : null,
    };
  }
  return {
    enter, exit, tick, jump, state,
    get active() { return active; },
    get time() { return whaleT; },
    setInput(name, on) { if (name in input) input[name] = !!on; },
    inputs: input,
  };
}
