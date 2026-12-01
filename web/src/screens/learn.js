import { api } from '../api/client.js';
import { esc, badge, skill, needStudent, errorBox, link, md, codeWarning, courseNotes, pageHeader, section, tabs, wireTabs, empty, ring } from '../ui.js';

const courseTile = (c) => `<article class="course-tile">
  <div class="pill-row"><span class="code">${esc(c.display_code || c.course_id || '')}</span>${c.credits != null ? `<span class="chip">${c.credits} cr</span>` : ''}${c.weekly_hours != null ? `<span class="chip">${c.weekly_hours} h/wk</span>` : ''}</div>
  <h4>${esc(c.title || '')}</h4>
  ${codeWarning(c.course_notes)}${courseNotes(c.course_notes)}
  ${(c.skills || []).length ? `<div class="pill-row">${c.skills.map((s) => `<span class="chip">${skill(s)}</span>`).join('')}</div>` : ''}
  <div class="res">${c.primary
    ? `<div>${link(c.primary.url, c.primary.title)}</div><div class="small muted">${esc(c.primary.provider)} · ${esc(c.primary.coverage_status)}</div>`
    : '<span class="small muted">No lecture resource in the knowledge base for this course.</span>'}
    ${c.backups.length ? `<details style="margin-top:6px;"><summary class="small">Alternative resources (${c.backups.length})</summary>${c.backups.map((b) => `<div class="small" style="margin-top:4px;">${link(b.url, b.title)}</div>`).join('')}</details>` : ''}</div>
</article>`;

const questionCard = (q) => `<div class="q-card" id="q-${esc(q.question_id)}">
  <div class="pill-row"><span class="chip">${esc(q.skill)}</span><span class="chip">difficulty ${q.difficulty_num}/3</span>${badge('counts as a test', 'info')}</div>
  <p class="stem">${esc(q.stem)}</p>
  ${q.options.map((o) => `<label class="option"><input type="radio" name="${esc(q.question_id)}" value="${esc(o)}"> <span>${esc(o)}</span></label>`).join('')}
  <div class="filters"><button class="btn btn-primary btn-sm" data-q="${esc(q.question_id)}">Check my answer</button></div><div class="fb small"></div></div>`;

function trackSection(t) {
  const ph = t.current_phase;
  if (!ph) return section(`${esc(t.track_name)} track`, '<div class="alert alert-success">Every phase of this track is demonstrated.</div>');
  const resources = ph.resources.map((r) => `<div class="card res-card"><strong>${esc(r.title)}</strong>
      <div class="small muted">${esc(r.provider || 'provider not stated')}${r.topic ? ` · ${esc(r.topic)}` : ''} ${r.tier ? badge(r.tier) : ''}</div>
      ${r.usage_guidance ? `<div class="small">${esc(r.usage_guidance.slice(0, 160))}</div>` : ''}<div>${link(r.url, 'Open')}</div></div>`).join('');
  const checkpoints = `<ul style="margin-left:18px;">${ph.checkpoints.map((c) => `<li class="small" style="margin:4px 0;">${esc(c.text)} ${c.type ? badge(c.type) : ''}</li>`).join('')}</ul>
    ${ph.projects.length ? `<h4 style="margin-top:12px;">Portfolio projects</h4>${ph.projects.map((p) => `<div class="card" style="margin-top:8px;"><strong>${esc(p.title)}</strong><div class="small">${esc(p.why)}</div>${(p.rubric || []).length ? `<div class="small muted">Rubric: ${esc(p.rubric.join('; '))}</div>` : ''}</div>`).join('')}` : ''}`;
  const problems = t.practice_problems.length ? `<ul style="margin-left:18px;">${t.practice_problems.map((p) => `<li class="small" style="margin:4px 0;">${link(p.url, p.title)} ${badge(p.difficulty)} <span class="muted">${esc(p.topic)}</span></li>`).join('')}</ul>` : empty('No practice problems listed for this phase.');
  const events = `<p class="small muted" style="margin-bottom:8px;">${esc(t.events.message || '')} (${t.events.locked_count} more unlock with later phases). Dates are expected windows, not confirmed: check the organiser's page.</p>
    <div class="grid-2">${t.events.events.map((e) => `<div class="card"><strong>${esc(e.name)}</strong> <div class="pill-row" style="margin:4px 0;">${badge(e.category)} ${e.is_home_campus ? badge('IIT Bhubaneswar', 'success') : ''}</div>
      <div class="small muted">${esc(e.organiser)} · expected ${esc(e.window || 'window not stated')}</div></div>`).join('') || empty('Nothing unlocked yet.')}</div>`;
  const quiz = t.practice_questions.length ? t.practice_questions.map(questionCard).join('') : empty(t.question_bank_note || 'No graded questions for this phase yet.');

  return section(`${esc(t.track_name)} track`, `
    <div class="phase-card">
      ${ring(Math.round(100 * (t.phase_status || []).filter((x) => x.status === 'demonstrated').length / Math.max(1, (t.phase_status || []).length)), 'phases done', 84)}
      <div><div class="eyebrow">Current phase ${ph.order}</div><h3 style="margin:2px 0 4px;">${esc(ph.name)}</h3>
        <p class="small">${esc(ph.objective)}</p>
        <div class="pill-row" style="margin-top:6px;"><span class="chip">~${ph.est_hours} h${ph.hours_basis !== 'source' ? ' (design default)' : ''}</span><span class="chip">checkpoint pass mark ${ph.pass_threshold_pct}%</span></div></div>
    </div>
    <div style="margin-top:14px;">${tabs('track', [
      { id: 'quiz', label: `Quick check (${t.practice_questions.length})`, html: quiz },
      { id: 'res', label: `Resources (${ph.resources.length})`, html: ph.resources.length ? `<div class="grid-2">${resources}</div>` : empty('No resources for this phase.') },
      { id: 'chk', label: 'Checkpoints & projects', html: checkpoints },
      { id: 'prob', label: `Practice problems (${t.practice_problems.length})`, html: problems },
      { id: 'ev', label: `Events (${t.events.events.length})`, html: events }
    ])}</div>`, 'current phase first');
}

function personaSection(ps) {
  return section(ps.persona_id === 'student_startup' ? 'Startup roadmap' : 'UPSC roadmap', `
    ${ps.advisories.map((a) => `<div class="alert alert-info">${esc(a)}</div>`).join('')}
    ${tabs('persona', [
      { id: 'ms', label: `Milestones (${ps.milestones.length})`, html: `<table class="table"><tbody>${ps.milestones.map((m) => `<tr><td style="white-space:nowrap;"><span class="chip">Sem ${m.semester_target}</span></td><td><strong>${esc(m.title)}</strong><br/><span class="small muted">${esc(m.description)}</span></td></tr>`).join('')}</tbody></table>` },
      { id: 'res', label: `Resources (${ps.resources.length})`, html: `<div class="grid-2">${ps.resources.map((r) => `<div class="card res-card"><strong>${esc(r.title)}</strong> <div>${r.verified ? badge('verified', 'success') : badge('not confirmed yet', 'warning')}</div>
          <div class="small muted">${esc(r.provider || '')} · ${skill(r.target_skill)}</div><div>${r.verified ? link(r.url, 'Open') : ''}</div><div class="small">${esc(r.note || '')}</div></div>`).join('')}</div>` },
      ...(ps.incubation_and_club_pointers.length ? [{ id: 'inc', label: 'Institute pointers', html: `<div class="grid-2">${ps.incubation_and_club_pointers.map((r) => `<div class="card"><strong>${esc(r.title)}</strong><div class="small muted">${esc(r.provider)}</div><div>${link(r.url, 'Open official page')}</div><div class="small">${esc(r.note || '')}</div></div>`).join('')}</div>` }] : [])
    ])}`);
}

export function renderLearn(container, state) {
  if (!state.studentId) return needStudent(container);
  container.innerHTML = `<div class="screen-card"><div id="learn-body" class="loading-state">Loading resources from the knowledge base…</div></div>`;
  load();

  async function load() {
    const body = document.getElementById('learn-body');
    try {
      const d = await api.getLearnV2(state.studentId);
      body.className = '';
      body.innerHTML = `
        ${pageHeader({
          eyebrow: 'Learn & practise',
          title: esc(d.goal_name),
          subtitle: 'What to study this semester, and quick checks that prove what you know.',
          actions: '<a class="btn btn-outline" href="#progress">My progress →</a>'
        })}
        ${d.remediation.length ? `<div>${d.remediation.map((r) => `<div class="priority"><span class="ico" aria-hidden="true">!</span>
          <div><div class="eyebrow" style="color:var(--color-error);">Do this first</div><strong>${esc(r.title)}</strong><div class="small" style="margin-top:4px;">${esc(r.reason.why_this)}</div>
          ${r.url ? `<div style="margin-top:6px;">${link(r.url, 'Open the course lectures')}</div>` : ''}</div></div>`).join('')}</div>` : ''}

        ${section("This semester's courses", d.courses.length ? `<div class="course-grid">${d.courses.map(courseTile).join('')}</div>` : empty('No courses this semester.'), `${d.courses.length} course(s)`)}
        <p class="small muted" style="margin-top:8px;">${esc(d.disclaimer)}</p>
        ${d.track ? trackSection(d.track) : ''}
        ${d.persona ? personaSection(d.persona) : ''}`;

      wireTabs(body);
      body.querySelectorAll('button[data-q]').forEach((b) => b.addEventListener('click', async () => {
        const qid = b.dataset.q; const sel = body.querySelector(`input[name="${CSS.escape(qid)}"]:checked`);
        const fb = b.closest('.q-card').querySelector('.fb');
        if (!sel) { fb.innerHTML = '<span class="muted">Choose an option first.</span>'; return; }
        b.disabled = true;
        try {
          const r = await api.submitPractice(state.studentId, qid, sel.value);
          fb.innerHTML = `<div class="alert ${r.is_correct ? 'alert-success' : 'alert-error'}"><strong>${r.is_correct ? 'Correct.' : `Not quite. Answer: ${esc(r.correct_answer)}.`}</strong> ${esc(r.explanation || '')}
            <div style="margin-top:6px;" class="small">Your plan was updated.</div>${r.what_changed_and_why ? `<div class="small" style="margin-top:4px;">${md(r.what_changed_and_why)}</div>` : ''}</div>`;
        } catch (err) { fb.innerHTML = errorBox(err); b.disabled = false; }
      }));
    } catch (err) { body.className = ''; body.innerHTML = errorBox(err); }
  }
}
