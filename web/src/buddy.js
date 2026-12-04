// eBuddy companion: soft, customizable SVG & preference store (zero external dependencies).
// Supports soft organic silhouettes (orb, mochi, cloud, heart), mood expressions
// (happy, peaceful, curious, focused, tired, stressed), cozy accessories, and pastel aura looks.

const reduced = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const escHtml = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const PREFS_KEY = 'ebuddy_companion_prefs';

export const BUDDY_SHAPES = [
  { id: 'orb', label: 'Aura Orb' },
  { id: 'mochi', label: 'Mochi' },
  { id: 'cloud', label: 'Cloud Puff' },
  { id: 'heart', label: 'Kind Heart' }
];

export const BUDDY_MOODS = [
  { id: 'happy', label: 'Happy', hint: 'Bright energy today — great momentum for a stretch topic or mock!', prod: 88, moodScore: 94, calm: 86 },
  { id: 'peaceful', label: 'Peaceful', hint: 'Calm and steady — ideal for reading concepts deeply without rushing.', prod: 82, moodScore: 90, calm: 96 },
  { id: 'curious', label: 'Curious', hint: 'Exploratory mood — try inspecting electives or faculty research!', prod: 85, moodScore: 88, calm: 84 },
  { id: 'focused', label: 'Focused', hint: 'Locked in — tackle one core prerequisite gap in a 45-min block.', prod: 95, moodScore: 84, calm: 82 },
  { id: 'tired', label: 'Tired', hint: 'Gentle pacing active: pick one light 15-min review, then rest well.', prod: 62, moodScore: 72, calm: 88 },
  { id: 'stressed', label: 'Overwhelmed', hint: 'Breathe easy — shrink today to 1 small win. Your CGPA buffer is safe.', prod: 56, moodScore: 68, calm: 76 }
];

export const BUDDY_VIBES = [
  { id: 'balanced', label: 'Balanced Flow', prodDelta: 6, moodDelta: 8, calmDelta: 8, note: 'Steady progress without crowding out sleep or core coursework.' },
  { id: 'deep', label: 'Deep Sprint', prodDelta: 12, moodDelta: 4, calmDelta: -4, note: 'High focus 45-min blocks paired with scheduled decompression.' },
  { id: 'gentle', label: 'Gentle Steps', prodDelta: -2, moodDelta: 12, calmDelta: 14, note: 'Micro-wins protect confidence and prevent burnout on heavy weeks.' },
  { id: 'shield', label: 'Exam Shield', prodDelta: 4, moodDelta: 9, calmDelta: 16, note: 'Extra career prep auto-throttled so your CGPA stays protected.' }
];

export const BUDDY_ACCESSORIES = [
  { id: 'none', label: 'Simple' },
  { id: 'sprout', label: 'Sprout' },
  { id: 'star', label: 'Sparkle' },
  { id: 'glasses', label: 'Glasses' },
  { id: 'headphones', label: 'Cozy Muffs' }
];

export const BUDDY_PALETTES = {
  sky: { name: 'Sky Cloud', body: '#8dc2ff', aura: '#f8cc66', cheek: '#ff9ebb', eye: '#1e2433' },
  sunrise: { name: 'Peach Bloom', body: '#ffb585', aura: '#ffe094', cheek: '#ff7b8a', eye: '#2a1d1f' },
  mint: { name: 'Mint Mist', body: '#7ce2c8', aura: '#fff0a6', cheek: '#ff9dbb', eye: '#172b28' },
  coral: { name: 'Rose Glow', body: '#ff93a6', aura: '#ffd67a', cheek: '#ff647f', eye: '#2d1820' },
  lavender: { name: 'Lavender Dream', body: '#bba9ff', aura: '#ffb3dd', cheek: '#ff96c5', eye: '#221b38' },
  midnight: { name: 'Buttercup', body: '#f7d86c', aura: '#a8e387', cheek: '#ff9999', eye: '#262115' },
  scholar: { name: 'Periwinkle', body: '#8fa9ee', aura: '#f0cc75', cheek: '#ff9dbb', eye: '#1a2138' },
  ember: { name: 'Apricot Warmth', body: '#ffa876', aura: '#ffe18c', cheek: '#ff7b89', eye: '#2c1c16' },
  civic: { name: 'Sage Leaf', body: '#88cfa9', aura: '#f7db7e', cheek: '#ff9ab5', eye: '#1a2b22' }
};

export const DEFAULT_PREFS = {
  name: 'Mochi',
  shape: 'mochi',
  mood: 'happy',
  look: 'sky',
  accessory: 'sprout',
  backdrop: 'dots',
  vibe: 'balanced',
  pinnedPath: 'Core'
};

export function computeWellbeingProfile(prefs, pathLabel = 'your goal') {
  const m = BUDDY_MOODS.find((x) => x.id === prefs?.mood) || BUDDY_MOODS[0];
  const v = BUDDY_VIBES.find((x) => x.id === prefs?.vibe) || BUDDY_VIBES[0];
  const clamp = (n) => Math.max(35, Math.min(99, Math.round(n)));
  const bonus = prefs?.accessory && prefs.accessory !== 'none' ? 3 : 0;
  const prod = clamp(m.prod + v.prodDelta);
  const mood = clamp(m.moodScore + v.moodDelta + bonus);
  const calm = clamp(m.calm + v.calmDelta);
  const name = prefs?.name || 'Mochi';
  const reflection = (m.id === 'tired' || m.id === 'stressed')
    ? `${name} shrinks ${pathLabel} to one calm 20-min step today — lifting mental ease (${calm}%) while keeping momentum warm.`
    : `${name} pairs ${v.label.toLowerCase()} with ${pathLabel}: strong output (${prod}%), joyful energy (${mood}%), and steady mental balance (${calm}%).`;
  return { prod, mood, calm, moodMeta: m, vibeMeta: v, reflection };
}

export function getBuddyPrefs() {
  try {
    const raw = JSON.parse(localStorage.getItem(PREFS_KEY) || 'null');
    if (raw && typeof raw === 'object') {
      return { ...DEFAULT_PREFS, ...raw };
    }
  } catch (e) { /* storage unavailable */ }
  return { ...DEFAULT_PREFS };
}

export function saveBuddyPrefs(patch) {
  const next = { ...getBuddyPrefs(), ...patch };
  next.name = String(next.name || 'Mochi').trim().slice(0, 18) || 'Mochi';
  try {
    localStorage.setItem(PREFS_KEY, JSON.stringify(next));
  } catch (e) { /* storage unavailable */ }
  try {
    window.dispatchEvent(new CustomEvent('ebuddy:prefs', { detail: next }));
  } catch (e) { /* ignore */ }
  return next;
}

function shapePath(shape) {
  if (shape === 'heart') {
    return 'M60 112 C26 94 14 70 16 46 C18 26 36 18 52 28 C56 31 58 34 60 36 C62 34 64 31 68 28 C84 18 102 26 104 46 C106 70 94 94 60 112 Z';
  }
  if (shape === 'cloud') {
    return 'M30 100 C16 98 14 82 22 70 C14 54 24 32 42 28 C48 16 72 16 78 28 C96 32 106 54 98 70 C106 82 104 98 90 100 C82 106 70 102 60 106 C50 102 38 106 30 100 Z';
  }
  if (shape === 'orb') {
    return 'M60 18 C92 18 106 42 106 66 C106 94 88 112 60 112 C32 112 14 94 14 66 C14 42 28 18 60 18 Z';
  }
  // default: chubby squishy mochi bean
  return 'M60 22 C88 22 106 40 106 70 C106 98 90 112 60 112 C30 112 14 98 14 70 C14 40 32 22 60 22 Z';
}

function faceMarkup(mood, animMood) {
  const effective = animMood === 'cheer' ? 'happy' : animMood === 'think' ? 'curious' : (mood || 'happy');
  if (effective === 'peaceful') {
    return `<g class="bd-eyes">
      <path d="M38 62 Q45 68 52 62" class="bd-stroke"/>
      <path d="M68 62 Q75 68 82 62" class="bd-stroke"/>
    </g>
    <path d="M54 74 Q60 79 66 74" class="bd-stroke sm"/>`;
  }
  if (effective === 'focused') {
    return `<g class="bd-eyes">
      <path d="M39 58 L50 62 L39 66" class="bd-stroke"/>
      <path d="M81 58 L70 62 L81 66" class="bd-stroke"/>
    </g>
    <path d="M55 75 Q60 78 65 75" class="bd-stroke sm"/>`;
  }
  if (effective === 'tired') {
    return `<g class="bd-eyes">
      <circle cx="44" cy="62" r="5" class="bd-eye"/>
      <circle cx="76" cy="62" r="5" class="bd-eye"/>
      <path d="M37 59 L51 61" class="bd-stroke"/>
      <path d="M83 59 L69 61" class="bd-stroke"/>
    </g>
    <ellipse cx="60" cy="76" rx="4.2" ry="3.2" class="bd-eye"/>`;
  }
  if (effective === 'stressed') {
    return `<g class="bd-eyes">
      <circle cx="44" cy="62" r="6" fill="#fff" stroke="var(--bd-eye, #1e2433)" stroke-width="2.5"/>
      <circle cx="76" cy="62" r="6" fill="#fff" stroke="var(--bd-eye, #1e2433)" stroke-width="2.5"/>
      <circle cx="44" cy="62" r="2.2" class="bd-eye"/>
      <circle cx="76" cy="62" r="2.2" class="bd-eye"/>
      <path d="M37 52 L49 55" class="bd-stroke sm"/>
      <path d="M83 52 L71 55" class="bd-stroke sm"/>
    </g>
    <path d="M52 76 Q56 73 60 76 Q64 79 68 76" class="bd-stroke sm"/>`;
  }
  if (effective === 'curious') {
    return `<g class="bd-eyes">
      <circle cx="44" cy="61" r="6" class="bd-eye"/>
      <circle cx="76" cy="61" r="6" class="bd-eye"/>
      <circle cx="42" cy="59" r="2.1" fill="#fff"/>
      <circle cx="74" cy="59" r="2.1" fill="#fff"/>
      <circle cx="46" cy="63.5" r="1" fill="#fff"/>
      <circle cx="78" cy="63.5" r="1" fill="#fff"/>
    </g>
    <path d="M55 74 Q60 80 65 74" class="bd-stroke sm"/>`;
  }
  // default: happy / joy
  return `<g class="bd-eyes">
    <path d="M38 64 Q44 55 50 64" class="bd-stroke"/>
    <path d="M70 64 Q76 55 82 64" class="bd-stroke"/>
  </g>
  <path d="M52 72 Q60 81 68 72" class="bd-stroke"/>`;
}

function accessoryMarkup(accessory) {
  if (accessory === 'sprout') {
    return `<g class="bd-acc">
      <path d="M60 22 Q60 11 54 6" class="bd-stroke sm" style="stroke:#4a9e66"/>
      <ellipse cx="49" cy="7" rx="7" ry="4" transform="rotate(-24 49 7)" fill="#6bcf84"/>
      <ellipse cx="64" cy="10" rx="6" ry="3.6" transform="rotate(20 64 10)" fill="#88df9c"/>
    </g>`;
  }
  if (accessory === 'star') {
    return `<g class="bd-acc">
      <path d="M96 24 L98.5 30 L105 30.5 L100 34.5 L101.5 41 L96 37.5 L90.5 41 L92 34.5 L87 30.5 L93.5 30 Z" fill="var(--bd-trim, #f8cc66)"/>
    </g>`;
  }
  if (accessory === 'glasses') {
    return `<g class="bd-acc">
      <circle cx="44" cy="62" r="11" fill="none" stroke="var(--bd-eye, #1e2433)" stroke-width="2.3" opacity="0.82"/>
      <circle cx="76" cy="62" r="11" fill="none" stroke="var(--bd-eye, #1e2433)" stroke-width="2.3" opacity="0.82"/>
      <line x1="55" y1="62" x2="65" y2="62" stroke="var(--bd-eye, #1e2433)" stroke-width="2.3" opacity="0.82"/>
    </g>`;
  }
  if (accessory === 'headphones') {
    return `<g class="bd-acc">
      <path d="M16 62 C14 26 34 12 60 12 C86 12 106 26 104 62" fill="none" stroke="var(--bd-trim, #f8cc66)" stroke-width="5" stroke-linecap="round"/>
      <rect x="7" y="54" width="11" height="22" rx="5.5" fill="var(--bd-trim, #f8cc66)"/>
      <rect x="102" y="54" width="11" height="22" rx="5.5" fill="var(--bd-trim, #f8cc66)"/>
    </g>`;
  }
  return '';
}

export function buddy(mood = 'idle', size = 64, label = '', opts = null) {
  const prefs = opts ? { ...getBuddyPrefs(), ...opts } : getBuddyPrefs();
  const pal = BUDDY_PALETTES[prefs.look] || BUDDY_PALETTES.sky;
  const aria = label ? `role="img" aria-label="${escHtml(label)}"` : 'aria-hidden="true"';
  const uid = `bdg_${Math.random().toString(36).slice(2, 8)}`;

  return `<span class="buddy ${escHtml(mood)}" style="--bd-size:${size}px;--bd-shell:${pal.body};--bd-trim:${pal.aura};--bd-eye:${pal.eye};" ${aria}>
  <svg viewBox="0 0 120 128" width="${size}" height="${Math.round(size * 1.07)}" focusable="false">
    <defs>
      <radialGradient id="${uid}_aura" cx="50%" cy="54%" r="50%">
        <stop offset="0%" stop-color="${pal.aura}" stop-opacity="0.55"/>
        <stop offset="65%" stop-color="${pal.body}" stop-opacity="0.22"/>
        <stop offset="100%" stop-color="${pal.body}" stop-opacity="0"/>
      </radialGradient>
      <radialGradient id="${uid}_body" cx="38%" cy="32%" r="68%">
        <stop offset="0%" stop-color="#ffffff" stop-opacity="0.65"/>
        <stop offset="45%" stop-color="${pal.body}" stop-opacity="1"/>
        <stop offset="100%" stop-color="${pal.aura}" stop-opacity="0.92"/>
      </radialGradient>
    </defs>
    <circle cx="60" cy="68" r="56" fill="url(#${uid}_aura)" class="bd-aura"/>
    <ellipse cx="60" cy="116" rx="28" ry="6" fill="rgba(18, 22, 38, 0.12)" class="bd-shadow"/>
    <g class="bd-body">
      <g class="bd-head">
        <path d="${shapePath(prefs.shape)}" fill="url(#${uid}_body)" stroke="rgba(255,255,255,0.65)" stroke-width="2" class="bd-blob"/>
        <ellipse cx="42" cy="40" rx="12" ry="5.5" transform="rotate(-18 42 40)" fill="#ffffff" opacity="0.38"/>
        <ellipse cx="32" cy="70" rx="7.5" ry="4.5" fill="${pal.cheek}" opacity="0.62"/>
        <ellipse cx="88" cy="70" rx="7.5" ry="4.5" fill="${pal.cheek}" opacity="0.62"/>
        ${faceMarkup(prefs.mood, mood)}
        ${accessoryMarkup(prefs.accessory)}
      </g>
    </g>
    <g class="bd-think-dots"><circle cx="100" cy="24" r="3.2"/><circle cx="108" cy="14" r="2.5"/><circle cx="114" cy="5" r="1.9"/></g>
  </svg></span>`;
}

// Plays a mood animation briefly on an existing buddy element, then returns to prior state.
export function play(el, mood, ms = 1600) {
  if (!el) return;
  const prev = el.dataset.mood || [...el.classList].find((c) => ['idle', 'wave', 'think', 'cheer'].includes(c)) || 'idle';
  el.dataset.mood = prev;
  el.classList.remove('idle', 'wave', 'think', 'cheer'); el.classList.add(mood);
  clearTimeout(el._bdTimer);
  el._bdTimer = setTimeout(() => { el.classList.remove(mood); el.classList.add(prev); }, ms);
}

let toastTimer = 0;
export function celebrate({ title, text = '', confetti: withConfetti = true }) {
  document.querySelectorAll('.bd-toast').forEach((x) => x.remove());
  const toast = document.createElement('div');
  toast.className = 'bd-toast';
  toast.setAttribute('role', 'status');
  toast.innerHTML = `${buddy('cheer', 56)}<div><strong>${escHtml(title)}</strong>${text ? `<p>${escHtml(text)}</p>` : ''}</div>
    <button type="button" class="bd-close" aria-label="Close">×</button>`;
  document.body.appendChild(toast);
  const close = () => { toast.classList.add('out'); setTimeout(() => toast.remove(), 300); };
  toast.querySelector('.bd-close').addEventListener('click', close);
  clearTimeout(toastTimer); toastTimer = setTimeout(close, 5200);
  if (withConfetti && !reduced()) confetti();
}

function confetti() {
  const layer = document.createElement('div');
  layer.className = 'bd-confetti'; layer.setAttribute('aria-hidden', 'true');
  const colours = ['var(--glow)', 'var(--glow2)', 'var(--bd-trim)', 'var(--bd-shell)'];
  for (let i = 0; i < 70; i++) {
    const p = document.createElement('i');
    const x = 50 + (Math.random() - 0.5) * 70, drift = (Math.random() - 0.5) * 220;
    p.style.cssText = `left:${x}vw;background:${colours[i % colours.length]};--dx:${drift}px;--rot:${Math.round(Math.random() * 720 - 360)}deg;`
      + `animation-delay:${Math.random() * 0.25}s;animation-duration:${1.6 + Math.random() * 1.1}s;width:${6 + Math.random() * 6}px;height:${8 + Math.random() * 8}px;`;
    layer.appendChild(p);
  }
  document.body.appendChild(layer);
  setTimeout(() => layer.remove(), 3200);
}

export function firstTimeOnly(studentId, key, items) {
  const k = `ebuddy_seen_${key}_${studentId}`;
  let seen = null;
  try { seen = JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { /* storage blocked */ }
  try { localStorage.setItem(k, JSON.stringify([...new Set([...(seen || []), ...items])])); } catch (e) { /* storage blocked */ }
  if (seen === null) return [];
  return items.filter((x) => !seen.includes(x));
}

export function celebrateNewlyProven(studentId, skills, nameOf = (s) => s.skill_name) {
  const proven = (skills || []).filter((s) => s.status === 'demonstrated');
  const fresh = firstTimeOnly(studentId, 'proven', proven.map((s) => s.skill_id));
  if (!fresh.length) return false;
  const names = proven.filter((s) => fresh.includes(s.skill_id)).map(nameOf);
  celebrate({
    title: fresh.length === 1 ? `You proved ${names[0]}!` : `You proved ${fresh.length} skills!`,
    text: fresh.length === 1 ? 'A test result shows you have it. Your plan has moved on.' : `${names.join(', ')}. Your plan has moved on.`
  });
  return true;
}

export function celebrateClearedCatchUps(studentId, plan, nameOf) {
  const now = {};
  for (const s of plan.semesters || []) {
    for (const it of s.remediation || []) {
      for (const sk of ((it.reason || {}).target_skills || [])) now[sk] = nameOf(sk);
    }
  }
  const k = `ebuddy_catchup_${studentId}`;
  let before = null;
  try { before = JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { /* storage blocked */ }
  try { localStorage.setItem(k, JSON.stringify(now)); } catch (e) { /* storage blocked */ }
  if (!before) return false;
  const cleared = Object.keys(before).filter((sk) => !(sk in now));
  if (!cleared.length) return false;
  celebrate({
    title: cleared.length === 1 ? 'Catch-up cleared!' : `${cleared.length} catch-ups cleared!`,
    text: cleared.length === 1 ? `${before[cleared[0]]} no longer needs extra work.` : `${cleared.map((sk) => before[sk]).join(' and ')} no longer need extra work.`
  });
  return true;
}
