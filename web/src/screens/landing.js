// Landing hero: the 3D eBuddy mascot turns as you scroll and changes colourway for each career path.
// New visitors see this first; "Get started" leads to the sign-up, "Explore a sample student" to the sample profiles.
import { api } from '../api/client.js';
import { esc, store } from '../ui.js';

// one entry per goal family used by the planner (see /api/v2/goals); copy is short on purpose
const PATHS = [
  { family: 'Core', key: 'core', look: 'sunrise', pose: 'idle', label: 'Core engineering',
    title: 'Build the grid. Shape the metal.', text: 'Power systems, VLSI, materials and process engineering, planned from the courses your branch actually offers.',
    points: ['Prerequisites checked for every course', 'Core electives ranked for your goal', 'GATE, PSU and core-job routes side by side'] },
  { family: 'AI / ML', key: 'aiml', look: 'lavender', pose: 'think', label: 'AI & ML',
    title: 'Teach machines to learn.', text: 'Maths, Python and machine learning fitted around an EE or MME timetable without losing your CGPA.',
    points: ['Maths and programming skills tracked', 'Practice that adapts to your level', 'Projects suggested at the right time'] },
  { family: 'Data Analyst', key: 'data', look: 'mint', pose: 'idle', label: 'Data analyst',
    title: 'Turn numbers into decisions.', text: 'Statistics, SQL and dashboards, built up week by week alongside your core courses.',
    points: ['Skills mapped to real course content', 'Weekly hours kept within your limit', 'Progress you can show, not just claim'] },
  { family: 'SDE', key: 'sde', look: 'midnight', pose: 'think', label: 'Software engineer',
    title: 'Ship software that scales.', text: 'Data structures, systems and interview practice for a core-branch student moving into software.',
    points: ['Programming skills checked with short quizzes', 'Minor and electives that support SDE roles', 'A plan that still clears every degree rule'] },
  { family: 'Higher Studies', key: 'higher', look: 'scholar', pose: 'idle', label: 'Higher studies',
    title: 'Go deeper: M.Tech, MS, PhD.', text: 'Research-ready electives, GATE preparation and a shortlist of programmes that fit your branch and CGPA.',
    points: ['GATE readiness from your mock scores', 'Programme eligibility explained rule by rule', 'Research electives in the right semesters'] },
  { family: 'MBA', key: 'mba', look: 'coral', pose: 'wave', label: 'MBA',
    title: 'Lead teams and businesses.', text: 'CAT preparation and a profile that stands out, planned next to your engineering degree.',
    points: ['CAT study hours that respect exam weeks', 'Profile gaps pointed out early', 'Engineering strengths turned into talking points'] },
  { family: 'Startup', key: 'startup', look: 'ember', pose: 'cheer', label: 'Startup founder',
    title: 'Build your own thing.', text: 'Product, prototyping and business basics, with room to test an idea while you study.',
    points: ['Courses that help you build and sell', 'Milestones for an idea, a prototype, a pitch', 'Your degree stays on track the whole time'] },
  { family: 'UPSC', key: 'upsc', look: 'civic', pose: 'idle', label: 'Civil services',
    title: 'Serve the country.', text: 'An early start on UPSC preparation that protects your CGPA and your engineering options.',
    points: ['UPSC hours capped when grades need care', 'Optional-subject choices explained', 'A fallback route always kept open'] }
];

let active = null; // the running landing page (only one at a time)

export function renderLanding(container, state, navigate) {
  if (active) active.dispose();
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const hasStudent = !!state.studentId;
  const startHref = hasStudent ? '#home' : '#start';
  const startText = hasStudent ? 'Open my plan' : 'Get started';

  container.innerHTML = `
  <div class="landing" id="landing">
    <div class="ld-stage" id="ld-stage" role="img" aria-label="eBuddy, the Ebuddy mascot, a small friendly robot">
      <div class="ld-bubble" id="ld-bubble" hidden>Hi, I'm eBuddy!</div>
      <div class="ld-load" id="ld-load">Waking up eBuddy…</div>
    </div>

    <header class="ld-top">
      <a class="ld-brand" href="#welcome" aria-label="Ebuddy home"><span class="brand-mark" aria-hidden="true">E</span><span>Ebuddy</span></a>
      <div class="ld-pills" aria-label="Mascot controls">
        <button type="button" class="ld-pill" id="ld-wave">Say hi</button>
        <button type="button" class="ld-pill" id="ld-spin" aria-pressed="false">Spin: off</button>
        <button type="button" class="ld-pill" id="ld-colour" aria-label="Change eBuddy's colour (now Sky)"><span class="ld-dot" aria-hidden="true"></span>Colour</button>
      </div>
      <div class="ld-actions">
        <a class="ld-pill ghost" href="#onboard">Explore a sample</a>
        <a class="ld-pill solid" href="${startHref}">${startText}</a>
        <button type="button" class="ld-pill icon" id="ld-theme" aria-label="Toggle light or dark">◐</button>
      </div>
    </header>

    <nav class="ld-rail" aria-label="Career paths">
      <div class="ld-rail-cap">Eight paths.<br>One buddy.</div>
      <ol>${PATHS.map((p, i) => `<li><button type="button" data-jump="${i + 2}" style="--sw:${esc(p.look)}">${esc(p.label)}</button></li>`).join('')}</ol>
    </nav>

    <div class="ld-hint" aria-hidden="true">Drag to spin · tap to say hi · double-tap for a new colour</div>
    <div class="ld-progress" aria-hidden="true"><span id="ld-bar"></span></div>

    <section class="ld-sec ld-hero" data-look="sky" data-pose="wave" data-x="1.9">
      <div class="ld-hero-copy">
        <p class="ld-eyebrow">Personalised learning buddy</p>
        <h1 class="ld-display">Your plan.<br><span class="accent">Your pace.</span></h1>
        <p class="ld-lede">One buddy that checks your level, plans every semester to your goal, and changes the plan when life does.</p>
        <div class="ld-cta">
          <a class="ld-btn solid" href="${startHref}">${startText} →</a>
          <a class="ld-btn ghost" href="#onboard">Explore a sample student</a>
        </div>
        <p class="ld-scroll" aria-hidden="true">Scroll to meet eBuddy ↓</p>
      </div>
      <div class="ld-ticker" aria-hidden="true"><div>${'<span>Check my level</span><span>Plan every semester</span><span>Learn &amp; practise</span><span>Prove your skills</span>'.repeat(6)}</div></div>
    </section>

    <section class="ld-sec" data-look="sky" data-pose="idle" data-x="1.7">
      <div class="ld-card">
        <p class="ld-eyebrow">How it works</p>
        <h2 class="ld-h2">Four steps, on repeat.</h2>
        <ol class="ld-steps">
          <li><b>Check my level</b><span>A short quiz on the skills your courses need.</span></li>
          <li><b>My plan</b><span>Every semester to graduation, within your credit and hour limits.</span></li>
          <li><b>Learn &amp; practise</b><span>Resources and questions picked for your weak spots.</span></li>
          <li><b>My progress</b><span>Skills move from "learning" to "proven" with real evidence.</span></li>
        </ol>
      </div>
    </section>

    ${PATHS.map((p, i) => `
    <section class="ld-sec" id="ld-path-${p.key}" data-look="${p.look}" data-pose="${p.pose}" data-x="1.7" data-path="${i}">
      <div class="ld-card">
        <p class="ld-eyebrow"><span class="ld-num">${String(i + 1).padStart(2, '0')}</span> ${esc(p.label)}</p>
        <h2 class="ld-h2">${esc(p.title)}</h2>
        <p>${esc(p.text)}</p>
        <ul class="ld-points">${p.points.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>
        <div class="ld-goals" data-goals="${esc(p.family)}"></div>
        <button type="button" class="ld-btn solid small" data-path-start="${esc(p.family)}">Start on this path →</button>
      </div>
    </section>`).join('')}

    <section class="ld-sec ld-end" data-look="sky" data-pose="cheer" data-x="1.9">
      <div class="ld-end-copy">
        <h2 class="ld-display small">Ready when you are.</h2>
        <p class="ld-lede">Five short questions and your plan is built. You can change any answer later.</p>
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
  let mascot = null, disposed = false, current = -1, bubbleTimer = 0, raf = 0;
  // colourways in the order the Colour button cycles them (same keys as the mascot's COLOURWAYS)
  const LOOKS = ['sky', 'sunrise', 'mint', 'coral', 'lavender', 'midnight', 'scholar', 'ember', 'civic'];
  const LOOK_NAMES = { sky: 'Sky', sunrise: 'Sunrise', mint: 'Mint', coral: 'Coral', lavender: 'Lavender', midnight: 'Midnight', scholar: 'Scholar', ember: 'Ember', civic: 'Civic' };
  const colourBtn = root.querySelector('#ld-colour');
  let pulseTimer = 0;

  // one place that changes the bot's colour: the page background eases to the same colour
  function applyLook(look, instant = false) {
    if (mascot) mascot.setColourway(look, instant);
    root.dataset.look = look;
    colourBtn.setAttribute('aria-label', `Change eBuddy's colour (now ${LOOK_NAMES[look] || look})`);
  }
  function pulse() {
    if (reduced) return;
    root.classList.add('pulse');
    clearTimeout(pulseTimer);
    pulseTimer = setTimeout(() => root.classList.remove('pulse'), 160);
  }
  // a picked colour holds until the next section, which brings back that section's colour
  function nextColour() {
    const now = root.dataset.look || 'sky';
    applyLook(LOOKS[(LOOKS.indexOf(now) + 1) % LOOKS.length]);
    pulse();
  }

  // the glow drifts a little toward the pointer
  const glowAt = { x: 60, y: 48, tx: 60, ty: 48 };
  let glowRaf = 0;
  function onPointer(e) {
    if (reduced) return;
    glowAt.tx = 60 + (e.clientX / window.innerWidth - 0.5) * 26;
    glowAt.ty = 48 + (e.clientY / window.innerHeight - 0.5) * 20;
    if (!glowRaf) glowRaf = requestAnimationFrame(stepGlow);
  }
  function stepGlow() {
    glowRaf = 0;
    glowAt.x += (glowAt.tx - glowAt.x) * 0.08; glowAt.y += (glowAt.ty - glowAt.y) * 0.08;
    stage.style.setProperty('--mx', glowAt.x.toFixed(2) + '%'); stage.style.setProperty('--my', glowAt.y.toFixed(2) + '%');
    if (!disposed && (Math.abs(glowAt.tx - glowAt.x) > 0.05 || Math.abs(glowAt.ty - glowAt.y) > 0.05)) glowRaf = requestAnimationFrame(stepGlow);
  }

  // colour the rail swatches from the colourway table once the mascot module is loaded
  const narrow = () => window.innerWidth < 860;

  function activeIndex() {
    const mid = window.innerHeight * 0.5;
    let idx = 0;
    sections.forEach((s, i) => { if (s.getBoundingClientRect().top <= mid) idx = i; });
    return idx;
  }

  function onScroll() {
    if (raf) return;
    raf = requestAnimationFrame(() => {
      raf = 0;
      const max = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      const prog = Math.min(1, window.scrollY / max);
      bar.style.transform = `scaleX(${prog})`;
      root.classList.toggle('scrolled', window.scrollY > 60);
      // the bot faces you while a section is centred and does one full spin between sections
      if (mascot) mascot.setScrollTurn(turnFor(sectionFloat()));
      const idx = activeIndex();
      if (idx !== current) setSection(idx);
    });
  }

  // continuous section position: 0 when the first section is centred, 1 for the second, …
  function sectionFloat() {
    const c = window.innerHeight / 2;
    const mids = sections.map((s) => { const r = s.getBoundingClientRect(); return r.top + r.height / 2; });
    if (c <= mids[0]) return 0;
    for (let i = 0; i < mids.length - 1; i++) {
      if (c < mids[i + 1]) return i + (c - mids[i]) / (mids[i + 1] - mids[i]);
    }
    return mids.length - 1;
  }
  // hold the front view through the middle of a section, spin during the hand-over
  function turnFor(x) {
    const i = Math.floor(x), f = x - i;
    const k = f < 0.2 ? 0 : f > 0.8 ? 1 : ((t) => t * t * (3 - 2 * t))((f - 0.2) / 0.6);
    const facing = narrow() ? 0 : -0.32; // turned a little toward the text on wide screens
    return (i + k) * Math.PI * 2 + facing;
  }

  function setSection(idx) {
    current = idx;
    const s = sections[idx];
    applyLook(s.dataset.look);
    if (mascot) {
      mascot.setPose(reduced ? 'idle' : s.dataset.pose);
      layout();
    }
    railBtns.forEach((b) => { const on = Number(b.dataset.jump) === idx; b.classList.toggle('on', on); if (on) b.setAttribute('aria-current', 'step'); else b.removeAttribute('aria-current'); });
    sections.forEach((x, i) => x.classList.toggle('in', i === idx));
    // on phones the careers are a sideways strip: keep the active one in view
    const on = railBtns.find((b) => b.classList.contains('on'));
    if (on && narrow()) { const ol = on.closest('ol'); ol.scrollTo({ left: on.parentElement.offsetLeft - (ol.clientWidth - on.offsetWidth) / 2, behavior: reduced ? 'auto' : 'smooth' }); }
  }

  function layout() {
    if (!mascot || current < 0) return;
    const s = sections[current];
    // on narrow screens the bot stays centred above the text
    if (narrow()) mascot.setOffset(0, 1.6);
    else mascot.setOffset(parseFloat(s.dataset.x || '0'), 0);
  }

  // rail: jump to a career section
  railBtns.forEach((b) => b.addEventListener('click', () => sections[Number(b.dataset.jump)].scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' })));

  // "Start on this path" remembers the family so the sign-up can preselect a goal from it
  root.querySelectorAll('[data-path-start]').forEach((b) => b.addEventListener('click', () => {
    try { sessionStorage.setItem('ebuddy_signup_family', b.dataset.pathStart); } catch (e) { /* storage blocked */ }
    const mine = b.dataset.pathStart === 'MBA' ? '#mba' : '#pathways';
    navigate(hasStudent ? mine : '#start');
  }));

  // real goal names per family, from both branches
  Promise.all([api.listGoals('BTECH_EE'), api.listGoals('BTECH_MM')]).then(([ee, mm]) => {
    if (disposed) return;
    const seen = new Map();
    for (const [r, br] of [[ee, 'EE'], [mm, 'MME']]) {
      for (const g of r.goals) {
        if (g.legacy) continue;
        const e = seen.get(g.goal_id) || { ...g, branches: [] };
        e.branches.push(br); seen.set(g.goal_id, e);
      }
    }
    root.querySelectorAll('[data-goals]').forEach((el) => {
      const list = [...seen.values()].filter((g) => g.family === el.dataset.goals);
      if (!list.length) return;
      el.innerHTML = `<span class="ld-goals-cap">${list.length === 1 ? 'Goal' : 'Goals'} you can pick</span>` +
        list.map((g) => `<span class="ld-chip" title="${esc(g.description || '')}">${esc(g.name)}${g.branches.length === 1 ? ` <small>${g.branches[0]}</small>` : ''}</span>`).join('');
    });
  }).catch(() => { /* the landing still works without the goal names */ });

  // top pills
  const spinBtn = root.querySelector('#ld-spin');
  spinBtn.addEventListener('click', () => {
    if (!mascot) return;
    mascot.setAutoSpin(!mascot.autoSpin);
    spinBtn.setAttribute('aria-pressed', mascot.autoSpin); spinBtn.textContent = mascot.autoSpin ? 'Spin: on' : 'Spin: off';
  });
  root.querySelector('#ld-wave').addEventListener('click', () => mascot && mascot.cheer());
  colourBtn.addEventListener('click', nextColour);
  stage.addEventListener('dblclick', nextColour);
  root.querySelector('#ld-theme').addEventListener('click', () => {
    const el = document.documentElement;
    const cur = el.dataset.theme || (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
    const next = cur === 'dark' ? 'light' : 'dark';
    el.dataset.theme = next; store.set('ebuddy_theme', next);
  });

  // speech bubble follows the head while it shows
  const LINES = ["Hi, I'm eBuddy!", 'Scroll to see your options', 'Pick a path, I\'ll plan it', 'I keep your CGPA safe', 'Ready when you are!'];
  let line = 0;
  function showBubble() {
    bubble.textContent = LINES[line++ % LINES.length];
    bubble.hidden = false;
    clearTimeout(bubbleTimer);
    bubbleTimer = setTimeout(() => { bubble.hidden = true; }, 1900);
    const track = () => {
      if (bubble.hidden || disposed || !mascot) return;
      const p = mascot.headScreen();
      bubble.style.transform = `translate(${Math.round(p.x)}px, ${Math.round(p.y)}px) translate(-50%, -100%)`;
      requestAnimationFrame(track);
    };
    track();
  }

  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('pointermove', onPointer, { passive: true });
  window.addEventListener('resize', layout);
  const onHash = () => { if (window.location.hash !== '#welcome') dispose(); };
  window.addEventListener('hashchange', onHash);

  function dispose() {
    if (disposed) return;
    disposed = true;
    window.removeEventListener('scroll', onScroll); window.removeEventListener('resize', layout); window.removeEventListener('hashchange', onHash);
    window.removeEventListener('pointermove', onPointer);
    clearTimeout(bubbleTimer); clearTimeout(pulseTimer); cancelAnimationFrame(raf); cancelAnimationFrame(glowRaf);
    if (mascot) mascot.dispose();
    if (active && active.dispose === dispose) active = null;
  }
  active = { dispose };

  setSection(0); onScroll();

  import('../landing/mascot.js').then(async ({ createMascot, COLOURWAYS }) => {
    if (disposed) return;
    railBtns.forEach((b) => { const v = COLOURWAYS[b.style.getPropertyValue('--sw').trim()]; if (v) { b.style.setProperty('--sw', v.shell); b.style.setProperty('--sw2', v.trim); } });
    try {
      mascot = await createMascot(stage, { reducedMotion: reduced });
    } catch (e) {
      stage.classList.add('no-3d');
      root.querySelector('#ld-load').textContent = '';
      return;
    }
    if (disposed) { mascot.dispose(); mascot = null; return; }
    root.querySelector('#ld-load').remove();
    mascot.onCheer(() => { showBubble(); pulse(); });
    mascot.setColourway(root.dataset.look || sections[current].dataset.look, true);
    current = -1; onScroll();
    if (!reduced) setTimeout(() => { if (!disposed && window.scrollY < 40) showBubble(); }, 900);
  }).catch(() => { stage.classList.add('no-3d'); });
}
