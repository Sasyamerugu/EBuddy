import { api } from '../api/client.js';
import { esc, badge, skill, needStudent, errorBox, tierBadge, md, pageHeader, section, ring, stackBar, tabs, wireTabs, empty } from '../ui.js';

const STATUS = {
  demonstrated: ['Demonstrated', 'success'], course_completed_only: ['Course completed, not yet demonstrated', 'warning'],
  in_progress: ['In progress', 'info'], self_declared_only: ['Self-declared only', 'warning'], no_evidence: ['No evidence yet', 'neutral']
};
const SOURCE_LABEL = {
  timed_quiz: 'Timed quiz', quiz: 'Quiz', diagnostic: 'Diagnostic', course_grade: 'Course grade', exercise: 'Practice exercise',
  project_rubric: 'Rubric-scored project', mock_interview: 'Mock interview', self_declaration: 'Self-declared',
  topic_test: 'Topic test', full_mock: 'Full mock', official_gate: 'Official GATE'
};

const skillRow = (s) => {
  const [txt, kind] = STATUS[s.status] || [s.status, 'neutral'];
  const e = s.evidence;
  const parts = [
    e.timed_assessment_best != null ? `timed assessment ${e.timed_assessment_best}` : null,
    e.project_rubric_best != null ? `project ${e.project_rubric_best}` : null,
    e.mock_interview_best != null ? `mock interview ${e.mock_interview_best}` : null,
    e.course_grade_based != null ? `course grade ${e.course_grade_based}` : null,
    e.self_declared != null ? `self-declared ${e.self_declared} (does not count)` : null
  ].filter(Boolean);
  return `<div class="skill-row">
    <div><div class="name">${esc(s.skill_name)}</div><div class="ev">${parts.length ? esc(parts.join(' · ')) : 'no evidence yet'}</div></div>
    <div><div class="bar" title="level ${s.estimated_level}, required ${s.required_level}"><span style="width:${Math.min(100, s.estimated_level)}%"></span><i style="left:${Math.min(100, s.required_level)}%"></i></div>
      <div class="nums"><span>level ${s.estimated_level}</span><span>required ${s.required_level}</span></div></div>
    <div class="pill-row" style="justify-content:flex-end;">${badge(txt, kind)} ${s.evidence_basis ? tierBadge(s.evidence_basis === 'mixed' ? 'strong' : s.evidence_basis) : ''}</div>
  </div>`;
};

export function renderProgress(container, state) {
  if (!state.studentId) return needStudent(container);
  container.innerHTML = `<div class="screen-card"><div id="pg-body" class="loading-state">Evaluating the evidence ledger…</div></div>`;
  load();

  async function load(flash = '') {
    const body = document.getElementById('pg-body');
    try {
      const d = await api.getProgress(state.studentId);
      const cc = d.course_completion; const pf = d.proficiency; const th = pf.thresholds;
      const relevant = cc.goal_relevant_completed.length + cc.goal_relevant_in_progress.length;
      const tierCount = (t) => d.evidence.filter((e) => e.reliability_tier === t).length;
      body.className = '';
      body.innerHTML = `
        ${pageHeader({
          eyebrow: 'Demonstrate mastery',
          title: esc(d.goal_name),
          subtitle: 'Two separate ledgers. Passing a course is recorded on the left. Mastery is only what you have demonstrated under assessment, on the right.',
          actions: '<a class="btn btn-outline" href="#learn">Learn &amp; practise</a><a class="btn btn-primary" href="#adapt">Try an adaptation →</a>'
        })}
        ${flash}
        <div class="two-ledgers">
          <div class="card"><div class="ledger">
            ${ring(relevant ? 100 * cc.goal_relevant_completed.length / relevant : 0, 'passed', 104)}
            <div><div class="eyebrow">Ledger 1</div><h3>Course completion</h3>
              <div class="small">${cc.completed_courses} courses passed · ${cc.registered_this_semester} registered now · ${cc.goal_relevant_completed.length} of ${relevant} goal-relevant passed</div>
              <p class="small muted" style="margin-top:6px;">${esc(cc.note)}</p></div></div>
            <table class="table" style="margin-top:12px;"><thead><tr><th>Goal-relevant course</th><th>State</th></tr></thead><tbody>
              ${cc.goal_relevant_completed.map((c) => `<tr><td><span class="code">${esc(c.course_id)}</span> ${esc(c.title)}<div class="small muted">${c.skills.map(skill).join(', ')}</div></td><td>${badge('passed', 'success')}</td></tr>`).join('')}
              ${cc.goal_relevant_in_progress.map((c) => `<tr><td><span class="code">${esc(c.course_id)}</span> ${esc(c.title)}<div class="small muted">${c.skills.map(skill).join(', ')}</div></td><td>${badge('registered', 'info')}</td></tr>`).join('')}
              ${relevant === 0 ? '<tr><td colspan="2" class="muted">No degree course maps to this goal\'s skills; the goal is pursued through its own roadmap.</td></tr>' : ''}</tbody></table></div>

          <div class="card"><div class="ledger">
            ${ring(pf.percentage, 'demonstrated', 104)}
            <div><div class="eyebrow">Ledger 2</div><h3>Demonstrated proficiency</h3>
              <div class="small">${pf.skills_demonstrated} of ${pf.skills_total} goal skills demonstrated · goal mastery ${pf.goal_demonstrated ? badge('demonstrated', 'success') : badge('not yet', 'warning')}</div>
              <p class="small muted" style="margin-top:6px;">Thresholds: timed quiz ${th.timed_quiz}% · project ${th.rubric_project}% · mock interview ${th.mock_interview}%</p></div></div>
            <div class="criteria" style="margin-top:12px;">${pf.goal_level.map((g) => `<div class="criterion"><span>${esc(g.name)}</span><span>${g.achieved} / ${g.required} ${g.met ? badge('met', 'success') : badge('open', 'warning')}</span></div>`).join('')}</div>
            ${pf.completed_but_not_demonstrated.length ? `<div class="alert alert-warning small"><strong>Completed ≠ mastered:</strong> ${pf.completed_but_not_demonstrated.map(skill).join(', ')}. The course is passed but no timed assessment at ${th.timed_quiz}% or better is on record.</div>` : ''}</div>
        </div>

        ${section('Skill by skill', pf.skills.length ? `<div class="card">${pf.skills.map(skillRow).join('')}</div>
          <p class="small muted" style="margin-top:6px;">Bar: evidence-weighted level. Red mark: level the goal requires.</p>` : empty('This goal has no skill requirements in the knowledge base.'), `${pf.skills_demonstrated}/${pf.skills_total} demonstrated`)}

        ${section('Evidence', tabs('evidence', [
          { id: 'log', label: 'Record new evidence', html: `<div class="card">
              <p class="small muted">Assessed evidence (timed quiz, rubric-scored project, mock interview) can demonstrate a skill. A self-rating is recorded as weak evidence and never counts towards mastery.</p>
              <div class="filters"><select id="ev-skill">${pf.skills.map((s) => `<option value="${s.skill_id}">${esc(s.skill_name)}</option>`).join('')}</select>
                <select id="ev-type"><option value="timed_quiz">Timed quiz</option><option value="project_rubric">Rubric-scored project</option><option value="mock_interview">Mock interview</option><option value="self_declaration">Self-rating (weak)</option></select>
                <input id="ev-score" type="number" min="0" max="100" value="80" class="inline-input" style="width:90px;" aria-label="Score" /><button class="btn btn-primary" id="ev-add">Record and re-plan</button></div>
              <div id="ev-msg"></div></div>` },
          { id: 'ledger', label: `Ledger (latest ${d.evidence.length})`, html: `
              <div class="card" style="margin-bottom:10px;">${stackBar([{ label: 'Strong', value: tierCount('strong'), cls: 's1' }, { label: 'Medium', value: tierCount('medium'), cls: 's2' }, { label: 'Weak (self-declared)', value: tierCount('weak'), cls: 's3' }])}
                <p class="small muted" style="margin-top:6px;">Tier weights: strong ${d.evidence_weights.tier_weights.strong}, medium ${d.evidence_weights.tier_weights.medium}, weak ${d.evidence_weights.tier_weights.weak}. Self-declared evidence alone is capped at level 40.</p></div>
              <div style="overflow-x:auto;"><table class="table"><thead><tr><th>Skill</th><th>Source</th><th>Score</th><th>Reliability</th><th>Note</th></tr></thead><tbody>
                ${d.evidence.map((e) => `<tr><td>${esc(e.skill_name)}</td><td>${esc(SOURCE_LABEL[e.source_type] || e.source_type)}</td><td>${e.score}</td><td>${tierBadge(e.reliability_tier)}</td><td class="small muted">${esc(e.notes || '')}</td></tr>`).join('')}</tbody></table></div>` }
        ]))}`;

      wireTabs(body);
      const btn = document.getElementById('ev-add');
      if (btn) btn.addEventListener('click', async () => {
        const msg = document.getElementById('ev-msg');
        btn.disabled = true;
        try {
          const r = await api.addEvidence(state.studentId, { skill_id: document.getElementById('ev-skill').value, source_type: document.getElementById('ev-type').value, score: parseFloat(document.getElementById('ev-score').value) });
          await load(`<div class="alert alert-success">Recorded as ${esc(r.reliability_tier)} evidence. Roadmap v${r.old_version} → v${r.new_version}.<br/>${md(r.what_changed_and_why || '')}</div>`);
        } catch (err) { msg.innerHTML = errorBox(err); btn.disabled = false; }
      });
    } catch (err) { body.className = ''; body.innerHTML = errorBox(err); }
  }
}
