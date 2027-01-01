// Optional attachment for Chimeric Labs' whale_cloud example. World units, +X nose, +Y deck normal.
// Add the returned deck to wScene. With an authored rig, constrain both boots to the named sockets.
// Surface frame on the deforming whale: +X along the spine, +Y out of the back, +Z across it.
export function surfaceFrame(THREE, whale, pointAt, time, u, phi) {
  if (!Number.isFinite(time) || !Number.isFinite(u) || !Number.isFinite(phi) || u < 0 || u > 1) throw Error('Pass finite surface coordinates with u in [0, 1]')
  const V = THREE.Vector3, Q = THREE.Quaternion
  const clampU = v => Math.min(1, Math.max(0, v))
  const at = (tm,uu,pp) => new V().fromArray(pointAt(tm,whale.surfacePoint(clampU(uu),pp)))
  const surface = at(time,u,phi)
  const front = at(time,u+.012,phi).sub(at(time,u-.012,phi)).normalize()
  const sideU = Math.min(1 - .012, Math.max(.012, u))   // keep the tangent inside the body at the tips
  const side = at(time,sideU,phi+.04).sub(at(time,sideU,phi-.04))
  const normal = front.clone().cross(side).normalize()
  if (normal.y < 0) normal.negate()
  const cross = front.clone().cross(normal).normalize()
  const tilt = new Q().setFromRotationMatrix(new THREE.Matrix4().makeBasis(front,normal,cross))
  return { surface, front, normal, cross, tilt }
}

export function makeHoverboard(THREE, whale, pointAt) {
  if (!THREE || typeof THREE.Group !== 'function' || !whale || typeof whale.surfacePoint !== 'function' || typeof pointAt !== 'function') throw Error('Pass THREE, a whale with surfacePoint and pointAt')
  const deck = new THREE.Group()
  deck.name = 'hoverboard'
  const clamp = v => Math.min(1, Math.max(0, v))
  const ease = v => { v = clamp(v); return v*v*v*(10 + v*(6*v - 15)) }
  const profile = new THREE.Shape()
  profile.moveTo(-.084, -.032)
  profile.lineTo(.084, -.032)
  profile.absarc(.084, 0, .032, -Math.PI/2, Math.PI/2, false)
  profile.lineTo(-.084,.032)
  profile.absarc(-.084, 0, .032, Math.PI/2, Math.PI*1.5, false)
  profile.closePath()
  const shell = new THREE.ExtrudeGeometry(profile, {depth:.004, bevelThickness:.0014, bevelSize:.0012, bevelSegments:2, curveSegments:8})
  shell.rotateX(-Math.PI/2)
  shell.translate(0,-.002,0)
  const layer = (name, color, y, size) => {
    const mesh = new THREE.Mesh(shell, new THREE.MeshBasicMaterial({color}))
    mesh.name = name
    mesh.position.y = y
    mesh.scale.set(size,1,size)
    deck.add(mesh)
  }
  layer('Sole', 0x141b31, -.007, .96)
  layer('Light strip', 0xff257d, -.002, 1)
  layer('Grip', 0x131823, .003, .96)
  const tread = new THREE.BoxGeometry(.009,.0014,.048)
  for (const x of [-.016,0,.016]) {
    const mark = new THREE.Mesh(tread,new THREE.MeshBasicMaterial({color:0xffce29}))
    mark.position.set(x,.0066,0)
    mark.rotation.y = .23
    deck.add(mark)
  }
  const bindings = [-.056, .056].map((x,i) => {
    const socket = new THREE.Group()
    socket.name = i ? 'Lead boot' : 'Trail boot'
    socket.position.set(x,.0064,0)
    socket.rotation.y = i ? .33 : -.08
    deck.add(socket)
    return socket
  })
  // No accumulated velocity. Jumping to a frame reproduces the same pose every run.
  function update(sceneTime, seconds) {
    if (!Number.isFinite(sceneTime) || !Number.isFinite(seconds)) throw Error('Pass scene time and clip seconds')
    const t = Math.max(0,Math.min(6,seconds))
    const u = .485 + .072*ease((t-1.5)/4.5)
    const phi = Math.PI*.5 - .08*Math.sin(t*1.25)
    const { surface, front, normal, cross, tilt } = surfaceFrame(THREE, whale, pointAt, sceneTime, u, phi)
    const coast = ease((t-.55)/3.25)
    const air = 1 - coast
    const bank = .23*Math.sin(2.6*t)*air
    const spring = Math.max(0, t-3.8)
    const gap = .087 + .006*Math.sin(t*3.1) - .009*Math.sin(9*spring)*Math.exp(-3*spring)
    deck.position.copy(surface).addScaledVector(normal,gap)
      .addScaledVector(front,-.6*air).addScaledVector(cross,.68*air)
    deck.position.y += air*(.23+.34*Math.sin(Math.PI*clamp(t/3.8)))
    deck.quaternion.setFromEuler(new THREE.Euler(bank,-.56,.09,'YXZ')).slerp(tilt,coast)
    deck.updateMatrixWorld(true)
    // Drive IK weight and knee compression in the character controller. 
    return { u, phi, surface, normal, gap, kneeBend: Math.exp(-(((t-3.85)/.23)**2)), weight: coast }
  }
  // An opt-in shot for the preview. Leave the live orbit camera alone.
  function framePreview(cam, seconds) {
    if (!cam || !cam.position || typeof cam.position.set !== 'function' || typeof cam.lookAt !== 'function' || typeof cam.updateMatrixWorld !== 'function' || !Number.isFinite(seconds)) throw Error('Pass the preview camera and clip seconds')
    const t=clamp(seconds/6)*6
    const reveal=ease((t-.55)/2.8), finish=ease((t-4)/2)
    const r=1.38+2.2*reveal-1.46*finish
    const target=deck.position.clone()
    target.y+=.186-.31*reveal+.20*finish
    target.x+=.067-.09*reveal
    const yaw=.42-.66*reveal+.22*finish
    cam.position.set(target.x+r*Math.sin(yaw),target.y+r*(.09+.08*finish),target.z+r*Math.cos(yaw))
    cam.lookAt(target)
    cam.updateMatrixWorld(true)
  }
  function dispose() {
    deck.removeFromParent()
    for(const m of deck.children) if(m.isMesh)m.material.dispose()
    shell.dispose()
    tread.dispose()
  }
  return { deck, bindings, update, framePreview, dispose }
}
