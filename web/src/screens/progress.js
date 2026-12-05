import { api } from '../api/client.js';
import { celebrateNewlyProven } from '../buddy.js';
import { readinessCardHtml } from '../engage.js';
import { computeTrackers, trackerList } from '../tracker.js';
import { plural, esc, badge, skill, needStudent, errorBox, tierBadge, md, pageHeader, section, ring, stackBar, tabs, wireTabs, empty, renderAdaptiveTierBadge, renderAdaptiveOfferCard, renderActiveRevisionBanner, wireAdaptiveActions } from '../ui.js';

const STATUS = {
  demonstrated: ['Proven', 'success'], course_completed_only: ['Passed, not proven yet', 'warning'],
  in_progress: ['In progress', 'info'], self_declared_only: ['Only self-rated', 'warning'], no_evidence: ['Not started', 'neutral']
};
const SOURCE_LABEL = {
  timed_quiz: 'Timed quiz', quiz: 'Quiz', diagnostic: 'Diagnostic', course_grade: 'Course grade', exercise: 'Practice exercise',
  project_rubric: 'Rubric-scored project', mock_interview: 'Mock interview', self_declaration: 'Self-declared',
  topic_test: 'Topic test', full_mock: 'Full mock', official_gate: 'Official GATE'
};

// What a student does to meet each goal-level criterion (same order as proficiency.goal_level from the server).
const CRITERION_ACTIONS = [
  ['project_rubric', 'Add a project score', 'a project graded with a rubric (for example a course or portfolio project)'],
  ['timed_quiz', 'Add a test score', 'a timed test; 3 answers on one skill in Learn &amp; practise also count as one'],
  ['mock_interview', 'Add an interview score', 'a mock interview scored by a mentor, senior or placement cell']
];

// What is still missing before a skill counts as proven, from the server's own criteria.
const stillNeeded = (s) => (s.criteria || []).filter((c) => c.counts_towards_mastery && !c.met).map((c) => {
  const m = /([<>]=?)\s*(\d+(?:\.\d+)?)/.exec(c.name || ''); const n = m ? m[2] : '';
  if (/timed/i.test(c.name)) return `a timed test score of ${n || 70}% or more`;
  if (/level/i.test(c.name)) return `level ${n || s.required_level} (now ${Math.round(Number(c.value) || 0)}; each good result raises it)`;
  return c.name;
});

const skillRow = (s) => {
  const [txt, kind] = STATUS[s.status] || [s.status, 'neutral'];
  const e = s.evidence;
  const parts = [
    e.timed_assessment_best != null ? `best test ${e.timed_assessment_best}%` : null,
    e.project_rubric_best != null ? `project ${e.project_rubric_best}%` : null,
    e.mock_interview_best != null ? `mock interview ${e.mock_interview_best}%` : null,
    e.course_grade_based != null ? `from course grade ${e.course_grade_based}` : null,
    e.self_declared != null ? `self-rated ${e.self_declared} (not counted)` : null
  ].filter(Boolean);
  return `<div class="skill-row">
    <div><div class="name">${esc(s.skill_name)}</div><div class="ev">${parts.length ? esc(parts.join(' · ')) : 'nothing yet'}</div>
      ${s.status !== 'demonstrated' && stillNeeded(s).length ? `<div class="ev still">To prove it: ${esc(stillNeeded(s).join(' and '))}</div>` : ''}</div>
    <div><div class="bar" title="level ${s.estimated_level}, required ${s.required_level}"><span style="width:${Math.min(100, s.estimated_level)}%"></span><i style="left:${Math.min(100, s.required_level)}%"></i></div>
      <div class="nums"><span>your level ${s.estimated_level}</span><span>needed ${s.required_level}</span></div></div>
    <div class="pill-row" style="justify-content:flex-end;">${badge(txt, kind)} ${s.evidence_basis ? tierBadge(s.evidence_basis === 'mixed' ? 'strong' : s.evidence_basis) : ''}
      ${s.status !== 'demonstrated' ? `<button type="button" class="btn btn-sm btn-outline" data-add-result="timed_quiz" data-skill="${esc(s.skill_id)}" aria-label="Add a test score for ${esc(s.skill_name)}">Add a test score</button>` : ''}</div>
  </div>`;
};

export function renderProgress(container, state) {
  if (!state.studentId) return needStudent(container);
  container.innerHTML = `<div class="screen-card"><div id="pg-body" class="loading-state">Evaluating the evidence ledger…</div></div>`;
  load();

  async function load(flash = '') {
    const body = document.getElementById('pg-body');
    try {
      const [d, plan, learn] = await Promise.all([api.getProgress(state.studentId),
        api.getPlanV2(state.studentId).catch(() => null), api.getLearnV2(state.studentId).catch(() => null)]);
      const trk = computeTrackers(state.studentId, plan, learn);
      const semName = trk.semester != null ? `Semester ${trk.semester}` : 'This semester';
      const cc = d.course_completion; const pf = d.proficiency; const th = pf.thresholds;
      const relevant = cc.goal_relevant_completed.length + cc.goal_relevant_in_progress.length;
      const tierCount = (t) => d.evidence.filter((e) => e.reliability_tier === t).length;
      const adaptive = d.adaptive_state || null;
      const retMark = Math.round((adaptive && adaptive.thresholds && adaptive.thresholds.return_at_or_above) ?? 60);
      const adaptiveBox = adaptive ? `<div class="card" style="margin-bottom:12px;">
        <div class="pill-row">${renderAdaptiveTierBadge(adaptive)}${adaptive.tier !== 'A' ? `<span class="chip">Return streak: ${adaptive.streak_count}/${adaptive.streak_target} at ${retMark}%+</span>` : '<span class="chip">Default path active</span>'}</div>
        ${adaptive.pending_offer ? renderAdaptiveOfferCard(adaptive.pending_offer) : ''}
        ${adaptive.active_revision ? renderActiveRevisionBanner(adaptive.active_revision) : ''}
      </div>` : '';
      body.className = '';
      body.innerHTML = `
        ${pageHeader({
          eyebrow: 'My progress',
          title: esc(d.goal_name),
          subtitle: 'Two different things: the courses you have passed, and the skills you have proven in a test. Only a test proves a skill.',
          actions: '<a class="btn btn-primary" href="#learn">Practise →</a>'
        })}
        ${flash}
        ${adaptiveBox}
        <div class="card goal-progress" id="goal-progress">
          <div class="gp-top"><div class="gp-pct"><strong>${trk.goal.pct}%</strong><span>of your goal done</span></div>
            <div><div class="eyebrow">Goal progress · Semesters 1-8</div><h3 style="margin:2px 0 2px;">${esc(d.goal_name)}</h3>
              <div class="small muted">${trk.goal.done} of ${plural(trk.goal.total, 'goal step')} marked done, across every semester. It grows each time you tap <strong>Mark as done</strong> on a goal step in My plan or Learn &amp; practise.</div></div></div>
          <div class="progress gp-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${trk.goal.pct}" aria-label="Goal progress"><span style="width:${trk.goal.pct}%"></span></div>
          ${trk.goal.bySem.length ? `<div class="gp-sems">${trk.goal.bySem.map((x) => `<div class="gp-sem${x.current ? ' now' : ''}" title="Semester ${x.semester}: ${x.done} of ${x.total} done"><div class="gp-sem-bar"><span style="height:${Math.round((100 * x.done) / x.total)}%"></span></div><small>S${x.semester}</small></div>`).join('')}</div>` : ''}
          ${pf ? `<details class="more-dd" style="margin-top:10px;"><summary>Skill readiness from your tests</summary><div class="more-body">${readinessCardHtml(pf, d.goal_name)}</div></details>` : ''}
        </div>
        <div class="two-ledgers">
          <div class="card"><div class="ledger">
            ${ring(trk.academic.pct, 'done', 104)}
            <div><div class="eyebrow">${semName}</div><h3>Academic progress</h3>
              <div class="small">${trk.academic.done} of ${plural(trk.academic.total, 'item')} done this semester: courses, catch-ups and practice from My plan and Learn &amp; practise.</div>
              <div class="small muted" style="margin-top:4px;">Starts again at 0% when the next semester begins.</div></div></div>
            ${trackerList(trk.academic)}
            <div class="filters" style="margin-top:8px;"><a class="btn btn-outline btn-sm" href="#plan" data-ws-view="academic">Mark items done in My plan →</a></div>
            <details class="more-dd" style="margin-top:8px;"><summary>Courses that matter for your goal</summary><div class="more-body">
            <div class="small">${cc.goal_relevant_completed.length} of ${relevant} courses that matter for your goal · ${cc.completed_courses} passed in total · ${cc.registered_this_semester} this semester</div>
            <table class="table" style="margin-top:12px;"><thead><tr><th>Course for your goal</th><th></th></tr></thead><tbody>
              ${cc.goal_relevant_completed.map((c) => `<tr><td><span class="code">${esc(c.course_id)}</span> ${esc(c.title)}<div class="small muted">${c.skills.map(skill).join(', ')}</div></td><td>${badge('passed', 'success')}</td></tr>`).join('')}
              ${cc.goal_relevant_in_progress.map((c) => `<tr><td><span class="code">${esc(c.course_id)}</span> ${esc(c.title)}<div class="small muted">${c.skills.map(skill).join(', ')}</div></td><td>${badge('this semester', 'info')}</td></tr>`).join('')}
              ${relevant === 0 ? '<tr><td colspan="2" class="muted">No degree course maps to this goal\'s skills; the goal is pursued through its own roadmap.</td></tr>' : ''}</tbody></table></div></details></div>

          <div class="card"><div class="ledger">
            ${ring(trk.career.pct, 'done', 104)}
            <div><div class="eyebrow">${semName}</div><h3>Career progress</h3>
              <div class="small">${trk.career.done} of ${plural(trk.career.total, 'item')} done this semester: goal steps, track resources, checkpoints and projects.</div>
              <div class="small muted" style="margin-top:4px;">Starts again at 0% when the next semester begins.</div></div></div>
            ${trackerList(trk.career)}
            <div class="filters" style="margin-top:8px;"><a class="btn btn-outline btn-sm" href="#learn" data-ws-view="career">Mark items done in Learn &amp; practise →</a></div>
            <details class="more-dd" style="margin-top:8px;"><summary>Skills proven by tests (${pf.skills_demonstrated} of ${pf.skills_total})</summary><div class="more-body">
            <div class="ledger"><div><h3>Skills proven</h3>
              <div class="small">${pf.skills_demonstrated} of ${pf.skills_total} skills for your goal ${pf.goal_demonstrated ? badge('goal reached', 'success') : ''}</div>
              <p class="small muted" style="margin-top:6px;">A skill counts as proven when you score ${th.timed_quiz}% or more in a timed test and reach the level your goal needs.</p></div></div>
            <div class="criteria" style="margin-top:12px;">${pf.goal_level.map((g, i) => {
              const [type, cta, how] = CRITERION_ACTIONS[i] || [];
              return `<div class="criterion"><span>${esc(g.name)}${!g.met && how ? `<details class="more-dd crit-how"><summary>What counts?</summary><div class="more-body small muted">${how}</div></details>` : ''}</span>
                <span class="crit-right">${g.achieved} done, ${g.required} needed ${g.met ? badge('met', 'success')
                  : type ? `<button type="button" class="btn btn-sm btn-primary" data-add-result="${type}">${cta} →</button>` : badge('open', 'warning')}</span></div>`;
            }).join('')}</div>
            ${pf.completed_but_not_demonstrated.length ? `<div class="alert alert-warning small"><strong>Passed but not proven yet:</strong> ${pf.completed_but_not_demonstrated.map((x) => `<button type="button" class="link-btn" data-add-result="timed_quiz" data-skill="${esc(x)}">${skill(x)}</button>`).join(', ')}.
              Answer 3 questions on it in <a href="#learn">Learn &amp; practise</a>, or add a timed test score you got elsewhere (tap a skill).</div>` : ''}</div></details></div>
        </div>

        ${section('Skill by skill', pf.skills.length ? `<div class="card">${pf.skills.map(skillRow).join('')}</div>
          <p class="small muted" style="margin-top:6px;">The bar is your level; the red mark is the level your goal needs.</p>` : empty('No skills are listed for this goal yet.'), `${pf.skills_demonstrated} of ${pf.skills_total} proven`)}

        <details class="card details-card"><summary><strong>Add a result or see all results</strong></summary><div style="margin-top:12px;">${tabs('evidence', [
          { id: 'log', label: 'Add a result', html: `<div>
              <p class="small muted">Add a test, project or mock-interview score. A self-rating is saved but never proves a skill.</p>
              <div class="filters"><select id="ev-skill">${pf.skills.map((s) => `<option value="${s.skill_id}">${esc(s.skill_name)}</option>`).join('')}</select>
                <select id="ev-type"><option value="timed_quiz">Timed test</option><option value="project_rubric">Graded project</option><option value="mock_interview">Mock interview</option><option value="self_declaration">Self-rating</option></select>
                <input id="ev-score" type="number" min="0" max="100" value="80" class="inline-input" style="width:90px;" aria-label="Score" /><button class="btn btn-primary" id="ev-add">Save and update my plan</button></div>
              <div id="ev-msg"></div></div>` },
          { id: 'ledger', label: `All results (${d.evidence.length})`, html: `
              <div class="card" style="margin-bottom:10px;">${stackBar([{ label: 'Tested', value: tierCount('strong'), cls: 's1' }, { label: 'Practice', value: tierCount('medium'), cls: 's2' }, { label: 'Self-rated', value: tierCount('weak'), cls: 's3' }])}
                <p class="small muted" style="margin-top:6px;">Tested results count the most. Self-ratings count the least and, on their own, can never take a skill above level 40.</p></div>
              <div style="overflow-x:auto;"><table class="table"><thead><tr><th>Skill</th><th>From</th><th>Score</th><th>Type</th><th>Note</th></tr></thead><tbody>
                ${d.evidence.map((e) => `<tr><td>${esc(e.skill_name)}</td><td>${esc(SOURCE_LABEL[e.source_type] || e.source_type)}</td><td>${e.score}</td><td>${tierBadge(e.reliability_tier)}</td><td class="small muted">${esc(e.notes || '')}</td></tr>`).join('')}</tbody></table></div>` }
        ])}</div></details>`;

      wireTabs(body);
      wireAdaptiveActions(body, api, state.studentId, (res) => load(res && res.message ? `<div class="alert alert-info" style="margin-bottom:12px;">${esc(res.message)}</div>` : ''));
      celebrateNewlyProven(state.studentId, pf.skills);
      body.querySelectorAll('[data-add-result]').forEach((b) => b.addEventListener('click', () => {
        const box = body.querySelector('#ev-add').closest('details');
        box.open = true;
        const logTab = box.querySelector('.tab[data-tab="log"]');
        if (logTab) logTab.click();
        const type = body.querySelector('#ev-type'); const sk = body.querySelector('#ev-skill');
        type.value = b.dataset.addResult;
        const notProven = pf.skills.find((x) => x.status !== 'demonstrated');
        if (b.dataset.skill) sk.value = b.dataset.skill; else if (notProven) sk.value = notProven.skill_id;
        box.classList.add('flash');
        setTimeout(() => box.classList.remove('flash'), 1600);
        box.scrollIntoView({ behavior: 'smooth', block: 'center' });
        setTimeout(() => body.querySelector('#ev-score').focus({ preventScroll: true }), 350);
      }));
      const btn = document.getElementById('ev-add');
      if (btn) btn.addEventListener('click', async () => {
        const msg = document.getElementById('ev-msg');
        btn.disabled = true;
        try {
          const r = await api.addEvidence(state.studentId, { skill_id: document.getElementById('ev-skill').value, source_type: document.getElementById('ev-type').value, score: parseFloat(document.getElementById('ev-score').value) });
          await load(`<div class="alert alert-success">Saved, and your plan was updated.<br/><span class="small">${md(r.what_changed_and_why || '')}</span></div>`);
        } catch (err) { msg.innerHTML = errorBox(err); btn.disabled = false; }
      });
    } catch (err) { body.className = ''; body.innerHTML = errorBox(err); }
  }
}
