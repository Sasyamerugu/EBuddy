import { api } from '../api/client.js';
import { celebrateClearedCatchUps } from '../buddy.js';
import { codeLabel, skillName, plainText, intentLabel, plural, proposalLabel, proposalWhy, esc, badge, skill, needStudent, errorBox, md, link, codeWarning, courseNotes, pageHeader, section, stat, stackBar, tabs, wireTabs, empty, doneBtn, doneScope, itemTitle, repeatLabels, wsPart, renderAdaptiveTierBadge, renderAdaptiveOfferCard, renderActiveRevisionBanner, wireAdaptiveActions } from '../ui.js';
import { registerPlanTwins } from '../tracker.js';
import { revealWs, pathwayLink } from '../workspace.js';

const PROPOSAL_STATUS = { ineligible_explanation: 'not open yet', pending_student_approval: 'your choice' };
const TYPE_LABEL = { course: 'Course', remediation: 'Catch-up', exercise: 'Practice', resource: 'Resource', milestone: 'Milestone', track_phase: 'Track step' };

const itemRow = (it, rep = {}) => {
  const r = it.reason || {};
  // printed code (display_code), not the internal id: ML4L001_CORE / ML4L001_ELEC are both printed as ML4L001
  const code = it.display_code || it.course_id;
  const title = (it.item_type === 'course' ? plainText(it.title || '') : itemTitle(it)) + (rep[it.item_id] || '');
  const rules = (r.rule_compliance || []).map((x) => `<li>${esc(plainText(x))}</li>`).join('');
  const warn = (r.rule_compliance || []).some((x) => x.includes('WARNING'));
  const dk = `plan:${it.item_id}`;
  const movedUp = String(it.item_id || '').startsWith('ITEM_TRACKRES_PF_') || r.intent === 'Pulled forward from next week';
  return `<details class="item-row${doneScope(dk)}"><summary>
      <span class="lhs"><span class="type-dot ${esc(it.item_type)}" aria-hidden="true"></span>
        ${it.item_type === 'course' && code ? `<span class="code">${esc(code)}</span>` : `<span class="chip">${esc(TYPE_LABEL[it.item_type] || it.item_type)}</span>`}
        <strong>${esc(title)}</strong>
        ${movedUp ? badge('moved up', 'info') : ''} ${warn ? badge('check this', 'warning') : ''} ${it.planning_status === 'beyond_horizon' ? badge('does not fit before Semester 8', 'error') : ''}</span>
      <span class="rhs">${it.credits ? `<span>${it.credits} cr</span>` : ''}${it.prep_hours_weekly != null && it.planning_status === 'current' ? `<span>${it.prep_hours_weekly} h/wk</span>` : ''}${doneBtn(dk, title)}<span class="chev" aria-hidden="true">▾</span></span>
      ${it.item_type === 'course' ? codeWarning(it.course_notes) : ''}</summary>
    <div class="why">${it.item_type === 'course' ? courseNotes(it.course_notes) : ''}
      ${r.intent ? `<div class="eyebrow" style="margin-bottom:4px;">${esc(intentLabel(r.intent))}</div>` : ''}<strong>Why this is here:</strong> ${esc(plainText(r.why_this || ''))}
      ${(r.target_skills || []).length ? `<div class="pill-row" style="margin-top:8px;">${r.target_skills.map((s) => `<span class="chip">${skill(s)}</span>`).join('')}</div>` : ''}
      ${(r.prerequisite_for || []).length ? `<div style="margin-top:8px;">Unlocks: ${esc(r.prerequisite_for.join(', '))}</div>` : ''}
      ${rules ? `<details style="margin-top:8px;"><summary class="small">Rules this follows</summary><ul style="margin:4px 0 0 20px;">${rules}</ul></details>` : ''}${it.url ? `<div style="margin-top:8px;">${link(it.url, 'Open resource')}</div>` : ''}</div></details>`;
};

function semesterBlock(s) {
  // only the current semester is open by default; later semesters are one click away
  return `<div class="tl-sem${s.is_current ? ' current' : ''}" id="sem-${s.semester_number}">
    <details class="sem-block ${s.is_current ? 'current' : ''}" ${s.is_current ? 'open' : ''}>
      <summary class="sem-head"><h4>Semester ${s.semester_number} ${s.is_current ? badge('now', 'info') : ''}</h4>
        <span class="small muted">${plural(s.courses.length, 'course')} · ${s.credits} credits <span class="chev" aria-hidden="true">▾</span></span></summary>
      ${s.remediation.length ? `<div class="group-label">Catch up first</div>${(() => { const rep = repeatLabels(s.remediation); return s.remediation.map((it) => itemRow(it, rep)).join(''); })()}` : ''}
      ${s.courses.length ? `<div class="group-label">Courses</div>${s.courses.map((it) => itemRow(it)).join('')}` : ''}
      ${s.practice.length ? `<details class="item-row"><summary><span class="lhs"><span class="type-dot practice"></span><span class="chip">Practice</span> <strong>${plural(s.practice.length, 'practice set')}</strong></span><span class="rhs"><span class="chev">▾</span></span></summary>${(() => { const rep = repeatLabels(s.practice); return s.practice.map((it) => itemRow(it, rep)).join(''); })()}</details>` : ''}
    </details></div>`;
}

// Career goal view: the "For your goal" steps of each semester, laid out like the academic semesters
function goalSemesterBlock(s) {
  return `<div class="tl-sem${s.is_current ? ' current' : ''}" id="gsem-${s.semester_number}">
    <details class="sem-block ${s.is_current ? 'current' : ''}" ${s.is_current ? 'open' : ''}>
      <summary class="sem-head"><h4>Semester ${s.semester_number} ${s.is_current ? badge('now', 'info') : ''}</h4>
        <span class="small muted">${plural(s.goal_items.length, 'goal step')} <span class="chev" aria-hidden="true">▾</span></span></summary>
      <div class="group-label">For your goal</div>${s.goal_items.map((it) => itemRow(it)).join('')}
    </details></div>`;
}
function goalSemestersHtml(p) {
  const sems = p.semesters.filter((s) => s.goal_items.length);
  if (!sems.length) return '';
  return section('Your goal, semester by semester', `
    <div class="sem-strip">${sems.map((s) => `<a class="sem-chip${s.is_current ? ' current' : ''}" href="#plan" data-gsem="${s.semester_number}">
      <div class="t">Semester ${s.semester_number}${s.is_current ? ' · now' : ''}</div><div class="v">${plural(s.goal_items.length, 'goal step')}</div></a>`).join('')}</div>
    <div class="timeline">${sems.map(goalSemesterBlock).join('')}</div>`, 'tap a semester to open it');
}

// ------------------------------------------------------------------ "what if I had more time?" slider
// Drag to see how much of the career track fits before graduation. Previews are built in memory; nothing is saved
// until the student presses "Use … h a week".
const savedHours = (h) => (h.weekly_hours_cap != null ? Number(h.weekly_hours_cap) : null);
function hoursTryHtml(tr, h) {
  const start = Math.round(savedHours(h) ?? 15);
  return `<div class="card hours-try" id="hours-try">
    <div class="flex-between"><label for="hrs" class="hrs-label">What if I had more time? <span class="muted small">Drag to try, nothing is saved</span></label>
      <strong class="hrs-val" id="hrs-val">${start} h a week</strong></div>
    <input type="range" id="hrs" min="2" max="60" step="1" value="${start}" aria-valuetext="${start} hours a week">
    <div class="hrs-scale small muted" aria-hidden="true"><span>2 h</span><span>20 h</span><span>40 h</span><span>60 h</span></div>
    <div id="hrs-out" aria-live="polite"><div class="small muted">Working it out…</div></div>
    <div class="filters" id="hrs-actions" hidden></div>
  </div>`;
}
function hoursResult(r) {
  if (!r.steps_open) return `<p class="small">Every step of this track is already proven. Nice work.</p>`;
  const all = r.steps_fit === r.steps_open;
  const pct = Math.round((100 * r.steps_fit) / r.steps_open);
  return `<p class="hrs-head"><strong>${all ? 'Everything fits' : `${r.steps_fit} of ${r.steps_open} steps fit`}</strong> before you graduate at ${r.weekly_hours} h a week.</p>
    <div class="progress hrs-meter" aria-hidden="true"><span style="width:${pct}%"></span></div>
    <div class="hrs-steps">${r.schedule.filter((x) => !x.done).map((x) => {
      const fits = x.status !== 'beyond_horizon';
      const when = fits ? `Sem ${x.start_semester}${x.end_semester && x.end_semester !== x.start_semester ? '-' + x.end_semester : ''}` : 'after Sem 8';
      return `<span class="hrs-step ${fits ? 'fits' : 'no'}"><b>${fits ? '✓' : '·'}</b> ${esc(x.name)} <small>${when}</small></span>`; }).join('')}</div>
    <p class="small muted" style="margin-top:8px;">Your courses always come first; the hours left over go to your goal.</p>`;
}
function wireHoursTry(body, state, h, reload) {
  const range = body.querySelector('#hrs'); if (!range) return;
  const out = body.querySelector('#hrs-out'), val = body.querySelector('#hrs-val'), act = body.querySelector('#hrs-actions');
  const saved = savedHours(h);
  let seq = 0, timer = 0;
  const run = async () => {
    const hours = Number(range.value), my = ++seq;
    try {
      const r = await api.previewWeeklyHours(state.studentId, hours);
      if (my !== seq) return;  // a newer drag position already asked
      out.innerHTML = hoursResult(r);
    } catch (err) { if (my === seq) out.innerHTML = errorBox(err); }
    const changed = saved == null || Math.round(saved) !== hours;
    act.hidden = !changed;
    act.innerHTML = changed ? `<button class="btn btn-primary btn-sm" id="hrs-save">Use ${hours} h a week</button>
      ${saved != null ? `<button class="btn btn-outline btn-sm" id="hrs-reset">Back to ${Math.round(saved)} h</button>` : ''}` : '';
    const sv = act.querySelector('#hrs-save'), rs = act.querySelector('#hrs-reset');
    if (sv) sv.addEventListener('click', async () => {
      sv.disabled = true; sv.textContent = 'Updating your plan…';
      try { await api.setWeeklyHours(state.studentId, hours); reload(); } catch (err) { act.insertAdjacentHTML('beforeend', errorBox(err)); sv.disabled = false; }
    });
    if (rs) rs.addEventListener('click', () => { range.value = Math.round(saved); range.dispatchEvent(new Event('input')); });
  };
  range.addEventListener('input', () => {
    val.textContent = `${range.value} h a week`;
    range.setAttribute('aria-valuetext', `${range.value} hours a week`);
    range.style.setProperty('--fill', `${((range.value - range.min) / (range.max - range.min)) * 100}%`);
    clearTimeout(timer); timer = setTimeout(run, 120);
  });
  range.dispatchEvent(new Event('input'));
}

// ------------------------------------------------------------------ rule checks, always in view
// PS 2.3: every plan must be verifiable against every constraint. One chip per check, so the student (and a reviewer)
// sees in a glance what the plan was checked against; a chip opens the full message under Plan details.
const CHECK_NAMES = {
  course_existence: 'Every course is in the catalogue', resource_existence: 'Every resource exists',
  prerequisites: 'Prerequisites in order', no_duplicate_mastery: 'Nothing you have mastered repeats',
  student_credit_cap: 'Your own credit cap', student_weekly_hours: 'Fits your weekly hours',
  semester_offering: 'Offered in that semester', student_not_together: 'Kept apart as you asked',
  RULE_SEM_CREDIT_CAP_REGULAR: 'Semester credit cap', RULE_SEM_CREDIT_CAP_PROBATION: 'Probation credit cap',
  RULE_MINOR_ELIGIBILITY: 'Minor eligibility', RULE_ONLINE_CREDIT_NPTEL: 'Online (NPTEL) credit limit',
};
const checkName = (n) => CHECK_NAMES[n] || codeLabel(n);

function ruleStrip(v) {
  const checks = v.checks || [];
  if (!checks.length) return '';
  const failed = checks.filter((c) => !c.passed && c.severity === 'error').length;
  const kind = (c) => (c.passed ? 'pass' : (c.severity === 'error' ? 'fail' : 'warn'));
  const mark = { pass: '✓', warn: '!', fail: '✕' };
  return `<div class="rule-strip">
    <p class="rs-head"><strong>${failed ? `${plural(failed, 'rule')} broken` : 'Every rule checked'}</strong>
      <span class="small muted">${plural(checks.length, 'check')} run on this plan · tap one for the detail</span></p>
    <ul class="rs-list">${checks.map((c) => `<li><button type="button" class="rs-chip ${kind(c)}" data-chk="${esc(c.check_name)}" title="${esc(plainText(c.message))}">
      <span class="rs-mark" aria-hidden="true">${mark[kind(c)]}</span>${esc(checkName(c.check_name))}<span class="sr-only">: ${c.passed ? 'passed' : 'not passed'}</span></button></li>`).join('')}</ul>
  </div>`;
}

// ------------------------------------------------------------------ adapt: the same student, two quiz outcomes
// PS "Demonstrating adaptation": the same persona's plan after a strong versus a weak mid-semester quiz.
// The comparison is a preview (nothing saved); applying one stores the score as evidence and makes a new plan version.
function adaptHtml(es) {
  const skills = (es.skills || []).filter((x) => x.skill_id);
  return `<div class="adapt" id="adapt-sec">
    <form class="adapt-ask" id="adapt-form">
      <label class="adapt-field"><span class="eyebrow">Quiz on</span>
        <select id="adapt-skill">${skills.length ? '' : '<option value="">A skill your goal needs</option>'}${skills.map((x) => `<option value="${esc(x.skill_id)}">${esc(x.skill_name)}${x.estimated_level != null ? ` · you ${Math.round(x.estimated_level)} / needs ${x.target_level ?? '?'}` : ' · not tested yet'}</option>`).join('')}</select></label>
      <label class="adapt-field adapt-num"><span class="eyebrow">Weak score</span><input id="adapt-weak" type="number" min="0" max="39" value="28" inputmode="numeric"></label>
      <label class="adapt-field adapt-num"><span class="eyebrow">Strong score</span><input id="adapt-strong" type="number" min="85" max="100" value="92" inputmode="numeric"></label>
      <button class="btn btn-primary" type="submit">Show both futures</button>
    </form>
    <div id="adapt-out" aria-live="polite"><p class="adapt-empty">Pick a skill and see how your plan would change after a weak or a strong mid-semester quiz. Nothing is saved until you choose one.</p></div>
  </div>`;
}

function because(why) {
  // lead with the first sentence, minus any bracketed scoring; the whole reason stays one tap away
  const cut = why.search(/\.(\s|$)/);
  let lead = cut > 0 ? why.slice(0, cut + 1) : why;
  const br = lead.indexOf(' (');
  if (br > 24) lead = `${lead.slice(0, br)}.`;
  return `<p><span class="fut-because">Because</span> ${esc(lead)}</p>${lead !== why ? `<details class="fut-more"><summary>Full reason</summary><p>${esc(why)}</p></details>` : ''}`;
}

function futureCol(c, b) {
  const tone = b.kind === 'weak' ? 'weak' : 'strong';
  const rows = (list, sign) => (list || []).map((x) => `<li class="fut-row ${sign === '+' ? 'add' : 'drop'}">
      <span class="fut-sign" aria-label="${sign === '+' ? 'added' : 'removed'}">${sign === '+' ? '+' : '−'}</span>
      <div><strong>${esc(plainText(x.item))}</strong>${x.semester ? ` <span class="fut-sem">Sem ${esc(x.semester)}</span>` : ''}
      ${x.why ? because(plainText(x.why)) : ''}</div></li>`).join('');
  const changes = (b.added || []).length + (b.removed || []).length;
  const t = b.this_semester;
  return `<article class="fut ${tone}">
    <header class="fut-head"><span class="fut-tag">${tone === 'weak' ? 'If it goes badly' : 'If it goes well'}</span>
      <strong class="fut-score">${esc(b.score)}%</strong>
      <span class="fut-level">${esc(c.skill_name)} level → ${esc(b.level_after ?? 'not assessed')}${c.target_level ? ` <span class="muted">(goal needs ${esc(c.target_level)})</span>` : ''}</span></header>
    <div class="fut-flags">${b.meets_target ? '<span class="fut-flag ok">✓ Meets the goal</span>' : ''}${b.needs_remediation ? '<span class="fut-flag cu">+ Catch-up added</span>' : ''}${b.validation_passed === false ? '<span class="fut-flag bad">✕ Breaks a rule</span>' : '<span class="fut-flag ok">✓ Every rule still holds</span>'}</div>
    ${changes ? `<ul class="fut-rows">${rows(b.added, '+')}${rows(b.removed, '-')}</ul>` : '<p class="fut-none">Nothing in your plan changes.</p>'}
    <p class="fut-load">This semester: ${esc(t.credits)} course credits · ${esc(t.practice_items)} practice items · ${esc(t.extra_study_hours)} h practice and catch-up</p>
    <button class="btn btn-outline btn-sm fut-apply" type="button" data-apply="${esc(b.kind)}">This happened: update my plan</button>
  </article>`;
}

export function renderPlan(container, state) {
  if (!state.studentId) return needStudent(container);
  container.innerHTML = `<div class="screen-card"><div id="plan-body" class="loading-state">Loading validated roadmap…</div></div>`;
  load();

  async function load(flash = '') {
    const body = document.getElementById('plan-body');
    try {
      const [p, props] = await Promise.all([api.getPlanV2(state.studentId), api.getProposals(state.studentId).catch(() => ({ proposals: [] }))]);
      registerPlanTwins(p);
      const v = p.validation || { passed: true, checks: [] };
      const h = p.horizon || {}; const wb = h.weekly_budget || {}; const tr = h.track;
      const es = p.evidence_summary || { skills: [] };
      const cur = p.semesters.find((s) => s.is_current) || p.semesters[0];

      const trackHtml = tr ? `<div style="overflow-x:auto;"><table class="table"><thead><tr><th>Step</th><th>Status</th><th>Hours</th><th>When</th><th>Skills needed</th></tr></thead><tbody>
          ${tr.phase_status.map((ph) => { const sc = (tr.schedule || []).find((x) => x.phase_id === ph.phase_id);
            const adBadge = ph.adaptive_status === 'revision' ? badge('Revision', 'warning') : (ph.adaptive_status === 'on_hold' ? badge('On hold', 'neutral') : '');
            return `<tr class="${doneScope(`track:${ph.phase_id}`)}"><td><div class="done-row"><span class="done-title">${ph.order}. ${esc(ph.name)}</span>${doneBtn(`track:${ph.phase_id}`, ph.name)}</div></td><td>${badge(ph.status.replace('_', ' '), ph.status === 'demonstrated' ? 'success' : (ph.status === 'in_progress' ? 'info' : 'neutral'))} ${adBadge}</td>
              <td>${sc ? sc.est_hours : '-'}</td><td>${sc ? (sc.status === 'beyond_horizon' ? badge('does not fit by Sem 8', 'error') : `Sem ${sc.start_semester}${sc.end_semester !== sc.start_semester ? '-' + sc.end_semester : ''}`) : 'tested out'}</td>
              <td class="small">${ph.skills.map((s) => `${skill(s.skill_id)} ≥ ${s.required_level} (you: ${s.assessed_level != null ? Math.round(s.assessed_level) : 'not tested'})`).join('; ')}</td></tr>`; }).join('')}
          </tbody></table></div>` : '';

      const evidenceHtml = `<p class="small muted" style="margin-bottom:8px;">${esc(es.rule || '')}</p>
        <div style="overflow-x:auto;"><table class="table"><thead><tr><th>Goal skill</th><th>Target</th><th>Estimate</th><th>Evidence</th><th>Planner treatment</th></tr></thead><tbody>
          ${es.skills.map((s) => `<tr><td>${esc(s.skill_name)}</td><td>${s.target_level ?? '-'}</td><td>${s.estimated_level ?? '-'}</td>
            <td>${badge(s.strong_evidence + ' strong', 'success')} ${badge(s.weak_evidence + ' weak', 'warning')} <div class="small muted">${esc((s.sources || []).join(', '))}</div></td><td class="small">${esc(s.planner_treatment)}</td></tr>`).join('')}
        </tbody></table></div>`;
      const checksHtml = `<table class="table"><thead><tr><th>Check</th><th>Severity</th><th>Result</th></tr></thead><tbody>${(v.checks || []).map((c) => `<tr><td>${c.passed ? '✓' : '✕'} ${esc(codeLabel(c.check_name))}</td>
          <td>${badge(c.severity, c.severity === 'error' ? 'error' : (c.severity === 'warning' ? 'warning' : 'neutral'))}</td><td class="small">${esc(plainText(c.message))}</td></tr>`).join('')}</tbody></table>`;
      const versionsHtml = `<table class="table"><thead><tr><th>Version</th><th>Trigger</th><th>Summary</th></tr></thead><tbody>${p.versions.slice().reverse().map((x) => `<tr><td>v${x.version}</td><td><span class="chip">${esc(codeLabel(x.trigger))}</span></td>
          <td class="small">${esc(x.summary)}${(x.reasons || []).length ? '<br/><em>' + esc(x.reasons.join(' ')) + '</em>' : ''}</td></tr>`).join('')}</tbody></table>`;
      const pointersHtml = p.official_pointers.length ? `<div class="grid-2">${p.official_pointers.map((r) => `<div class="card"><strong>${esc(r.title)}</strong><div class="small muted">${esc(r.provider || '')}</div>
          <div>${r.verified ? link(r.url, 'Open official page') : '<span class="muted small">not confirmed yet</span>'}</div><div class="small">${esc(r.note || '')}</div></div>`).join('')}</div>` : '';
      const proposalsHtml = (p.proposals || []).map((x) => `<div class="alert ${x.status.includes('explanation') ? 'alert-info' : 'alert-warning'}"><strong>${esc(x.course_id || x.title || (x.status === 'ineligible_explanation' ? 'Minor in Computer Science' : 'Note'))}</strong> ${x.title && x.course_id ? esc(x.title) : ''} ${badge(PROPOSAL_STATUS[x.status] || x.status.replace(/_/g, ' '))}<br/>${esc(x.reason)}
        ${String(x.proposal_id || '').startsWith('PROP_OPTIONAL_') && x.course_id ? `<div class="filters" style="margin-top:8px;"><button class="btn btn-outline btn-sm" data-optin="${esc(x.course_id)}">Add it anyway</button></div>` : ''}</div>`).join('');

      const adaptive = p.adaptive_state || null;
      const retMark = Math.round((adaptive && adaptive.thresholds && adaptive.thresholds.return_at_or_above) ?? 60);
      const adaptiveHtml = adaptive ? `<div class="pill-row" style="margin-top:6px;">${renderAdaptiveTierBadge(adaptive)}${adaptive.tier !== 'A' ? `<span class="chip">Return streak: ${adaptive.streak_count}/${adaptive.streak_target} at ${retMark}%+</span>` : ''}</div>${adaptive.pending_offer ? renderAdaptiveOfferCard(adaptive.pending_offer) : ''}${adaptive.active_revision ? renderActiveRevisionBanner(adaptive.active_revision) : ''}` : '';

      const wp = tr && tr.weekly_plan;
      const pf = wp && wp.pull_forward;
      const co = wp && wp.carry_over;
      const pfNote = [
        co && co.reason ? `<div class="alert alert-info" style="margin-top:8px;">${esc(co.reason)}</div>` : '',
        pf && pf.reason ? `<div class="alert alert-success" style="margin-top:8px;">${esc(pf.reason)}</div>` : '',
        wp && wp.target_date_note ? `<div class="alert alert-warning" style="margin-top:8px;">${esc(wp.target_date_note)}</div>` : '',
      ].join('');
      const thisWeekPlan = (wp && Array.isArray(wp.this_week)) ? wp.this_week.filter((x) => !x.on_hold) : [];
      const thisWeekHtml = thisWeekPlan.length
        ? `<div style="margin-top:12px;" data-this-week><strong>This week (${thisWeekPlan.length})</strong><div class="grid-2" style="margin-top:8px;">${thisWeekPlan.map((it) => `<div class="card res-card done-scope${it.done ? ' is-done' : ''}">
            <div class="done-row"><strong class="done-title">${esc(it.title)}</strong>${it.done ? badge('Done', 'success') : ''}</div>
            <div class="small muted">${esc(it.provider || 'provider not stated')}${it.topic ? ` · ${esc(it.topic)}` : ''} ${it.pulled_forward ? badge('moved up', 'info') : ''} ${it.carried_over ? badge('carried over', 'warning') : ''}</div>
            <div class="vt-res-links">${it.url ? link(it.url, 'Open') : ''}${it.resource_id ? ` <button type="button" class="btn btn-sm ${it.done ? 'btn-success' : 'btn-outline'}" data-res-done="${esc(it.resource_id)}" data-res-state="${it.done ? '1' : '0'}">${it.done ? 'Done ✓' : 'Mark as done'}</button>` : ''}</div>
          </div>`).join('')}</div></div>`
        : '';

      // Career goal view: the goal and where to work on it
      const goalHtml = section('Your career goal', `
        <div class="card ws-goal"><div class="eyebrow">${esc(p.goal_family)}</div><h3 style="margin:4px 0 8px;">${esc(p.goal_name)}</h3>
          <p class="small">${tr ? `Your plan follows the <strong>${esc(tr.track_name)}</strong> track: ${plural(tr.phase_status.length, 'step')}, ${plural(tr.phase_status.filter((x) => x.status === 'demonstrated').length, 'step')} proven so far.`
            : 'Your goal has no step-by-step track in the plan. Its full roadmap is on your career pathway page.'}</p>
          ${wb.goal_prep_hours ? `<div class="pill-row"><span class="chip">${wb.goal_prep_hours} h a week for your goal</span></div>` : ''}
          ${pfNote}
          ${thisWeekHtml}
          ${adaptiveHtml}
          <div class="filters" style="margin-top:8px;"><a class="btn btn-primary btn-sm" href="#learn">Work on it in Learn &amp; practise →</a>${pathwayLink(p.goal_family)}</div></div>`, 'what you are working towards');

      body.className = '';
      body.innerHTML = `
        ${pageHeader({
          eyebrow: `My plan · ${esc(p.goal_family)}`,
          title: esc(p.goal_name),
          subtitle: 'Your courses for every semester left, built from your transcript and results. Tap any item to see why it is there.',
          actions: `<a class="btn btn-primary" href="#learn">Start learning →</a>`
        })}
        ${flash ? `<div class="alert alert-info" style="margin-bottom:12px;">${esc(flash)}</div>` : ''}
        ${wsPart('academic', 'Overview', `<div class="stat-row" style="margin-top:0;">
          ${stat('This semester', `${cur ? cur.courses.length : 0} courses`, `${cur ? cur.credits : 0} credits`)}
          ${stat('Study time per week', `${wb.allocated_hours ?? '—'} h`, wb.cap_hours ? `you have ${wb.cap_hours} h${wb.compressed ? ' · squeezed to fit' : ''}` : 'no limit set')}
        </div>
        ${wb.allocated_hours != null ? `<div class="card" style="margin-top:12px;"><div class="small muted">How your weekly study time is split</div>
          ${stackBar([{ label: 'Courses', value: wb.academic_hours, cls: 's1' }, { label: 'Practice', value: wb.practice_hours, cls: 's2' },
                      { label: 'Catch-up', value: wb.remediation_hours, cls: 's3' }, { label: 'Your goal', value: wb.goal_prep_hours, cls: 's4' }])}</div>` : ''}
        ${ruleStrip(v)}

        ${p.mismatch_warning ? `<div class="alert alert-warning"><strong>Basics first.</strong> Your interests and your results so far point in different directions, so the plan builds the missing basics before the advanced topics.
          <details style="margin-top:8px;"><summary class="small">Why?</summary><p class="small" style="margin-top:4px;">${esc(p.mismatch_warning.explanation)}</p><p class="small"><strong>Trade-off:</strong> ${esc(p.mismatch_warning.tradeoff)}</p></details></div>` : ''}
        ${(p.advisories || []).length ? `<details class="alert alert-info"><summary><strong>${plural(p.advisories.length, 'note')} about your plan</strong>${p.advisories.some((a) => /do not fit|does not fit/.test(a)) ? ' <span class="small">· some steps do not fit before you graduate</span>' : ''} <span class="chev" aria-hidden="true">▾</span></summary>${p.advisories.map((a) => `<p class="small" style="margin-top:8px;">${esc(plainText(a.replace(/^Honest pacing note:\s*(.)/, (m, c) => c.toUpperCase())))}</p>`).join('')}${tr && p.advisories.some((a) => /do not fit|does not fit/.test(a)) ? '<p style="margin-top:8px;"><a href="#plan" class="btn btn-outline btn-sm" data-jump-hours>Try more hours a week →</a></p>' : ''}</details>` : ''}
        ${p.version > 1 && p.what_changed_and_why ? `<details class="alert alert-success"><summary><strong>What changed last time, and why</strong> <span class="small">· version ${p.version}</span> <span class="chev" aria-hidden="true">▾</span></summary><div style="margin-top:8px;">${md(p.what_changed_and_why)}</div></details>` : ''}`)}
        <div id="prop-box"></div>
        ${wsPart('academic', 'If a quiz goes well or badly', section('If your next quiz goes well, or badly', adaptHtml(es), 'the same plan, two futures'))}
        ${wsPart('career', 'Your goal', goalHtml)}
        ${wsPart('career', 'Goal steps by semester', goalSemestersHtml(p))}

        ${wsPart('academic', 'Semester by semester', section('Semester by semester', `
          <div class="sem-strip">${p.semesters.map((s) => `<a class="sem-chip${s.is_current ? ' current' : ''}" href="#plan" data-sem="${s.semester_number}">
            <div class="t">Semester ${s.semester_number}${s.is_current ? ' · now' : ''}</div><div class="v">${s.courses.length} courses</div><div class="s">${s.credits} credits${s.remediation.length ? ` · ${s.remediation.length} catch-up` : ''}</div></a>`).join('')}</div>
          <div class="timeline">${p.semesters.map(semesterBlock).join('')}</div>`, 'tap a semester to open it'))}

        ${tr ? wsPart('career', `${tr.track_name} track`, section(`${esc(tr.track_name)} track`, hoursTryHtml(tr, h) + trackHtml, 'steps of your career track')) : ''}
        ${proposalsHtml ? wsPart('academic', 'Options for you to decide', section('Options for you to decide', proposalsHtml)) : ''}
        ${pointersHtml ? wsPart('career', 'Useful official links', section('Useful official links', pointersHtml)) : ''}

        ${wsPart('academic', 'Plan details', `<details class="card details-card"><summary><strong>Show details</strong> <span class="small muted">what the plan is based on, rule checks, past versions</span></summary>
          <div style="margin-top:12px;">${tabs('plan-detail', [
          { id: 'ev', label: 'What it is based on', html: es.skills.length ? evidenceHtml : empty('No results for your goal skills yet.') },
          { id: 'chk', label: `Rule checks (${(v.checks || []).length})`, html: checksHtml },
          { id: 'ver', label: `Past versions (${p.versions.length})`, html: versionsHtml }
        ])}</div></details>`)}`;

      wireTabs(body);
      wireAdapt(body, p);
      body.querySelectorAll('[data-chk]').forEach((b) => b.addEventListener('click', () => {
        const dt = body.querySelector('.details-card');
        if (!dt) return;
        dt.open = true;
        const tab = dt.querySelector('[data-tab="chk"]');
        if (tab) tab.click();
        revealWs(dt);
        dt.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }));
      if (state.routeParams && state.routeParams.get('focus') === 'adapt') {
        const box = document.getElementById('adapt-sec');
        revealWs(box);
        if (box) { box.style.scrollMarginTop = '88px'; box.scrollIntoView({ block: 'start' }); }
      }
      wireAdaptiveActions(body, api, state.studentId, (res) => load(res && res.message ? res.message : ''));
      if (tr) wireHoursTry(body, state, h, () => load());
      celebrateClearedCatchUps(state.studentId, p, skillName);
      body.querySelectorAll('[data-jump-hours]').forEach((x) => x.addEventListener('click', (e) => {
        e.preventDefault();
        const box = document.getElementById('hours-try');
        revealWs(box);
        if (box) { box.scrollIntoView({ behavior: 'smooth', block: 'center' }); setTimeout(() => box.querySelector('#hrs').focus({ preventScroll: true }), 400); }
      }));
      body.querySelectorAll('.sem-chip').forEach((a) => a.addEventListener('click', (e) => {
        e.preventDefault();
        const el = document.getElementById(a.dataset.gsem ? `gsem-${a.dataset.gsem}` : `sem-${a.dataset.sem}`);
        if (el) { const dt = el.querySelector('details'); if (dt) dt.open = true; el.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
      }));

      body.querySelectorAll('button[data-res-done]').forEach((b) => b.addEventListener('click', async () => {
        const rid = b.dataset.resDone;
        const nextDone = b.dataset.resState !== '1';
        const card = b.closest('.res-card');
        if (card) card.querySelectorAll('.res-done-err').forEach((el) => el.remove());
        b.disabled = true;
        try {
          await api.setResourceDone(state.studentId, rid, nextDone, tr ? tr.track_id : null);
          window.dispatchEvent(new CustomEvent('ebuddy:plan-updated'));
          await load();
        } catch (err) {
          b.disabled = false;
          const errHtml = `<div class="res-done-err" style="margin-top:6px;">${errorBox(err)}</div>`;
          if (card) card.insertAdjacentHTML('beforeend', errHtml);
          else b.insertAdjacentHTML('afterend', errHtml);
        }
      }));

      body.querySelectorAll('[data-optin]').forEach((b) => b.addEventListener('click', async () => {
        b.disabled = true; b.textContent = 'Adding…';
        try { await api.acceptOptionalCourse(state.studentId, b.dataset.optin); load(); }
        catch (err) { b.insertAdjacentHTML('afterend', errorBox(err)); b.disabled = false; b.textContent = 'Add it anyway'; }
      }));

      const pb = document.getElementById('prop-box');
      if ((props.proposals || []).length) {
        pb.innerHTML = `<div class="alert alert-warning"><strong>Suggested changes (${props.proposals.length})</strong>. Nothing changes until you approve.
          ${props.proposals.map((x) => `<div class="card" style="margin-top:8px;"><div class="pill-row">${badge(proposalLabel(x), 'info')}</div><div class="small" style="margin-top:8px;">${esc(proposalWhy(x))}</div>
            <div class="small"><strong>Effect:</strong> ${esc(x.impact_summary)}</div><div class="filters"><button class="btn btn-primary btn-sm" data-p="${esc(x.proposal_id)}" data-a="1">Approve</button><button class="btn btn-outline btn-sm" data-p="${esc(x.proposal_id)}" data-a="0">Reject</button></div></div>`).join('')}</div>`;
        pb.querySelectorAll('button[data-p]').forEach((b) => b.addEventListener('click', async () => {
          b.disabled = true;
          try { await api.decideProposal(state.studentId, b.dataset.p, b.dataset.a === '1', 'Decided on the roadmap screen'); load(); }
          catch (err) { pb.insertAdjacentHTML('beforeend', errorBox(err)); }
        }));
        // arriving from Home's "Review it": jump straight to the suggestions
        let focus = null; try { focus = sessionStorage.getItem('ebuddy_focus'); sessionStorage.removeItem('ebuddy_focus'); } catch (e) { /* storage blocked */ }
        if (focus === 'changes') { pb.style.scrollMarginTop = '72px'; pb.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
      }
    } catch (err) { body.className = ''; body.innerHTML = errorBox(err); }
  }

  function wireAdapt(body, p) {
    const form = body.querySelector('#adapt-form');
    if (!form) return;
    const out = body.querySelector('#adapt-out');
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const strong = Number(form.querySelector('#adapt-strong').value);
      const weak = Number(form.querySelector('#adapt-weak').value);
      if (!(strong >= 85 && strong <= 100) || !(weak >= 0 && weak < 40)) {
        out.innerHTML = '<p class="adapt-empty">A strong score is 85 to 100 and a weak score is below 40, so the two futures are clearly different.</p>';
        return;
      }
      const btn = form.querySelector('button[type="submit"]');
      btn.disabled = true;
      out.innerHTML = '<div class="fut-grid is-loading" aria-hidden="true"><div class="fut"></div><div class="fut"></div><div class="fut"></div></div><p class="sr-only">Working out both futures…</p>';
      const body2 = { strong_score: strong, weak_score: weak };
      const sid = form.querySelector('#adapt-skill').value;
      if (sid) body2.skill_id = sid;
      let c;
      try { c = await api.compareQuiz(state.studentId, body2); }
      catch (err) { out.innerHTML = errorBox(err); btn.disabled = false; return; }
      btn.disabled = false;
      const now = c.current_this_semester;
      out.innerHTML = `<div class="fut-grid">
          <article class="fut now"><header class="fut-head"><span class="fut-tag">Today · plan v${esc(c.current_version)}</span>
            <strong class="fut-score${c.level_before == null ? ' small' : ''}">${c.level_before == null ? 'Not tested yet' : esc(c.level_before)}</strong>
            <span class="fut-level">${esc(c.skill_name)} level now${c.target_level ? ` <span class="muted">(goal needs ${esc(c.target_level)})</span>` : ''}</span></header>
            <p class="fut-load">This semester: ${esc(now.credits)} course credits · ${esc(now.practice_items)} practice items · ${esc(now.extra_study_hours)} h practice and catch-up</p>
            <p class="fut-note">Degree courses never change because of one quiz. Only practice, catch-up and pacing move.</p></article>
          ${futureCol(c, c.weak)}${futureCol(c, c.strong)}
        </div>
        <p class="fut-sum">${esc(c.summary)}</p>`;
      out.querySelectorAll('[data-apply]').forEach((b) => b.addEventListener('click', async () => {
        const isStrong = b.dataset.apply === 'strong';
        const score = isStrong ? c.strong.score : c.weak.score;
        if (!window.confirm(`Record a ${score}% quiz in ${c.skill_name}? It is saved as strong evidence and your plan becomes version ${Number(c.current_version) + 1}. Every earlier version is kept.`)) return;
        b.disabled = true; b.textContent = 'Updating your plan…';
        try {
          await api.runPreset(state.studentId, isStrong ? 'strong_quiz' : 'weak_quiz', { skill_id: c.skill_id, score });
          load();
          window.scrollTo({ top: 0, behavior: 'smooth' });
        } catch (err) { b.disabled = false; b.textContent = 'This happened: update my plan'; b.insertAdjacentHTML('afterend', errorBox(err)); }
      }));
    });
  }
}
