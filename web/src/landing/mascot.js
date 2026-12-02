// The eBuddy 3D mascot (ported from the "eBuddy 3D Mascot" studio), built from primitives with three.js.
// three.js is bundled in web/vendor/three so the landing page works offline; it is only loaded on the landing page.

export const COLOURWAYS = {
  sky: { n: 'Sky', shell: '#3d7fe0', trim: '#f0b43c', second: '#e6ecf5', face: '#eef1f6', eye: '#1b1f27', pupil: true, joint: '#2b303a' },
  sunrise: { n: 'Sunrise', shell: '#f3f5f8', trim: '#ff7a1a', second: '#ffffff', face: '#0c1220', eye: '#40d8ff', pupil: false, joint: '#3a3f49' },
  mint: { n: 'Mint', shell: '#28bfa1', trim: '#fff3d6', second: '#eafff9', face: '#0e1c1c', eye: '#9dffe9', pupil: false, joint: '#21403a' },
  coral: { n: 'Coral', shell: '#ff5f6d', trim: '#ffcf5a', second: '#fff1e6', face: '#fff4ec', eye: '#2a1a1f', pupil: true, joint: '#3b2a30' },
  lavender: { n: 'Lavender', shell: '#9a8bff', trim: '#ff8fc8', second: '#f3f0ff', face: '#14102a', eye: '#a6f6ff', pupil: false, joint: '#2f2a48' },
  midnight: { n: 'Midnight', shell: '#262c38', trim: '#c8ff3e', second: '#3b4352', face: '#05070b', eye: '#c8ff3e', pupil: false, joint: '#11141a' },
  scholar: { n: 'Scholar', shell: '#24427a', trim: '#e2b04a', second: '#dfe6f3', face: '#f2f4f8', eye: '#151a24', pupil: true, joint: '#1b2233' },
  ember: { n: 'Ember', shell: '#ff7b29', trim: '#2a2f3a', second: '#fff0e3', face: '#141821', eye: '#ffd36b', pupil: false, joint: '#2a2f3a' },
  civic: { n: 'Civic', shell: '#2f7d5b', trim: '#f2c14e', second: '#eef6ef', face: '#f6f3ea', eye: '#1d2620', pupil: true, joint: '#22302a' }
};

/**
 * Builds the mascot inside `host` (a positioned element). Returns a controller, or throws if WebGL is unavailable.
 * The controller is driven from outside: setColourway(key), setPose(name), setScrollTurn(radians), setOffset(x, y), cheer().
 */
export async function createMascot(host, { reducedMotion = false } = {}) {
  const THREE = await import('../../vendor/three/three.module.min.js');
  const { RoomEnvironment } = await import('../../vendor/three/RoomEnvironment.js');

  const R = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  R.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  R.toneMapping = THREE.ACESFilmicToneMapping; R.toneMappingExposure = 1.05;
  R.domElement.setAttribute('aria-hidden', 'true');
  host.prepend(R.domElement);

  const S = new THREE.Scene();
  const pm = new THREE.PMREMGenerator(R);
  const envTex = pm.fromScene(new RoomEnvironment(R), 0.04).texture;
  S.environment = envTex;
  const key = new THREE.DirectionalLight(0xffffff, 1.6); key.position.set(4, 7, 6); S.add(key);
  const rim = new THREE.DirectionalLight(0xbfd8ff, 1.2); rim.position.set(-5, 4, -6); S.add(rim);
  S.add(new THREE.HemisphereLight(0xffffff, 0x8890a0, 0.5));
  const cam = new THREE.PerspectiveCamera(30, 1, 0.1, 100);
  cam.position.set(0, 2.2, 14.5); cam.lookAt(0, 1.55, 0);

  const P = (o) => new THREE.MeshPhysicalMaterial(o);
  const M = {
    shell: P({ roughness: 0.32, clearcoat: 1, clearcoatRoughness: 0.12 }),
    trim: P({ roughness: 0.28, metalness: 0.35, clearcoat: 0.9, clearcoatRoughness: 0.15 }),
    second: P({ roughness: 0.38, clearcoat: 0.7 }),
    face: P({ roughness: 0.1, metalness: 0.1, clearcoat: 1, clearcoatRoughness: 0.04 }),
    joint: P({ roughness: 0.45, metalness: 0.25, clearcoat: 0.4 }),
    eye: new THREE.MeshBasicMaterial({ toneMapped: false }),
    pupil: P({ color: '#0b0d12', roughness: 0.05, clearcoat: 1 }),
    hi: new THREE.MeshBasicMaterial({ color: '#ffffff' })
  };
  const geos = [];
  const G = (g) => { geos.push(g); return g; };
  const mesh = (g, m, p = [0, 0, 0], s, r) => { const o = new THREE.Mesh(g, m); o.position.set(...p); if (s) o.scale.set(...s); if (r) o.rotation.set(...r); return o; };
  const SPH = G(new THREE.SphereGeometry(1, 64, 48));

  const stageGroup = new THREE.Group(); S.add(stageGroup); // moved left/right by the page layout
  const root = new THREE.Group(); stageGroup.add(root);    // turned by scroll and drag
  const body = new THREE.Group(); root.add(body);

  // head
  const head = new THREE.Group(); head.position.y = 2.78; body.add(head);
  head.add(mesh(SPH, M.shell, [0, 0, 0], [1.12, 0.98, 1]));
  head.add(mesh(SPH, M.face, [0, -0.02, 0.7], [0.86, 0.64, 0.36]));
  const eyes = [], pupils = [];
  const ring = G(new THREE.TorusGeometry(0.17, 0.038, 20, 48));
  for (const s of [-1, 1]) {
    const e = new THREE.Group(); e.position.set(s * 0.32, 0.06, 1.035); e.rotation.y = s * 0.28; head.add(e);
    e.add(mesh(ring, M.eye));
    const pu = new THREE.Group();
    pu.add(mesh(SPH, M.pupil, [0, 0, -0.01], [0.15, 0.15, 0.07]));
    pu.add(mesh(SPH, M.hi, [-0.05, 0.055, 0.05], [0.04, 0.04, 0.02]));
    pu.add(mesh(SPH, M.hi, [0.05, -0.05, 0.05], [0.018, 0.018, 0.01]));
    e.add(pu); eyes.push(e); pupils.push(pu);
  }
  head.add(mesh(G(new THREE.TorusGeometry(0.15, 0.03, 16, 40, Math.PI)), M.eye, [0, -0.2, 1.02], null, [-0.25, 0, Math.PI]));
  const earOuter = G(new THREE.CylinderGeometry(0.34, 0.34, 0.24, 48));
  const earInner = G(new THREE.CylinderGeometry(0.21, 0.21, 0.27, 48));
  const antenna = G(new THREE.CylinderGeometry(0.026, 0.026, 0.78, 16));
  for (const s of [-1, 1]) {
    head.add(mesh(earOuter, M.trim, [s * 1.08, 0.04, 0], null, [0, 0, Math.PI / 2]));
    head.add(mesh(earInner, M.shell, [s * 1.09, 0.04, 0], null, [0, 0, Math.PI / 2]));
    head.add(mesh(antenna, M.joint, [s * 1.229, 0.652, 0], null, [0, 0, -s * 0.35]));
    head.add(mesh(SPH, M.trim, [s * 1.37, 1.03, 0], [0.11, 0.11, 0.11]));
  }
  body.add(mesh(G(new THREE.CylinderGeometry(0.22, 0.27, 0.32, 32)), M.joint, [0, 1.9, 0]));
  // torso
  body.add(mesh(G(new THREE.CapsuleGeometry(0.6, 0.45, 16, 48)), M.shell, [0, 1.02, 0], [1.1, 1, 0.9]));
  body.add(mesh(SPH, M.second, [0, 1.12, 0.5], [0.42, 0.36, 0.14]));
  body.add(mesh(G(new THREE.CylinderGeometry(0.11, 0.11, 0.07, 40)), M.trim, [0, 1.14, 0.64], null, [Math.PI / 2, 0, 0]));
  body.add(mesh(G(new THREE.TorusGeometry(0.6, 0.048, 16, 64)), M.trim, [0, 0.8, 0], [1.1, 0.9, 1], [Math.PI / 2, 0, 0]));
  // arms
  const arms = {};
  const upper = G(new THREE.CapsuleGeometry(0.15, 0.42, 12, 32));
  const cuff = G(new THREE.TorusGeometry(0.165, 0.055, 16, 40));
  const thumb = G(new THREE.CapsuleGeometry(0.055, 0.1, 8, 16));
  for (const s of [-1, 1]) {
    body.add(mesh(SPH, M.trim, [s * 0.74, 1.5, 0], [0.23, 0.23, 0.23]));
    const a = new THREE.Group(); a.position.set(s * 0.76, 1.5, 0); body.add(a);
    a.add(mesh(upper, M.shell, [0, -0.38, 0]));
    a.add(mesh(cuff, M.trim, [0, -0.66, 0], null, [Math.PI / 2, 0, 0]));
    const h = new THREE.Group(); h.position.y = -0.84; a.add(h);
    h.add(mesh(SPH, M.joint, [0, 0, 0], [0.17, 0.19, 0.13]));
    h.add(mesh(thumb, M.joint, [-s * 0.13, 0.04, 0.06], null, [0, 0, s * 0.7]));
    arms[s] = { a, h };
  }
  // legs
  const leg = G(new THREE.CapsuleGeometry(0.19, 0.32, 12, 32));
  const sole = G(new THREE.TorusGeometry(0.29, 0.05, 16, 48));
  for (const s of [-1, 1]) {
    body.add(mesh(leg, M.shell, [s * 0.3, 0.02, 0]));
    body.add(mesh(SPH, M.second, [s * 0.3, -0.34, 0.07], [0.29, 0.17, 0.37]));
    body.add(mesh(sole, M.trim, [s * 0.3, -0.4, 0.07], [1, 1.27, 1], [Math.PI / 2, 0, 0]));
  }
  // soft contact shadow
  const sc = document.createElement('canvas'); sc.width = sc.height = 128;
  const g = sc.getContext('2d'); const gr = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  gr.addColorStop(0, 'rgba(10,14,30,.42)'); gr.addColorStop(1, 'rgba(10,14,30,0)'); g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
  const shadowTex = new THREE.CanvasTexture(sc);
  const shadow = mesh(G(new THREE.PlaneGeometry(2.6, 2.6)), new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false }), [0, -0.52, 0], null, [-Math.PI / 2, 0, 0]);
  stageGroup.add(shadow);

  // ---- colour: materials ease toward the target colourway every frame
  const target = {};
  const PARTS = ['shell', 'trim', 'second', 'face', 'eye', 'joint'];
  let current = 'sky';
  function setColourway(k, instant = false) {
    const v = COLOURWAYS[k] || COLOURWAYS.sky;
    current = k;
    for (const p of PARTS) { target[p] = new THREE.Color(v[p]); if (instant) M[p].color.copy(target[p]); }
    for (const pu of pupils) pu.visible = v.pupil;
  }
  setColourway('sky', true);

  // ---- state driven by the page
  let pose = 'wave', cheerUntil = 0, scrollTurn = 0, dragTurn = 0, dragVel = 0, autoSpin = false, spinAngle = 0;
  const offset = { x: 0, y: 0, tx: 0, ty: 0 };
  const look = { x: 0, y: 0 };

  function setPoseArms(t, p) {
    for (const s of [-1, 1]) {
      const { a, h } = arms[s];
      if (p === 'cheer') { a.rotation.z = s * (2.55 + Math.sin(t * 6) * 0.18); h.rotation.z = 0; }
      else if (p === 'wave' && s === -1) { a.rotation.z = -2.55 + Math.sin(t * 7) * 0.22; h.rotation.z = Math.sin(t * 7 + 0.6) * 0.35; }
      else if (p === 'think' && s === 1) { a.rotation.z = 2.2; a.rotation.x = -0.6; h.rotation.z = 0.4; }
      else { a.rotation.z += (s * (0.17 + Math.sin(t * 1.6) * 0.03) - a.rotation.z) * 0.25; a.rotation.x *= 0.8; h.rotation.z = 0; }
      if (p !== 'think') a.rotation.x *= 0.8;
    }
  }

  // ---- drag to spin (with a little inertia); a click without dragging makes it cheer
  const el = R.domElement;
  let down = null;
  el.addEventListener('pointerdown', (e) => { down = { x: e.clientX, moved: 0 }; el.setPointerCapture(e.pointerId); });
  el.addEventListener('pointermove', (e) => {
    const r = el.getBoundingClientRect();
    look.x = ((e.clientX - r.left) / r.width) * 2 - 1; look.y = ((e.clientY - r.top) / r.height) * 2 - 1;
    if (!down) return;
    const dx = e.clientX - down.x; down.x = e.clientX; down.moved += Math.abs(dx);
    dragVel = dx * 0.012; dragTurn += dragVel;
  });
  const up = () => { if (down && down.moved < 4) cheer(); down = null; };
  el.addEventListener('pointerup', up);
  el.addEventListener('pointercancel', () => { down = null; });
  el.addEventListener('pointerleave', () => { look.x = look.y = 0; });

  let onCheer = null;
  function cheer() { cheerUntil = clock.getElapsedTime() + 1.6; if (onCheer) onCheer(); }

  // ---- sizing
  function size() {
    const w = host.clientWidth || window.innerWidth, h = host.clientHeight || window.innerHeight;
    R.setSize(w, h, false); cam.aspect = w / h;
    // keep the whole bot in view on tall narrow screens
    cam.position.z = w / h < 0.8 ? 20 : 14.5;
    cam.updateProjectionMatrix();
  }
  const ro = new ResizeObserver(size); ro.observe(host); size();

  // ---- screen position of the head (for the speech bubble)
  const headPos = new THREE.Vector3();
  function headScreen() {
    head.getWorldPosition(headPos); headPos.y += 1.25; headPos.project(cam);
    return { x: (headPos.x * 0.5 + 0.5) * host.clientWidth, y: (-headPos.y * 0.5 + 0.5) * host.clientHeight };
  }

  const clock = new THREE.Clock();
  let blink = 2;
  R.setAnimationLoop(() => {
    const t = reducedMotion ? 0.3 : clock.getElapsedTime();
    const now = clock.getElapsedTime();
    body.position.y = reducedMotion ? 0 : Math.sin(t * 2.2) * 0.05;
    shadow.scale.setScalar(1 - Math.sin(t * 2.2) * 0.04);
    head.rotation.y += (look.x * 0.4 - head.rotation.y) * 0.08;
    head.rotation.x += (look.y * 0.22 - head.rotation.x) * 0.08;
    head.rotation.z = Math.sin(t * 1.3) * 0.04;
    setPoseArms(reducedMotion ? 0.3 : now, now < cheerUntil ? 'cheer' : pose);
    if (!reducedMotion) {
      blink -= 0.016; const b = blink < 0.12 && blink > 0 ? 0.12 : 1; for (const e of eyes) e.scale.y = b;
      if (blink < 0) blink = 2.5 + Math.random() * 2.5;
    }
    // turning: scroll + drag (+ inertia) + optional turntable
    if (!down) { dragTurn += dragVel; dragVel *= 0.93; }
    if (autoSpin && !reducedMotion) spinAngle += 0.012;
    const want = scrollTurn + dragTurn + spinAngle;
    root.rotation.y += (want - root.rotation.y) * 0.12;
    // a small hop when cheering
    if (now < cheerUntil && !reducedMotion) body.position.y += Math.abs(Math.sin((cheerUntil - now) * 6)) * 0.12;
    // layout offset and colour easing
    offset.x += (offset.tx - offset.x) * 0.08; offset.y += (offset.ty - offset.y) * 0.08;
    stageGroup.position.set(offset.x, offset.y, 0);
    for (const p of PARTS) M[p].color.lerp(target[p], reducedMotion ? 1 : 0.07);
    R.render(S, cam);
  });

  return {
    canvas: el,
    get colourway() { return current; },
    setColourway,
    setPose(p) { pose = p; },
    setScrollTurn(rad) { scrollTurn = rad; },
    setOffset(x, y = 0) { offset.tx = x; offset.ty = y; },
    setAutoSpin(on) { autoSpin = on; },
    get autoSpin() { return autoSpin; },
    cheer,
    onCheer(fn) { onCheer = fn; },
    headScreen,
    dispose() {
      R.setAnimationLoop(null); ro.disconnect();
      geos.forEach((x) => x.dispose()); Object.values(M).forEach((m) => m.dispose());
      shadowTex.dispose(); envTex.dispose(); pm.dispose(); R.dispose();
      el.remove();
    }
  };
}
