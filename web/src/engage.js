// Things that bring a student back each week: a weekly checklist with a streak, a goal-readiness meter, and a
// first-run tour with eBuddy. Display only: nothing here changes the plan or proves a skill.
import { esc, plural, doneBtn, doneScope, isDone, isDoneAny, twinsOf, more, ring, itemTitle } from './ui.js';
import { buddy, celebrate } from './buddy.js';

const read = (k, d) => { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } };
const write = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* storage blocked */ } };

// ------------------------------------------------------------------ weeks (ISO week, Monday start, local time)
export function weekId(d = new Date()) {
  const t = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
  const day = t.getUTCDay() || 7;
  t.setUTCDate(t.getUTCDate() + 4 - day);
  const y = t.getUTCFullYear();
  const w = Math.ceil(((t - Date.UTC(y, 0, 1)) / 86400000 + 1) / 7);
  return `${y}-W${String(w).padStart(2, '0')}`;
}
const prevWeek = (id) => { const [y, w] = id.split('-W').map(Number); const d = new Date(Date.UTC(y, 0, 4 + (w - 1) * 7 - 7)); return weekId(new Date(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate())); };

// weeks in which the student ticked at least one item of their weekly checklist
const weeksKey = (sid) => `ebuddy_weeks_${sid}`;
export function recordWeek(sid, wk = weekId()) { const s = new Set(read(weeksKey(sid), [])); s.add(wk); write(weeksKey(sid), [...s]); }
export function streak(sid) {
  const s = new Set(read(weeksKey(sid), []));
  let wk = weekId(); if (!s.has(wk)) wk = prevWeek(wk);   // this week is still open: the streak is not lost yet
  let n = 0; while (s.has(wk)) { n += 1; wk = prevWeek(wk); }
  return { weeks: n, activeThisWeek: s.has(weekId()) };
}

// ------------------------------------------------------------------ "This week" checklist
// Up to five things from the current semester of the plan: catch-ups first, then goal steps, then the courses
// that need the most self-study. The list is picked once a week (items already done are skipped) and then kept for
// the whole week. Each tick is the item's own tick, so it shows in My plan and Learn & practise and moves every tracker.
const weekListKey = (sid, wk) => `ebuddy_weeklist_${sid}_${wk}`;
export function weeklyItems(plan, sid = 'guest') {
  const cur = (plan.semesters || []).find((s) => s.is_current);
  if (!cur) return [];
  const wkNow = weekId();
  const byId = new Map([...(cur.remediation || []), ...(cur.goal_items || []), ...(cur.courses || [])].map((it) => [it.item_id, it]));
  const kept = read(weekListKey(sid, wkNow), null);
  if (Array.isArray(kept) && kept.length && kept.every((x) => byId.has(x.id))) {
    return kept.map((x) => weekItem(byId.get(x.id), x.label));
  }
  const open = (it) => !isDoneAny(`plan:${it.item_id}`) && it.planning_status !== 'beyond_horizon';
  const seen = new Set();   // several stored blocks can share one name: list it once
  const once = (it) => { const t = itemTitle(it); if (seen.has(t)) return false; seen.add(t); return true; };
  const kind = (label) => (it) => ({ it, label });
  const pick = [
    ...(cur.remediation || []).filter(open).filter(once).map(kind('Catch-up')),
    ...(cur.goal_items || []).filter(open).filter((it) => it.item_type !== 'milestone').slice(0, 2).map(kind('Goal step')),
    ...(cur.courses || []).filter(open).sort((a, b) => (b.prep_hours_weekly || 0) - (a.prep_hours_weekly || 0)).slice(0, 3).map(kind('Course'))
  ].slice(0, 5);
  write(weekListKey(sid, wkNow), pick.map(({ it, label }) => ({ id: it.item_id, label })));
  return pick.map(({ it, label }) => weekItem(it, label));
}

function weekItem(it, label) {
  const title = it.item_type === 'course' ? `${it.display_code || it.course_id} ${it.title || ''}` : itemTitle(it);
  const h = it.prep_hours_weekly != null ? it.prep_hours_weekly : it.estimated_hours;
  const hrs = h != null ? `${h} h` : '';
  const what = label === 'Course' ? `Study ${title}` : title;
  // where the item lives: a course or catch-up has its lectures in Learn & practise; a goal step sits in My plan's
  // Career goal view, with its resource link and why it is there
  const go = label === 'Course' && it.course_id ? { href: '#learn', view: 'academic', key: `course:${it.course_id}` }
    : label === 'Catch-up' ? { href: '#learn', view: 'academic', key: `plan:${it.item_id}` }
    : { href: '#plan', view: 'career', key: `plan:${it.item_id}` };
  return { key: `plan:${it.item_id}`, label, text: what.replace(/\s+/g, ' ').trim(), hrs, go };
}

export function weekCardHtml(sid, plan) {
  const items = weeklyItems(plan, sid);
  const st = streak(sid);
  if (!items.length) {
    return `<div class="card week-card" id="week-card"><div class="eyebrow">This week</div><h3>Nothing left on your list</h3>
      <p class="small muted">Everything this semester is marked done. Try a quick check in Learn &amp; practise to prove what you know.</p></div>`;
  }
  const done = items.filter((x) => isDoneAny(x.key)).length;
  return `<div class="card week-card" id="week-card" data-total="${items.length}">
    <div class="week-head">
      <div class="week-ring">${ring(Math.round((100 * done) / items.length), 'done', 74)}</div>
      <div><div class="eyebrow">This week</div><h3 class="week-count">${done} of ${items.length} done</h3>
        <div class="streak ${st.weeks ? 'on' : ''}" title="Weeks in a row with at least one item ticked">${streakText(st)}</div></div>
    </div>
    <ul class="week-list">${items.map((x) => `<li class="${doneScope(x.key).trim()}"><div class="done-row">
        <div><span class="chip">${esc(x.label)}</span> <a class="done-title week-go" href="${x.go.href}" data-ws-view="${x.go.view}" data-focus-key="${esc(x.go.key)}" title="Open it in ${x.go.href === '#learn' ? 'Learn &amp; practise' : 'My plan'}">${esc(x.text)}</a>${x.hrs ? ` <span class="small muted">· ${esc(x.hrs)}</span>` : ''}</div>
        ${doneBtn(x.key, x.text)}</div></li>`).join('')}</ul>
    <p class="small muted" style="margin-top:8px;">A fresh list every Monday, from your plan. Tick one thing each week to keep your streak.</p>
  </div>`;
}
const streakText = (st) => (st.weeks
  ? `<span class="flame" aria-hidden="true"></span> ${plural(st.weeks, 'week')} in a row${st.activeThisWeek ? '' : ' · tick one this week to keep it'}`
  : 'Tick one item to start a streak');

// keeps the card in step when a tick happens anywhere on the page (the click itself is handled in app.js)
document.addEventListener('ebuddy:done', (e) => {
  const { key, on, sid } = e.detail || {};
  const card = document.getElementById('week-card');
  // one tick arrives once per twin key: react to the key the weekly list itself uses
  if (!key || !card || ![...card.querySelectorAll('[data-done]')].some((b) => b.dataset.done === key)) {
    // ticked on another screen: still counts for the streak if it is on this week's list
    if (on && key && sid) { const kept = read(weekListKey(sid, weekId()), []); if (kept.some((x) => twinsOf(`plan:${x.id}`).includes(key))) recordWeek(sid); }
    return;
  }
  if (on) recordWeek(sid);
  const total = Number(card.dataset.total) || 0;
  const done = [...card.querySelectorAll('.done-btn')].filter((b) => b.classList.contains('on')).length;
  card.querySelector('.week-count').textContent = `${done} of ${total} done`;
  const r = card.querySelector('.week-ring');
  if (r) r.innerHTML = ring(Math.round((100 * done) / Math.max(1, total)), 'done', 74);
  const s = card.querySelector('.streak');
  const st = streak(sid);
  if (s) { s.innerHTML = streakText(st); s.classList.toggle('on', !!st.weeks); }
  if (on && total && done === total) {
    celebrate({ title: 'Week complete!', text: `All ${total} things on this week's list are done.${st.weeks > 1 ? ` That is ${st.weeks} weeks in a row.` : ''}` });
  }
});

// ------------------------------------------------------------------ goal readiness
// How close each goal skill is to the level the goal needs (capped at 100% each), averaged. A proven skill counts
// fully. A guide for the student; only a test proves a skill.
export function readiness(pf) {
  const skills = (pf && pf.skills) || [];
  if (!skills.length) return null;
  const part = (s) => (s.status === 'demonstrated' ? 1 : Math.max(0, Math.min(1, (Number(s.estimated_level) || 0) / Math.max(1, Number(s.required_level) || 1))));
  const parts = skills.map((s) => ({ s, c: part(s) }));
  const pct = Math.round((100 * parts.reduce((a, x) => a + x.c, 0)) / parts.length);
  const open = parts.filter((x) => x.s.status !== 'demonstrated').sort((a, b) => a.c - b.c);
  const best = open[0];
  return {
    pct, proven: skills.length - open.length, total: skills.length,
    boost: best ? { name: best.s.skill_name, gain: Math.max(1, Math.round((100 * (1 - best.c)) / parts.length)), level: Math.round(Number(best.s.estimated_level) || 0), need: best.s.required_level } : null
  };
}

export function readinessCardHtml(pf, goalName) {
  const r = readiness(pf);
  if (!r) return '';
  const word = r.pct >= 100 ? 'Ready' : r.pct >= 75 ? 'Nearly there' : r.pct >= 45 ? 'On the way' : 'Getting started';
  return `<div class="card readiness-card" id="readiness-card">
    <div class="eyebrow">Goal readiness</div>
    <div class="rd-top"><div class="rd-num"><strong>${r.pct}%</strong><span>${esc(word)}</span></div>
      <div class="rd-text">ready for <strong>${esc(goalName || 'your goal')}</strong><div class="small muted">${r.proven} of ${r.total} skills proven</div></div></div>
    <div class="rd-bar" role="img" aria-label="${r.pct}% ready"><span style="width:${r.pct}%"></span></div>
    ${r.boost ? `<a class="rd-boost" href="#progress"><span class="rd-up" aria-hidden="true">↑</span><span>Biggest boost: <strong>prove ${esc(r.boost.name)}</strong>
      <span class="small muted">(level ${r.boost.level}, needs ${r.boost.need})</span></span><b>up to +${r.boost.gain}%</b></a>` : '<p class="small">Every skill for your goal is proven.</p>'}
    ${more('<span class="small muted">For each skill your goal needs, how close your level is to the level needed (counted up to 100%), averaged over the skills. A proven skill counts in full. It is a guide: only a test result proves a skill.</span>', 'How is this worked out?')}
  </div>`;
}

// ------------------------------------------------------------------ first-run tour
const TOUR = [
  { sel: '.home-greeting .buddy', title: "Hi, I'm eBuddy!", text: 'Let me show you around. It takes 20 seconds.' },
  { sel: '.next-card', title: 'Your next step', text: 'I always pick the one thing that helps you most right now. Start here.' },
  { sel: '#week-card', title: 'This week', text: 'A short list from your plan, fresh every Monday. Tick things off to keep your streak going.' },
  { sel: '#home-trackers', title: 'How far you have come', text: 'Your career goal and your degree, Semester 1 to 8. Both grow each time you tap Mark as done in My plan or Learn & practise.' },
  { sel: '.nav-item a[href="#plan"]', title: 'Your plan', text: 'Your academic path and your career goal, each with its own view. Tap any item to see why it is there.' },
  { sel: '.nav-item a[href="#chat"]', title: 'Ask me anything', text: 'Ask about your plan or a course. I can suggest changes, but nothing changes until you say yes.' }
];
const TOUR_KEY = 'ebuddy_tour_seen';
export const tourSeen = () => read(TOUR_KEY, false) === true;

export function startTour() {
  document.querySelectorAll('.tour').forEach((x) => x.remove());
  const steps = TOUR.filter((s) => document.querySelector(s.sel));
  if (!steps.length) return;
  const opener = document.activeElement;
  const box = document.createElement('div');
  box.className = 'tour';
  box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true'); box.setAttribute('aria-labelledby', 'tour-title');
  box.innerHTML = `<div class="tour-hole" aria-hidden="true"></div>
    <div class="tour-bubble">${buddy('wave', 48)}<div class="tour-body"><strong id="tour-title"></strong><p id="tour-text"></p>
      <div class="tour-foot"><span class="small muted" id="tour-count"></span><span class="tour-btns">
        <button type="button" class="btn btn-sm btn-outline" data-t="skip">Skip</button>
        <button type="button" class="btn btn-sm btn-outline" data-t="back">Back</button>
        <button type="button" class="btn btn-sm btn-primary" data-t="next">Next</button></span></div></div></div>`;
  document.body.appendChild(box);
  const hole = box.querySelector('.tour-hole'); const bubble = box.querySelector('.tour-bubble');
  let i = 0;

  function place() {
    const el = document.querySelector(steps[i].sel);
    const r = el ? el.getBoundingClientRect() : null;
    const visible = r && r.width > 0 && r.height > 0;
    const pad = 8; const vw = window.innerWidth; const vh = window.innerHeight;
    if (visible) {
      Object.assign(hole.style, { display: 'block', left: `${r.left - pad}px`, top: `${r.top - pad}px`, width: `${r.width + 2 * pad}px`, height: `${r.height + 2 * pad}px` });
      const bw = Math.min(360, vw - 24); const bh = bubble.offsetHeight || 160;
      let top = r.bottom + pad + 12; if (top + bh > vh - 12) top = Math.max(12, r.top - pad - 12 - bh);
      let left = Math.min(Math.max(12, r.left), vw - bw - 12);
      if (r.right < vw * 0.3 && r.top >= 0) { left = Math.min(r.right + pad + 14, vw - bw - 12); top = Math.min(Math.max(12, r.top - 10), vh - bh - 12); }
      Object.assign(bubble.style, { left: `${left}px`, top: `${top}px`, width: `${bw}px`, transform: 'none' });
    } else {   // e.g. the sidebar is folded away on a phone: show the bubble in the middle
      hole.style.display = 'none';
      Object.assign(bubble.style, { left: '50%', top: '50%', width: `${Math.min(360, vw - 24)}px`, transform: 'translate(-50%,-50%)' });
    }
  }
  function show() {
    const s = steps[i];
    box.querySelector('#tour-title').textContent = s.title;
    box.querySelector('#tour-text').textContent = s.text;
    box.querySelector('#tour-count').textContent = `${i + 1} of ${steps.length}`;
    box.querySelector('[data-t="back"]').style.display = i === 0 ? 'none' : '';
    box.querySelector('[data-t="next"]').textContent = i === steps.length - 1 ? 'Got it' : 'Next';
    const el = document.querySelector(s.sel);
    if (el && el.getBoundingClientRect().width) el.scrollIntoView({ block: 'center', behavior: 'instant' });
    requestAnimationFrame(place);
    box.querySelector('[data-t="next"]').focus({ preventScroll: true });
  }
  function end(finished) {
    write(TOUR_KEY, true);
    window.removeEventListener('resize', place); window.removeEventListener('scroll', place, true);
    document.removeEventListener('keydown', onKey, true);
    box.remove();
    if (opener && opener.focus) opener.focus({ preventScroll: true });
    if (finished) celebrate({ title: "You're all set!", text: 'Tap me on Home any time. I will be around.', confetti: false });
  }
  function onKey(e) {
    if (e.key === 'Escape') { e.preventDefault(); end(false); }
    else if (e.key === 'ArrowRight') { e.preventDefault(); box.querySelector('[data-t="next"]').click(); }
    else if (e.key === 'ArrowLeft' && i > 0) { e.preventDefault(); i -= 1; show(); }
    else if (e.key === 'Tab') {   // keep focus inside the tour
      const f = [...box.querySelectorAll('button')].filter((x) => x.style.display !== 'none'); const a = f.indexOf(document.activeElement);
      e.preventDefault(); f[(a + (e.shiftKey ? f.length - 1 : 1)) % f.length].focus();
    }
  }
  box.addEventListener('click', (e) => {
    const t = e.target.closest('[data-t]'); if (!t) return;
    if (t.dataset.t === 'skip') return end(false);
    if (t.dataset.t === 'back') { i = Math.max(0, i - 1); return show(); }
    if (i === steps.length - 1) return end(true);
    i += 1; show();
  });
  window.addEventListener('resize', place); window.addEventListener('scroll', place, true);
  document.addEventListener('keydown', onKey, true);
  show();
}
