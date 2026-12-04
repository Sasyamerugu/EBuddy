// Landing (#welcome): scroll-driven 3D companion tour across the 4-step workflow and all 8 career cards.
// As the visitor scrolls smoothly past each career branch card, the page aura background and 3D soft companion
// continuously blend into that branch's colour palette while every choice updates Productivity, Mood & Mental Calm.
import { api } from '../api/client.js';
import { esc, store } from '../ui.js';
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
const LOOK_NAMES = Object.fromEntries(LOOKS.map((k) => [k, BUDDY_PALETTES[k].name]));

let active = null;

export function renderLanding(container, state, navigate) {
  if (active) active.dispose();
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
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
      <div class="ld-pills" aria-label="Companion controls">
        <button type="button" class="ld-pill" id="ld-wave">Say hi</button>
        <button type="button" class="ld-pill" id="ld-spin" aria-pressed="false">Spin: off</button>
        <button type="button" class="ld-pill" id="ld-colour" aria-label="Change companion aura"><span class="ld-dot" aria-hidden="true"></span>Colour</button>
        <button type="button" class="ld-pill" id="ld-open-custom" aria-expanded="false" aria-controls="ld-custom-popover">✦ Personalise</button>
      </div>
      <div class="ld-actions">
        <a class="ld-pill ghost" href="#onboard">Explore a sample</a>
        <a class="ld-pill solid" href="${startHref}">${startText}</a>
        <button type="button" class="ld-pill icon" id="ld-theme" aria-label="Toggle light or dark">◐</button>
      </div>
    </header>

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

    <div class="ld-hint" aria-hidden="true">Drag companion to spin · tap to squish · double-tap bg for aura</div>
    <div class="ld-progress" aria-hidden="true"><span id="ld-bar"></span></div>

    <!-- Section 0: Spacious Editorial Hero (3D Soft Companion breathes freely on the right) -->
    <section class="ld-sec ld-hero" id="ld-hero-sec" data-look="${esc(prefs.look)}" data-pose="wave" data-x="1.9">
      <div class="ld-hero-copy">
        <p class="ld-eyebrow">Personalised learning buddy</p>
        <h1 class="ld-display">Your plan.<br><span class="accent">Your pace.</span></h1>
        <p class="ld-lede">Meet <strong id="ld-hero-buddy-inline">${esc(prefs.name)}</strong> — one buddy that checks your level, plans every semester to your goal, and adapts when life does.</p>
        <div class="ld-cta">
          <a class="ld-btn solid" href="${startHref}">${startText} →</a>
          <button type="button" class="ld-btn ghost" id="ld-hero-style-btn"><span>✦ Personalise <span id="ld-hero-btn-name">${esc(prefs.name)}</span></span></button>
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

    <!-- Sections 2–9: Classic Bold-Paper Career Branch Cards with Softened Mochi & Personalised Reflections -->
    ${PATHS.map((p, i) => `
    <section class="ld-sec ld-path-sec" id="ld-path-${p.key}" data-look="${p.look}" data-pose="${p.pose}" data-x="1.7" data-path="${i}">
      <div class="ld-card ld-branch-card">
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
    </section>`).join('')}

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

  let mascot = null, disposed = false, current = -1, bubbleTimer = 0, raf = 0, pulseTimer = 0;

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
    const activeSec = sections[current];
    const activeFamily = (activeSec && activeSec.dataset.path != null)
      ? PATHS[Number(activeSec.dataset.path)]?.label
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
    setText('#ld-hero-btn-name', prefs.name);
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
    const mid = window.innerHeight * 0.5;
    let idx = 0;
    sections.forEach((s, i) => { if (s.getBoundingClientRect().top <= mid) idx = i; });
    return idx;
  }

  function sectionFloat() {
    const c = window.innerHeight / 2;
    const mids = sections.map((s) => { const r = s.getBoundingClientRect(); return r.top + r.height / 2; });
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
    const s = sections[idx];
    applyLook(s.dataset.look || prefs.look);
    if (mascot) {
      mascot.setPose(reduced ? 'idle' : s.dataset.pose);
      layout();
    }
    railBtns.forEach((b) => {
      const on = Number(b.dataset.jump) === idx;
      b.classList.toggle('on', on);
      if (on) b.setAttribute('aria-current', 'step'); else b.removeAttribute('aria-current');
    });
    sections.forEach((x, i) => x.classList.toggle('in', i === idx));
    const on = railBtns.find((b) => b.classList.contains('on'));
    if (on && narrow()) {
      const ol = on.closest('ol');
      ol.scrollTo({ left: on.parentElement.offsetLeft - (ol.clientWidth - on.offsetWidth) / 2, behavior: reduced ? 'auto' : 'smooth' });
    }
  }

  function layout() {
    if (!mascot || current < 0) return;
    const s = sections[current];
    if (narrow()) mascot.setOffset(0, 1.6);
    else mascot.setOffset(parseFloat(s.dataset.x || '0'), 0);
  }

  // Rail & CTA navigation
  railBtns.forEach((b) => b.addEventListener('click', () => {
    const sec = sections[Number(b.dataset.jump)];
    if (sec) sec.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' });
  }));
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

  const heroStyleBtn = root.querySelector('#ld-hero-style-btn');
  openCustomBtn.addEventListener('click', (e) => { e.stopPropagation(); togglePopover(); });
  heroStyleBtn.addEventListener('click', (e) => { e.stopPropagation(); togglePopover(); });
  root.querySelector('#ld-pop-close').addEventListener('click', () => togglePopover(false));
  const onDocClick = (e) => {
    if (customOpen && !popover.contains(e.target) && e.target !== openCustomBtn && e.target !== heroStyleBtn) togglePopover(false);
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
  const spinBtn = root.querySelector('#ld-spin');
  spinBtn.addEventListener('click', () => {
    if (!mascot) return;
    mascot.setAutoSpin(!mascot.autoSpin);
    spinBtn.setAttribute('aria-pressed', mascot.autoSpin);
    spinBtn.textContent = mascot.autoSpin ? 'Spin: on' : 'Spin: off';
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
    if (mascot) mascot.dispose();
    if (active && active.dispose === dispose) active = null;
  }
  active = { dispose };

  renderWellbeingBoxes();
  renderCardBuddies();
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
    if (!reduced) setTimeout(() => { if (!disposed && window.scrollY < 40) showBubble(); }, 750);
  }).catch(() => { stage.classList.add('no-3d'); });
}
