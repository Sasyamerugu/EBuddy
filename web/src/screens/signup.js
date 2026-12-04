import { api } from '../api/client.js';
import { esc, store, errorBox, plural } from '../ui.js';

// Step-by-step sign-up: the student describes themself, then lands in the app with a plan built for them.
const STEPS = [
  { id: 'about', title: 'About you', hint: 'Name, branch, semester' },
  { id: 'record', title: 'Your record', hint: 'What you have passed' },
  { id: 'goal', title: 'Your goal', hint: 'Where you want to go' },
  { id: 'time', title: 'Your time', hint: 'Hours and how you learn' },
  { id: 'review', title: 'Check and start', hint: 'Build your plan' }
];
const BRANCHES = [['BTECH_EE', 'Electrical Engineering', 'B.Tech EE'], ['BTECH_MM', 'Metallurgical & Materials Engineering', 'B.Tech MME']];
const DEFAULT_GOAL = { BTECH_EE: 'GOAL_EE_CORE_POWER', BTECH_MM: 'GOAL_MM_PROCESS_ENGINEER' };
const STYLES = [['video', 'Video lectures'], ['reading', 'Books and notes'], ['practice', 'Hands-on practice'], ['', 'No preference']];
const NOT_SURE = '__not_sure__';

export function renderSignup(container, state, navigate) {
  const f = {
    name: '', programme_id: '', semester: null, cgpa: '', notPassed: new Set(), goal_id: '', interests: '',
    hours: 12, credit_cap: '', learning_style: ''
  };
  let step = 0;
  let earlier = null;      // { key, semesters }
  let goals = null;        // { prog, list }
  let busy = false;

  container.innerHTML = `
    <div class="signup">
      <div class="signup-head">
        <div class="eyebrow">Welcome to Ebuddy</div>
        <h2>Tell us about yourself</h2>
        <p class="muted">Five short steps. Your plan is built from your answers, and you can change any of them later.</p>
      </div>
      <ol class="signup-steps" id="su-steps"></ol>
      <form class="card signup-card" id="su-form" novalidate>
        <div id="su-body"></div>
        <div id="su-error" role="alert"></div>
        <div class="signup-actions">
          <button type="button" class="btn btn-outline" id="su-back">Back</button>
          <button type="submit" class="btn btn-primary" id="su-next">Next</button>
        </div>
      </form>
      <p class="small muted signup-alt">Just looking around? <a href="#onboard">Explore a sample student</a> instead.</p>
    </div>`;

  const body = document.getElementById('su-body');
  const err = document.getElementById('su-error');
  const back = document.getElementById('su-back');
  const next = document.getElementById('su-next');

  back.addEventListener('click', () => { if (step > 0 && !busy) { step -= 1; draw(); } });
  // once the student starts fixing an answer, the old error message goes away
  ['input', 'change', 'click'].forEach((ev) => body.addEventListener(ev, () => { if (!busy) showError(''); }));
  document.getElementById('su-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (busy) return;
    const problem = check();
    if (problem) { showError(problem); return; }
    if (step < STEPS.length - 1) { step += 1; draw(); return; }
    await create();
  });
  draw();

  function showError(text) { err.innerHTML = text ? `<div class="alert alert-error small">${esc(text)}</div>` : ''; }

  function drawSteps() {
    document.getElementById('su-steps').innerHTML = STEPS.map((s, i) => `<li class="${i === step ? 'active' : ''}${i < step ? ' done' : ''}" ${i === step ? 'aria-current="step"' : ''}>
      <span class="n">${i < step ? '✓' : i + 1}</span><span><strong>${esc(s.title)}</strong><small>${esc(s.hint)}</small></span></li>`).join('');
  }

  async function draw() {
    showError('');
    drawSteps();
    back.hidden = step === 0;
    next.textContent = step === STEPS.length - 1 ? 'Build my plan' : 'Next';
    const id = STEPS[step].id;
    if (id === 'about') drawAbout();
    else if (id === 'record') await drawRecord();
    else if (id === 'goal') await drawGoal();
    else if (id === 'time') drawTime();
    else drawReview();
    const first = body.querySelector('input, button.choice');
    if (first && id !== 'review') first.focus({ preventScroll: true });
  }

  // ---------------------------------------------------------------- step 1
  function drawAbout() {
    body.innerHTML = `
      <h3>About you</h3>
      <label class="su-field">Your name<input id="su-name" autocomplete="name" maxlength="120" placeholder="e.g. Riya Sharma" value="${esc(f.name)}" /></label>
      <fieldset class="su-field"><legend>Branch</legend><div class="choice-row">
        ${BRANCHES.map(([v, label, short]) => `<button type="button" class="choice${f.programme_id === v ? ' on' : ''}" data-prog="${v}" aria-pressed="${f.programme_id === v}" aria-label="${esc(`${short}, ${label}`)}">
          <strong>${esc(short)}</strong><span>${esc(label)}</span></button>`).join('')}</div></fieldset>
      <fieldset class="su-field"><legend>Semester you are in now</legend><div class="choice-row compact">
        ${[1, 2, 3, 4, 5, 6, 7, 8].map((s) => `<button type="button" class="choice sem${f.semester === s ? ' on' : ''}" data-sem="${s}" aria-pressed="${f.semester === s}">${s}</button>`).join('')}</div></fieldset>`;
    body.querySelector('#su-name').addEventListener('input', (e) => { f.name = e.target.value; });
    body.querySelectorAll('[data-prog]').forEach((b) => b.addEventListener('click', () => {
      if (f.programme_id !== b.dataset.prog) { f.notPassed.clear(); f.goal_id = ''; }
      f.programme_id = b.dataset.prog; drawAbout();
    }));
    body.querySelectorAll('[data-sem]').forEach((b) => b.addEventListener('click', () => {
      const s = parseInt(b.dataset.sem, 10);
      if (f.semester !== s) f.notPassed.clear();
      f.semester = s; drawAbout();
    }));
  }

  // ---------------------------------------------------------------- step 2
  async function drawRecord() {
    if (f.semester === 1) {
      body.innerHTML = `<h3>Your record</h3><p>You are in your first semester, so there is nothing to fill in here. Your level is checked with a short quiz once you are in.</p>`;
      return;
    }
    const key = `${f.programme_id}:${f.semester}`;
    if (!earlier || earlier.key !== key) {
      body.innerHTML = '<div class="loading-state">Loading your earlier courses…</div>';
      try { earlier = { key, ...(await api.earlierCourses(f.programme_id, f.semester)) }; }
      catch (e) { body.innerHTML = errorBox(e); return; }
    }
    const all = earlier.semesters.flatMap((s) => s.courses);
    body.innerHTML = `
      <h3>Your record</h3>
      <label class="su-field narrow">CGPA so far <span class="muted">(optional)</span>
        <input id="su-cgpa" type="number" inputmode="decimal" step="0.01" min="0" max="10" placeholder="e.g. 8.10" value="${esc(f.cgpa)}" /></label>
      <p class="su-help">These are the compulsory courses of your earlier semesters. <strong>Untick any you have not passed yet</strong>;
        they are planned as backlog courses to clear.</p>
      <div class="su-count" id="su-count"></div>
      ${earlier.semesters.map((s) => `<fieldset class="su-sem"><legend>Semester ${s.semester}${s.common_first_year_assumed ? ' <span class="muted small">(common first year)</span>' : ''}</legend>
        ${s.common_first_year_assumed ? '<p class="su-help small">Our course list for your branch starts at Semester 3, so this is the Institute&rsquo;s common first year. Untick anything you did not take or have not passed.</p>' : ''}
        ${s.courses.map((c) => `<label class="su-course"><input type="checkbox" data-cid="${esc(c.course_id)}" aria-label="${esc(c.display_code)} ${esc(c.title)}: passed" ${f.notPassed.has(c.course_id) ? '' : 'checked'} />
          <span class="code">${esc(c.display_code)}</span><span class="t">${esc(c.title)}</span>${c.credits ? `<span class="muted small">${c.credits} cr</span>` : ''}</label>`).join('')}
      </fieldset>`).join('')}`;
    const count = () => {
      document.getElementById('su-count').innerHTML = f.notPassed.size
        ? `<span class="badge badge-warning">${plural(f.notPassed.size, 'course')} not passed yet</span>`
        : `<span class="badge badge-success">All ${all.length} passed</span>`;
    };
    count();
    body.querySelector('#su-cgpa').addEventListener('input', (e) => { f.cgpa = e.target.value; });
    body.querySelectorAll('[data-cid]').forEach((cb) => cb.addEventListener('change', () => {
      if (cb.checked) f.notPassed.delete(cb.dataset.cid); else f.notPassed.add(cb.dataset.cid);
      count();
    }));
  }

  // ---------------------------------------------------------------- step 3
  async function drawGoal() {
    if (!goals || goals.prog !== f.programme_id) {
      body.innerHTML = '<div class="loading-state">Loading goals…</div>';
      try {
        const r = await api.listGoals(f.programme_id);
        goals = { prog: f.programme_id, list: r.goals.filter((g) => !g.legacy) };
      } catch (e) { body.innerHTML = errorBox(e); return; }
    }
    const families = [...new Set(goals.list.map((g) => g.family))];
    // "Start on this path" on the landing page preselects the first goal of that career family
    if (!f.goal_id) {
      let fam = null;
      try { fam = sessionStorage.getItem('ebuddy_signup_family'); sessionStorage.removeItem('ebuddy_signup_family'); } catch (e) { /* storage blocked */ }
      const pick = fam && goals.list.find((g) => g.family === fam);
      if (pick) f.goal_id = pick.goal_id;
    }
    body.innerHTML = `
      <h3>Your goal</h3>
      <p class="su-help">Where do you want to be after your B.Tech? Pick the closest one; you can switch later and keep everything you have done.</p>
      ${families.map((fam) => `<div class="su-family"><div class="su-family-name">${esc(fam)}</div><div class="goal-grid">
        ${goals.list.filter((g) => g.family === fam).map((g) => `<button type="button" class="choice goal${f.goal_id === g.goal_id ? ' on' : ''}" data-goal="${esc(g.goal_id)}" aria-pressed="${f.goal_id === g.goal_id}">
          <strong>${esc(g.name)}</strong><span>${esc(shorten(g.description, 110))}</span></button>`).join('')}</div></div>`).join('')}
      <button type="button" class="choice goal not-sure${f.goal_id === NOT_SURE ? ' on' : ''}" data-goal="${NOT_SURE}" aria-pressed="${f.goal_id === NOT_SURE}">
        <strong>I'm not sure yet</strong><span>Start with your branch's core plan. The buddy can help you choose later.</span></button>
      <label class="su-field">Anything you are especially interested in? <span class="muted">(optional)</span>
        <input id="su-int" maxlength="200" placeholder="e.g. electric vehicles, machine learning" value="${esc(f.interests)}" /></label>`;
    body.querySelectorAll('[data-goal]').forEach((b) => b.addEventListener('click', () => {
      f.goal_id = b.dataset.goal;
      body.querySelectorAll('[data-goal]').forEach((x) => { const on = x.dataset.goal === f.goal_id; x.classList.toggle('on', on); x.setAttribute('aria-pressed', on); });
      showError('');
    }));
    body.querySelector('#su-int').addEventListener('input', (e) => { f.interests = e.target.value; });
  }

  // ---------------------------------------------------------------- step 4
  function drawTime() {
    body.innerHTML = `
      <h3>Your time</h3>
      <label class="su-field">Hours a week you can study outside class: <strong id="su-hours-v">${f.hours} h</strong>
        <input id="su-hours" type="range" min="4" max="40" step="1" value="${f.hours}" aria-describedby="su-hours-help" /></label>
      <p class="su-help" id="su-hours-help">The plan fits your courses into this. If it is not enough, it tells you what it squeezed.</p>
      <label class="su-field narrow">Most credits you want this semester <span class="muted">(optional)</span>
        <select id="su-cap"><option value="">No personal limit</option>${[16, 18, 20, 22, 24, 26].map((c) => `<option value="${c}" ${String(f.credit_cap) === String(c) ? 'selected' : ''}>${c} credits</option>`).join('')}</select></label>
      <fieldset class="su-field"><legend>How do you like to learn?</legend><div class="choice-row">
        ${STYLES.map(([v, label]) => `<button type="button" class="choice${f.learning_style === v ? ' on' : ''}" data-style="${v}" aria-pressed="${f.learning_style === v}">${esc(label)}</button>`).join('')}</div></fieldset>`;
    const range = body.querySelector('#su-hours');
    range.addEventListener('input', () => { f.hours = parseInt(range.value, 10); document.getElementById('su-hours-v').textContent = `${f.hours} h`; });
    body.querySelector('#su-cap').addEventListener('change', (e) => { f.credit_cap = e.target.value; });
    body.querySelectorAll('[data-style]').forEach((b) => b.addEventListener('click', () => { f.learning_style = b.dataset.style; drawTime(); }));
  }

  // ---------------------------------------------------------------- step 5
  function drawReview() {
    const courseName = (cid) => {
      const c = earlier && earlier.semesters.flatMap((s) => s.courses).find((x) => x.course_id === cid);
      return c ? `${c.title} (${c.display_code})` : cid;
    };
    const branchName = (BRANCHES.find(([v]) => v === f.programme_id) || [])[2] || '';
    const goal = f.goal_id === NOT_SURE ? 'Not sure yet (core plan for your branch)' : ((goals && goals.list.find((g) => g.goal_id === f.goal_id)) || {}).name;
    const rows = [
      ['Name', f.name.trim(), 0],
      ['Branch and semester', `${branchName}, Semester ${f.semester}`, 0],
      ['CGPA', f.cgpa || 'not given', 1],
      ['Backlogs', f.semester === 1 ? 'none (first semester)' : (f.notPassed.size ? `${plural(f.notPassed.size, 'course')}: ${[...f.notPassed].map(courseName).join(', ')}` : 'none'), 1],
      ['Goal', goal || '', 2],
      ['Interests', f.interests.trim() || 'none given', 2],
      ['Study time', `${f.hours} h a week${f.credit_cap ? `, at most ${f.credit_cap} credits` : ''}`, 3],
      ['Learning style', (STYLES.find(([v]) => v === f.learning_style) || [])[1], 3]
    ];
    body.innerHTML = `
      <h3>Check and start</h3>
      <dl class="su-review">${rows.map(([k, v, s]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)} <button type="button" class="link-btn" data-edit="${s}">Edit</button></dd></div>`).join('')}</dl>
      <p class="su-help">Next, Ebuddy builds your plan for every semester left. Your level starts from your courses; a short quiz in
        "Check my level" makes it sharper.</p>`;
    body.querySelectorAll('[data-edit]').forEach((b) => b.addEventListener('click', () => { step = parseInt(b.dataset.edit, 10); draw(); }));
  }

  // ---------------------------------------------------------------- validation per step
  function check() {
    const id = STEPS[step].id;
    if (id === 'about') {
      if (f.name.trim().length < 2) return 'Please enter your name.';
      if (!f.programme_id) return 'Please choose your branch.';
      if (!f.semester) return 'Please choose your current semester.';
    }
    if (id === 'record' && f.cgpa !== '') {
      const c = Number(f.cgpa);
      if (Number.isNaN(c) || c < 0 || c > 10) return 'CGPA must be a number between 0 and 10.';
    }
    if (id === 'goal' && !f.goal_id) return 'Please pick a goal, or choose "I\'m not sure yet".';
    return '';
  }

  // ---------------------------------------------------------------- create
  async function create() {
    busy = true; next.disabled = true; back.disabled = true;
    next.textContent = 'Building your plan…';
    try {
      const sid = await freeId(f.name);
      const done = earlier && f.semester > 1 ? earlier.semesters.flatMap((s) => s.courses.map((c) => c.course_id)).filter((c) => !f.notPassed.has(c)) : null;
      const p = await api.createStudent({
        student_id: sid, name: f.name.trim(), programme_id: f.programme_id, current_semester: f.semester,
        cgpa: f.cgpa === '' ? null : Number(f.cgpa), backlogs: f.notPassed.size,
        goal_id: f.goal_id === NOT_SURE ? DEFAULT_GOAL[f.programme_id] : f.goal_id,
        weekly_hours_cap: f.hours, credit_cap: f.credit_cap ? Number(f.credit_cap) : null,
        interests: f.interests.split(',').map((x) => x.trim()).filter(Boolean),
        aims: f.interests.trim() ? `Interested in ${f.interests.trim()}` : null,
        completed_course_ids: done, learning_style: f.learning_style || null
      });
      state.studentId = p.student_id; state.profile = p; store.set('ebuddy_student_id', p.student_id); state.refreshPill();
      store.set('ebuddy_just_signed_up', '1');
      navigate(p.goal_family === 'MBA' ? '#mba' : '#home');
    } catch (e) {
      showError(e.message || String(e));
      busy = false; next.disabled = false; back.disabled = false; next.textContent = 'Build my plan';
    }
  }
}

// A readable, unused id such as STU_RIYA_4F2A (the student never types it).
async function freeId(name) {
  const base = 'STU_' + (String(name).trim().split(/\s+/)[0] || 'NEW').toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 20);
  for (let i = 0; i < 5; i += 1) {
    const id = `${base || 'STU_NEW'}_${Math.random().toString(16).slice(2, 6).toUpperCase()}`;
    try { if ((await api.studentIdAvailable(id)).available) return id; } catch (e) { return id; }
  }
  return `${base}_${Date.now().toString(16).slice(-6).toUpperCase()}`;
}

function shorten(text, n) {
  const t = String(text || '').trim();
  return t.length > n ? t.slice(0, n - 1).replace(/\s+\S*$/, '') + '…' : t;
}
