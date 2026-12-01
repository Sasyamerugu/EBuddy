import { api } from '../api/client.js';
import { esc, badge, tagBadges, TAG_LABELS, errorBox, STAGES } from '../ui.js';

const branchName = (p) => (p === 'BTECH_EE' ? 'Electrical Engineering' : 'Metallurgical & Materials Engg.');
const first = (name) => String(name || '').split(/\s+/)[0] || 'there';

const PRINCIPLES = [
  ['⚖', 'A deterministic planner decides', 'Every course, credit load and verdict comes from rules you can audit. The LLM only explains and converses.'],
  ['◎', 'Evidence over claims', 'Assessed results outweigh self-ratings. A self-declaration alone is capped at level 40 and never skips content.'],
  ['✓', 'Completed is not mastered', 'Passing a course and demonstrating a skill are kept in two separate ledgers.'],
  ['ⓘ', 'Honest data labels', 'Unreviewed or sample data is labelled on screen. Nothing is shown as verified without a confirmed source.']
];

const DEMO = [
  ['Pick an edge-case profile', 'Use the switcher (Ctrl+K): try one with an active backlog or an interest-vs-evidence clash.', '#onboard', 'Profiles'],
  ['Assess', 'Adaptive diagnostic: difficulty starts from assessed evidence; self-ratings carry no weight.', '#diagnostic', 'Diagnostic'],
  ['Personalise', 'Semester-by-semester roadmap. Open any course to see why it is there and which rule it satisfies.', '#plan', 'Roadmap'],
  ['Adapt', 'Run "Weak quiz" in the simulator: a remedial block appears, with a diff and a reason per change.', '#adapt', 'Simulator'],
  ['Demonstrate mastery', 'Two ledgers: course completion vs demonstrated proficiency, skill by skill.', '#progress', 'Mastery'],
  ['Ask the buddy', 'Ask "Why is this course on my roadmap?" Answers are grounded in the plan; injections are refused.', '#chat', 'Chat']
];

function principlesCard() {
  return `<div class="card"><h3>How Ebuddy decides</h3><div class="principles" style="margin-top:10px;">
    ${PRINCIPLES.map(([ico, t, d]) => `<div class="principle"><span class="ico" aria-hidden="true">${ico}</span><div><strong>${esc(t)}</strong><div class="small muted">${esc(d)}</div></div></div>`).join('')}
  </div></div>`;
}

function demoCard() {
  return `<div class="card"><div class="flex-between"><h3>Six-minute walkthrough</h3><span class="badge badge-info">for reviewers</span></div>
    <ol class="demo-steps" style="margin-top:6px;">
      ${DEMO.map(([t, d, href, cta]) => `<li><div><div class="title">${esc(t)}</div><div class="desc">${esc(d)}</div></div><a class="btn btn-outline btn-sm" href="${href}">${esc(cta)} →</a></li>`).join('')}
    </ol></div>`;
}

// One profile per interesting situation, so a reviewer can jump straight to an edge case.
function featuredProfiles(students) {
  const picks = [];
  const used = new Set();
  const want = ['ACTIVE_BACKLOG', 'INTEREST_EVIDENCE_CLASH', 'MID_DEGREE_GOAL_SWITCH', 'TIGHT_WEEKLY_HOURS', 'CGPA_ON_MINOR_CUTOFF', 'TIGHT_CREDIT_CAP'];
  for (const tag of want) {
    const s = students.find((x) => (x.edge_case_tags || []).includes(tag) && !used.has(x.student_id));
    if (s) { picks.push([s, TAG_LABELS[tag] || tag]); used.add(s.student_id); }
  }
  for (const fam of [...new Set(students.map((s) => s.goal_family))]) {
    if (picks.length >= 9) break;
    const s = students.find((x) => x.goal_family === fam && !used.has(x.student_id));
    if (s) { picks.push([s, fam]); used.add(s.student_id); }
  }
  return picks;
}

function nextAction(ov, prog, plan, proposals) {
  const diag = (prog.evidence || []).filter((e) => ['diagnostic', 'timed_quiz', 'quiz', 'topic_test', 'full_mock'].includes(e.source_type)).length;
  const pf = prog.proficiency || {};
  if (proposals.length) return { stage: 'personalise', title: `Review ${proposals.length} pending change proposal${proposals.length > 1 ? 's' : ''}`, why: 'Other agents can only propose changes; the roadmap changes when you approve.', href: '#plan', cta: 'Review proposals' };
  if (diag === 0) return { stage: 'assess', title: 'Take the adaptive diagnostic', why: 'There is no assessed result on record yet, so the roadmap relies on course grades alone.', href: '#diagnostic', cta: 'Start diagnostic' };
  if (plan && plan.validation && !plan.validation.passed) return { stage: 'personalise', title: 'Check the roadmap', why: 'This version did not pass a hard validation check.', href: '#plan', cta: 'Open roadmap' };
  if ((pf.completed_but_not_demonstrated || []).length) return { stage: 'mastery', title: 'Turn completed courses into demonstrated skills', why: `${pf.completed_but_not_demonstrated.length} skill(s) have a passed course but no timed assessment at the threshold.`, href: '#progress', cta: 'See the gaps' };
  if ((pf.skills_demonstrated || 0) < (pf.skills_total || 0)) return { stage: 'learn', title: 'Continue this semester\'s learning and practice', why: `${(pf.skills_total || 0) - (pf.skills_demonstrated || 0)} goal skill(s) are not demonstrated yet.`, href: '#learn', cta: 'Learn & practise' };
  return { stage: 'adapt', title: 'See how the plan adapts', why: 'All goal skills are demonstrated. Try a scenario to see the re-planning logic.', href: '#adapt', cta: 'Open simulator' };
}

function loopCards(ov, prog, plan, next) {
  const pf = prog.proficiency || {};
  const tiers = ov.evidence_by_tier || {};
  const wb = (plan && plan.horizon && plan.horizon.weekly_budget) || {};
  const assessed = (prog.evidence || []).filter((e) => e.reliability_tier === 'strong' && e.source_type !== 'course_grade').length;
  const cur = plan ? (plan.semesters || []).find((s) => s.is_current) : null;
  const info = {
    assess: [assessed ? `${assessed}` : '—', assessed ? 'assessed results' : 'no assessment yet', assessed > 0],
    personalise: [plan ? `v${plan.version}` : '—', plan && plan.validation && plan.validation.passed ? 'validated roadmap' : 'roadmap', !!plan],
    learn: [cur ? `${cur.courses.length}` : '—', 'courses this semester', !!cur],
    practise: [wb.allocated_hours != null ? `${wb.allocated_hours} h` : '—', `per week${wb.cap_hours ? ` of ${wb.cap_hours} h cap` : ''}`, !!wb.allocated_hours],
    adapt: [plan ? `${(plan.versions || []).length}` : '—', 'plan versions so far', plan && (plan.versions || []).length > 1],
    mastery: [`${pf.skills_demonstrated ?? 0}/${pf.skills_total ?? 0}`, 'goal skills demonstrated', (pf.skills_demonstrated || 0) > 0]
  };
  return `<div class="loop">${STAGES.map((s, i) => {
    const [val, hint, done] = info[s.id];
    const isNext = next.stage === s.id;
    return `<a class="loop-card${done ? ' done' : ''}${isNext ? ' next' : ''}" href="${s.href}">
      <span class="stage"><span class="n">${i + 1}</span>${esc(s.label)}</span>
      <span class="val">${esc(val)}</span><span class="hint">${esc(hint)}</span></a>`;
  }).join('')}</div>
  <p class="small muted" style="margin-top:8px;">Evidence ledger: ${badge(`${tiers.strong || 0} strong`, 'success')} ${badge(`${tiers.medium || 0} medium`, 'info')} ${badge(`${tiers.weak || 0} weak (self-declared)`, 'warning')}</p>`;
}

export function renderHome(container, state, navigate) {
  container.innerHTML = '<div class="screen-card"><div class="loading-state">Preparing your dashboard…</div></div>';
  if (!state.studentId) return renderWelcome(container, state);
  renderStudent(container, state);
}

async function renderWelcome(container, state) {
  let students = [];
  try { students = (await api.listStudents()).students; } catch (err) { container.innerHTML = errorBox(err); return; }
  const picks = featuredProfiles(students);
  const ee = students.filter((s) => s.programme_id === 'BTECH_EE').length;
  container.innerHTML = `
    <section class="hero">
      <div style="position:relative;z-index:1;">
        <div class="eyebrow">Personalised Learning Buddy · IIT Bhubaneswar</div>
        <h2>An academic buddy that plans from evidence, not guesses.</h2>
        <p class="lead">Ebuddy runs the full loop for B.Tech EE and MME students: <strong>Assess → Personalise → Learn → Practise → Adapt → Demonstrate mastery</strong>, for core, career-track, higher-studies, MBA, UPSC and startup goals.</p>
        <div class="hero-actions"><a class="btn btn-primary btn-lg" href="#onboard">Choose a student profile</a><button class="btn btn-outline btn-lg" id="hm-open-switch">Quick switch (Ctrl+K)</button></div>
      </div>
      <div class="profile-card">
        <div class="eyebrow" style="margin-bottom:6px;">Demo data</div>
        <div class="row"><span>Synthetic profiles</span><strong>${students.length}</strong></div>
        <div class="row"><span>EE / MME</span><strong>${ee} / ${students.length - ee}</strong></div>
        <div class="row"><span>Goal families</span><strong>${new Set(students.map((s) => s.goal_family)).size}</strong></div>
        <div class="row"><span>Edge-case profiles</span><strong>${students.filter((s) => (s.edge_case_tags || []).length).length}</strong></div>
        <p class="small muted" style="margin-top:8px;">No real students. Every profile is generated deterministically.</p>
      </div>
    </section>
    <div class="card" style="margin-top:20px;"><div class="flex-between"><h3>Start from an interesting situation</h3><span class="small muted">one click loads the profile and builds a validated roadmap</span></div>
      <div class="featured">${picks.map(([s, why]) => `<button data-id="${esc(s.student_id)}"><div class="pill-row" style="margin-bottom:6px;">${badge(why, 'warning')}</div>
        <strong>${esc(s.name)}</strong><div class="small muted">${s.programme_id === 'BTECH_EE' ? 'EE' : 'MME'} · Sem ${s.current_semester} · CGPA ${Number(s.cgpa).toFixed(2)}</div>
        <div class="small">${esc(s.goal_name)}</div></button>`).join('')}</div></div>
    <div class="home-grid">${demoCard()}${principlesCard()}</div>`;
  container.querySelectorAll('.featured button').forEach((b) => b.addEventListener('click', () => state.selectProfile(b.dataset.id)));
  document.getElementById('hm-open-switch').addEventListener('click', (e) => { e.stopPropagation(); document.getElementById('switcher-btn').click(); });
}

async function renderStudent(container, state) {
  try {
    const [ov, prog, plan, props] = await Promise.all([
      api.getOverview(state.studentId), api.getProgress(state.studentId), api.getPlanV2(state.studentId),
      api.getProposals(state.studentId).catch(() => ({ proposals: [] }))
    ]);
    const next = nextAction(ov, prog, plan, props.proposals || []);
    const wb = (plan.horizon && plan.horizon.weekly_budget) || {};
    const cur = (plan.semesters || []).find((s) => s.is_current);
    container.innerHTML = `
      <section class="hero">
        <div style="position:relative;z-index:1;">
          <div class="eyebrow">Semester ${ov.current_semester} · ${esc(ov.goal_family)}</div>
          <h2>Hi ${esc(first(ov.name))}, here is where you stand.</h2>
          <p class="lead">Goal: <strong>${esc(ov.goal_name)}</strong>. Roadmap version ${plan.version} ${plan.validation && plan.validation.passed ? 'passed every hard check' : 'needs attention'}, built by the deterministic planner from your transcript and assessed evidence.</p>
          <div class="hero-actions"><a class="btn btn-primary btn-lg" href="${next.href}">${esc(next.cta)} →</a><a class="btn btn-outline btn-lg" href="#plan">Open roadmap</a></div>
        </div>
        <div class="profile-card">
          <div class="flex-between" style="margin-bottom:6px;"><strong>${esc(ov.name)}</strong><span class="small muted">${esc(ov.student_id)}</span></div>
          <div class="row"><span>Programme</span><span>${esc(branchName(ov.programme_id))}</span></div>
          <div class="row"><span>Year · Semester</span><span>${ov.year} · ${ov.current_semester}</span></div>
          <div class="row"><span>CGPA</span><span>${ov.cgpa != null ? Number(ov.cgpa).toFixed(2) : '—'}${ov.backlogs ? ` · ${badge(`${ov.backlogs} backlog`, 'error')}` : ''}</span></div>
          <div class="row"><span>Weekly self-study cap</span><span>${ov.weekly_hours_cap ?? 'not set'}${ov.weekly_hours_cap ? ' h' : ''}</span></div>
          <div class="row"><span>Credit cap</span><span>${ov.credit_cap ?? 'none'}</span></div>
          ${(ov.edge_case_tags || []).length ? `<div class="pill-row" style="margin-top:8px;">${tagBadges(ov.edge_case_tags)}</div>` : ''}
        </div>
      </section>

      <div class="next-action">
        <div><div class="eyebrow">Next best step</div><h3>${esc(next.title)}</h3><div class="small muted">${esc(next.why)}</div></div>
        <a class="btn btn-primary" href="${next.href}">${esc(next.cta)}</a>
      </div>

      ${loopCards(ov, prog, plan, next)}

      <div class="stat-row">
        <div class="stat"><div class="label">This semester</div><div class="value">${cur ? cur.credits : '—'} cr</div><div class="sub">${cur ? cur.courses.length : 0} courses${cur && cur.remediation.length ? ` · ${cur.remediation.length} remedial` : ''}</div></div>
        <div class="stat"><div class="label">Weekly hours</div><div class="value">${wb.allocated_hours ?? '—'}</div><div class="sub">${wb.cap_hours ? `cap ${wb.cap_hours} h${wb.compressed ? ' · compressed to fit' : ''}` : 'no cap set'}</div></div>
        <div class="stat"><div class="label">Semesters planned</div><div class="value">${(plan.semesters || []).length}</div><div class="sub">to Semester 8</div></div>
        <div class="stat"><div class="label">Goal mastery</div><div class="value">${prog.proficiency && prog.proficiency.goal_demonstrated ? 'Yes' : 'Not yet'}</div><div class="sub">${prog.proficiency ? prog.proficiency.percentage : 0}% of goal skills</div></div>
      </div>

      ${plan.mismatch_warning ? `<div class="alert alert-warning"><strong>Interest vs evidence:</strong> ${esc(plan.mismatch_warning.explanation)}</div>` : ''}

      <div class="home-grid">${demoCard()}${principlesCard()}</div>`;
  } catch (err) { container.innerHTML = errorBox(err); }
}
