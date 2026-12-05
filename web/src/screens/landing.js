// Landing (#welcome): scroll-driven 3D companion tour across the 4-step workflow and all 8 career cards.
// As the visitor scrolls smoothly past each career branch card, the page aura background and 3D soft companion
// continuously blend into that branch's colour palette while every choice updates Productivity, Mood & Mental Calm.
import { api } from '../api/client.js';
import { esc, store } from '../ui.js';
import { isCalm, setCalm, CALM_MOODS } from '../calm.js';
import {
  buddy,
  getBuddyPrefs,
  saveBuddyPrefs,
  computeWellbeingProfile,
  BUDDY_SHAPES,
  BUDDY_MOODS,
  BUDDY_ACCESSORIES,
  BUDDY_VIBES,
  BUDDY_PALETTES
} from '../buddy.js';

const PATHS = [
  { family: 'Core', key: 'core', look: 'sunrise', pose: 'idle', mood: 'focused', label: 'Core engineering',
    title: 'Build the grid. Shape the metal.', text: 'Power systems, VLSI, materials and process engineering, planned from the courses your branch actually offers.',
    points: ['Prerequisites checked for every course', 'Core electives ranked for your goal', 'GATE, PSU and core-job routes side by side'],
    wellbeing: 'Clear semester sequencing eliminates last-minute backlog panic.' },
  { family: 'AI / ML', key: 'aiml', look: 'lavender', pose: 'think', mood: 'curious', label: 'AI & ML',
    title: 'Teach machines to learn.', text: 'Maths, Python and machine learning fitted around an EE or MME timetable without losing your CGPA.',
    points: ['Maths and programming skills tracked', 'Practice that adapts to your level', 'Projects suggested at the right time'],
    wellbeing: 'Curated weekly practice keeps curiosity high without overwhelming labs.' },
  { family: 'Data Analyst', key: 'data', look: 'mint', pose: 'idle', mood: 'happy', label: 'Data analyst',
    title: 'Turn numbers into decisions.', text: 'Statistics, SQL and dashboards, built up week by week alongside your core courses.',
    points: ['Skills mapped to real course content', 'Weekly hours kept within your limit', 'Progress you can show, not just claim'],
    wellbeing: 'Small verifiable wins turn ambiguous prep into calm visible progress.' },
  { family: 'SDE', key: 'sde', look: 'midnight', pose: 'think', mood: 'focused', label: 'Software engineer',
    title: 'Ship software that scales.', text: 'Data structures, systems and interview practice for a core-branch student moving into software.',
    points: ['Programming skills checked with short quizzes', 'Minor and electives that support SDE roles', 'A plan that still clears every degree rule'],
    wellbeing: 'Balanced DSA caps stop late-night cramming from hurting morning classes.' },
  { family: 'Higher Studies', key: 'higher', look: 'scholar', pose: 'idle', mood: 'peaceful', label: 'Higher studies',
    title: 'Go deeper: M.Tech, MS, PhD.', text: 'Research-ready electives, GATE preparation, and curated faculty projects & papers fitting your branch.',
    points: ['GATE readiness from your mock scores', 'Programme eligibility explained rule by rule', 'Faculty projects, research electives & open papers'],
    wellbeing: 'Deep structured reading cadence protects long-term research stamina.' },
  { family: 'MBA', key: 'mba', look: 'coral', pose: 'wave', mood: 'happy', label: 'MBA',
    title: 'Lead teams and businesses.', text: 'CAT preparation and a profile that stands out, planned next to your engineering degree.',
    points: ['CAT study hours that respect exam weeks', 'Profile gaps pointed out early', 'Engineering strengths turned into talking points'],
    wellbeing: 'Exam-week throttling keeps midsem stress down while CAT stays consistent.' },
  { family: 'Startup', key: 'startup', look: 'ember', pose: 'cheer', mood: 'curious', label: 'Startup founder',
    title: 'Build your own thing.', text: 'Product, prototyping and business basics, with room to test an idea while you study.',
    points: ['Courses that help you build and sell', 'Milestones for an idea, a prototype, a pitch', 'Your degree stays on track the whole time'],
    wellbeing: 'Dedicated prototype hours free your mind to explore creatively guilt-free.' },
  { family: 'UPSC', key: 'upsc', look: 'civic', pose: 'idle', mood: 'peaceful', label: 'Civil services',
    title: 'Serve the country.', text: 'An early start on UPSC preparation that protects your CGPA and your engineering options.',
    points: ['UPSC hours capped when grades need care', 'Optional-subject choices explained', 'A fallback route always kept open'],
    wellbeing: 'Built-in fallback security lowers anxiety so GS prep stays steady and calm.' }
];

const STEPS_META = [
  { name: 'Check my level', desc: 'A short quiz on the skills your courses need.', tip: 'Calibrates your baseline gently in minutes — clarity lowers overwhelm right away.' },
  { name: 'My plan', desc: 'Every semester to graduation, within your credit and hour limits.', tip: 'Balances weekly hours with built-in exam buffers to protect sleep & CGPA.' },
  { name: 'Learn & practise', desc: 'Resources, curated playlists and questions picked for your weak spots.', tip: 'Focused bite-sized blocks match your energy mood so studying feels lighter.' },
  { name: 'My progress', desc: 'Skills move from "learning" to "proven" with real evidence.', tip: 'Celebrating small proven milestones builds real motivation & study confidence.' }
];

const LOOKS = Object.keys(BUDDY_PALETTES);
const pathColour = (p) => (BUDDY_PALETTES[p.look] || BUDDY_PALETTES.sky).body;
const LOOK_NAMES = Object.fromEntries(LOOKS.map((k) => [k, BUDDY_PALETTES[k].name]));

let active = null;

export function renderLanding(container, state, navigate) {
  if (active) active.dispose();
  const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let reduced = prefersReduced || isCalm();
  const hasStudent = !!state.studentId;
  const startHref = hasStudent ? '#home' : '#start';
  const startText = hasStudent ? 'Open my plan' : 'Get started';
  let prefs = getBuddyPrefs();
  let customOpen = false;
  let goalsCache = new Map();
  let checkedPoints = new Set();

  const initialWb = computeWellbeingProfile(prefs, prefs.pinnedPath || PATHS[0].label);

  container.innerHTML = `
  <div class="landing" id="landing" data-look="${esc(prefs.look)}">
    <div class="ld-stage" id="ld-stage" role="img" aria-label="Interactive soft companion">
      <div class="ld-bubble" id="ld-bubble" hidden>Hi, I'm ${esc(prefs.name)}!</div>
      <div class="ld-load" id="ld-load">Waking up ${esc(prefs.name)}…</div>
    </div>

    <header class="ld-top">
      <a class="ld-brand" href="#welcome" aria-label="Ebuddy home">
        <span class="brand-mark" aria-hidden="true">E</span>
        <span>Ebuddy</span>
        <span class="ld-buddy-tag" id="ld-top-buddy-name">${esc(prefs.name)}</span>
      </a>
      <div class="ld-actions">
        <a class="ld-pill solid ld-top-cta" href="${startHref}">${startText}</a>
        <button type="button" class="ld-pill" id="ld-calm" aria-pressed="${isCalm()}" title="Fewer moving parts: ${esc(prefs.name)} stops floating and the page stops animating">Calm: ${isCalm() ? 'on' : 'off'}</button>
        <button type="button" class="ld-pill icon" id="ld-theme" aria-label="Toggle light or dark">◐</button>
      </div>
    </header>

    <!-- what you can do to the companion sits under the companion, so cause and effect stay together -->
    <div class="ld-buddy-bar" id="ld-buddy-bar" title="Drag ${esc(prefs.name)} to turn it, tap to squish" role="toolbar" aria-label="${esc(prefs.name)} controls">
      <div class="ld-buddy-btns">
        <button type="button" class="ld-pill" id="ld-wave">Say hi</button>
        <button type="button" class="ld-pill" id="ld-colour" aria-label="Change companion colour"><span class="ld-dot" aria-hidden="true"></span>Colour</button>
        <button type="button" class="ld-pill" id="ld-open-custom" aria-expanded="false" aria-controls="ld-custom-popover">Personalise</button>
      </div>
    </div>

    <!-- Personalise Studio Drawer (opens on demand via Personalise button, keeps Hero spacious) -->
    <aside class="ld-custom-popover" id="ld-custom-popover" hidden aria-label="Personalise your companion">
      <div class="ld-pop-head">
        <strong>Personalise <span id="ld-pop-name-lbl">${esc(prefs.name)}</span></strong>
        <button type="button" class="ld-pop-close" id="ld-pop-close" aria-label="Close customiser">×</button>
      </div>
      <div class="ld-pop-body">
        <div class="ld-pop-row">
          <label for="ld-pop-name-input">Buddy name</label>
          <input id="ld-pop-name-input" type="text" maxlength="18" value="${esc(prefs.name)}" placeholder="e.g. Mochi">
        </div>
        <div class="ld-pop-row">
          <span>Form</span>
          <div class="ld-pill-grid" id="ld-shape-picks">
            ${BUDDY_SHAPES.map((s) => `<button type="button" class="ld-opt-pill ${prefs.shape === s.id ? 'on' : ''}" data-shape="${esc(s.id)}">${esc(s.label)}</button>`).join('')}
          </div>
        </div>
        <div class="ld-pop-row">
          <span>Accessory</span>
          <div class="ld-pill-grid" id="ld-acc-picks">
            ${BUDDY_ACCESSORIES.map((a) => `<button type="button" class="ld-opt-pill ${prefs.accessory === a.id ? 'on' : ''}" data-acc="${esc(a.id)}">${esc(a.label)}</button>`).join('')}
          </div>
        </div>
        <div class="ld-pop-row">
          <span>Pastel aura</span>
          <div class="ld-swatch-row" id="ld-look-picks">
            ${LOOKS.map((k) => {
              const pal = BUDDY_PALETTES[k];
              return `<button type="button" class="ld-swatch ${prefs.look === k ? 'on' : ''}" data-look-pick="${esc(k)}" title="${esc(pal.name)}" aria-label="${esc(pal.name)}" style="--sw-a:${pal.body};--sw-b:${pal.aura};"></button>`;
            }).join('')}
          </div>
        </div>

        <div class="ld-pop-section">
          <span class="ld-mc-q">In this moment, how do you feel?</span>
          <div class="ld-mood-row" id="ld-mood-row">
            ${BUDDY_MOODS.map((m) => `
              <button type="button" class="ld-mood-pill ${prefs.mood === m.id ? 'on' : ''}" data-mood="${esc(m.id)}">
                <span class="ld-mood-dot" data-m="${esc(m.id)}"></span>
                <span>${esc(m.label)}</span>
              </button>
            `).join('')}
          </div>
          <p class="ld-mood-hint" id="ld-mood-hint">${esc(initialWb.moodMeta.hint)}</p>
        </div>

        <div class="ld-pop-section">
          <span class="ld-mc-q">Choose your study rhythm</span>
          <div class="ld-pill-grid" id="ld-vibe-row">
            ${BUDDY_VIBES.map((v) => `<button type="button" class="ld-opt-pill ${prefs.vibe === v.id ? 'on' : ''}" data-vibe="${esc(v.id)}">${esc(v.label)}</button>`).join('')}
          </div>
        </div>

        <div class="ld-wb-meters" id="ld-hero-wellbeing" aria-live="polite">
          <div class="ld-meter">
            <div class="ld-meter-lbl"><span>Productivity</span><b id="ld-m-prod">${initialWb.prod}%</b></div>
            <div class="ld-meter-track"><span id="ld-b-prod" style="width:${initialWb.prod}%"></span></div>
          </div>
          <div class="ld-meter">
            <div class="ld-meter-lbl"><span>Mood Lift</span><b id="ld-m-mood">${initialWb.mood}%</b></div>
            <div class="ld-meter-track"><span id="ld-b-mood" style="width:${initialWb.mood}%"></span></div>
          </div>
          <div class="ld-meter">
            <div class="ld-meter-lbl"><span>Mental Calm</span><b id="ld-m-calm">${initialWb.calm}%</b></div>
            <div class="ld-meter-track"><span id="ld-b-calm" style="width:${initialWb.calm}%"></span></div>
          </div>
          <p class="ld-meter-note" id="ld-hero-reflection">${esc(initialWb.reflection)}</p>
        </div>
      </div>
    </aside>

    <!-- Classic Right Rail synced smoothly to scroll position -->
    <nav class="ld-rail" aria-label="Career paths">
      <div class="ld-rail-cap">Eight paths.<br>One buddy.</div>
      <ol>${PATHS.map((p, i) => `<li><button type="button" data-jump="${i + 2}" style="--sw:${esc(p.look)}">${esc(p.label)}</button></li>`).join('')}</ol>
    </nav>

    <div class="ld-progress" aria-hidden="true"><span id="ld-bar"></span></div>

    <!-- Section 0: Spacious Editorial Hero (3D Soft Companion breathes freely on the right) -->
    <section class="ld-sec ld-hero" id="ld-hero-sec" data-look="${esc(prefs.look)}" data-pose="wave" data-x="1.9">
      <div class="ld-hero-copy">
        <p class="ld-eyebrow">Personalised learning buddy</p>
        <h1 class="ld-display">Your plan.<br><span class="accent">Your pace.</span></h1>
        <p class="ld-lede">Meet <strong id="ld-hero-buddy-inline">${esc(prefs.name)}</strong> — one buddy that checks your level, plans every semester to your goal, and adapts when life does.</p>
        <div class="ld-cta">
          <a class="ld-btn solid" href="${startHref}">${startText} →</a>
          <a class="ld-btn ghost" href="#onboard">Explore a sample student</a>
        </div>
        <p class="ld-scroll" aria-hidden="true">Scroll to meet <span id="ld-scroll-name">${esc(prefs.name)}</span> ↓</p>
      </div>
      <div class="ld-ticker" aria-hidden="true"><div>${'<span>Check my level</span><span>Plan every semester</span><span>Learn &amp; practise</span><span>Prove your skills</span><span>Mood-aware pacing</span>'.repeat(5)}</div></div>
    </section>

    <!-- Section 1: Four steps, on repeat -->
    <section class="ld-sec" id="ld-how-sec" data-look="${esc(prefs.look)}" data-pose="idle" data-x="1.7">
      <div class="ld-card">
        <div class="ld-card-top">
          <div>
            <p class="ld-eyebrow">How it works</p>
            <h2 class="ld-h2">Four steps, on repeat.</h2>
          </div>
          <div class="ld-card-buddy" data-card-buddy="wave"></div>
        </div>
        <ol class="ld-steps" id="ld-how-steps">
          ${STEPS_META.map((st, idx) => `
            <li class="${idx === 0 ? 'active' : ''}" data-step-idx="${idx}" style="--i:${idx}">
              <b>${esc(st.name)}</b>
              <span>${esc(st.desc)}</span>
              <small class="ld-step-tip">${esc(st.tip)}</small>
            </li>
          `).join('')}
        </ol>
      </div>
    </section>

    <!-- Section 2: the career deck. One pinned section; scrolling deals the next path card forward,
         the cards behind stay visible as coloured layers, and the index jumps straight to any path. -->
    <section class="ld-sec ld-deck-sec" id="ld-deck" data-look="${PATHS[0].look}" data-pose="${PATHS[0].pose}" data-x="1.7" style="--n:${PATHS.length}" aria-label="Career paths">
      <div class="ld-deck-pin">
        <div class="ld-deck-side">
          <div class="ld-deck-head">
            <p class="ld-eyebrow">Career paths</p>
            <h2 class="ld-h2">Eight paths.<br>One buddy.</h2>
          </div>
          <ol class="ld-deck-index">
            ${PATHS.map((p, i) => `<li><button type="button" class="ld-di${i === 0 ? ' on' : ''}" data-deck-go="${i}" style="--pc:${pathColour(p)}"${i === 0 ? ' aria-current="true"' : ''}>
              <span class="ld-di-n">${String(i + 1).padStart(2, '0')}</span><span class="ld-di-t">${esc(p.label)}</span></button></li>`).join('')}
          </ol>
          <div class="ld-deck-meter" aria-hidden="true"><span><b id="ld-deck-count">01</b> / ${String(PATHS.length).padStart(2, '0')}</span><i><b id="ld-deck-fill"></b></i><small>Scroll to deal the next path</small></div>
        </div>
        <div class="ld-deck-stack">
          ${PATHS.map((p, i) => `
          <article class="ld-card ld-branch-card ld-deck-card${i === 0 ? ' front' : ''}" id="ld-path-${p.key}" data-path="${i}" style="--pc:${pathColour(p)};--o:${i}"${i === 0 ? '' : ' aria-hidden="true"'}>
            <div class="ld-deck-tab" aria-hidden="true"><span>${String(i + 1).padStart(2, '0')}</span>${esc(p.label)}</div>
            <div class="ld-deck-body">
              <div class="ld-card-top">
                <div>
                  <p class="ld-eyebrow"><span class="ld-num">${String(i + 1).padStart(2, '0')}</span> ${esc(p.label)}</p>
                  <h2 class="ld-h2">${esc(p.title)}</h2>
                </div>
                <div class="ld-card-buddy" data-card-buddy="${esc(p.pose)}" data-card-look="${esc(p.look)}" data-card-mood="${esc(p.mood)}"></div>
              </div>
              <p>${esc(p.text)}</p>
              <ul class="ld-points">
                ${p.points.map((x, pi) => `<li data-point-id="${p.key}:${pi}" style="--i:${pi}" title="Tap to prioritize">${esc(x)}</li>`).join('')}
              </ul>
              <div class="ld-card-reflect" data-reflect-for="${esc(p.family)}" data-reflect-label="${esc(p.label)}" data-reflect-tip="${esc(p.wellbeing)}"></div>
              <div class="ld-goals" data-goals="${esc(p.family)}"></div>
              <div class="ld-card-foot">
                <button type="button" class="ld-btn solid small" data-path-start="${esc(p.family)}">Start on this path →</button>
                <button type="button" class="ld-pin-btn ${prefs.pinnedPath === p.family ? 'on' : ''}" data-pin-family="${esc(p.family)}">${prefs.pinnedPath === p.family ? `★ ${esc(prefs.name)}'s Pick` : `☆ Pin to ${esc(prefs.name)}`}</button>
              </div>
            </div>
          </article>`).join('')}
        </div>
      </div>
    </section>

    <!-- Section 10: Closing Section -->
    <section class="ld-sec ld-end" id="ld-end-sec" data-look="${esc(prefs.look)}" data-pose="cheer" data-x="1.9">
      <div class="ld-end-copy">
        <h2 class="ld-display small">Ready when you are.</h2>
        <p class="ld-lede">Five short questions and <strong id="ld-end-buddy-name">${esc(prefs.name)}</strong> builds your <strong id="ld-end-path-name">${esc(prefs.pinnedPath || PATHS[0].label)}</strong> plan while keeping mood &amp; CGPA protected.</p>
        <div class="ld-cta">
          <a class="ld-btn solid" href="${startHref}">${startText} →</a>
          <a class="ld-btn ghost" href="#onboard">Explore a sample student</a>
        </div>
        <p class="ld-foot">All students in this demo are made-up sample profiles. <a href="#reviewers">For reviewers</a></p>
      </div>
    </section>
  </div>`;

  const root = container.querySelector('#landing');
  const stage = root.querySelector('#ld-stage');
  const sections = [...root.querySelectorAll('.ld-sec')];
  const railBtns = [...root.querySelectorAll('[data-jump]')];
  const bubble = root.querySelector('#ld-bubble');
  const bar = root.querySelector('#ld-bar');
  const colourBtn = root.querySelector('#ld-colour');
  const popover = root.querySelector('#ld-custom-popover');
  const openCustomBtn = root.querySelector('#ld-open-custom');

  let mascot = null, disposed = false, current = -1, bubbleTimer = 0, raf = 0, pulseTimer = 0, deckAt = -1;

  // what the companion and page react to, in scroll order: hero, how it works, each card of the deck, the end
  const deckSec = root.querySelector('#ld-deck');
  const deckCards = [...root.querySelectorAll('.ld-deck-card')];
  const deckBtns = [...root.querySelectorAll('[data-deck-go]')];
  const views = [
    { el: root.querySelector('#ld-hero-sec'), look: () => prefs.look, pose: 'wave', x: 1.9 },
    { el: root.querySelector('#ld-how-sec'), look: () => prefs.look, pose: 'idle', x: 1.7 },
    // the companion steps further right while the deck is open, so the cards never sit on it
    ...PATHS.map((p, k) => ({ el: deckSec, card: k, path: k, look: () => p.look, pose: p.pose, x: 3.1 })),
    { el: root.querySelector('#ld-end-sec'), look: () => prefs.look, pose: 'cheer', x: 1.9 },
  ];
  const docTop = (el) => el.getBoundingClientRect().top + window.scrollY;
  const deckStep = () => Math.max(1, deckSec.offsetHeight - window.innerHeight) / PATHS.length;
  // the scroll line (middle of the screen) at which each view takes over
  function viewTops() {
    const half = window.innerHeight / 2, dt = docTop(deckSec), step = deckStep();
    return views.map((v) => {
      if (v.card == null) return docTop(v.el);
      if (narrow()) return docTop(deckCards[v.card]);
      return v.card === 0 ? dt : dt + v.card * step + half;
    });
  }
  function viewMids() {
    const half = window.innerHeight / 2, dt = docTop(deckSec), step = deckStep();
    return views.map((v) => {
      if (v.card == null) return docTop(v.el) + v.el.offsetHeight / 2;
      if (narrow()) { const c = deckCards[v.card]; return docTop(c) + c.offsetHeight / 2; }
      return dt + (v.card + 0.5) * step + half;
    });
  }
  function goView(i) {
    const v = views[i];
    if (!v) return;
    const behavior = reduced ? 'auto' : 'smooth';
    if (v.card == null) v.el.scrollIntoView({ behavior, block: 'start' });
    else if (narrow()) deckCards[v.card].scrollIntoView({ behavior, block: 'center' });
    else window.scrollTo({ top: docTop(deckSec) + v.card * deckStep() + 2, behavior });
  }
  function setDeck(k) {
    if (k === deckAt) return;
    deckAt = k;
    deckCards.forEach((c, i) => {
      c.style.setProperty('--o', String(i - k));
      c.classList.toggle('front', i === k);
      c.classList.toggle('gone', i < k);
      c.classList.toggle('far', i - k > 3);
      if (i === k) c.removeAttribute('aria-hidden'); else c.setAttribute('aria-hidden', 'true');
    });
    deckBtns.forEach((b, i) => {
      b.classList.toggle('on', i === k);
      if (i === k) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current');
    });
    const count = root.querySelector('#ld-deck-count');
    if (count) count.textContent = String(k + 1).padStart(2, '0');
    const fill = root.querySelector('#ld-deck-fill');
    if (fill) fill.style.transform = `scaleX(${(k + 1) / PATHS.length})`;
    deckSec.dataset.look = PATHS[k].look;
  }

  function applyLook(look, instant = false) {
    root.style.removeProperty('--glow');
    root.style.removeProperty('--glow2');
    if (mascot) mascot.setColourway(look, instant);
    root.dataset.look = look;
    colourBtn.setAttribute('aria-label', `Change companion aura (now ${LOOK_NAMES[look] || look})`);
  }

  function pulse() {
    if (reduced) return;
    root.classList.add('pulse');
    clearTimeout(pulseTimer);
    pulseTimer = setTimeout(() => root.classList.remove('pulse'), 180);
  }

  function renderCardBuddies() {
    root.querySelectorAll('[data-card-buddy]').forEach((slot) => {
      const anim = slot.dataset.cardBuddy || 'idle';
      const lookOverride = slot.dataset.cardLook || prefs.look;
      const moodOverride = slot.dataset.cardMood || prefs.mood;
      slot.innerHTML = buddy(anim, 50, `${prefs.name} preview`, { ...prefs, look: lookOverride, mood: moodOverride });
    });
  }

  function renderWellbeingBoxes() {
    const activeView = views[current];
    const activeFamily = (activeView && activeView.path != null)
      ? PATHS[activeView.path].label
      : (prefs.pinnedPath || PATHS[0].label);

    const heroWb = computeWellbeingProfile(prefs, activeFamily);
    const setT = (sel, t) => { const el = root.querySelector(sel); if (el) el.textContent = t; };
    const setW = (sel, w) => { const el = root.querySelector(sel); if (el) el.style.width = `${w}%`; };
    setT('#ld-m-prod', `${heroWb.prod}%`);
    setT('#ld-m-mood', `${heroWb.mood}%`);
    setT('#ld-m-calm', `${heroWb.calm}%`);
    setW('#ld-b-prod', heroWb.prod);
    setW('#ld-b-mood', heroWb.mood);
    setW('#ld-b-calm', heroWb.calm);
    setT('#ld-hero-reflection', heroWb.reflection);
    setT('#ld-mood-hint', heroWb.moodMeta.hint);

    root.querySelectorAll('[data-reflect-for]').forEach((box) => {
      const label = box.dataset.reflectLabel || box.dataset.reflectFor;
      const tip = box.dataset.reflectTip || '';
      const wb = computeWellbeingProfile(prefs, label);
      box.innerHTML = `
        <div class="ld-cr-pills">
          <span class="ld-cr-pill">Focus <b>${wb.prod}%</b></span>
          <span class="ld-cr-pill">Mood <b>${wb.mood}%</b></span>
          <span class="ld-cr-pill">Calm <b>${wb.calm}%</b></span>
        </div>
        <p class="ld-cr-note">${esc(prefs.name)}: ${esc(tip)}</p>
      `;
    });
  }

  function renderGoalChips() {
    root.querySelectorAll('[data-goals]').forEach((el) => {
      const fam = el.dataset.goals;
      const list = [...goalsCache.values()].filter((g) => g.family === fam);
      if (!list.length) { el.innerHTML = ''; return; }
      const visible = list.slice(0, 3);
      const extra = list.slice(3);
      el.innerHTML = `
        <span class="ld-goals-cap">${list.length === 1 ? 'Goal' : 'Goals'} you can pick</span>
        ${visible.map((g) => `<span class="ld-chip" title="${esc(g.description || '')}">${esc(g.name)}${g.branches.length === 1 ? ` <small>${g.branches[0]}</small>` : ''}</span>`).join('')}
        ${extra.length ? `<button type="button" class="ld-chip ld-chip-more" title="${esc(extra.map((x) => x.name).join(', '))}">+${extra.length} more</button>` : ''}
      `;
      const moreBtn = el.querySelector('.ld-chip-more');
      if (moreBtn) {
        moreBtn.addEventListener('click', (e) => {
          e.stopPropagation();
          el.innerHTML = `<span class="ld-goals-cap">Goals you can pick</span>` +
            list.map((g) => `<span class="ld-chip" title="${esc(g.description || '')}">${esc(g.name)}${g.branches.length === 1 ? ` <small>${g.branches[0]}</small>` : ''}</span>`).join('');
        });
      }
    });
  }

  function syncBuddyUI() {
    const setText = (sel, val) => { const el = root.querySelector(sel); if (el) el.textContent = val; };
    setText('#ld-top-buddy-name', prefs.name);
    setText('#ld-hero-buddy-inline', prefs.name);
    root.querySelector('#ld-buddy-bar').setAttribute('aria-label', `${prefs.name} controls`);
    setText('#ld-scroll-name', prefs.name);
    setText('#ld-pop-name-lbl', prefs.name);
    setText('#ld-end-buddy-name', prefs.name);
    setText('#ld-end-path-name', prefs.pinnedPath || PATHS[0].label);

    const namePop = root.querySelector('#ld-pop-name-input');
    if (namePop && namePop.value !== prefs.name && document.activeElement !== namePop) namePop.value = prefs.name;

    root.querySelectorAll('[data-pin-family]').forEach((btn) => {
      const fam = btn.dataset.pinFamily;
      const on = prefs.pinnedPath === fam;
      btn.classList.toggle('on', on);
      btn.textContent = on ? `★ ${prefs.name}'s Pick` : `☆ Pin to ${prefs.name}`;
    });

    if (sections[0]) sections[0].dataset.look = prefs.look;
    if (sections[1]) sections[1].dataset.look = prefs.look;
    if (sections[sections.length - 1]) sections[sections.length - 1].dataset.look = prefs.look;

    if (mascot) {
      mascot.setShape(prefs.shape);
      mascot.setMood(prefs.mood);
      mascot.setAccessory(prefs.accessory);
    }
    renderWellbeingBoxes();
    renderCardBuddies();
  }

  function togglePopover(force) {
    customOpen = typeof force === 'boolean' ? force : !customOpen;
    popover.hidden = !customOpen;
    openCustomBtn.setAttribute('aria-expanded', String(customOpen));
    // while personalising, the page text blurs but the companion stays sharp beside the panel,
    // so every change (form, accessory, aura, mood) is seen on it live
    root.classList.toggle('customising', customOpen);
    layout();
  }

  function nextColour() {
    const now = root.dataset.look || 'sky';
    const nextLook = LOOKS[(LOOKS.indexOf(now) + 1) % LOOKS.length];
    prefs = saveBuddyPrefs({ look: nextLook });
    root.querySelectorAll('#ld-look-picks [data-look-pick]').forEach((b) => b.classList.toggle('on', b.dataset.lookPick === nextLook));
    applyLook(nextLook);
    pulse();
  }

  // Interactive checklist toggle & 4-step accordion
  root.querySelectorAll('[data-point-id]').forEach((li) => {
    li.addEventListener('click', () => {
      const pid = li.dataset.pointId;
      if (checkedPoints.has(pid)) checkedPoints.delete(pid); else checkedPoints.add(pid);
      li.classList.toggle('checked', checkedPoints.has(pid));
    });
  });

  root.querySelectorAll('#ld-how-steps li').forEach((li) => {
    li.addEventListener('click', () => {
      root.querySelectorAll('#ld-how-steps li').forEach((item) => item.classList.remove('active'));
      li.classList.add('active');
    });
  });

  const narrow = () => window.innerWidth < 860;
  function activeIndex() {
    const mid = window.scrollY + window.innerHeight * 0.5;
    let idx = 0;
    viewTops().forEach((t, i) => { if (t <= mid) idx = i; });
    return idx;
  }

  function sectionFloat() {
    const c = window.scrollY + window.innerHeight / 2;
    const mids = viewMids();
    if (c <= mids[0]) return 0;
    for (let i = 0; i < mids.length - 1; i++) {
      if (c < mids[i + 1]) return i + (c - mids[i]) / (mids[i + 1] - mids[i]);
    }
    return mids.length - 1;
  }

  function turnFor(x) {
    const i = Math.floor(x), f = x - i;
    const k = f < 0.2 ? 0 : f > 0.8 ? 1 : ((t) => t * t * (3 - 2 * t))((f - 0.2) / 0.6);
    const facing = narrow() ? 0 : -0.32;
    return (i + k) * Math.PI * 2 + facing;
  }

  function onScroll() {
    if (raf) return;
    raf = requestAnimationFrame(() => {
      raf = 0;
      const max = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      const prog = Math.min(1, window.scrollY / max);
      bar.style.transform = `scaleX(${prog})`;
      root.classList.toggle('scrolled', window.scrollY > 60);
      const fIdx = sectionFloat();
      if (mascot) mascot.setScrollTurn(turnFor(fIdx));
      const idx = activeIndex();
      if (idx !== current) setSection(idx);
    });
  }

  function setSection(idx) {
    current = idx;
    const v = views[idx];
    applyLook(v.look() || prefs.look);
    if (v.card != null) setDeck(v.card);
    if (mascot) {
      mascot.setPose(reduced ? 'idle' : v.pose);
      layout();
    }
    railBtns.forEach((b) => {
      const on = Number(b.dataset.jump) === idx;
      b.classList.toggle('on', on);
      if (on) b.setAttribute('aria-current', 'step'); else b.removeAttribute('aria-current');
    });
    sections.forEach((x) => x.classList.toggle('in', x === v.el));
    // the hero has its own primary button, so the top bar only repeats it once the hero is gone;
    // in the deck the companion wears each path's colours, so its own controls step aside
    root.classList.toggle('at-hero', idx === 0);
    root.classList.toggle('in-deck', v.card != null);
    renderWellbeingBoxes();
    const on = railBtns.find((b) => b.classList.contains('on'));
    if (on && narrow()) {
      const ol = on.closest('ol');
      ol.scrollTo({ left: on.parentElement.offsetLeft - (ol.clientWidth - on.offsetWidth) / 2, behavior: reduced ? 'auto' : 'smooth' });
    }
  }

  function layout() {
    if (!mascot || current < 0) return;
    if (narrow()) mascot.setOffset(0, 1.6);
    else mascot.setOffset(customOpen ? 1.9 : views[current].x, 0);
  }

  // Rail & CTA navigation
  railBtns.forEach((b) => b.addEventListener('click', () => goView(Number(b.dataset.jump))));
  deckBtns.forEach((b) => b.addEventListener('click', () => goView(2 + Number(b.dataset.deckGo))));
  // a card behind the front one: tapping its tab brings it forward
  deckCards.forEach((c) => c.addEventListener('click', () => { if (!c.classList.contains('front')) goView(2 + Number(c.dataset.path)); }));
  deckSec.addEventListener('keydown', (e) => {
    if (deckAt < 0 || !['ArrowDown', 'ArrowRight', 'ArrowUp', 'ArrowLeft'].includes(e.key)) return;
    if (/^(INPUT|TEXTAREA)$/.test(document.activeElement?.tagName)) return;
    const next = deckAt + (e.key === 'ArrowDown' || e.key === 'ArrowRight' ? 1 : -1);
    if (next >= 0 && next < PATHS.length) { e.preventDefault(); goView(2 + next); deckBtns[next].focus({ preventScroll: true }); }
  });
  root.querySelectorAll('[data-path-start]').forEach((b) => b.addEventListener('click', () => {
    try { sessionStorage.setItem('ebuddy_signup_family', b.dataset.pathStart); } catch (e) { /* storage blocked */ }
    navigate(hasStudent ? '#pathways' : '#start');
  }));
  root.querySelectorAll('[data-pin-family]').forEach((b) => b.addEventListener('click', () => {
    const fam = b.dataset.pinFamily;
    const pObj = PATHS.find((x) => x.family === fam) || PATHS[0];
    prefs = saveBuddyPrefs({ pinnedPath: fam, look: pObj.look });
    syncBuddyUI();
    if (mascot) mascot.cheer();
    showBubble(`${prefs.name} pinned ${pObj.label}!`);
  }));

  // Name, Mood, Vibe, Shape, Accessory, Palette controls
  const onNameInput = (e) => {
    prefs = saveBuddyPrefs({ name: e.target.value });
    syncBuddyUI();
  };
  root.querySelector('#ld-pop-name-input').addEventListener('input', onNameInput);

  root.querySelectorAll('#ld-mood-row [data-mood]').forEach((btn) => {
    btn.addEventListener('click', () => {
      root.querySelectorAll('#ld-mood-row [data-mood]').forEach((b) => b.classList.remove('on'));
      btn.classList.add('on');
      const m = btn.dataset.mood;
      prefs = saveBuddyPrefs({ mood: m });
      syncBuddyUI();
      if (mascot) mascot.cheer();
      pulse();
      // feeling tired or overwhelmed turns calm mode on (the student can switch it off again)
      if (CALM_MOODS.includes(m) && !isCalm()) {
        setCalm(true);
        applyCalm(true);
        showBubble(`${prefs.name}: Calm mode on, so things move less while you rest.`);
        return;
      }
      showBubble(m === 'tired' || m === 'stressed' ? `${prefs.name}: Deep breath — pace stays gentle!` : `${prefs.name} feels ${m} with you!`);
    });
  });

  root.querySelectorAll('#ld-vibe-row [data-vibe]').forEach((btn) => {
    btn.addEventListener('click', () => {
      root.querySelectorAll('#ld-vibe-row [data-vibe]').forEach((b) => b.classList.remove('on'));
      btn.classList.add('on');
      prefs = saveBuddyPrefs({ vibe: btn.dataset.vibe });
      syncBuddyUI();
      pulse();
      const vObj = BUDDY_VIBES.find((v) => v.id === prefs.vibe);
      showBubble(`${prefs.name}: ${vObj ? vObj.label : 'Updated'} active!`);
    });
  });

  root.querySelectorAll('#ld-shape-picks [data-shape]').forEach((btn) => {
    btn.addEventListener('click', () => {
      root.querySelectorAll('#ld-shape-picks [data-shape]').forEach((b) => b.classList.remove('on'));
      btn.classList.add('on');
      prefs = saveBuddyPrefs({ shape: btn.dataset.shape });
      syncBuddyUI();
      if (mascot) mascot.cheer();
    });
  });

  root.querySelectorAll('#ld-acc-picks [data-acc]').forEach((btn) => {
    btn.addEventListener('click', () => {
      root.querySelectorAll('#ld-acc-picks [data-acc]').forEach((b) => b.classList.remove('on'));
      btn.classList.add('on');
      prefs = saveBuddyPrefs({ accessory: btn.dataset.acc });
      syncBuddyUI();
      if (mascot) mascot.cheer();
    });
  });

  root.querySelectorAll('#ld-look-picks [data-look-pick]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const k = btn.dataset.lookPick;
      root.querySelectorAll('#ld-look-picks [data-look-pick]').forEach((b) => b.classList.toggle('on', b.dataset.lookPick === k));
      prefs = saveBuddyPrefs({ look: k });
      applyLook(k);
      syncBuddyUI();
      pulse();
    });
  });

  openCustomBtn.addEventListener('click', (e) => { e.stopPropagation(); togglePopover(); });
  root.querySelector('#ld-pop-close').addEventListener('click', () => togglePopover(false));
  const onDocClick = (e) => {
    if (customOpen && !popover.contains(e.target) && !openCustomBtn.contains(e.target)) togglePopover(false);
  };
  const onEsc = (e) => { if (e.key === 'Escape' && customOpen) togglePopover(false); };
  document.addEventListener('click', onDocClick);
  window.addEventListener('keydown', onEsc);

  // Real goals per family
  Promise.all([api.listGoals('BTECH_EE'), api.listGoals('BTECH_MM')]).then(([ee, mm]) => {
    if (disposed) return;
    const seen = new Map();
    for (const [r, br] of [[ee, 'EE'], [mm, 'MME']]) {
      for (const g of r.goals) {
        if (g.legacy) continue;
        const e = seen.get(g.goal_id) || { ...g, branches: [] };
        e.branches.push(br);
        seen.set(g.goal_id, e);
      }
    }
    goalsCache = seen;
    renderGoalChips();
  }).catch(() => {});

  // Top controls
  // Calm mode: for a tired or overwhelmed student. Stops the companion floating and the page animating.
  const calmBtn = root.querySelector('#ld-calm');
  function applyCalm(on) {
    reduced = prefersReduced || on;
    calmBtn.setAttribute('aria-pressed', String(on));
    calmBtn.textContent = on ? 'Calm: on' : 'Calm: off';
    if (mascot) { mascot.setReducedMotion(reduced); mascot.setPose(reduced ? 'idle' : (views[current] || views[0]).pose); }
  }
  calmBtn.addEventListener('click', () => {
    const on = !isCalm();
    setCalm(on);
    applyCalm(on);
    showBubble(on ? `${prefs.name}: Calm mode on, fewer moving parts.` : `${prefs.name}: Calm mode off.`);
  });
  root.querySelector('#ld-wave').addEventListener('click', () => {
    if (mascot) mascot.cheer();
    showBubble(`Hi! I'm ${prefs.name}!`);
  });
  colourBtn.addEventListener('click', nextColour);
  stage.addEventListener('dblclick', nextColour);
  root.querySelector('#ld-theme').addEventListener('click', () => {
    const el = document.documentElement;
    const cur = el.dataset.theme || (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
    const next = cur === 'dark' ? 'light' : 'dark';
    el.dataset.theme = next;
    store.set('ebuddy_theme', next);
  });

  // keep the companion's toolbar just under its resting body (not its float), every frame it moves
  const buddyBar = root.querySelector('#ld-buddy-bar');
  const ticker = root.querySelector('.ld-ticker');
  let dockRaf = 0, dockFloor = Infinity;
  // the lowest the toolbar may sit: above the ticker while it is on screen, else above the window edge
  function measureDock() {
    const top = ticker.getBoundingClientRect().top;
    dockFloor = (top > 0 && top < window.innerHeight ? top : window.innerHeight) - buddyBar.offsetHeight - 16;
  }
  window.addEventListener('scroll', measureDock, { passive: true });
  window.addEventListener('resize', measureDock);
  function dock() {
    dockRaf = 0;
    if (disposed || !mascot) return;
    const p = mascot.restScreen(narrow() ? -1.15 : -2.05);
    buddyBar.style.transform = `translate(${Math.round(p.x)}px, ${Math.round(Math.min(p.y, dockFloor))}px) translateX(-50%)`;
    buddyBar.classList.add('docked');
    dockRaf = requestAnimationFrame(dock);
  }

  let line = 0;
  function showBubble(customText = null) {
    const LINES = [
      `Hi, I'm ${prefs.name}!`,
      'Scroll down — watch my aura morph!',
      'Every choice protects your peace',
      'Pick a mood & rhythm below!',
      'Tap "Personalise" to style me'
    ];
    bubble.textContent = customText || LINES[line++ % LINES.length];
    bubble.hidden = false;
    clearTimeout(bubbleTimer);
    bubbleTimer = setTimeout(() => { bubble.hidden = true; }, 2100);
    const track = () => {
      if (bubble.hidden || disposed || !mascot) return;
      const p = mascot.headScreen();
      bubble.style.transform = `translate(${Math.round(p.x)}px, ${Math.round(p.y)}px) translate(-50%, -100%)`;
      requestAnimationFrame(track);
    };
    track();
  }

  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', layout);
  const onHash = () => { if (window.location.hash !== '#welcome') dispose(); };
  window.addEventListener('hashchange', onHash);

  function dispose() {
    if (disposed) return;
    disposed = true;
    window.removeEventListener('scroll', onScroll);
    window.removeEventListener('resize', layout);
    window.removeEventListener('hashchange', onHash);
    document.removeEventListener('click', onDocClick);
    window.removeEventListener('keydown', onEsc);
    clearTimeout(bubbleTimer);
    clearTimeout(pulseTimer);
    cancelAnimationFrame(raf);
    cancelAnimationFrame(dockRaf);
    window.removeEventListener('scroll', measureDock);
    window.removeEventListener('resize', measureDock);
    if (mascot) mascot.dispose();
    if (active && active.dispose === dispose) active = null;
  }
  active = { dispose };

  renderWellbeingBoxes();
  renderCardBuddies();
  setDeck(0);
  setSection(0);
  onScroll();

  import('../landing/mascot.js').then(async ({ createMascot, COLOURWAYS }) => {
    if (disposed) return;
    railBtns.forEach((b) => {
      const v = COLOURWAYS[b.style.getPropertyValue('--sw').trim()];
      if (v) { b.style.setProperty('--sw', v.shell); b.style.setProperty('--sw2', v.trim); }
    });
    try {
      mascot = await createMascot(stage, { reducedMotion: reduced });
    } catch (e) {
      stage.classList.add('no-3d');
      root.querySelector('#ld-load').innerHTML = buddy('happy', 130, prefs.name);
      return;
    }
    if (disposed) { mascot.dispose(); mascot = null; return; }
    root.querySelector('#ld-load').remove();
    mascot.onCheer(() => { showBubble(); pulse(); });
    mascot.setColourway(root.dataset.look || prefs.look, true);
    mascot.setShape(prefs.shape);
    mascot.setMood(prefs.mood);
    mascot.setAccessory(prefs.accessory);
    current = -1;
    onScroll();
    measureDock();
    dock();
    if (!reduced) setTimeout(() => { if (!disposed && window.scrollY < 40) showBubble(); }, 750);
  }).catch(() => { stage.classList.add('no-3d'); });
}
