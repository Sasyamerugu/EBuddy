import { renderHome, renderReviewers } from './screens/home.js';
import { renderOnboarding } from './screens/onboarding.js';
import { renderDiagnostic } from './screens/diagnostic.js';
import { renderPlan } from './screens/plan.js';
import { renderLearn } from './screens/learn.js';
import { renderVideoTest } from './screens/video_test.js';
import { renderProgress } from './screens/progress.js';
import { renderChat } from './screens/chat.js';
import { renderAdmin } from './screens/admin.js';
import { renderMBA } from './screens/mba.js';
import { renderMTechScreen } from './screens/mtech.js';
import { renderPathways } from './screens/pathways.js';
import { renderCore } from './screens/core.js';
import { renderElectives } from './screens/electives.js';
import { renderSignup } from './screens/signup.js';
import { renderLanding } from './screens/landing.js';
import { api } from './api/client.js';
import { store, esc, badge, TAG_LABELS, STAGES, setSkillNames, setResourceNames, setDoneStudent, setDone, plainText, codeLabel, twinsOf, doneCount, paintDone } from './ui.js';
import { celebrate } from './buddy.js';
import { syncWorkspace } from './workspace.js';
import { setTrackerStudent } from './tracker.js';
import { syncLoopNav } from './loopnav.js';

const state = { studentId: store.get('ebuddy_student_id') || null, profile: null, activeRoute: '#home' };

const routes = {
  '#welcome': { title: 'Welcome', render: renderLanding, bare: true },
  '#home': { title: 'Home', render: renderHome },
  '#start': { title: 'Get started', render: renderSignup },
  '#onboard': { title: 'Switch student', render: renderOnboarding },
  '#diagnostic': { title: 'Check my level', render: renderDiagnostic },
  '#plan': { title: 'My plan', render: renderPlan },
  '#electives': { title: 'Choose electives', render: renderElectives },
  '#learn': { title: 'Learn & practise', render: renderLearn },
  '#video-test': { title: 'Video MCQ Test', render: renderVideoTest, nav: '#learn' },
  '#progress': { title: 'My progress', render: renderProgress },
  '#chat': { title: 'Ask the buddy', render: renderChat },
  '#pathways': { title: 'Career pathways', render: renderPathways },
  '#core': { title: 'Core to Core', render: renderCore, nav: '#pathways' },
  '#pw-noncore': { title: 'Career pathways', render: (c, s, n) => renderPathways(c, s, n, 'noncore'), nav: '#pathways' },
  '#pw-upsc': { title: 'Career pathways', render: (c, s, n) => renderPathways(c, s, n, 'upsc'), nav: '#pathways' },
  '#pw-startup': { title: 'Career pathways', render: (c, s, n) => renderPathways(c, s, n, 'startup'), nav: '#pathways' },
  '#mba': { title: 'Core to MBA', render: renderMBA, nav: '#pathways' },
  '#mtech': { title: 'Higher studies (M.Tech)', render: renderMTechScreen, nav: '#pathways' },
  '#reviewers': { title: 'For reviewers', render: renderReviewers },
  '#admin': { title: 'Admin', render: renderAdmin }
};

// the loop stage each screen belongs to: it sets the screen's colour (see design/loop.css)
const ROUTE_STAGE = { '#start': 'assess', '#onboard': 'assess', '#diagnostic': 'assess',
  '#plan': 'personalise', '#electives': 'personalise', '#learn': 'learn', '#chat': 'learn',
  '#video-test': 'practise', '#progress': 'mastery' };
const stageOf = (route, hash) => ROUTE_STAGE[hash] || (route.nav === '#pathways' || hash === '#pathways' ? 'adapt' : 'home');

// going to the route already on screen (e.g. sign-up on #home → #home) fires no hashchange, so draw it again directly
function navigate(hash) { if (window.location.hash === hash) handleRoute(); else window.location.hash = hash; }

// ------------------------------------------------------------------ journey stepper
function renderJourney(stage) {
  const el = document.getElementById('journey');
  if (!el) return;
  if (!stage) { el.hidden = true; el.innerHTML = ''; return; }
  el.hidden = false;
  el.innerHTML = STAGES.map((s, i) => {
    const active = s.id === stage || s.same === stage;
    return `<a class="step${active ? ' active' : ''}" href="${s.href}" ${active ? 'aria-current="step"' : ''}>
      <span class="n">${i + 1}</span><span class="step-label">${esc(s.label)}<small>${esc(s.hint)}</small></span></a>`;
  }).join('');
}

// ------------------------------------------------------------------ profile switcher
const initials = (name) => String(name || '?').split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join('');
const branch = (p) => String(p || '').replace('BTECH_', '').replace('MM', 'MME');

// the app glow follows the student's career path, in the same colours as that path on the landing page
const FAMILY_LOOK = { 'Core': 'sunrise', 'AI / ML': 'lavender', 'Data Analyst': 'mint', 'SDE': 'midnight',
  'Higher Studies': 'scholar', 'MBA': 'coral', 'Startup': 'ember', 'UPSC': 'civic' };

export function refreshPill() {
  const p = state.profile;
  setDoneStudent(state.studentId);
  setTrackerStudent(state.studentId, p ? p.current_semester : null);
  document.body.dataset.look = (p && FAMILY_LOOK[p.goal_family]) || 'sky';
  document.getElementById('sw-avatar').textContent = p ? initials(p.name) : '?';
  document.getElementById('sw-name').textContent = p ? p.name : (state.studentId || 'Choose a profile');
  document.getElementById('sw-meta').textContent = p
    ? `${branch(p.programme_id)} · Sem ${p.current_semester} · ${p.goal_family}`
    : 'Sign up or try a sample';
  syncLoopNav(document.body.dataset.stage, p);
}
state.refreshPill = refreshPill;

let roster = null;
async function openSwitcher() {
  const panel = document.getElementById('switcher-panel');
  const btn = document.getElementById('switcher-btn');
  panel.hidden = false;
  btn.setAttribute('aria-expanded', 'true');
  const input = document.getElementById('sw-search');
  input.value = '';
  input.focus();
  if (!roster) {
    document.getElementById('sw-list').innerHTML = '<div class="loading-state small">Loading profiles…</div>';
    try { roster = (await api.listStudents()).students; } catch (e) { document.getElementById('sw-list').innerHTML = `<div class="alert alert-error small">${esc(e.message)}</div>`; return; }
  }
  drawSwitcher('');
}
function closeSwitcher() {
  document.getElementById('switcher-panel').hidden = true;
  document.getElementById('switcher-btn').setAttribute('aria-expanded', 'false');
}
function drawSwitcher(q) {
  const list = document.getElementById('sw-list');
  const needle = q.trim().toLowerCase();
  const rows = (roster || []).filter((s) => !needle || [s.name, s.student_id, s.goal_family, s.goal_name, ...(s.edge_case_tags || []).map((t) => TAG_LABELS[t] || t)]
    .join(' ').toLowerCase().includes(needle));
  document.getElementById('sw-count').textContent = `${rows.length} of ${(roster || []).length}`;
  list.innerHTML = rows.slice(0, 80).map((s) => `<button class="switcher-item${s.student_id === state.studentId ? ' current' : ''}" role="option" data-id="${esc(s.student_id)}">
      <span class="avatar">${esc(initials(s.name))}</span>
      <span class="switcher-text"><span class="switcher-name">${esc(s.name)}</span>
        <span class="switcher-meta" style="display:block;">${branch(s.programme_id)} · Sem ${s.current_semester} · ${esc(s.goal_family)}</span></span>
      <span class="tags">${(s.edge_case_tags || []).slice(0, 2).map((t) => badge(TAG_LABELS[t] || t, 'warning')).join('')}</span></button>`).join('')
    || '<div class="muted small" style="padding:12px;">No profile matches.</div>';
  list.querySelectorAll('.switcher-item').forEach((b) => b.addEventListener('click', () => selectProfile(b.dataset.id)));
}
async function selectProfile(id) {
  closeSwitcher();
  const screen = document.getElementById('app-screen');
  screen.innerHTML = '<div class="screen-card"><div class="loading-state">Loading profile and building a validated roadmap…</div></div>';
  try {
    state.profile = await api.selectStudent(id);
    state.studentId = id;
    store.set('ebuddy_student_id', id);
    refreshPill();
  } catch (e) { screen.innerHTML = `<div class="alert alert-error">${esc(e.message)}</div>`; return; }
  handleRoute();
}
state.selectProfile = selectProfile;

function wireChrome() {
  const btn = document.getElementById('switcher-btn');
  btn.addEventListener('click', (e) => { e.stopPropagation(); document.getElementById('switcher-panel').hidden ? openSwitcher() : closeSwitcher(); });
  document.getElementById('sw-search').addEventListener('input', (e) => drawSwitcher(e.target.value));
  document.getElementById('sw-search').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') { const first = document.querySelector('#sw-list .switcher-item'); if (first) first.click(); }
  });
  document.addEventListener('click', (e) => { if (!document.getElementById('switcher').contains(e.target)) closeSwitcher(); });
  document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); openSwitcher(); }
    if (e.key === 'Escape') { closeSwitcher(); document.body.classList.remove('nav-open'); }
  });

  // theme: explicit choice wins over the system setting
  document.getElementById('theme-btn').addEventListener('click', () => {
    const root = document.documentElement;
    const current = root.dataset.theme || (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
    const next = current === 'dark' ? 'light' : 'dark';
    root.dataset.theme = next;
    store.set('ebuddy_theme', next);
  });

  // mobile navigation drawer
  document.getElementById('menu-btn').addEventListener('click', () => document.body.classList.toggle('nav-open'));
  document.getElementById('scrim').addEventListener('click', () => document.body.classList.remove('nav-open'));
  document.querySelectorAll('.nav-item a').forEach((a) => a.addEventListener('click', () => document.body.classList.remove('nav-open')));
}

// ------------------------------------------------------------------ router
async function handleRoute() {
  const rawHash = window.location.hash || '#home';
  const qIdx = rawHash.indexOf('?');
  const baseHash = qIdx >= 0 ? rawHash.slice(0, qIdx) : rawHash;
  const queryStr = qIdx >= 0 ? rawHash.slice(qIdx + 1) : '';
  const hash = routes[baseHash] ? baseHash : '#home';
  state.routeParams = new URLSearchParams(queryStr);
  // a new visitor with no profile meets the 3D landing page first; returning students go straight Home
  if (hash === '#home' && !state.studentId) { window.location.replace('#welcome'); return; }
  const route = routes[hash];
  state.activeRoute = hash;
  const navHash = route.nav || hash;
  document.querySelectorAll('.nav-item a').forEach((a) => {
    const on = (a.dataset.nav || a.getAttribute('href')) === navHash;
    a.classList.toggle('active', on);
    if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  });
  document.getElementById('screen-title').textContent = route.title;
  document.title = `${route.title} · Ebuddy`;
  renderJourney(null);
  document.body.classList.toggle('landing-mode', !!route.bare);
  document.body.dataset.stage = stageOf(route, hash);
  if (state.studentId && !state.profile) {
    try { state.profile = await api.selectStudent(state.studentId); }
    catch (e) { state.studentId = null; store.remove('ebuddy_student_id'); }
  }
  refreshPill();
  syncWorkspace(hash, state);
  window.scrollTo(0, 0);
  route.render(document.getElementById('app-screen'), state, navigate);
  document.documentElement.classList.remove('booting');
}

window.addEventListener('hashchange', handleRoute);
// skill names first (short wait at most), so no screen shows a raw skill tag
const skillNamesReady = Promise.race([
  Promise.all([
    api.skillNames().then((r) => setSkillNames(r.skills)).catch(() => {}),
    api.resourceNames().then((r) => setResourceNames(r.resources)).catch(() => {})
  ]),
  new Promise((ok) => setTimeout(ok, 1500)),
]);
window.addEventListener('DOMContentLoaded', () => { wireChrome(); skillNamesReady.then(handleRoute); });


// ------------------------------------------------------------------ "Mark as done" on every screen
const DONE_CHEERS = ['Nice one!', 'Done and dusted!', 'Great work!', 'One more down!', 'Keep it going!'];
document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-done]');
  if (!b) return;
  e.preventDefault();            // the button often sits in a dropdown's summary: do not open or close it
  e.stopPropagation();
  const on = !b.classList.contains('on');
  const keys = twinsOf(b.dataset.done);   // the same item ticked here is ticked on every other screen too
  keys.forEach((k) => setDone(k, on));
  const total = doneCount();
  document.querySelectorAll('[data-done]').forEach((x) => { if (keys.includes(x.dataset.done)) paintDone(x, on); });
  const announce = () => keys.forEach((k) => document.dispatchEvent(new CustomEvent('ebuddy:done', { detail: { key: k, on, sid: state.studentId, from: b.dataset.done } })));
  if (!on) { announce(); return; }
  const full = b.dataset.doneLabel || '';
  const label = full.length > 60 ? full.slice(0, 57).replace(/\s+\S*$/, '') + '…' : full;
  const milestone = total % 10 === 0 ? `${total} things done. That is a real streak.` : `${total} done so far.`;
  celebrate({ title: DONE_CHEERS[total % DONE_CHEERS.length], text: label ? `${label}: done. ${milestone}` : milestone });
  announce();
}, true);


// ------------------------------------------------------------------ no internal codes on screen
// Engine text keeps its ids (tests and the audit trail use them). As a last step before the student reads it, any
// text on screen that still holds one (SKILL_..., RULE_..., ML4L001_CORE, OUTCOME_CHECK, file_names_like_this) is
// put into words. Only text is touched, never attributes, so keys, form values and links stay exact.
// Admin is left alone: staff there edit the real ids.
const CODEY = /\bRS\d{2,}\b|\bITEM_|proposal from |evidence \(\w+ reliability\)|\b(?:timed_quiz|project_rubric|mock_interview|self_declaration|course_grade|topic_test|full_mock|official_gate|other_eligible)\b|link_verified=|\bfuture_options\b|\b(?:SKILL|RULE|BTECH)_[A-Z0-9_]+\b|\b[A-Z]{2}\d[A-Z]\d{3}_(?:CORE|ELEC)\b|\[WARNING: [a-z_]+\]|[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+){2,}|^\s*[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\s*$|^\s*[a-z]+(?:_[a-z]+)+\s*$/;
const SKIP_TAGS = new Set(['SCRIPT', 'STYLE', 'TEXTAREA', 'INPUT', 'PRE', 'OPTION', 'SELECT']);
function tidyText(root) {
  if (location.hash === '#admin') return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode: (n) => (n.nodeValue && CODEY.test(n.nodeValue) && !(n.parentElement && (SKIP_TAGS.has(n.parentElement.tagName) || n.parentElement.closest('a[href^="http"] .url, [data-raw]')))
      ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT)
  });
  const nodes = []; while (walker.nextNode()) nodes.push(walker.currentNode);
  for (const n of nodes) {
    const v = n.nodeValue;
    const whole = v.trim();
    const out = /^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+$|^[a-z]+(?:_[a-z]+)+$/.test(whole) && !/^(SKILL|RULE|BTECH)_/.test(whole)
      ? v.replace(whole, codeLabel(whole)) : plainText(v);
    if (out !== v) n.nodeValue = out;
  }
}
const screenEl = document.getElementById('app-screen');
if (screenEl) {
  let queued = false;
  new MutationObserver(() => {
    if (queued) return; queued = true;
    requestAnimationFrame(() => { queued = false; tidyText(screenEl); });
  }).observe(screenEl, { childList: true, subtree: true, characterData: false });
}
