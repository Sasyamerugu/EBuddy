import { api } from '../api/client.js';
import { esc, badge, skill, needStudent, errorBox, md, link, codeWarning, courseNotes, pageHeader, section, stat, stackBar, tabs, wireTabs, empty } from '../ui.js';

const TYPE_LABEL = { course: 'Course', remediation: 'Remedial', exercise: 'Practice', resource: 'Resource', milestone: 'Milestone', track_phase: 'Track phase' };

const itemRow = (it) => {
  const r = it.reason || {};
  // printed code (display_code), not the internal id: ML4L001_CORE / ML4L001_ELEC are both printed as ML4L001
  const code = it.display_code || it.course_id;
  const title = it.item_type === 'course' ? (it.title || '') : (it.title || it.course_id || it.item_id);
  const rules = (r.rule_compliance || []).map((x) => `<li>${esc(x)}</li>`).join('');
  const warn = (r.rule_compliance || []).some((x) => x.includes('WARNING'));
  return `<details class="item-row"><summary>
      <span class="lhs"><span class="type-dot ${esc(it.item_type)}" aria-hidden="true"></span>
        ${it.item_type === 'course' && code ? `<span class="code">${esc(code)}</span>` : `<span class="chip">${esc(TYPE_LABEL[it.item_type] || it.item_type)}</span>`}
        <strong>${esc(title)}</strong>
        ${warn ? badge('rule warning', 'warning') : ''} ${it.planning_status === 'beyond_horizon' ? badge('does not fit before Sem 8', 'error') : ''}</span>
      <span class="rhs">${it.credits ? `<span>${it.credits} cr</span>` : ''}${it.prep_hours_weekly != null && it.planning_status === 'current' ? `<span>${it.prep_hours_weekly} h/wk</span>` : ''}<span class="chev" aria-hidden="true">▾</span></span>
      ${it.item_type === 'course' ? codeWarning(it.course_notes) : ''}</summary>
    <div class="why">${it.item_type === 'course' ? courseNotes(it.course_notes) : ''}
      ${r.intent ? `<div class="eyebrow" style="margin-bottom:4px;">${esc(r.intent)}</div>` : ''}<strong>Why this is here:</strong> ${esc(r.why_this || '')}
      ${(r.target_skills || []).length ? `<div class="pill-row" style="margin-top:6px;">${r.target_skills.map((s) => `<span class="chip">${skill(s)}</span>`).join('')}</div>` : ''}
      ${(r.prerequisite_for || []).length ? `<div style="margin-top:6px;">Unlocks: ${esc(r.prerequisite_for.join(', '))}</div>` : ''}
      ${rules ? `<ul style="margin:6px 0 0 18px;">${rules}</ul>` : ''}${it.url ? `<div style="margin-top:6px;">${link(it.url, 'Open resource')}</div>` : ''}</div></details>`;
};

function semesterBlock(s) {
  return `<div class="tl-sem${s.is_current ? ' current' : ''}" id="sem-${s.semester_number}">
    <div class="sem-block ${s.is_current ? 'current' : ''}">
      <div class="sem-head"><h4>Semester ${s.semester_number} ${s.is_current ? badge('current', 'info') : ''}</h4>
        <span class="small muted">${s.credits} credits · ${s.courses.length} courses${s.goal_items.length ? ` · ${s.goal_items.length} goal items` : ''}</span></div>
      ${s.remediation.length ? `<div class="group-label">Remedial foundation first</div>${s.remediation.map(itemRow).join('')}` : ''}
      ${s.courses.length ? `<div class="group-label">Courses</div>${s.courses.map(itemRow).join('')}` : ''}
      ${s.goal_items.length ? `<div class="group-label">Goal preparation and milestones</div>${s.goal_items.map(itemRow).join('')}` : ''}
      ${s.practice.length ? `<details class="item-row"><summary><span class="lhs"><span class="type-dot practice"></span><span class="chip">Practice</span> <strong>${s.practice.length} practice set(s)</strong></span><span class="rhs"><span class="chev">▾</span></span></summary>${s.practice.map(itemRow).join('')}</details>` : ''}
    </div></div>`;
}

export function renderPlan(container, state) {
  if (!state.studentId) return needStudent(container);
  container.innerHTML = `<div class="screen-card"><div id="plan-body" class="loading-state">Loading validated roadmap…</div></div>`;
  load();

  async function load() {
    const body = document.getElementById('plan-body');
    try {
      const [p, props] = await Promise.all([api.getPlanV2(state.studentId), api.getProposals(state.studentId).catch(() => ({ proposals: [] }))]);
      const v = p.validation || { passed: true, checks: [] };
      const h = p.horizon || {}; const wb = h.weekly_budget || {}; const tr = h.track;
      const es = p.evidence_summary || { skills: [] };
      const cur = p.semesters.find((s) => s.is_current) || p.semesters[0];
      const warnings = (v.checks || []).filter((c) => c.severity === 'warning').length;

      const trackHtml = tr ? `<div style="overflow-x:auto;"><table class="table"><thead><tr><th>Phase</th><th>Status</th><th>Hours</th><th>Planned in</th><th>Needs (assessed)</th></tr></thead><tbody>
          ${tr.phase_status.map((ph) => { const sc = (tr.schedule || []).find((x) => x.phase_id === ph.phase_id);
            return `<tr><td>${ph.order}. ${esc(ph.name)}</td><td>${badge(ph.status.replace('_', ' '), ph.status === 'demonstrated' ? 'success' : (ph.status === 'in_progress' ? 'info' : 'neutral'))}</td>
              <td>${sc ? sc.est_hours : '-'}</td><td>${sc ? (sc.status === 'beyond_horizon' ? badge('after Sem 8 / breaks', 'error') : `Sem ${sc.start_semester}${sc.end_semester !== sc.start_semester ? '-' + sc.end_semester : ''}`) : 'tested out'}</td>
              <td class="small">${ph.skills.map((s) => `${skill(s.skill_id)} ≥ ${s.required_level} (${s.assessed_level ?? 'no evidence'})`).join('; ')}</td></tr>`; }).join('')}
          </tbody></table></div>` : '';

      const evidenceHtml = `<p class="small muted" style="margin-bottom:8px;">${esc(es.rule || '')}</p>
        <div style="overflow-x:auto;"><table class="table"><thead><tr><th>Goal skill</th><th>Target</th><th>Estimate</th><th>Evidence</th><th>Planner treatment</th></tr></thead><tbody>
          ${es.skills.map((s) => `<tr><td>${esc(s.skill_name)}</td><td>${s.target_level ?? '-'}</td><td>${s.estimated_level ?? '-'}</td>
            <td>${badge(s.strong_evidence + ' strong', 'success')} ${badge(s.weak_evidence + ' weak', 'warning')} <div class="small muted">${esc((s.sources || []).join(', '))}</div></td><td class="small">${esc(s.planner_treatment)}</td></tr>`).join('')}
        </tbody></table></div>`;
      const checksHtml = `<table class="table"><thead><tr><th>Check</th><th>Severity</th><th>Result</th></tr></thead><tbody>${(v.checks || []).map((c) => `<tr><td>${c.passed ? '✓' : '✕'} ${esc(c.check_name)}</td>
          <td>${badge(c.severity, c.severity === 'error' ? 'error' : (c.severity === 'warning' ? 'warning' : 'neutral'))}</td><td class="small">${esc(c.message)}</td></tr>`).join('')}</tbody></table>`;
      const versionsHtml = `<table class="table"><thead><tr><th>Version</th><th>Trigger</th><th>Summary</th></tr></thead><tbody>${p.versions.slice().reverse().map((x) => `<tr><td>v${x.version}</td><td><span class="chip">${esc(x.trigger)}</span></td>
          <td class="small">${esc(x.summary)}${(x.reasons || []).length ? '<br/><em>' + esc(x.reasons.join(' ')) + '</em>' : ''}</td></tr>`).join('')}</tbody></table>`;
      const pointersHtml = p.official_pointers.length ? `<div class="grid-2">${p.official_pointers.map((r) => `<div class="card"><strong>${esc(r.title)}</strong><div class="small muted">${esc(r.provider || '')}</div>
          <div>${r.verified ? link(r.url, 'Open official page') : '<span class="muted small">not confirmed yet</span>'}</div><div class="small">${esc(r.note || '')}</div></div>`).join('')}</div>` : '';
      const proposalsHtml = (p.proposals || []).map((x) => `<div class="alert ${x.status.includes('explanation') ? 'alert-info' : 'alert-warning'}"><strong>${esc(x.course_id || x.title || 'Note')}</strong> ${x.title && x.course_id ? esc(x.title) : ''} ${badge(x.status.replace(/_/g, ' '))}<br/>${esc(x.reason)}</div>`).join('');

      body.className = '';
      body.innerHTML = `
        ${pageHeader({
          eyebrow: `Roadmap version ${p.version} · ${esc(p.goal_family)}`,
          title: esc(p.goal_name),
          subtitle: 'Built by the deterministic planner (Agent 1) and checked by the validator. The LLM never chooses courses. Open any item to see why it is there.',
          actions: `<a class="btn btn-primary" href="#learn">Learn &amp; practise →</a><a class="btn btn-outline" href="#adapt">Try an adaptation</a>`
        })}
        <div class="stat-row" style="margin-top:0;">
          ${stat('Validation', v.passed ? 'Passed' : 'Failed', `${(v.checks || []).length} checks · ${warnings} labelled warning(s)`)}
          ${stat('This semester', `${cur ? cur.credits : '—'} cr`, `cap ${h.student_credit_cap ?? 'none'} · institute baseline ${h.institute_credit_cap}`)}
          ${stat('Weekly hours', `${wb.allocated_hours ?? '—'}`, wb.cap_hours ? `of ${wb.cap_hours} h cap${wb.compressed ? ' · compressed to fit' : ''}` : 'no cap set')}
          ${stat('Semesters planned', p.semesters.length, 'to Semester 8')}
        </div>
        ${wb.allocated_hours != null ? `<div class="card" style="margin-top:12px;"><div class="small muted">Where this semester's weekly hours go</div>
          ${stackBar([{ label: 'Courses', value: wb.academic_hours, cls: 's1' }, { label: 'Practice', value: wb.practice_hours, cls: 's2' },
                      { label: 'Remediation', value: wb.remediation_hours, cls: 's3' }, { label: 'Goal prep', value: wb.goal_prep_hours, cls: 's4' }])}</div>` : ''}

        ${p.mismatch_warning ? `<div class="alert alert-warning"><strong>Interest vs evidence (${esc(p.mismatch_warning.severity || 'gap')}):</strong> ${esc(p.mismatch_warning.explanation)}<br/><span class="small"><strong>Trade-off:</strong> ${esc(p.mismatch_warning.tradeoff)}</span></div>` : ''}
        ${(p.advisories || []).map((a) => `<div class="alert alert-info">${esc(a)}</div>`).join('')}
        ${p.version > 1 && p.what_changed_and_why ? `<div class="alert alert-success"><strong>What changed in this version, and why</strong><br/>${md(p.what_changed_and_why)}</div>` : ''}
        <div id="prop-box"></div>

        ${section('Semester by semester', `
          <div class="sem-strip">${p.semesters.map((s) => `<a class="sem-chip${s.is_current ? ' current' : ''}" href="#plan" data-sem="${s.semester_number}">
            <div class="t">Sem ${s.semester_number}${s.is_current ? ' · now' : ''}</div><div class="v">${s.credits} cr</div><div class="s">${s.courses.length} courses${s.remediation.length ? ` · ${s.remediation.length} remedial` : ''}</div></a>`).join('')}</div>
          <div class="timeline">${p.semesters.map(semesterBlock).join('')}</div>`, 'click a semester to jump')}

        ${tr ? section(`Career track: ${esc(tr.track_name)}`, trackHtml) : ''}
        ${proposalsHtml ? section('Needs your decision', proposalsHtml, 'not in the default plan') : ''}
        ${pointersHtml ? section('Official pointers for this goal', pointersHtml) : ''}

        ${section('Behind the plan', tabs('plan-detail', [
          { id: 'ev', label: `Evidence used (${es.skills.length})`, html: es.skills.length ? evidenceHtml : empty('No goal skills with evidence.') },
          { id: 'chk', label: `Validator checks (${(v.checks || []).length})`, html: checksHtml },
          { id: 'ver', label: `Version history (${p.versions.length})`, html: versionsHtml }
        ]))}`;

      wireTabs(body);
      body.querySelectorAll('.sem-chip').forEach((a) => a.addEventListener('click', (e) => {
        e.preventDefault();
        const el = document.getElementById(`sem-${a.dataset.sem}`);
        if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }));

      const pb = document.getElementById('prop-box');
      if ((props.proposals || []).length) {
        pb.innerHTML = `<div class="alert alert-warning"><strong>Pending change proposals (${props.proposals.length})</strong>. Other agents can only propose; Agent 1 commits after your approval.
          ${props.proposals.map((x) => `<div class="card" style="margin-top:8px;"><div class="pill-row">${badge(x.proposer_agent)} ${badge(x.proposal_type)}</div><div class="small" style="margin-top:6px;">${esc(x.reasoning)}</div>
            <div class="small"><strong>Effect:</strong> ${esc(x.impact_summary)}</div><div class="filters"><button class="btn btn-primary btn-sm" data-p="${esc(x.proposal_id)}" data-a="1">Approve</button><button class="btn btn-outline btn-sm" data-p="${esc(x.proposal_id)}" data-a="0">Reject</button></div></div>`).join('')}</div>`;
        pb.querySelectorAll('button[data-p]').forEach((b) => b.addEventListener('click', async () => {
          b.disabled = true;
          try { await api.decideProposal(state.studentId, b.dataset.p, b.dataset.a === '1', 'Decided on the roadmap screen'); load(); }
          catch (err) { pb.insertAdjacentHTML('beforeend', errorBox(err)); }
        }));
      }
    } catch (err) { body.className = ''; body.innerHTML = errorBox(err); }
  }
}
