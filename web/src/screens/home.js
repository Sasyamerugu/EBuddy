import { api } from '../api/client.js';
import { renderSignup } from './signup.js';
import { buddy, play, celebrateNewlyProven, celebrateClearedCatchUps, getBuddyPrefs, saveBuddyPrefs, computeWellbeingProfile, BUDDY_MOODS } from '../buddy.js';
import { weekCardHtml, readinessCardHtml, startTour, tourSeen } from '../engage.js';
import { computeTrackers, semBars } from '../tracker.js';
import { setCalm, isCalm, CALM_MOODS } from '../calm.js';
import { liven } from '../motion.js';

// a tick on this screen (the weekly list) redraws the trackers at once
let homeCtx = null;
document.addEventListener('ebuddy:done', () => {
  if (!homeCtx || !document.getElementById('home-trackers')) return;
  clearTimeout(homeCtx.timer);
  homeCtx.timer = setTimeout(() => {
    const el = document.getElementById('home-trackers'); if (!el) return;
    const c = homeCtx; const trk = computeTrackers(c.sid, c.plan, c.learn, c.passed);
    // the numbers run from where they were to where they are now, so the change is the thing you see
    const was = [...el.querySelectorAll('[data-count]')].map((x) => x.dataset.count);
    const wasW = [...el.querySelectorAll('.progress > span')].map((b) => b.style.width);
    el.outerHTML = trackersCardHtml(trk, c.goalName, c.pf);
    const now = document.getElementById('home-trackers');
    now.querySelectorAll('[data-count]').forEach((x, i) => { if (was[i] != null) x.dataset.from = was[i]; });
    const stop = document.getElementById('hl-learn');
    const ac = trk.academic;
    if (stop && ac.total) {
      const n = stop.querySelector('[data-count]');
      if (n) { n.dataset.from = n.dataset.count; n.dataset.count = ac.done; n.textContent = ac.done; }
      const done = ac.done >= ac.total;
      stop.classList.toggle('is-done', done);
      const badge = stop.querySelector('.hl-n');
      if (badge && !stop.classList.contains('is-now')) badge.textContent = done ? '✓' : '3';
    }
    now.querySelectorAll('.progress > span').forEach((b, i) => {
      b.style.animation = 'none';
      if (wasW[i] == null || wasW[i] === b.style.width) return;
      const to = b.style.width; b.style.width = wasW[i];
      b.getBoundingClientRect();
      requestAnimationFrame(() => { b.style.width = to; });
    });
    liven(now, { ms: 600 });
    if (stop) liven(stop, { ms: 600 });
  }, 60);
});

// Right of the weekly list: how far the student is from their role, and through their degree, Semesters 1-8.
// Both move when "Mark as done" is tapped in My plan or Learn & practise (career and academic items respectively).
function trackersCardHtml(trk, goalName, pf) {
  const g = trk.goal; const d = trk.degree; const left = Math.max(0, g.total - g.done);
  return `<div class="card home-trackers" id="home-trackers">
    <div class="ht-block">
      <div class="eyebrow">Career goal · Semesters 1-8</div>
      <div class="ht-top"><strong class="ht-pct"><span data-count="${g.pct}">${g.pct}</span>%</strong><div class="small">of the way to <strong>${esc(goalName || 'your goal')}</strong>
        <div class="muted">${g.total ? (left ? `${plural(left, 'step')} left · ${g.done} of ${g.total} done` : 'Every goal step is done!') : 'No goal steps in your plan yet'}</div></div></div>
      <div class="progress gp-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${g.pct}" aria-label="Career goal progress"><span style="width:${g.pct}%"></span></div>
      ${semBars(g.bySem)}
      <a class="small ht-link" href="#learn" data-ws-view="career">Work on my goal →</a>
    </div>
    <div class="ht-block">
      <div class="eyebrow">Academic · Semesters 1-8</div>
      <div class="ht-top"><strong class="ht-pct"><span data-count="${d.pct}">${d.pct}</span>%</strong><div class="small">of your degree courses done
        <div class="muted">${d.done} of ${plural(d.total, 'course')}${d.passed ? ` · ${d.passed} already passed` : ''} · this semester ${trk.academic.done} of ${trk.academic.total}</div></div></div>
      <div class="progress gp-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${d.pct}" aria-label="Academic progress"><span style="width:${d.pct}%"></span></div>
      ${semBars(d.bySem)}
      <a class="small ht-link" href="#plan" data-ws-view="academic">See my semesters →</a>
    </div>
    ${pf && (pf.skills || []).length ? `<details class="more-dd"><summary>Skill readiness from your tests</summary><div class="more-body">${readinessCardHtml(pf, goalName)}</div></details>` : ''}
  </div>`;
}
import { plural, esc, badge, TAG_LABELS, errorBox, ring, section, store, skillName, doneSet, doneCount } from '../ui.js';

const branchName = (p) => (p === 'BTECH_EE' ? 'Electrical Engineering' : 'Metallurgical & Materials Engineering');
const first = (name) => String(name || '').split(/\s+/)[0] || 'there';

const PRINCIPLES = [
  ['⚖', 'Rules decide, AI explains', 'Every course and every "ready / not ready" verdict comes from clear rules you can check. The AI chat only explains them.'],
  ['◎', 'Tests count more than claims', 'A test result counts far more than saying "I am good at it". A self-rating alone can never skip a topic.'],
  ['✓', 'Passed is not the same as mastered', 'Passing a course and proving a skill in a test are tracked separately.'],
  ['ⓘ', 'Honest labels', 'Sample or unreviewed data is marked as such on screen.']
];

// One student per interesting situation, so anyone can jump straight to an edge case.
function featuredProfiles(students) {
  const picks = []; const used = new Set();
  for (const tag of ['ACTIVE_BACKLOG', 'INTEREST_EVIDENCE_CLASH', 'MID_DEGREE_GOAL_SWITCH', 'TIGHT_WEEKLY_HOURS']) {
    const s = students.find((x) => (x.edge_case_tags || []).includes(tag) && !used.has(x.student_id));
    if (s) { picks.push([s, TAG_LABELS[tag] || tag]); used.add(s.student_id); }
  }
  for (const fam of [...new Set(students.map((s) => s.goal_family))]) {
    if (picks.length >= 8) break;
    const s = students.find((x) => x.goal_family === fam && !used.has(x.student_id));
    if (s) { picks.push([s, fam]); used.add(s.student_id); }
  }
  return picks;
}

function nextStep(prog, plan, proposals) {
  const tested = (prog.evidence || []).filter((e) => ['diagnostic', 'timed_quiz', 'quiz', 'topic_test', 'full_mock'].includes(e.source_type)).length;
  const pf = prog.proficiency || {};
  if (proposals.length) return { title: 'Review a suggested change to your plan', why: 'The buddy suggested a change. Nothing changes until you say yes.', href: '#plan', cta: 'Review it', focus: 'changes', step: 'plan' };
  if (tested === 0) return { title: 'Take a 5-minute level check', why: 'We only know your course grades so far. A short test makes your plan fit you better.', href: '#diagnostic', cta: 'Start the check', step: 'assess' };
  if (plan && plan.validation && !plan.validation.passed) return { title: 'Look at your plan', why: 'Something in the latest version needs attention.', href: '#plan', cta: 'Open my plan', step: 'plan' };
  if ((pf.completed_but_not_demonstrated || []).length) return { title: 'Prove a skill you have studied', why: `You passed the course for ${plural(pf.completed_but_not_demonstrated.length, 'skill')} but have not shown it in a test yet.`, href: '#learn', cta: 'Practise now', step: 'prove' };
  if ((pf.skills_demonstrated || 0) < (pf.skills_total || 0)) return { title: "Continue this semester's learning", why: `${plural((pf.skills_total || 0) - (pf.skills_demonstrated || 0), 'skill')} for your goal still to prove.`, href: '#learn', cta: 'Learn & practise', step: 'learn' };
  return { title: 'You are on track', why: 'Every skill for your goal is proven. Keep ticking off goal steps to finish the whole goal.', href: '#progress', cta: 'See my progress', step: 'prove' };
}

// The loop at a glance: four stops, each with its real status, and the stop "Your next step" points at filled in.
// It is a map, not a second call to action, so it stays quiet: outlines, ticks, one solid stop.
function loopRailHtml(prog, plan, proposals, trk, next) {
  const tested = (prog.evidence || []).filter((e) => ['diagnostic', 'timed_quiz', 'quiz', 'topic_test', 'full_mock'].includes(e.source_type)).length;
  const pf = prog.proficiency || {};
  const sems = (plan && plan.semesters) || [];
  const checked = plan && plan.validation ? plan.validation.passed : true;
  const ac = trk.academic || { done: 0, total: 0 };
  const proven = pf.skills_demonstrated || 0; const skills = pf.skills_total || 0;
  const stops = [
    { key: 'assess', n: 1, title: 'Check my level', href: '#diagnostic',
      sub: tested ? `${plural(tested, 'test')} taken` : 'About 5 minutes', done: tested > 0 },
    { key: 'plan', n: 2, title: 'My plan', href: '#plan',
      sub: proposals.length ? `${plural(proposals.length, 'change')} to review` : (checked ? `Checked · ${plural(sems.length, 'semester')}` : 'Needs a look'),
      done: checked && !proposals.length && sems.length > 0 },
    { key: 'learn', n: 3, title: 'Learn & practise', href: '#learn',
      sub: ac.total ? `<span data-count="${ac.done}">${ac.done}</span> of ${ac.total} done this semester` : 'Nothing set this semester',
      done: ac.total > 0 && ac.done >= ac.total, id: 'hl-learn' },
    { key: 'prove', n: 4, title: 'Prove it', href: '#progress',
      sub: skills ? `<span data-count="${proven}">${proven}</span> of ${plural(skills, 'skill')} proven` : 'No skills to prove yet',
      done: skills > 0 && proven >= skills }
  ];
  return `<nav class="home-loop" aria-label="Your learning loop">${stops.map((s) => {
    const now = s.key === next.step;
    return `<a class="hl-step hl-${s.key}${s.done ? ' is-done' : ''}${now ? ' is-now' : ''}" href="${s.href}"${now ? ' aria-current="step"' : ''}${s.id ? ` id="${s.id}"` : ''}>
      <span class="hl-n" aria-hidden="true">${s.done && !now ? '✓' : s.n}</span>
      <span class="hl-body"><span class="hl-t">${esc(s.title)}${now ? ' <em class="hl-tag">Next</em>' : ''}</span><span class="hl-s">${s.sub}</span></span>
    </a>`;
  }).join('')}</nav>`;
}

export function renderHome(container, state, navigate) {
  container.innerHTML = '<div class="screen-card"><div class="loading-state">Loading…</div></div>';
  if (!state.studentId) return renderWelcome(container, state, navigate);
  renderStudent(container, state);
}

// No profile yet: the sign-up comes first; the sample students stay one click away.
async function renderWelcome(container, state, navigate) {
  renderSignup(container, state, navigate || ((h) => { window.location.hash = h; }));
  let students = [];
  try { students = (await api.listStudents()).students; } catch (err) { return; }  // the sign-up works without them
  const box = document.createElement('div');
  box.className = 'signup-samples';
  box.innerHTML = section('Or explore a sample student', `<div class="featured">${featuredProfiles(students).map(([s, why]) => `<button data-id="${esc(s.student_id)}">
      <div class="pill-row" style="margin-bottom:8px;">${badge(why, 'info')}</div><strong>${esc(s.name)}</strong>
      <div class="small muted">${s.programme_id === 'BTECH_EE' ? 'EE' : 'MME'} · Semester ${s.current_semester}</div><div class="small">${esc(s.goal_name)}</div></button>`).join('')}</div>`,
    '75 made-up profiles with different goals and edge cases');
  container.appendChild(box);
  box.querySelectorAll('.featured button').forEach((b) => b.addEventListener('click', () => state.selectProfile(b.dataset.id)));
}

async function renderStudent(container, state) {
  const fresh = store.get('ebuddy_just_signed_up') === '1';
  store.remove('ebuddy_just_signed_up');
  try {
    const [ov, prog, plan, props, learn] = await Promise.all([
      api.getOverview(state.studentId), api.getProgress(state.studentId), api.getPlanV2(state.studentId),
      api.getProposals(state.studentId).catch(() => ({ proposals: [] })), api.getLearnV2(state.studentId).catch(() => null)
    ]);
    const passed = (prog.course_completion || {}).completed_courses;
    const trk = computeTrackers(state.studentId, plan, learn, passed);
    homeCtx = { sid: state.studentId, plan, learn, passed, goalName: ov.goal_name, pf: prog.proficiency || {} };
    const next = nextStep(prog, plan, props.proposals || []);
    const wb = (plan.horizon && plan.horizon.weekly_budget) || {};
    const cur = (plan.semesters || []).find((s) => s.is_current);
    const pf = prog.proficiency || {};
    const prefs = getBuddyPrefs();
    const wbHome = computeWellbeingProfile(prefs, ov.goal_name || 'your goal');
    container.innerHTML = `
      <div class="home-greeting with-buddy">
        <div id="home-buddy-slot">${buddy('wave', 64, `${prefs.name} waving hello`)}</div>
        <div>
          <h2>Hi ${esc(first(ov.name))}</h2>
          <p class="subtitle">Semester ${ov.current_semester}, ${esc(branchName(ov.programme_id))} · Goal: <strong>${esc(ov.goal_name)}</strong> · Companion: <strong>${esc(prefs.name)}</strong></p>
          <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-top:4px;">
            <button type="button" class="link-btn tour-link" id="tour-again">Show me around</button>
            <a class="link-btn" href="#welcome">Customize ${esc(prefs.name)}</a>
          </div>
          <div class="home-mood-strip" id="home-mood-strip" aria-label="In this moment, how do you feel?">
            <span class="home-mood-label">How do you feel today?</span>
            ${BUDDY_MOODS.map((m) => `<button type="button" class="home-mood-pill ${prefs.mood === m.id ? 'on' : ''}" data-hm="${esc(m.id)}">${esc(m.label)}</button>`).join('')}
          </div>
          <p class="small muted" id="home-wb-note" style="margin:8px 0 0;">${esc(wbHome.reflection)}</p>
          ${doneCount() ? `<p class="small done-count"><span class="done-tick-sm" aria-hidden="true">✓</span> You have marked ${plural(doneCount(), 'thing')} as done. Keep going!</p>` : ''}
        </div>
      </div>

      ${fresh ? `<div class="alert alert-success"><strong>Your plan is ready.</strong> It is built from what you told us. Start with
        <a href="#diagnostic">Check my level</a> so the plan uses your real level, not just your course list.</div>` : ''}
      ${loopRailHtml(prog, plan, props.proposals || [], trk, next)}

      <a class="next-card" href="${next.href}"${next.focus ? ` data-focus="${esc(next.focus)}"` : ''}>
        <div><div class="eyebrow">Your next step</div><h3>${esc(next.title)}</h3><p class="small muted">${esc(next.why)}</p></div>
        <span class="btn btn-primary">${esc(next.cta)} →</span>
      </a>

      ${ov.goal_family === 'MBA' ? `<a class="next-card" href="#mba">
        <div><div class="eyebrow">Your MBA workspace</div><h3>Core to MBA</h3><p class="small muted">Routes, aptitude check, weekly guidance, mocks and interview practice.</p></div>
        <span class="btn btn-outline">Open Core to MBA →</span>
      </a>` : ''}

      <div class="engage-row">${weekCardHtml(state.studentId, plan)}${trackersCardHtml(trk, ov.goal_name, pf)}</div>

      <div class="home-cards">
        <a class="home-card" href="#plan">
          <div class="label">This semester</div>
          <div class="value"><span data-count="${cur ? cur.courses.length : 0}">${cur ? cur.courses.length : 0}</span> ${cur && cur.courses.length === 1 ? 'course' : 'courses'}</div>
          <div class="sub">${cur ? `${cur.credits} credits` : ''}${cur && cur.remediation.length ? ` · ${plural(cur.remediation.length, 'catch-up block')}` : ''}</div>
          <span class="go">See my plan →</span>
        </a>
        <a class="home-card" href="#learn">
          <div class="label">Study time per week</div>
          <div class="value">${wb.allocated_hours != null ? (Number.isInteger(wb.allocated_hours) ? `<span data-count="${wb.allocated_hours}">${wb.allocated_hours}</span> h` : `${wb.allocated_hours} h`) : '—'}</div>
          <div class="sub">${wb.cap_hours ? `You said you have ${wb.cap_hours} h${wb.compressed ? ' (plan squeezed to fit)' : ''}` : 'No weekly limit set'}</div>
          <span class="go">Learn & practise →</span>
        </a>
        <a class="home-card ring-card" href="#progress">
          ${ring(pf.percentage || 0, 'proven', 86)}
          <div><div class="label">Skills proven</div><div class="value"><span data-count="${pf.skills_demonstrated ?? 0}">${pf.skills_demonstrated ?? 0}</span> of ${pf.skills_total ?? 0}</div><span class="go">My progress →</span></div>
        </a>
      </div>

      ${plan.mismatch_warning ? `<div class="alert alert-warning"><strong>Heads-up:</strong> your interests and your results so far point in different directions, so your plan starts with the basics first. <a href="#plan">See why</a></div>` : ''}

      <details class="card how-card"><summary><strong>How does Ebuddy decide?</strong></summary>
        <div class="principles" style="margin-top:12px;">${PRINCIPLES.map(([ico, t, d]) => `<div class="principle"><span class="ico" aria-hidden="true">${ico}</span><div><strong>${esc(t)}</strong><div class="small muted">${esc(d)}</div></div></div>`).join('')}</div>
      </details>`;
    liven(container);
    if (!celebrateNewlyProven(state.studentId, pf.skills)) celebrateClearedCatchUps(state.studentId, plan, skillName);
    const wireBuddyClick = () => {
      const hb = container.querySelector('#home-buddy-slot .buddy');
      if (hb) hb.addEventListener('click', () => play(hb, 'cheer', 2400));
    };
    wireBuddyClick();
    container.querySelectorAll('#home-mood-strip [data-hm]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const nextPrefs = saveBuddyPrefs({ mood: btn.dataset.hm });
        // feeling tired or overwhelmed turns calm mode on across the app
        if (CALM_MOODS.includes(nextPrefs.mood) && !isCalm()) setCalm(true);
        container.querySelectorAll('#home-mood-strip [data-hm]').forEach((b) => b.classList.toggle('on', b.dataset.hm === nextPrefs.mood));
        const slot = container.querySelector('#home-buddy-slot');
        if (slot) {
          slot.innerHTML = buddy('cheer', 64, `${nextPrefs.name} feeling ${nextPrefs.mood}`, nextPrefs);
          wireBuddyClick();
        }
        const wbNote = container.querySelector('#home-wb-note');
        if (wbNote) wbNote.textContent = computeWellbeingProfile(nextPrefs, ov.goal_name || 'your goal').reflection;
      });
    });
    container.querySelector('#tour-again').addEventListener('click', () => startTour());
    if (!tourSeen()) setTimeout(() => { if (container.isConnected && container.querySelector('.next-card')) startTour(); }, 700);
    container.querySelectorAll('[data-focus]').forEach((a) => a.addEventListener('click', () => {
      try { sessionStorage.setItem('ebuddy_focus', a.dataset.focus); } catch (e) { /* storage blocked: plain link */ }
    }));
  } catch (err) { container.innerHTML = errorBox(err); }
}
