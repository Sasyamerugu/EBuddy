// Workspace layout for My plan and Learn & practise (same browser tab).
// On those two screens the main menu is swapped for a sidebar with two views, Academic path and Career goal.
// Screens mark their blocks with wsPart(group, label, html) (ui.js); this file only shows, hides and links them.
// On every other screen nothing here runs, so they look exactly as before.
import { esc, store } from './ui.js';

export const WS_ROUTES = { '#plan': 'My plan', '#learn': 'Learn & practise' };
const GROUPS = [
  { id: 'academic', label: 'Academic path', icon: '▤', hint: 'Semesters, courses, catch-ups and books' },
  { id: 'career', label: 'Career goal', icon: '➚', hint: 'Your goal, its track and what to do next' }
];
const VIEW_KEY = 'ebuddy_ws_view';
const FAMILY_PAGE = { Core: ['#core', 'Core to Core'], MBA: ['#mba', 'Core to MBA'], 'Higher Studies': ['#mtech', 'Higher studies (M.Tech)'] };
/** Link to the student's own career-pathway page (full roadmap). */
export const pathwayLink = (family) => { const [h, t] = FAMILY_PAGE[family] || ['#pathways', 'Career pathways'];
  return `<a class="btn btn-outline btn-sm" href="${h}">${esc(t)} →</a>`; };

const params = () => new URLSearchParams(window.location.search);

let view = null;
let observer = null;
let timer = null;
let current = null;

function getView() {
  if (view) return view;
  const v = params().get('view') || store.get(VIEW_KEY);
  view = GROUPS.some((g) => g.id === v) ? v : 'academic';
  return view;
}

function setView(v, focusFirst = false) {
  view = v;
  store.set(VIEW_KEY, v);   // remembered in this browser, so a refresh or coming back keeps the view
  apply();
  window.scrollTo({ top: 0 });
  if (focusFirst) { const first = document.querySelector('.ws-links a'); if (first) first.focus({ preventScroll: true }); }
}

/** Show the view a block belongs to (e.g. a link inside one view that points into the other). */
export function revealWs(el) {
  const part = el && el.closest('[data-ws]');
  if (part && document.body.classList.contains('workspace-mode') && part.dataset.ws !== getView()) setView(part.dataset.ws);
}

// links elsewhere can open a workspace screen on a chosen view: <a href="#plan" data-ws-view="career">
// …and data-focus-key="<done key>" opens the screen at that item: <a href="#learn" data-focus-key="course:MA1L001">
let focusKey = null; let focusUntil = 0;
document.addEventListener('click', (e) => {
  const a = e.target.closest('a[data-ws-view], a[data-focus-key]');
  if (!a) return;
  if (GROUPS.some((g) => g.id === a.dataset.wsView)) { view = a.dataset.wsView; store.set(VIEW_KEY, view); }
  if (a.dataset.focusKey) { focusKey = a.dataset.focusKey; focusUntil = Date.now() + 10000; }
}, true);

// once the screen has drawn the item: show its view, open what hides it, scroll to it and flash it
function runFocus(screen) {
  if (!focusKey) return;
  if (Date.now() > focusUntil) { focusKey = null; return; }
  const btn = [...screen.querySelectorAll('[data-done]')].find((b) => b.dataset.done === focusKey);
  if (!btn) return;   // not drawn yet; the next change to the screen tries again
  focusKey = null;
  const box = btn.closest('.item-row, .course-tile, .res-card, .priority, .card, li, tr') || btn;
  revealWs(box);
  const panel = box.closest('.tab-panel');
  if (panel && panel.hidden) panel.closest('[data-tabs]')?.querySelector(`.tab[data-tab="${panel.dataset.panel}"]`)?.click();
  for (let d = box.closest('details'); d; d = d.parentElement && d.parentElement.closest('details')) d.open = true;
  if (box.matches('details')) box.open = true;
  setTimeout(() => {
    box.scrollIntoView({ behavior: 'smooth', block: 'center' });
    box.classList.add('focus-flash');
    setTimeout(() => box.classList.remove('focus-flash'), 2600);
  }, 60);
}

function aside() {
  let el = document.getElementById('ws-side');
  if (!el) {
    el = document.createElement('aside');
    el.id = 'ws-side'; el.className = 'ws-side'; el.setAttribute('aria-label', 'Workspace');
    document.body.insertBefore(el, document.querySelector('.main-wrapper'));
    el.addEventListener('click', (e) => {
      const g = e.target.closest('[data-ws-group]');
      if (g) { e.preventDefault(); if (g.dataset.wsGroup !== getView()) setView(g.dataset.wsGroup); return; }
      const l = e.target.closest('[data-ws-jump]');
      if (l) {
        e.preventDefault();
        const t = document.getElementById(l.dataset.wsJump);
        if (t) { t.scrollIntoView({ behavior: 'smooth', block: 'start' }); t.querySelector('details:not([open])')?.setAttribute('open', ''); }
      }
    });
    el.addEventListener('keydown', (e) => {   // arrow keys move between the two views, like tabs
      const g = e.target.closest('[data-ws-group]');
      if (!g || !['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(e.key)) return;
      e.preventDefault();
      const other = GROUPS.find((x) => x.id !== g.dataset.wsGroup).id;
      setView(other);
      el.querySelector(`[data-ws-group="${other}"]`)?.focus();
    });
  }
  return el;
}

function who(state) {
  const p = state.profile || {};
  const name = p.name || p.student_name || (p.student && p.student.name) || '';
  return name ? esc(name) : '';
}

function drawAside(hash, state) {
  const el = aside();
  const v = getView();
  el.innerHTML = `
    <a class="ws-back" href="#home" title="Back to the Ebuddy home screen">← Ebuddy home</a>
    <div class="ws-head"><div class="eyebrow">Workspace</div><div class="ws-title">${esc(WS_ROUTES[hash])}</div>${who(state) ? `<div class="small muted">${who(state)}</div>` : ''}</div>
    <div class="ws-switch" role="navigation" aria-label="Switch workspace">
      ${Object.entries(WS_ROUTES).map(([h, t]) => `<a href="${h}" class="${h === hash ? 'on' : ''}" ${h === hash ? 'aria-current="page"' : ''}>${esc(t)}</a>`).join('')}
    </div>
    <div class="ws-groups" role="tablist" aria-label="Choose a view" aria-orientation="vertical">
      ${GROUPS.map((g) => `<button type="button" role="tab" class="ws-group${g.id === v ? ' on' : ''}" data-ws-group="${g.id}" aria-selected="${g.id === v}" tabindex="${g.id === v ? 0 : -1}" aria-controls="app-screen">
        <span class="ws-ico" aria-hidden="true">${g.icon}</span><span><strong>${g.label}</strong><small>${g.hint}</small></span></button>`).join('')}
    </div>
    <nav class="ws-links" aria-label="${esc(GROUPS.find((g) => g.id === v).label)} sections"><div class="ws-links-head small muted">In this view</div><ul id="ws-link-list"><li class="small muted">Loading…</li></ul></nav>
    <div class="ws-foot small"><div class="ws-links-head muted">Other pages</div>
      <a href="#diagnostic">Check my level</a><a href="#progress">My progress</a><a href="#chat">Ask the buddy</a><a href="#pathways">Career pathways</a></div>`;
}

let slug = 0;
function apply() {
  const screen = document.getElementById('app-screen');
  if (!screen || !document.body.classList.contains('workspace-mode')) return;
  const v = getView();
  const parts = [...screen.querySelectorAll('[data-ws]')];
  parts.forEach((p) => p.classList.toggle('ws-off', p.dataset.ws !== v));
  document.querySelectorAll('[data-ws-group]').forEach((b) => {
    const on = b.dataset.wsGroup === v;
    b.classList.toggle('on', on); b.setAttribute('aria-selected', String(on)); b.tabIndex = on ? 0 : -1;
  });
  const nav = document.querySelector('.ws-links');
  if (nav) nav.setAttribute('aria-label', `${GROUPS.find((g) => g.id === v).label} sections`);
  const list = document.getElementById('ws-link-list');
  if (list) {
    const mine = parts.filter((p) => p.dataset.ws === v && p.dataset.wsLabel);
    const loading = screen.querySelector('.loading-state');
    list.innerHTML = mine.length
      ? mine.map((p) => { if (!p.id) p.id = `ws-part-${++slug}`; return `<li><a href="#${p.id}" data-ws-jump="${p.id}">${esc(p.dataset.wsLabel)}</a></li>`; }).join('')
      : `<li class="small muted">${loading ? 'Loading…' : 'Nothing here yet.'}</li>`;
  }
  const g = GROUPS.find((x) => x.id === v);
  if (current) document.title = `${WS_ROUTES[current]} · ${g.label} · Ebuddy`;
  runFocus(screen);
}

/** Called by the router before each screen is drawn. */
export function syncWorkspace(hash, state) {
  const on = !!WS_ROUTES[hash];
  document.body.classList.toggle('workspace-mode', on);
  const side = document.getElementById('ws-side');
  if (!on) { if (side) side.hidden = true; current = null; if (observer) { observer.disconnect(); observer = null; } return; }
  current = hash;
  drawAside(hash, state);
  aside().hidden = false;
  if (!observer) {
    // screens load their data after drawing: re-sort the blocks whenever the screen changes
    observer = new MutationObserver(() => { clearTimeout(timer); timer = setTimeout(apply, 30); });
    observer.observe(document.getElementById('app-screen'), { childList: true, subtree: true });
  }
  setTimeout(apply, 0);
}
