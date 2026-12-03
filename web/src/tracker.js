// Progress from "Mark as done" ticks (My plan and Learn & practise), kept in this browser.
//   goal      – every career-goal step in Semesters 1-8, plus the current track step's extras (overall, never resets)
//   academic  – this semester's courses, catch-ups and practice (starts again at 0 each semester)
//   career    – this semester's goal steps plus the current track step's extras (starts again at 0 each semester)
// An item is one unit even if it can be ticked in two places (e.g. a course in My plan and in Learn); academic and
// career units never share an item, so a tick counts towards one of them only.
import { store, doneSet, esc, itemTitle, plainText, registerTwins } from './ui.js';

const SEM_KEY = (sid) => `ebuddy_done_sem_${sid || 'guest'}`;
let curSem = null;
let curSid = null;

const readMap = (sid) => { try { return JSON.parse(store.get(SEM_KEY(sid)) || '{}') || {}; } catch (e) { return {}; } };
const writeMap = (sid, m) => store.set(SEM_KEY(sid), JSON.stringify(m));

/** The router tells us who is signed in and their semester, so each tick is stamped with the semester it was made in. */
export function setTrackerStudent(sid, semester) { curSid = sid || null; curSem = semester != null ? Number(semester) : null; }

document.addEventListener('ebuddy:done', (e) => {
  const { key, on, sid } = e.detail || {};
  if (!key) return;
  const m = readMap(sid);
  if (on) m[key] = curSem; else delete m[key];
  writeMap(sid, m);
});

// ticks made before this tracker existed have no semester: treat them as this semester's, once
function stampOld(sid, sem, done) {
  const m = readMap(sid); let changed = false;
  done.forEach((k) => { if (!(k in m)) { m[k] = sem; changed = true; } });
  if (changed) writeMap(sid, m);
  return m;
}

const unit = (title, keys, kind) => ({ title, keys: keys.filter(Boolean), kind });

function goalItemUnit(it) {
  return unit(plainText(it.title || 'Goal step'), [`plan:${it.item_id}`,
    it.item_type === 'milestone' && it.track_phase_id ? `track:${it.track_phase_id}` : null,
    it.url ? `res:${it.url}` : null], it.item_type);
}

/** Teaches the app which ticks are the same item (My plan row = Learn card = track table row). */
export function registerPlanTwins(plan) {
  const groups = [];
  ((plan && plan.semesters) || []).forEach((s) => {
    s.courses.forEach((it) => groups.push([`plan:${it.item_id}`, it.course_id ? `course:${it.course_id}` : null]));
    s.goal_items.forEach((it) => groups.push(goalItemUnit(it).keys));
  });
  registerTwins(groups);
}

// Learn-page items of the current track step / roadmap that are not already a goal step in the plan
function extraUnits(learn, goalUrls, sem, all) {
  if (!learn) return [];
  const out = [];
  const t = learn.track; const ph = t && t.current_phase;
  if (ph) {
    (ph.resources || []).forEach((r) => { const k = r.url || r.title; if (!goalUrls.has(k)) out.push(unit(r.title, [`res:${k}`], 'resource')); });
    (ph.checkpoints || []).forEach((c, i) => out.push(unit(c.text, [`chk:${ph.phase_id}:${i}`], 'checkpoint')));
    (ph.projects || []).forEach((p) => out.push(unit(p.title, [`proj:${p.title}`], 'project')));
    (t.practice_problems || []).forEach((p) => out.push(unit(p.title, [`prob:${p.url || p.title}`], 'problem')));
  }
  const ps = learn.persona;
  if (ps) {
    (ps.milestones || []).filter((m) => all || Number(m.semester_target) === Number(sem)).forEach((m) => out.push(unit(m.title, [`ms:${m.title}`], 'milestone')));
    (ps.resources || []).forEach((r) => { const k = r.url || r.title; if (!goalUrls.has(k)) out.push(unit(r.title, [`res:${k}`], 'resource')); });
  }
  return out;
}

/** Works out the three trackers from the plan, the Learn page data and this browser's ticks. */
// passedCourses: courses already passed (from My progress), so the degree tracker covers Semester 1 onwards
export function computeTrackers(sid, plan, learn, passedCourses = 0) {
  const sems = (plan && plan.semesters) || [];
  registerPlanTwins(plan);
  const cur = sems.find((s) => s.is_current) || sems[0] || null;
  const sem = cur ? cur.semester_number : curSem;
  const done = doneSet();
  const when = stampOld(sid, sem, done);
  const isDoneAny = (u) => u.keys.some((k) => done.has(k));
  const isDoneNow = (u) => u.keys.some((k) => done.has(k) && Number(when[k]) === Number(sem));

  const goalUrls = new Set();
  sems.forEach((s) => s.goal_items.forEach((it) => { if (it.url) goalUrls.add(it.url); }));

  const academic = cur ? [
    ...cur.courses.map((it) => unit(plainText(it.title || it.course_id || 'Course'), [`plan:${it.item_id}`, it.course_id ? `course:${it.course_id}` : null], 'course')),
    ...cur.remediation.map((it) => unit(itemTitle(it), [`plan:${it.item_id}`], 'catch-up')),
    ...cur.practice.map((it) => unit(itemTitle(it), [`plan:${it.item_id}`], 'practice'))
  ] : [];
  const career = [...(cur ? cur.goal_items.map(goalItemUnit) : []), ...extraUnits(learn, goalUrls, sem, false)];
  const goal = [...sems.flatMap((s) => s.goal_items.map(goalItemUnit)), ...extraUnits(learn, goalUrls, sem, true)];
  const bySem = sems.map((s) => { const us = s.goal_items.map(goalItemUnit); return { semester: s.semester_number, current: s.is_current, total: us.length, done: us.filter(isDoneAny).length }; }).filter((x) => x.total);

  const pack = (units, test) => { const d = units.filter(test); return { total: units.length, done: d.length, pct: units.length ? Math.round((100 * d.length) / units.length) : 0, units: units.map((u) => ({ ...u, done: test(u) })) }; };
  // degree, Semesters 1-8: courses already passed, plus the plan's courses ticked done (any semester)
  const courseUnit = (it) => unit(plainText(it.title || it.course_id || 'Course'), [`plan:${it.item_id}`, it.course_id ? `course:${it.course_id}` : null], 'course');
  const firstPlanned = sems.length ? Math.min(...sems.map((s) => Number(s.semester_number))) : 1;
  const past = []; for (let n = 1; n < firstPlanned; n += 1) past.push({ semester: n, past: true, total: 1, done: 1 });
  const planned = sems.map((s) => { const us = s.courses.map(courseUnit); return { semester: s.semester_number, current: s.is_current, total: us.length, done: us.filter(isDoneAny).length }; }).filter((x) => x.total);
  const pTotal = planned.reduce((a, x) => a + x.total, 0); const pDone = planned.reduce((a, x) => a + x.done, 0);
  const passed = Number(passedCourses) || 0;
  const dTotal = passed + pTotal; const dDone = passed + pDone;
  const degree = { passed, total: dTotal, done: dDone, pct: dTotal ? Math.round((100 * dDone) / dTotal) : 0, bySem: [...past, ...planned] };
  return { semester: sem, academic: pack(academic, isDoneNow), career: pack(career, isDoneNow), goal: { ...pack(goal, isDoneAny), bySem }, degree };
}

/** Small per-semester bars (S1 … S8). */
export const semBars = (bySem) => bySem.length ? `<div class="gp-sems">${bySem.map((x) => {
  const pct = Math.round((100 * x.done) / Math.max(1, x.total));
  const tip = x.past ? `Semester ${x.semester}: passed` : `Semester ${x.semester}: ${x.done} of ${x.total} done`;
  return `<div class="gp-sem${x.current ? ' now' : ''}${x.past ? ' past' : ''}" title="${tip}"><div class="gp-sem-bar"><span style="height:${pct}%"></span></div><small>S${x.semester}</small></div>`; }).join('')}</div>` : '';

/** A short to-do list for a tracker: what is left first, then what is done. */
export const trackerList = (t, max = 6) => {
  const left = t.units.filter((u) => !u.done); const done = t.units.filter((u) => u.done);
  const rows = [...left, ...done].slice(0, max);
  if (!rows.length) return '';
  return `<ul class="trk-list">${rows.map((u) => `<li class="${u.done ? 'is-done' : ''}"><span class="trk-tick" aria-hidden="true">${u.done ? '✓' : ''}</span><span>${esc(u.title)}</span><span class="sr-only">${u.done ? ' (done)' : ' (to do)'}</span></li>`).join('')}</ul>
    ${t.units.length > max ? `<div class="small muted" style="margin-top:4px;">and ${t.units.length - max} more</div>` : ''}`;
};
