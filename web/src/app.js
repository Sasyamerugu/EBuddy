import { renderHome } from './screens/home.js';
import { renderOnboarding } from './screens/onboarding.js';
import { renderDiagnostic } from './screens/diagnostic.js';
import { renderPlan } from './screens/plan.js';
import { renderLearn } from './screens/learn.js';
import { renderProgress } from './screens/progress.js';
import { renderChat } from './screens/chat.js';
import { renderAdapt } from './screens/adapt.js';
import { renderAdmin } from './screens/admin.js';
import { renderMBA } from './screens/mba.js';
import { renderMTechScreen } from './screens/mtech.js';
import { renderPathways } from './screens/pathways.js';
import { renderCore } from './screens/core.js';
import { api } from './api/client.js';
import { store, esc, badge, TAG_LABELS, STAGES } from './ui.js';

const state = { studentId: store.get('ebuddy_student_id') || null, profile: null, activeRoute: '#home' };

const routes = {
  '#home': { title: 'Home', render: renderHome },
  '#onboard': { title: 'Profiles & Goals', render: renderOnboarding },
  '#diagnostic': { title: 'Assess · Adaptive diagnostic', render: renderDiagnostic, stage: 'assess' },
  '#plan': { title: 'Personalise · Roadmap', render: renderPlan, stage: 'personalise' },
  '#learn': { title: 'Learn & Practise', render: renderLearn, stage: 'learn' },
  '#adapt': { title: 'Adapt · Simulator', render: renderAdapt, stage: 'adapt' },
  '#progress': { title: 'Demonstrate Mastery', render: renderProgress, stage: 'mastery' },
  '#chat': { title: 'Buddy Chat', render: renderChat },
  '#pathways': { title: 'Pathways', render: renderPathways },
  '#core': { title: 'Core to Core', render: renderCore },
  '#pw-noncore': { title: 'Pathways · Core to Non-core', render: (c, s, n) => renderPathways(c, s, n, 'noncore') },
  '#pw-upsc': { title: 'Pathways · UPSC', render: (c, s, n) => renderPathways(c, s, n, 'upsc') },
  '#pw-startup': { title: 'Pathways · Student Startup', render: (c, s, n) => renderPathways(c, s, n, 'startup') },
  '#mba': { title: 'Core to MBA', render: renderMBA },
  '#mtech': { title: 'Core to M.Tech', render: renderMTechScreen },
  '#admin': { title: 'Admin & Data', render: renderAdmin }
};

function navigate(hash) { window.location.hash = hash; }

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

export function refreshPill() {
  const p = state.profile;
  document.getElementById('sw-avatar').textContent = p ? initials(p.name) : '?';
  document.getElementById('sw-name').textContent = p ? p.name : (state.studentId || 'Choose a profile');
  document.getElementById('sw-meta').textContent = p
    ? `${branch(p.programme_id)} · Sem ${p.current_semester} · ${p.goal_family}`
    : '75 synthetic students';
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
    || '<div class="muted small" style="padding:10px;">No profile matches.</div>';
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
  const hash = routes[window.location.hash] ? window.location.hash : '#home';
  const route = routes[hash];
  state.activeRoute = hash;
  document.querySelectorAll('.nav-item a').forEach((a) => {
    const on = a.getAttribute('href') === hash;
    a.classList.toggle('active', on);
    if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  });
  document.getElementById('screen-title').textContent = route.title;
  document.title = `${route.title} · Ebuddy`;
  renderJourney(state.studentId ? route.stage : null);
  if (state.studentId && !state.profile) {
    try { state.profile = await api.selectStudent(state.studentId); }
    catch (e) { state.studentId = null; store.remove('ebuddy_student_id'); }
  }
  refreshPill();
  window.scrollTo(0, 0);
  route.render(document.getElementById('app-screen'), state, navigate);
}

window.addEventListener('hashchange', handleRoute);
window.addEventListener('DOMContentLoaded', () => { wireChrome(); handleRoute(); });
