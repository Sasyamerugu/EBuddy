// Soft, squishy, personalized 3D aura & mochi companion built with bundled Three.js (zero network fetches).
// Designed as an organic, warm, expressive buddy (never mechanical or robotic) with selectable forms,
// moods, pastel aura colourways, cozy accessories, and tactile jelly squash-and-stretch interaction.

export const COLOURWAYS = {
  sky: { n: 'Sky Cloud', shell: '#8dc2ff', trim: '#f8cc66', second: '#dceeff', cheek: '#ff9ebb', eye: '#1e2433', glow: '#7bb6ff' },
  sunrise: { n: 'Peach Bloom', shell: '#ffb585', trim: '#ffe094', second: '#fff0e4', cheek: '#ff7b8a', eye: '#2a1d1f', glow: '#ff9f68' },
  mint: { n: 'Mint Mist', shell: '#7ce2c8', trim: '#fff0a6', second: '#e8fff8', cheek: '#ff9dbb', eye: '#172b28', glow: '#5ad8b8' },
  coral: { n: 'Rose Glow', shell: '#ff93a6', trim: '#ffd67a', second: '#ffeef2', cheek: '#ff647f', eye: '#2d1820', glow: '#ff7a93' },
  lavender: { n: 'Lavender Dream', shell: '#bba9ff', trim: '#ffb3dd', second: '#f3efff', cheek: '#ff96c5', eye: '#221b38', glow: '#a991ff' },
  midnight: { n: 'Buttercup', shell: '#f7d86c', trim: '#a8e387', second: '#fff9de', cheek: '#ff9999', eye: '#262115', glow: '#f3c84a' },
  scholar: { n: 'Periwinkle', shell: '#8fa9ee', trim: '#f0cc75', second: '#eaefff', cheek: '#ff9dbb', eye: '#1a2138', glow: '#7593eb' },
  ember: { n: 'Apricot Warmth', shell: '#ffa876', trim: '#ffe18c', second: '#fff1e8', cheek: '#ff7b89', eye: '#2c1c16', glow: '#ff8f52' },
  civic: { n: 'Sage Leaf', shell: '#88cfa9', trim: '#f7db7e', second: '#eaf9f1', cheek: '#ff9ab5', eye: '#1a2b22', glow: '#6ac494' }
};

export async function createMascot(host, { reducedMotion = false } = {}) {
  const THREE = await import('../../vendor/three/three.module.min.js');
  const { RoomEnvironment } = await import('../../vendor/three/RoomEnvironment.js');

  const R = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
  R.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  R.toneMapping = THREE.ACESFilmicToneMapping;
  R.toneMappingExposure = 1.08;
  R.domElement.setAttribute('aria-hidden', 'true');
  host.prepend(R.domElement);

  const S = new THREE.Scene();
  const pm = new THREE.PMREMGenerator(R);
  const envTex = pm.fromScene(new RoomEnvironment(R), 0.05).texture;
  S.environment = envTex;
  const key = new THREE.DirectionalLight(0xfffaf2, 1.35);
  key.position.set(3.5, 6, 6);
  S.add(key);
  const rim = new THREE.DirectionalLight(0xffe6f2, 0.9);
  rim.position.set(-4, 3, -5);
  S.add(rim);
  S.add(new THREE.HemisphereLight(0xffffff, 0xe8dff5, 0.72));

  const cam = new THREE.PerspectiveCamera(28, 1, 0.1, 100);
  cam.position.set(0, 1.65, 11.2);
  cam.lookAt(0, 1.4, 0);

  // Soft velvet pastel materials (no harsh metallic or plastic chrome)
  const P = (o) => new THREE.MeshPhysicalMaterial(o);
  const M = {
    shell: P({ roughness: 0.42, metalness: 0.0, clearcoat: 0.35, clearcoatRoughness: 0.45, sheen: 0.65, sheenRoughness: 0.5 }),
    second: P({ roughness: 0.5, metalness: 0.0, clearcoat: 0.2 }),
    trim: P({ roughness: 0.35, metalness: 0.05, clearcoat: 0.4 }),
    leaf: P({ color: '#6fd189', roughness: 0.48, clearcoat: 0.25 }),
    stem: P({ color: '#4da368', roughness: 0.55 }),
    glasses: P({ color: '#2b2433', roughness: 0.3, metalness: 0.1 }),
    aura: new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.22, depthWrite: false }),
    halo: new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.11, depthWrite: false }),
    spark: new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.8 })
  };

  const geos = [];
  const G = (g) => { geos.push(g); return g; };
  const mesh = (g, m, p = [0, 0, 0], s, r) => {
    const o = new THREE.Mesh(g, m);
    o.position.set(...p);
    if (s) o.scale.set(...s);
    if (r) o.rotation.set(...r);
    return o;
  };
  const SPH = G(new THREE.SphereGeometry(1, 36, 28));

  const stageGroup = new THREE.Group();
  stageGroup.position.y = 1.45;
  S.add(stageGroup);

  const root = new THREE.Group();
  stageGroup.add(root);

  const jelly = new THREE.Group();
  root.add(jelly);

  // Soft outer pastel aura spheres (creates Reference 2 glowing bloom feel)
  const auraInner = mesh(SPH, M.aura, [0, 0, -0.05], [1.62, 1.46, 1.38]);
  const auraOuter = mesh(SPH, M.halo, [0, 0, -0.15], [1.98, 1.78, 1.65]);
  jelly.add(auraInner);
  jelly.add(auraOuter);

  // Shape variants (all ultra-soft rounded silhouettes)
  const shapeGroups = {};

  // 1. Aura Orb: plump luminous floating orb
  const gOrb = new THREE.Group();
  gOrb.add(mesh(SPH, M.shell, [0, 0, 0], [1.34, 1.24, 1.22]));
  jelly.add(gOrb);
  shapeGroups.orb = gOrb;

  // 2. Squishy Mochi: chubby cushion base + two tiny rounded mochi ears
  const gMochi = new THREE.Group();
  gMochi.add(mesh(SPH, M.shell, [0, -0.08, 0], [1.46, 1.15, 1.26]));
  gMochi.add(mesh(SPH, M.shell, [-0.82, 0.88, -0.08], [0.34, 0.36, 0.28], [0, 0, 0.38]));
  gMochi.add(mesh(SPH, M.shell, [0.82, 0.88, -0.08], [0.34, 0.36, 0.28], [0, 0, -0.38]));
  jelly.add(gMochi);
  shapeGroups.mochi = gMochi;

  // 3. Dream Cloud: scalloped soft cloud puffs
  const gCloud = new THREE.Group();
  gCloud.add(mesh(SPH, M.shell, [0, 0.06, 0], [1.35, 1.18, 1.2]));
  gCloud.add(mesh(SPH, M.shell, [-0.86, -0.25, 0], [0.76, 0.72, 0.78]));
  gCloud.add(mesh(SPH, M.shell, [0.86, -0.25, 0], [0.76, 0.72, 0.78]));
  gCloud.add(mesh(SPH, M.shell, [0, -0.58, 0], [1.02, 0.65, 0.88]));
  jelly.add(gCloud);
  shapeGroups.cloud = gCloud;

  // 4. Kind Heart: rounded pastel heart cushion
  const gHeart = new THREE.Group();
  gHeart.add(mesh(SPH, M.shell, [-0.48, 0.36, 0], [0.88, 0.84, 0.92]));
  gHeart.add(mesh(SPH, M.shell, [0.48, 0.36, 0], [0.88, 0.84, 0.92]));
  gHeart.add(mesh(SPH, M.shell, [0, -0.22, 0], [1.14, 0.98, 0.98]));
  jelly.add(gHeart);
  shapeGroups.heart = gHeart;

  // Dynamic crisp canvas face mapped directly onto the front curve of the companion
  const faceCanvas = document.createElement('canvas');
  faceCanvas.width = 512;
  faceCanvas.height = 512;
  const fCtx = faceCanvas.getContext('2d');
  const faceTex = new THREE.CanvasTexture(faceCanvas);
  faceTex.colorSpace = THREE.SRGBColorSpace;
  const faceMat = new THREE.MeshBasicMaterial({ map: faceTex, transparent: true, depthWrite: false });
  const facePlane = mesh(G(new THREE.PlaneGeometry(1.75, 1.75)), faceMat, [0, -0.02, 1.29]);
  jelly.add(facePlane);

  // Little squishy paws/nubs at sides (soft blobs, no joints)
  const nubGeo = SPH;
  const leftNub = mesh(nubGeo, M.second, [-1.36, -0.35, 0.25], [0.24, 0.2, 0.22]);
  const rightNub = mesh(nubGeo, M.second, [1.36, -0.35, 0.25], [0.24, 0.2, 0.22]);
  jelly.add(leftNub);
  jelly.add(rightNub);

  // Cozy Accessories
  const accGroups = {};

  // Sprout
  const gSprout = new THREE.Group();
  gSprout.position.set(0, 1.18, 0);
  gSprout.add(mesh(G(new THREE.CapsuleGeometry(0.035, 0.24, 8, 16)), M.stem, [0, 0.14, 0]));
  gSprout.add(mesh(SPH, M.leaf, [-0.18, 0.3, 0], [0.22, 0.1, 0.08], [0, 0, -0.45]));
  gSprout.add(mesh(SPH, M.leaf, [0.16, 0.26, 0], [0.18, 0.09, 0.07], [0, 0, 0.4]));
  jelly.add(gSprout);
  accGroups.sprout = gSprout;

  // Floating Golden Sparkle
  const gStar = new THREE.Group();
  gStar.position.set(1.15, 1.12, 0.45);
  gStar.add(mesh(G(new THREE.OctahedronGeometry(0.2, 0)), M.trim, [0, 0, 0], [1, 1.35, 0.55]));
  jelly.add(gStar);
  accGroups.star = gStar;

  // Cozy Glasses
  const gGlasses = new THREE.Group();
  gGlasses.position.set(0, 0.08, 1.32);
  const frameGeo = G(new THREE.TorusGeometry(0.24, 0.028, 16, 40));
  gGlasses.add(mesh(frameGeo, M.glasses, [-0.36, 0, 0]));
  gGlasses.add(mesh(frameGeo, M.glasses, [0.36, 0, 0]));
  gGlasses.add(mesh(G(new THREE.CapsuleGeometry(0.02, 0.24, 6, 12)), M.glasses, [0, 0.03, 0], null, [0, 0, Math.PI / 2]));
  jelly.add(gGlasses);
  accGroups.glasses = gGlasses;

  // Cozy Headphones
  const gPhones = new THREE.Group();
  const bandGeo = G(new THREE.TorusGeometry(1.36, 0.065, 16, 48, Math.PI));
  gPhones.add(mesh(bandGeo, M.trim, [0, 0.06, 0], [1.04, 1.02, 1]));
  const muffGeo = G(new THREE.CylinderGeometry(0.28, 0.28, 0.22, 32));
  gPhones.add(mesh(muffGeo, M.trim, [-1.42, 0.04, 0], null, [0, 0, Math.PI / 2]));
  gPhones.add(mesh(muffGeo, M.trim, [1.42, 0.04, 0], null, [0, 0, Math.PI / 2]));
  jelly.add(gPhones);
  accGroups.headphones = gPhones;

  // Ambient orbiting sparkles
  const sparkles = [];
  for (let i = 0; i < 6; i++) {
    const sp = mesh(SPH, M.spark, [Math.cos(i) * 1.9, (i % 3) * 0.5 - 0.5, Math.sin(i) * 1.3], [0.055, 0.055, 0.055]);
    root.add(sp);
    sparkles.push({ m: sp, ang: (i * Math.PI) / 3, rad: 1.7 + (i % 2) * 0.35, yOff: (i - 2.5) * 0.32, spd: 0.45 + (i % 3) * 0.18 });
  }

  // Soft pastel contact shadow
  const sc = document.createElement('canvas');
  sc.width = sc.height = 128;
  const g = sc.getContext('2d');
  const gr = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  gr.addColorStop(0, 'rgba(30, 36, 56, 0.22)');
  gr.addColorStop(1, 'rgba(30, 36, 56, 0)');
  g.fillStyle = gr;
  g.fillRect(0, 0, 128, 128);
  const shadowTex = new THREE.CanvasTexture(sc);
  const shadow = mesh(G(new THREE.PlaneGeometry(3.2, 3.2)), new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false }), [0, -1.55, 0], null, [-Math.PI / 2, 0, 0]);
  stageGroup.add(shadow);

  // State
  let currentLook = 'sky';
  let currentShape = 'mochi';
  let currentMood = 'happy';
  let currentAccessory = 'sprout';
  let blinkActive = false;
  let lastFaceKey = '';

  const target = {
    shell: new THREE.Color(),
    second: new THREE.Color(),
    trim: new THREE.Color(),
    aura: new THREE.Color(),
    halo: new THREE.Color(),
    spark: new THREE.Color()
  };

  function drawFace() {
    const c = COLOURWAYS[currentLook] || COLOURWAYS.sky;
    const faceKey = `${currentLook}|${currentMood}|${blinkActive ? '1' : '0'}`;
    if (faceKey === lastFaceKey) return;
    lastFaceKey = faceKey;

    fCtx.clearRect(0, 0, 512, 512);

    // Rosy pastel cheeks
    fCtx.save();
    fCtx.fillStyle = c.cheek;
    fCtx.globalAlpha = 0.58;
    fCtx.beginPath();
    fCtx.ellipse(134, 286, 36, 21, 0, 0, Math.PI * 2);
    fCtx.fill();
    fCtx.beginPath();
    fCtx.ellipse(378, 286, 36, 21, 0, 0, Math.PI * 2);
    fCtx.fill();
    fCtx.restore();

    fCtx.strokeStyle = c.eye;
    fCtx.fillStyle = c.eye;
    fCtx.lineCap = 'round';
    fCtx.lineJoin = 'round';

    const lx = 186, rx = 326, ey = 236;
    const drawBlink = () => {
      fCtx.lineWidth = 14;
      for (const x of [lx, rx]) {
        fCtx.beginPath();
        fCtx.moveTo(x - 24, ey);
        fCtx.quadraticCurveTo(x, ey + 14, x + 24, ey);
        fCtx.stroke();
      }
    };

    if (blinkActive || currentMood === 'peaceful') {
      drawBlink();
      fCtx.lineWidth = 12;
      fCtx.beginPath();
      fCtx.moveTo(232, 294);
      fCtx.quadraticCurveTo(256, 316, 280, 294);
      fCtx.stroke();
    } else if (currentMood === 'focused') {
      fCtx.lineWidth = 15;
      // Cozy > <
      fCtx.beginPath(); fCtx.moveTo(lx - 22, ey - 16); fCtx.lineTo(lx + 18, ey); fCtx.lineTo(lx - 22, ey + 16); fCtx.stroke();
      fCtx.beginPath(); fCtx.moveTo(rx + 22, ey - 16); fCtx.lineTo(rx - 18, ey); fCtx.lineTo(rx + 22, ey + 16); fCtx.stroke();
      fCtx.lineWidth = 12;
      fCtx.beginPath(); fCtx.moveTo(234, 298); fCtx.quadraticCurveTo(256, 312, 278, 298); fCtx.stroke();
    } else if (currentMood === 'tired') {
      fCtx.lineWidth = 13;
      for (const x of [lx, rx]) {
        fCtx.beginPath(); fCtx.arc(x, ey + 6, 18, 0, Math.PI * 2); fCtx.fill();
        fCtx.beginPath(); fCtx.moveTo(x - 28, ey - 8); fCtx.lineTo(x + 28, ey); fCtx.stroke();
      }
      fCtx.beginPath(); fCtx.ellipse(256, 304, 14, 11, 0, 0, Math.PI * 2); fCtx.fill();
    } else if (currentMood === 'stressed') {
      for (const x of [lx, rx]) {
        fCtx.fillStyle = '#ffffff';
        fCtx.lineWidth = 11;
        fCtx.beginPath(); fCtx.arc(x, ey, 26, 0, Math.PI * 2); fCtx.fill(); fCtx.stroke();
        fCtx.fillStyle = c.eye;
        fCtx.beginPath(); fCtx.arc(x, ey, 10, 0, Math.PI * 2); fCtx.fill();
      }
      fCtx.lineWidth = 11;
      fCtx.beginPath(); fCtx.moveTo(lx - 24, ey - 40); fCtx.lineTo(lx + 18, ey - 28); fCtx.stroke();
      fCtx.beginPath(); fCtx.moveTo(rx + 24, ey - 40); fCtx.lineTo(rx - 18, ey - 28); fCtx.stroke();
      fCtx.beginPath();
      fCtx.moveTo(224, 304);
      fCtx.quadraticCurveTo(240, 292, 256, 304);
      fCtx.quadraticCurveTo(272, 316, 288, 304);
      fCtx.stroke();
    } else if (currentMood === 'curious') {
      for (const x of [lx, rx]) {
        fCtx.beginPath(); fCtx.arc(x, ey, 26, 0, Math.PI * 2); fCtx.fill();
        fCtx.fillStyle = '#ffffff';
        fCtx.beginPath(); fCtx.arc(x - 8, ey - 9, 9, 0, Math.PI * 2); fCtx.fill();
        fCtx.beginPath(); fCtx.arc(x + 9, ey + 8, 4.5, 0, Math.PI * 2); fCtx.fill();
        fCtx.fillStyle = c.eye;
      }
      fCtx.lineWidth = 12;
      fCtx.beginPath(); fCtx.moveTo(234, 294); fCtx.quadraticCurveTo(256, 318, 278, 294); fCtx.stroke();
    } else {
      // Happy / Joy ^ ◡ ^
      fCtx.lineWidth = 15;
      for (const x of [lx, rx]) {
        fCtx.beginPath();
        fCtx.moveTo(x - 24, ey + 10);
        fCtx.quadraticCurveTo(x, ey - 26, x + 24, ey + 10);
        fCtx.stroke();
      }
      fCtx.lineWidth = 14;
      fCtx.beginPath();
      fCtx.moveTo(220, 286);
      fCtx.quadraticCurveTo(256, 330, 292, 286);
      fCtx.stroke();
    }

    faceTex.needsUpdate = true;
  }

  const tmpColorA = new THREE.Color();
  const tmpColorB = new THREE.Color();

  function setColourway(k, instant = false) {
    const v = COLOURWAYS[k] || COLOURWAYS.sky;
    currentLook = k in COLOURWAYS ? k : 'sky';
    target.shell.set(v.shell);
    target.second.set(v.second);
    target.trim.set(v.trim);
    target.aura.set(v.glow);
    target.halo.set(v.trim);
    target.spark.set(v.trim);
    if (instant) {
      M.shell.color.copy(target.shell);
      M.second.color.copy(target.second);
      M.trim.color.copy(target.trim);
      M.aura.color.copy(target.aura);
      M.halo.color.copy(target.halo);
      M.spark.color.copy(target.spark);
    }
    drawFace();
  }

  function blendColourways(kA, kB, t) {
    const a = COLOURWAYS[kA] || COLOURWAYS.sky;
    const b = COLOURWAYS[kB] || COLOURWAYS.sky;
    const f = Math.max(0, Math.min(1, t));
    const mix = (out, ca, cb) => {
      tmpColorA.set(ca);
      tmpColorB.set(cb);
      out.copy(tmpColorA).lerp(tmpColorB, f);
    };
    mix(target.shell, a.shell, b.shell);
    mix(target.second, a.second, b.second);
    mix(target.trim, a.trim, b.trim);
    mix(target.aura, a.glow, b.glow);
    mix(target.halo, a.trim, b.trim);
    mix(target.spark, a.trim, b.trim);
  }

  function setShape(s) {
    currentShape = s in shapeGroups ? s : 'mochi';
    Object.entries(shapeGroups).forEach(([k, grp]) => { grp.visible = k === currentShape; });
    facePlane.position.z = currentShape === 'heart' ? 1.03 : currentShape === 'cloud' ? 1.24 : 1.28;
    leftNub.visible = currentShape !== 'orb';
    rightNub.visible = currentShape !== 'orb';
  }

  function setMood(m) {
    currentMood = m || 'happy';
    drawFace();
  }

  function setAccessory(a) {
    currentAccessory = a || 'none';
    Object.entries(accGroups).forEach(([k, grp]) => { grp.visible = k === currentAccessory; });
  }

  setColourway('sky', true);
  setShape('mochi');
  setMood('happy');
  setAccessory('sprout');

  // Interaction state
  let pose = 'wave', cheerUntil = 0, scrollTurn = 0, dragTurn = 0, dragVel = 0, autoSpin = false, spinAngle = 0;
  const offset = { x: 0, y: 0, tx: 0, ty: 0 };
  const look = { x: 0, y: 0 };

  const el = R.domElement;
  let down = null;
  el.addEventListener('pointerdown', (e) => { down = { x: e.clientX, moved: 0 }; el.setPointerCapture(e.pointerId); });
  el.addEventListener('pointermove', (e) => {
    const r = el.getBoundingClientRect();
    look.x = ((e.clientX - r.left) / r.width) * 2 - 1;
    look.y = ((e.clientY - r.top) / r.height) * 2 - 1;
    if (!down) return;
    const dx = e.clientX - down.x;
    down.x = e.clientX;
    down.moved += Math.abs(dx);
    dragVel = dx * 0.013;
    dragTurn += dragVel;
  });
  const up = () => { if (down && down.moved < 4) cheer(); down = null; };
  el.addEventListener('pointerup', up);
  el.addEventListener('pointercancel', () => { down = null; });
  el.addEventListener('pointerleave', () => { look.x = look.y = 0; });

  let onCheer = null;
  function cheer() {
    cheerUntil = clock.getElapsedTime() + 1.5;
    if (onCheer) onCheer();
  }

  function size() {
    const w = host.clientWidth || 420;
    const h = host.clientHeight || 420;
    R.setSize(w, h, false);
    cam.aspect = w / h;
    cam.position.z = w / h < 0.85 ? 12.6 : 10.6;
    cam.updateProjectionMatrix();
  }
  const ro = new ResizeObserver(size);
  ro.observe(host);
  size();

  const headPos = new THREE.Vector3();
  function headScreen() {
    jelly.getWorldPosition(headPos);
    headPos.y += 1.55;
    headPos.project(cam);
    return {
      x: (headPos.x * 0.5 + 0.5) * host.clientWidth,
      y: (-headPos.y * 0.5 + 0.5) * host.clientHeight
    };
  }

  // a point on the companion's resting axis (no float or squash), for docking page UI to it
  const restPos = new THREE.Vector3();
  function restScreen(dy = 0) {
    restPos.set(offset.x, 1.45 + offset.y + dy, 0).project(cam);
    return { x: (restPos.x * 0.5 + 0.5) * host.clientWidth, y: (-restPos.y * 0.5 + 0.5) * host.clientHeight };
  }

  const clock = new THREE.Clock();
  let blinkTimer = 2.4;

  R.setAnimationLoop(() => {
    const now = clock.getElapsedTime();
    const t = reducedMotion ? 0.2 : now;

    // Gentle breathing float + squishy jelly squash-and-stretch
    const floatY = reducedMotion ? 0 : Math.sin(t * 2.1) * 0.09;
    let sy = 1 + (reducedMotion ? 0 : Math.sin(t * 2.1 - 0.5) * 0.025);
    let sxz = 1 - (reducedMotion ? 0 : Math.sin(t * 2.1 - 0.5) * 0.015);
    let hop = 0;

    if (now < cheerUntil && !reducedMotion) {
      const p = cheerUntil - now;
      hop = Math.abs(Math.sin(p * 6.5)) * 0.26;
      const sq = Math.sin(p * 13) * 0.09;
      sy = 1 + sq;
      sxz = 1 - sq * 0.6;
    }

    jelly.position.y = floatY + hop;
    jelly.scale.set(sxz, sy, sxz);
    shadow.scale.setScalar(1 - (floatY + hop) * 0.14);

    // Warm tilt toward cursor
    jelly.rotation.y += (look.x * 0.34 - jelly.rotation.y) * 0.08;
    jelly.rotation.x += (look.y * 0.2 - jelly.rotation.x) * 0.08;
    jelly.rotation.z = Math.sin(t * 1.4) * 0.04;

    // Paws wave / wiggle
    leftNub.position.y = -0.35 + Math.sin(t * 2.6) * 0.05;
    rightNub.position.y = -0.35 + (now < cheerUntil || pose === 'wave' ? Math.sin(t * 8) * 0.18 + 0.18 : Math.cos(t * 2.6) * 0.05);

    // Sprout gentle sway & star orbit
    if (gSprout.visible) gSprout.rotation.z = Math.sin(t * 2.4) * 0.12;
    if (gStar.visible) {
      gStar.rotation.y = t * 1.5;
      gStar.position.y = 1.12 + Math.sin(t * 3.1) * 0.08;
    }

    // Orbit ambient sparkles
    const boost = now < cheerUntil ? 2.6 : 1.0;
    for (const sp of sparkles) {
      sp.ang += 0.008 * sp.spd * boost;
      sp.m.position.set(
        Math.cos(sp.ang) * sp.rad,
        sp.yOff + Math.sin(t * 1.8 + sp.ang) * 0.18,
        Math.sin(sp.ang) * sp.rad * 0.7
      );
    }

    // Natural eye blinking
    if (!reducedMotion) {
      blinkTimer -= 0.016;
      const shouldBlink = blinkTimer < 0.13 && blinkTimer > 0;
      if (shouldBlink !== blinkActive) {
        blinkActive = shouldBlink;
        drawFace();
      }
      if (blinkTimer < 0) blinkTimer = 2.6 + Math.random() * 2.6;
    }

    // Rotation inertia
    if (!down) { dragTurn += dragVel; dragVel *= 0.92; }
    if (autoSpin && !reducedMotion) spinAngle += 0.011;
    const want = scrollTurn + dragTurn + spinAngle;
    root.rotation.y += (want - root.rotation.y) * 0.12;

    offset.x += (offset.tx - offset.x) * 0.08;
    offset.y += (offset.ty - offset.y) * 0.08;
    stageGroup.position.set(offset.x, 1.45 + offset.y, 0);

    // Smooth color transitions
    const spd = reducedMotion ? 1 : 0.08;
    M.shell.color.lerp(target.shell, spd);
    M.second.color.lerp(target.second, spd);
    M.trim.color.lerp(target.trim, spd);
    M.aura.color.lerp(target.aura, spd);
    M.halo.color.lerp(target.halo, spd);
    M.spark.color.lerp(target.spark, spd);

    R.render(S, cam);
  });

  return {
    canvas: el,
    get colourway() { return currentLook; },
    setColourway,
    blendColourways,
    setShape,
    setMood,
    setAccessory,
    setPose(p) { pose = p; },
    setScrollTurn(rad) { scrollTurn = rad; },
    setOffset(x, y = 0) { offset.tx = x; offset.ty = y; },
    setAutoSpin(on) { autoSpin = on; },
    // calm mode: no float, squash or spin while it is on
    setReducedMotion(on) { reducedMotion = !!on; },
    get autoSpin() { return autoSpin; },
    cheer,
    onCheer(fn) { onCheer = fn; },
    headScreen,
    restScreen,
    dispose() {
      R.setAnimationLoop(null);
      ro.disconnect();
      geos.forEach((x) => x.dispose());
      Object.values(M).forEach((m) => m.dispose());
      faceTex.dispose();
      faceMat.dispose();
      shadowTex.dispose();
      envTex.dispose();
      pm.dispose();
      R.dispose();
      el.remove();
    }
  };
}
