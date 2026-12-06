import { api } from '../api/client.js';
import { esc, badge, needStudent, errorBox, link, pageHeader, section, stat, empty, doneBtn, doneScope, more } from '../ui.js';

// Core to MBA. Five steps, in the order a student needs them: where you stand today, the exams, the colleges,
// preparing, and the interview. Facts come from /api/mba (collected from official sites, labelled until checked).

async function call(url, body) {
  const res = await fetch(url, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : undefined);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `Request failed (HTTP ${res.status})`);
  return data;
}
const remember = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* storage blocked */ } };
const recall = (key) => { try { return JSON.parse(localStorage.getItem(key) || 'null'); } catch (e) { return null; } };
const lines = (text) => String(text || '').split('\n').map((l) => l.trim()).filter(Boolean);
const day = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
// replaces ISO dates inside server sentences with readable ones
const readable = (text) => esc(String(text || '').replace(/\d{4}-\d{2}-\d{2}/g, day));
const checked = (row) => (row.verified ? badge('checked', 'success') : badge('not yet checked', 'warning'));
const note = (text) => `<p class="small muted" style="margin-top:8px;">${text}</p>`;
const grid = (cards) => `<div class="grid grid-2">${cards.join('')}</div>`;
const field = (id, label, attrs = '') => `<label class="small" style="display:block;">${label}<input id="${id}" ${attrs} style="width:100%;margin-top:4px;"></label>`;
const area = (id, label, rows = 2) => `<label class="small" style="display:block;">${label}<textarea id="${id}" rows="${rows}" style="width:100%;margin-top:4px;"></textarea></label>`;
const UNREVIEWED = 'Team-written study material, not yet reviewed.';
const STEPS = [['today', '1. Where you stand'], ['exams', '2. Exams'], ['colleges', '3. Colleges'], ['prepare', '4. Prepare'], ['interview', '5. Interview']];
const resourceCard = (r) => `<div class="card res-card${doneScope(`res:${r.url || r.title}`)}">
  <div class="done-row"><strong class="done-title">${esc(r.title)}</strong>${doneBtn(`res:${r.url || r.title}`, r.title)}</div>
  <div class="small muted">${esc(r.provider || 'provider not stated')}${r.type ? ` · ${esc(r.type)}` : ''}</div>
  <div class="pill-row">${r.free ? badge('free', 'info') : ''}${checked(r)}${(r.exam_names || []).map((n) => `<span class="chip">${esc(n)}</span>`).join('')}</div>
  <div class="vt-res-links">${link(r.url, 'Open resource')}</div>
</div>`;

export function renderMBA(container, state, navigate) {
  if (!state.studentId) { needStudent(container); return; }
  const sid = state.studentId;
  const profile = state.profile || {};
  const semester = profile.current_semester || 6;
  const cgpa = typeof profile.cgpa === 'number' ? profile.cgpa : undefined;
  const backlogs = typeof profile.backlogs === 'number' ? profile.backlogs : 0;
  const hours = profile.weekly_hours_cap || undefined;
  const branch = profile.programme_id === 'BTECH_MM' ? 'MM' : 'EE';
  const diagKey = `ebuddy_mba_diag_${sid}`;
  const scoreKey = `ebuddy_mba_scores_${sid}`;
  let step = 'today';

  container.innerHTML = `
    ${pageHeader({
      eyebrow: 'Pathway · Core to MBA',
      title: 'From your B.Tech to an MBA',
      subtitle: `Semester ${esc(semester)}${cgpa !== undefined ? ` · CGPA ${esc(cgpa)}` : ''} · ${branch === 'MM' ? 'Metallurgy and Materials' : 'Electrical'}. Follow the five steps; nothing here changes your goal unless you choose to.`,
      actions: '<a class="btn btn-outline" href="#pathways">All pathways</a>'
    })}
    <div class="tabs">
      <div class="tab-list" role="tablist">${STEPS.map(([id, label]) => `<button role="tab" class="tab${id === step ? ' active' : ''}" data-step="${id}" aria-selected="${id === step}">${label}</button>`).join('')}</div>
      <div id="mba-error" aria-live="polite"></div>
      <div id="mba-body"></div>
    </div>`;

  const body = container.querySelector('#mba-body');
  const errBox = container.querySelector('#mba-error');
  const buttons = container.querySelectorAll('[data-step]');
  const open = (id) => {
    step = id;
    buttons.forEach((b) => { const on = b.dataset.step === id; b.classList.toggle('active', on); b.setAttribute('aria-selected', on); });
    load();
  };
  buttons.forEach((b) => b.addEventListener('click', () => open(b.dataset.step)));
  // failures inside button handlers are shown above the step instead of leaving a spinner behind
  const on = (root, selector, handler) => root.querySelectorAll(selector).forEach((el) => el.addEventListener('click', async () => {
    errBox.innerHTML = '';
    el.disabled = true;
    try { await handler(el); } catch (err) { errBox.innerHTML = errorBox(err); }
    el.disabled = false;
  }));
  load();

  async function load() {
    const wanted = step;
    errBox.innerHTML = '';
    body.innerHTML = '<div class="loading-state">Loading…</div>';
    // each step draws into its own element, so a slow answer cannot overwrite the step opened after it
    const view = document.createElement('div');
    try {
      await ({ today, exams, colleges, prepare, interview }[wanted])(view);
      if (step === wanted) { body.innerHTML = ''; body.appendChild(view); }
    } catch (err) {
      if (step === wanted) body.innerHTML = errorBox(err);
    }
  }

  // ---------------------------------------------------------------- 1. where you stand
  async function today(view) {
    const [j, map] = await Promise.all([
      call(`/api/mba/journey?semester=${encodeURIComponent(semester)}`),
      call(`/api/mba/career-map?branch=${branch}&include_general=true`)
    ]);
    const now = j.stage === 'this_cycle';
    const next = j.upcoming[0];
    view.innerHTML = `
      <div class="card">
        <h3>${esc(j.headline)}</h3>
        <p class="small muted">${esc(j.entry_note)}</p>
        <div class="stat-row">
          ${stat('You graduate', esc(j.graduation_year))}
          ${stat('Your final-year CAT', `CAT ${esc(j.cat_year)}`, now ? 'held on 29 November' : `about ${esc(j.months_to_cat)} months away`)}
          ${next ? stat('Next date this season', `${esc(next.days_left)} days`, readable(next.label)) : ''}
        </div>
      </div>
      ${section('Do these next', `<div class="card">${j.steps.map((s, i) => `<div class="criterion${doneScope(`mbastep:${j.stage}:${i}`)}"><span class="done-title">${readable(s)}</span>${doneBtn(`mbastep:${j.stage}:${i}`, 'MBA step')}</div>`).join('')}
        <p class="filters" style="margin-top:12px;">${now ? '<button class="btn btn-primary" data-go="colleges">Compare my percentiles with colleges</button><button class="btn btn-outline" data-go="interview">Practise interviews</button>'
          : '<button class="btn btn-primary" data-go="prepare">Start the aptitude check</button><button class="btn btn-outline" data-go="exams">See the exams</button>'}</p></div>`)}
      ${section(now ? 'Dates coming up' : 'This season’s dates, to show how a year runs', j.upcoming.length ? `<div class="card">${j.upcoming.map((e) => `<div class="criterion">
          <span><strong>${day(e.date)}</strong> · ${esc(e.label)}${e.note ? ` <span class="small muted">(${esc(e.note)})</span>` : ''}</span>
          <span class="pill-row">${badge(`${e.days_left} days`, e.days_left <= 7 ? 'error' : 'info')} ${link(e.source_url, 'source')}</span></div>`).join('')}</div>`
        : empty('No upcoming dates in the data. Check the official exam sites.'), esc(j.data_note))}
      ${section('Your three routes', `<div class="grid grid-3">${j.routes.map((r) => `<div class="card"><h4>${esc(r.title)}</h4><p class="small"><strong>${esc(r.when)}</strong></p><p class="small">${esc(r.fits)}</p><p class="small muted">The cost: ${esc(r.cost)}</p></div>`).join('')}</div>`)}
      ${section('Where an MBA can take you', more(grid((map.paths || []).map((p) => `<div class="card"><h4>${esc(p.name)}</h4><p class="small">${esc(p.description)}</p><p class="small muted">Roles: ${esc(p.typical_roles)}</p></div>`)) + note(UNREVIEWED), `Show ${(map.paths || []).length} career paths`))}
      ${section('Changed your mind?', `<div class="card"><p class="small">Switching sets a core goal and builds a new plan version. Your courses and results are kept.</p>
        <div class="filters" style="margin-top:8px;"><label class="sr-only" for="mba-goal">New goal</label><select id="mba-goal"></select><button class="btn btn-outline" id="mba-switch" disabled>Switch my goal</button></div><div id="mba-switched"></div></div>`)}`;
    view.querySelectorAll('[data-go]').forEach((b) => b.addEventListener('click', () => open(b.dataset.go)));
    const goals = (await api.listGoals(profile.programme_id)).goals.filter((g) => !g.legacy && ['Core', 'Higher Studies'].includes(g.family || 'Core'));
    const select = view.querySelector('#mba-goal');
    select.innerHTML = goals.map((g) => `<option value="${esc(g.goal_id)}">${esc(g.name)}</option>`).join('');
    view.querySelector('#mba-switch').disabled = !goals.length;
    on(view, '#mba-switch', async () => {
      state.profile = await api.selectStudent(sid, select.value);
      if (state.refreshPill) state.refreshPill();
      view.querySelector('#mba-switched').innerHTML = `<div class="alert alert-success small" style="margin-top:8px;">Your goal is now <strong>${esc(state.profile.goal_name)}</strong> (plan version ${esc(state.profile.plan_version)}). <a href="#plan">See the new plan →</a></div>`;
    });
  }

  // ---------------------------------------------------------------- 2. exams
  async function exams(view) {
    const data = await call('/api/mba/exams');
    const row = (label, value) => (value ? `<div class="criterion"><span class="muted">${label}</span><span>${readable(value)}</span></div>` : '');
    view.innerHTML = data.exams.map((e) => {
      const c = e.cycle;
      return `<div class="card" style="margin-bottom:12px;">
        <div class="flex-between"><h3>${esc(e.name)}${c ? ` ${esc(c.cycle)}` : ''}</h3><span class="pill-row">${checked(e)} ${link(e.official_url, 'official site')}</span></div>
        <p class="small muted">By ${esc(e.conducting_body)}</p>
        ${c ? row('Registration', [c.reg_open, c.reg_close].filter(Boolean).length === 2 ? `${c.reg_open} to ${c.reg_close}` : (c.reg_close ? `closes ${c.reg_close}` : '')) + row('Test', c.exam_dates) + row('Result', c.result_date) + row('Fee', c.fee)
          : '<p class="small">No dates, fee or pattern were collected: the official page could not be read. Use the official site.</p>'}
        ${row('Length', e.total_minutes ? `${e.total_minutes} minutes, ${e.total_questions} questions` : '')}
        ${row('Marking', e.marking_scheme)}${row('Who can apply', e.eligibility)}${row('Attempts', e.attempts_rule)}${row('Score', e.score_scale)}
        ${e.sections.length ? more(e.sections.map((s) => `<div class="criterion"><span>${esc(s.section)}</span><span>${esc(s.questions)} questions${s.minutes ? `, ${esc(s.minutes)} min` : ''}</span></div>`).join(''), 'Sections') : ''}
        <p class="small" style="margin-top:8px;">${link(e.source_url, 'Source for these facts')}${e.resources.filter((r) => String(r.type || '').toLowerCase().startsWith('official')).map((r) => ` · ${link(r.url, r.title)}`).join('')} · <button type="button" class="link-btn small" data-go="prepare">Study resources →</button></p>
      </div>`;
    }).join('');
    view.querySelectorAll('[data-go]').forEach((b) => b.addEventListener('click', () => open(b.dataset.go)));
  }

  // ---------------------------------------------------------------- 3. colleges
  async function colleges(view) {
    const saved = recall(scoreKey) || { category: 'GEN' };
    const num = (v) => (v === '' || v === undefined || v === null ? null : Number(v));
    const ask = (s) => call('/api/mba/colleges', { category: s.category, overall: num(s.overall), varc: num(s.varc), dilr: num(s.dilr), qa: num(s.qa) });
    const [first, docs] = await Promise.all([ask(saved), call(`/api/mba/checklist/${encodeURIComponent(sid)}?category=${encodeURIComponent(saved.category)}`)]);
    const kind = { meets: ['meets minimums', 'success'], below: ['below a minimum', 'error'], incomplete: ['add your percentiles', 'info'], no_minimum: ['no published minimum', 'neutral'] };
    const cards = (data) => data.programmes.map((p) => `<div class="card" style="margin-bottom:12px;">
        <div class="flex-between"><div><h4>${esc(p.institution)}</h4><p class="small muted">${esc(p.programme_name)} · ${esc(p.city)} · ${esc(p.duration_months)} months · ${esc(String(p.exams_accepted || '').replace(/MBA-EX-/g, ''))}</p></div>
          <span class="pill-row">${badge(...kind[p.status])} ${checked(p)}</span></div>
        <p class="small">${esc(p.status_text)}</p>
        ${p.minimums.length ? p.minimums.map((m) => `<div class="criterion"><span>${esc(m.metric)}: at least ${esc(m.minimum)}</span><span>${m.met === null ? '<span class="muted small">not entered</span>' : `yours ${esc(m.yours)} ${badge(m.met ? 'met' : 'below', m.met ? 'success' : 'error')}`}</span></div>`).join('') : ''}
        ${more(`${[['Work experience', p.work_ex_policy], ['Selection', p.selection_process], ['Last application date', p.application_deadline], ['Fees', p.fees]]
            .map(([k, v]) => `<div class="criterion"><span class="muted">${k}</span><span>${v ? readable(v) : 'not found on the official page'}</span></div>`).join('')}`, 'Fees, deadline and selection')}
        <p class="small" style="margin-top:8px;">${link(p.minimum_source_url, 'Source')} · ${link(p.official_url, 'Institute site')}</p>
      </div>`).join('');
    view.innerHTML = `
      <div class="card"><h3>Your CAT percentiles</h3><p class="small muted">Actual or from a recent full mock. Kept only in this browser.</p>
        <div class="grid grid-3" style="margin-top:8px;">
          <label class="small">Category<select id="c-category" style="width:100%;margin-top:4px;">${first.categories.map((c) => `<option ${c === first.category ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select></label>
          ${[['overall', 'Overall'], ['varc', 'VARC'], ['dilr', 'DILR'], ['qa', 'QA']].map(([k, label]) => field(`c-${k}`, label, `type="number" min="0" max="100" step="0.01" value="${esc(saved[k] ?? '')}"`)).join('')}
        </div>
        <p class="filters" style="margin-top:12px;"><button class="btn btn-primary" id="c-go">Compare</button></p></div>
      ${section('Colleges', `<div id="c-list">${cards(first)}</div>`, esc(first.note))}
      ${section('Application documents', `<div class="card">${(docs.items || []).map((d) => `<div class="criterion${doneScope(`mbadoc:${d.item_id}`)}"><span class="done-title">${esc(d.document)} <span class="small muted">(${esc(d.applies_to)})</span></span>${doneBtn(`mbadoc:${d.item_id}`, d.document)}</div>`).join('')}</div>`)}`;
    on(view, '#c-go', async () => {
      const s = { category: view.querySelector('#c-category').value };
      for (const k of ['overall', 'varc', 'dilr', 'qa']) {
        const v = view.querySelector(`#c-${k}`).value;
        if (v !== '' && !(Number(v) >= 0 && Number(v) <= 100)) throw new Error('Percentiles go from 0 to 100.');
        s[k] = v;
      }
      const data = await ask(s);
      remember(scoreKey, s);
      view.querySelector('#c-list').innerHTML = cards(data);
    });
  }

  // ---------------------------------------------------------------- 4. prepare
  async function prepare(view) {
    const diag = recall(diagKey);
    const [plan, band, resData, quizData] = await Promise.all([
      call('/api/mba/plan', { student_id: sid, branch, current_cgpa: cgpa, backlogs, free_hours_per_week: hours, total_weeks: 16, verbal_gap: !!(diag && diag.verbal_gap) }),
      call(`/api/mba/mocks/band/${encodeURIComponent(sid)}`),
      call('/api/mba/resources').catch(() => ({ resources: [], categories: [], learning_methods: [], note: '' })),
      call(`/api/mba/quiz/${encodeURIComponent(sid)}`).catch(() => ({ quizzes: [], note: '' }))
    ]);
    const allRes = resData.resources || [];
    const cats = resData.categories || [];
    const methods = resData.learning_methods || [];
    const renderResGrid = (cat) => {
      const list = cat === 'All' ? allRes : allRes.filter((r) => r.category === cat);
      return list.length ? grid(list.map(resourceCard)) : empty('No resources in this category yet.');
    };
    const week = (w, i) => {
      const key = `mbaweek:${w.week_number}`;
      const h = w.hours_budget;
      return `<details class="card${doneScope(key)}" style="margin-bottom:8px;" ${i === 0 ? 'open' : ''}>
        <summary class="flex-between" style="cursor:pointer;"><strong>Week ${esc(w.week_number)}: ${esc(w.phase_name)}</strong><span class="pill-row">${w.is_exam_week ? badge('semester exams', 'error') : ''}${doneBtn(key, `Week ${w.week_number}`)}</span></summary>
        ${w.alert ? `<p class="small" style="margin-top:8px;">${esc(w.alert)}</p>` : ''}
        <p class="small muted" style="margin-top:8px;">Courses ${esc(h.core_courses)} h · QA ${esc(h.qa)} h · DILR ${esc(h.dilr)} h · VARC ${esc(h.varc)} h · Mocks ${esc(h.mocks)} h</p>
        <ul style="margin:6px 0 0 18px;">${w.focus_goals.map((g) => `<li class="small">${esc(g)}</li>`).join('')}</ul></details>`;
    };
    view.innerHTML = `
      ${section('Aptitude check', `<div class="card"><p class="small">Up to 15 questions across QA, DILR and VARC. It finds your weakest section; it is not a percentile prediction.</p>
        <div id="d-area" style="margin-top:8px;"><button class="btn btn-primary" id="d-start">${diag ? 'Take it again' : 'Start the check'}</button>
        ${diag ? `<span class="small muted" style="margin-left:8px;">Last result: ${diag.verbal_gap ? 'verbal gap found' : 'no verbal gap'}</span>` : ''}</div></div>`)}
      ${section('Practice quizzes', (quizData.quizzes || []).length ? `<div class="grid grid-2">${quizData.quizzes.map((q) => `<div class="card">
          <div class="flex-between"><h4>${esc(q.title)}</h4><span class="pill-row">${badge(q.section, 'info')}${q.last_percent !== null ? badge(`last ${q.last_percent}%`, q.last_percent >= 60 ? 'success' : 'warning') : ''}</span></div>
          <p class="small muted">${esc(q.description)}</p>
          <p class="small">${esc(q.n_questions)} questions · about ${esc(q.minutes)} min${q.attempts ? ` · taken ${esc(q.attempts)}×, best ${esc(q.best_percent)}%` : ''}</p>
          <p class="filters"><button class="btn btn-primary btn-sm" data-quiz="${esc(q.id)}">${q.open_attempt_id ? 'Resume quiz' : (q.attempts ? 'Take it again' : 'Start quiz')}</button></p></div>`).join('')}</div>
        ${note(`Answers and full solutions appear after you submit, for every question, right or wrong. ${esc(quizData.note || '')}`)}
        <div id="q-history"></div>` : empty('No quizzes are loaded.'), 'Scored after you submit; kept to track your progress')}
      ${section('Study resources', allRes.length ? `<div class="filters" id="r-filters" style="margin-bottom:10px;">
        <button type="button" class="btn btn-primary btn-sm" data-cat="All">All (${allRes.length})</button>
        ${cats.map((c) => `<button type="button" class="btn btn-outline btn-sm" data-cat="${esc(c)}">${esc(c)} (${allRes.filter((r) => r.category === c).length})</button>`).join('')}
      </div><div id="r-grid">${renderResGrid('All')}</div>${resData.note ? note(esc(resData.note)) : ''}` : empty('No MBA study resources loaded.'), 'QA, DILR, VARC, XAT Decision Making & WAT/PI')}
      ${methods.length ? section('Study methods', more(grid(methods.map((m) => `<div class="card"><h4>${esc(m.name)}</h4><p class="small muted">${esc(m.when_to_use || '')}</p><p class="small">${esc(m.how || '')}</p></div>`)), `Show ${methods.length} study methods`)) : ''}
      ${section('Your next 16 weeks', `${plan.weekly_schedule.slice(0, 4).map(week).join('')}
        ${more(plan.weekly_schedule.slice(4).map((w) => week(w, 1)).join(''), `Weeks 5 to ${plan.weekly_schedule.length}`)}`,
        diag && diag.verbal_gap ? 'Extra verbal time, from your last check' : 'Study hours drop in mid-sem and end-sem weeks')}
      ${section('Full mocks', `<div class="card"><p class="small">${band.calibrated ? `Your recent range: <strong>${esc(band.band_str)}</strong>` : `${esc(band.mocks_completed || 0)} of 2 mocks logged. A range appears after two.`}</p>
        <div class="grid grid-3" style="margin-top:8px;">${field('m-name', 'Mock name')}${field('m-score', 'Raw score', 'type="number"')}${field('m-pct', 'Percentile', 'type="number" min="0" max="100" step="0.01"')}</div>
        <p class="filters" style="margin-top:12px;"><button class="btn btn-outline" id="m-save">Log mock</button></p></div>`)}
      ${note(`Practice questions and weekly goals: ${UNREVIEWED}`)}`;

    view.querySelectorAll('#r-filters [data-cat]').forEach((b) => b.addEventListener('click', () => {
      view.querySelectorAll('#r-filters [data-cat]').forEach((x) => {
        x.classList.toggle('btn-primary', x === b);
        x.classList.toggle('btn-outline', x !== b);
      });
      view.querySelector('#r-grid').innerHTML = renderResGrid(b.dataset.cat);
    }));

    const box = view.querySelector('#d-area');
    const question = (data) => {
      if (data.completed) {
        remember(diagKey, { verbal_gap: !!data.verbal_gap_detected });
        box.innerHTML = `<div class="alert alert-success small"><strong>Done.</strong> ${esc(data.overall_accuracy)}% correct over ${esc(data.total_questions_taken)} questions. ${data.verbal_gap_detected ? 'Verbal is your gap.' : 'No verbal gap.'} ${esc(data.indicative_level_range || '')}</div>
          <p class="filters" style="margin-top:8px;"><button class="btn btn-primary btn-sm" id="d-plan">Update my weeks</button></p>`;
        on(box, '#d-plan', load);
        return;
      }
      const q = data.next_question;
      if (!q) { box.innerHTML = empty('No more questions in this check.'); return; }
      box.innerHTML = `<div class="q-card"><div class="pill-row"><span class="chip">${esc(q.section)}</span><span class="chip">${esc(q.topic)}</span></div><p class="stem">${esc(q.stem)}</p>
        <div class="filters">${q.option_a ? ['a', 'b', 'c', 'd'].filter((k) => q[`option_${k}`]).map((k) => `<button class="btn btn-outline btn-sm" data-answer="${k}">${k.toUpperCase()}) ${esc(q[`option_${k}`])}</button>`).join('')
          : '<input id="d-num" aria-label="Your answer"><button class="btn btn-primary btn-sm" data-answer="">Submit</button>'}</div></div>`;
      on(box, '[data-answer]', async (el) => {
        const answer = el.dataset.answer || box.querySelector('#d-num').value.trim();
        if (!answer) throw new Error('Type an answer first.');
        question(await call('/api/mba/diagnostic/answer', { session_id: data.session_id, question_id: q.id, user_answer: answer }));
      });
    };
    on(view, '[data-quiz]', async (el) => runQuiz(view, el.dataset.quiz));
    quizHistory(view.querySelector('#q-history'));
    on(view, '#d-start', async () => question(await call('/api/mba/diagnostic/start', { student_id: sid, exam_id: 'MBA-EX-CAT' })));
    on(view, '#m-save', async () => {
      const raw = view.querySelector('#m-pct').value;
      const pct = Number(raw);
      if (raw === '' || !(pct >= 0 && pct <= 100)) throw new Error('Enter a percentile from 0 to 100.');
      await call('/api/mba/mocks/record', { student_id: sid, exam_id: 'MBA-EX-CAT', mock_name: view.querySelector('#m-name').value || 'Mock', raw_score: Number(view.querySelector('#m-score').value) || 0, percentile: pct });
      await load();
    });
  }

  // ---------------------------------------------------------------- practice quizzes (inside step 4)
  const quizKey = (attemptId) => `ebuddy_mbaquiz_${sid}_${attemptId}`;
  const clock = (sec) => `${Math.floor(sec / 60)} min ${String(sec % 60).padStart(2, '0')} s`;

  // a shared passage, table or puzzle is shown once above the questions that use it
  function context(text) {
    if (!text) return '';
    const rows = text.split('\n');
    const tableRows = rows.filter((r) => r.includes(' | '));
    if (tableRows.length >= 2) {
      const cells = tableRows.map((r) => r.split(' | ').map((c) => c.trim()));
      const lead = rows.filter((r) => !r.includes(' | ')).join(' ');
      return `<div class="card" style="margin-bottom:8px;">${lead ? `<p class="small"><strong>${esc(lead)}</strong></p>` : ''}
        <div style="overflow-x:auto;"><table class="table"><thead><tr>${cells[0].map((c) => `<th>${esc(c)}</th>`).join('')}</tr></thead>
        <tbody>${cells.slice(1).map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody></table></div></div>`;
    }
    return `<div class="card" style="margin-bottom:8px;"><p class="small" style="white-space:pre-line;">${esc(text)}</p></div>`;
  }

  async function quizHistory(box) {
    if (!box) return;
    try {
      const h = await call(`/api/mba/quiz/${encodeURIComponent(sid)}/history`);
      if (!h.attempts.length) return;
      box.innerHTML = more(h.attempts.slice(0, 15).map((a) => `<div class="criterion"><span>${esc(a.title)} · ${esc(new Date(a.submitted_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' }))}</span>
        <span class="pill-row">${esc(a.score)} / ${esc(a.total)} (${esc(a.percent)}%) <button class="btn btn-outline btn-sm" data-review="${esc(a.attempt_id)}">Review</button></span></div>`).join(''), `Your quiz attempts (${h.attempts.length})`);
      on(box, '[data-review]', async (el) => showResult(box.closest('#mba-body > div') || body, await call(`/api/mba/quiz/${encodeURIComponent(sid)}/attempts/${el.dataset.review}`)));
    } catch (e) { /* history is optional */ }
  }

  async function runQuiz(view, quizId) {
    const attempt = await call(`/api/mba/quiz/${encodeURIComponent(sid)}/${encodeURIComponent(quizId)}/start`, {});
    const answers = recall(quizKey(attempt.attempt_id)) || {};
    const qs = attempt.questions;
    let lastGroup = null;
    const field_ = (q, i) => {
      const head = q.group && q.group !== lastGroup ? context(q.context) : '';
      lastGroup = q.group || null;
      const input = q.type === 'mcq'
        ? Object.entries(q.options).map(([k, v]) => `<label class="small" style="display:block;margin:4px 0;"><input type="radio" name="q-${esc(q.id)}" value="${k}" ${answers[q.id] === k ? 'checked' : ''}> <strong>${k}.</strong> ${esc(v)}</label>`).join('')
        : `<input type="text" inputmode="decimal" name="q-${esc(q.id)}" value="${esc(answers[q.id] || '')}" placeholder="Type your answer (a number)" aria-label="Answer to question ${i + 1}" style="max-width:260px;">`;
      return `${head}<div class="q-card"><div class="pill-row"><span class="chip">Question ${i + 1}</span><span class="chip">${esc(q.topic)}</span></div><p class="stem" style="white-space:pre-line;">${esc(q.stem)}</p>${input}</div>`;
    };
    view.innerHTML = `<p class="filters"><button class="btn btn-outline btn-sm" id="q-back">← Back to Prepare</button><span class="small muted">${esc(attempt.title)} · about ${esc(attempt.minutes)} min. No answers or solutions are shown until you submit.</span></p>
      ${qs.map(field_).join('')}
      <div class="card"><p class="small" id="q-count"></p><p class="filters"><button class="btn btn-primary" id="q-submit">Submit and see solutions</button></p>${note(esc(attempt.note))}</div>`;
    const count = () => { view.querySelector('#q-count').textContent = `${Object.values(answers).filter((a) => String(a).trim()).length} of ${qs.length} answered. You can submit with questions left blank.`; };
    count();
    view.querySelectorAll('input[type=radio], input[type=text]').forEach((el) => el.addEventListener('input', () => {
      answers[el.name.slice(2)] = el.value; remember(quizKey(attempt.attempt_id), answers); count();
    }));
    view.querySelector('#q-back').addEventListener('click', () => load());
    on(view, '#q-submit', async () => {
      const done = Object.values(answers).filter((a) => String(a).trim()).length;
      if (done < qs.length && !window.confirm(`${qs.length - done} question(s) are blank. Submit anyway?`)) return;
      const result = await call(`/api/mba/quiz/${encodeURIComponent(sid)}/attempts/${attempt.attempt_id}/submit`, { answers });
      try { localStorage.removeItem(quizKey(attempt.attempt_id)); } catch (e) { /* storage blocked */ }
      showResult(view, result);
    });
  }

  // score first, then EVERY question with the right answer and its solution, whether it was answered correctly or not
  function showResult(view, r) {
    const bar = (c, t) => `<div class="progress" style="margin-top:4px;"><span style="width:${t ? Math.round(100 * c / t) : 0}%"></span></div>`;
    let lastGroup = null;
    const card = (q, i) => {
      const head = q.group && q.group !== lastGroup ? context(q.context) : '';
      lastGroup = q.group || null;
      const kind = { correct: 'success', wrong: 'error', skipped: 'neutral' }[q.status];
      const yours = q.status === 'skipped' ? 'not answered' : (q.type === 'mcq' ? `${q.your_answer}${q.your_answer_text ? `. ${q.your_answer_text}` : ''}` : q.your_answer);
      const right = q.type === 'mcq' ? `${q.correct_answer}. ${q.correct_answer_text}` : q.correct_answer;
      const opts = q.type === 'mcq' ? `<div class="small muted">${Object.entries(q.options).map(([k, v]) => `${k}. ${esc(v)}`).join(' &nbsp;·&nbsp; ')}</div>` : '';
      return `${head}<div class="q-card"><div class="pill-row"><span class="chip">Question ${i + 1}</span><span class="chip">${esc(q.topic)}</span>${badge(q.status === 'correct' ? 'Correct' : (q.status === 'wrong' ? 'Wrong' : 'Not answered'), kind)}</div>
        <p class="stem" style="white-space:pre-line;">${esc(q.stem)}</p>${opts}
        <div class="criterion" style="margin-top:8px;"><span>Your answer</span><span>${esc(yours)}</span></div>
        <div class="criterion"><span>Correct answer</span><span><strong>${esc(right)}</strong></span></div>
        <div class="alert alert-info small" style="margin-top:8px;"><strong>Solution.</strong> ${esc(q.solution)}</div></div>`;
    };
    view.innerHTML = `<p class="filters"><button class="btn btn-outline btn-sm" id="q-back">← Back to Prepare</button></p>
      <div class="card"><h3>${esc(r.title)}</h3>
        <div class="stat-row">${stat('Score', `${esc(r.score)} / ${esc(r.total)}`, `${esc(r.percent)}%`)}${stat('Correct', esc(r.correct))}${stat('Wrong', esc(r.wrong))}${stat('Not answered', esc(r.skipped))}${stat('Time', clock(r.seconds_taken))}</div>
        <h4 style="margin-top:12px;">By topic</h4>${r.by_topic.map((t) => `<div class="small"><div class="flex-between"><span>${esc(t.topic)}</span><span>${esc(t.correct)} / ${esc(t.total)}</span></div>${bar(t.correct, t.total)}</div>`).join('')}
        ${note(esc(r.note))}
        <p class="filters"><button class="btn btn-primary btn-sm" id="q-again">Take it again</button><a class="btn btn-outline btn-sm" href="#progress">See my progress</a></p></div>
      ${section('Answers and solutions', `<p class="small muted">Shown for every question, whether you got it right or not.</p>${r.review.map(card).join('')}`)}`;
    view.querySelector('#q-back').addEventListener('click', () => load());
    on(view, '#q-again', async () => runQuiz(view, r.quiz_id));
  }

  // ---------------------------------------------------------------- 5. interview
  async function interview(view) {
    const [data, resData] = await Promise.all([
      call(`/api/mba/interview/topics?branch=${branch}`),
      call('/api/mba/resources').catch(() => ({ resources: [] }))
    ]);
    const watPiRes = (resData.resources || []).filter((r) => r.category === 'WAT & PI' || r.category === 'Decision Making & GK');
    const questions = (list, text = (q) => q.question) => (list || []).map((q) => `<div class="card${doneScope(`pi:${q.id}`)}" style="margin-bottom:8px;">
      <div class="done-row"><span class="done-title">${esc(text(q))}</span>${doneBtn(`pi:${q.id}`, 'Interview question')}</div>
      ${q.what_good_looks_like ? more(`<span class="small muted">${esc(q.what_good_looks_like)}</span>`, 'What a good answer does') : ''}</div>`).join('') || empty('None yet.');
    view.innerHTML = `
      ${section('Your story', `<div class="card">
        <label class="small">Prompt<select id="s-kind" style="width:100%;margin-top:4px;"><option value="why_mba">Why an MBA after engineering?</option><option value="why_not_core">Why not stay in core?</option><option value="project_story">A project and what it changed</option></select></label>
        ${area('s-text', 'Your draft', 6)}<p class="filters" style="margin-top:8px;"><button class="btn btn-primary" id="s-go">Get feedback</button></p><div id="s-out"></div></div>`, 'You write it; the buddy only scores and asks')}
      ${section('Check your profile', `<div class="card">${grid([area('p-projects', 'Projects (one per line)'), area('p-roles', 'Positions of responsibility (one per line)'), field('p-intern', 'Internship, if any'), field('p-weeks', 'Internship length in weeks', 'type="number" min="0"'), area('p-extra', 'Extracurriculars (one per line)'), field('p-work', 'Work-experience plan')])}
        <p class="filters" style="margin-top:8px;"><button class="btn btn-outline" id="p-go">Check my profile</button></p><div id="p-out"></div></div>`)}
      ${section('Questions to practise', `<h4>From your branch</h4>${questions(data.branch_questions)}<h4 style="margin-top:12px;">General</h4>${more(questions(data.general_questions), `Show ${(data.general_questions || []).length} questions`)}
        <h4 style="margin-top:12px;">Writing topics</h4>${more(questions(data.wat_topics), `Show ${(data.wat_topics || []).length} topics`)}${note(UNREVIEWED)}`)}
      ${watPiRes.length ? section('Reading & prep resources', grid(watPiRes.map(resourceCard)), 'Business fundamentals, policy GK & case studies') : ''}`;
    on(view, '#s-go', async () => {
      const text = view.querySelector('#s-text').value.trim();
      if (text.length < 10) throw new Error('Write a few sentences first.');
      const d = await call('/api/mba/story/evaluate', { student_id: sid, kind: view.querySelector('#s-kind').value, text, branch });
      view.querySelector('#s-out').innerHTML = `<div style="margin-top:8px;"><strong>${esc(d.total_score)} / ${esc(d.max_score)}</strong>
        ${Object.entries(d.scores || {}).map(([k, v]) => `<div class="criterion"><span>${esc(k)}</span><span>${esc(v)} / 4</span></div>`).join('')}
        <p class="small" style="margin-top:8px;">Answer these in your next draft:</p><ul style="margin-left:18px;">${(d.probing_questions || []).map((q) => `<li class="small">${esc(q)}</li>`).join('')}</ul>${note(esc(d.coaching_notice))}</div>`;
    });
    on(view, '#p-go', async () => {
      const v = (id) => view.querySelector(id).value.trim();
      const d = await call('/api/mba/profile-audit', { student_id: sid, branch, cgpa, backlogs,
        projects: lines(v('#p-projects')).map((title) => ({ title })),
        internships: v('#p-intern') ? [{ title: v('#p-intern'), duration_weeks: parseInt(v('#p-weeks'), 10) || 0 }] : [],
        leadership_roles: lines(v('#p-roles')), extracurriculars: lines(v('#p-extra')), work_ex_plan: v('#p-work') || null });
      view.querySelector('#p-out').innerHTML = `<div style="margin-top:8px;"><strong>${esc(d.total_score)} / ${esc(d.max_score)}</strong> ${badge(d.tier, 'info')}
        ${Object.entries(d.criteria_scores || {}).map(([k, c]) => `<div class="criterion"><span>${esc(k)}: ${esc(c.benchmark)}</span><span>${esc(c.level)} / 4</span></div>`).join('')}
        ${(d.recommended_actions || []).length ? `<p class="small" style="margin-top:8px;">What would raise it:</p><ul style="margin-left:18px;">${d.recommended_actions.map((a) => `<li class="small">${esc(a.action)}</li>`).join('')}</ul>` : ''}
        ${note('Scored only from your CGPA, backlogs and what you typed; not saved to your profile.')}</div>`;
    });
  }
}
