// The three global controls from the "one loop, six colours" design, drawn on every app screen:
//   · the degree scrubber (S1-S8 in the top bar: what is done, where you are, what is ahead)
//   · "Ask or jump" (press / anywhere: jump to any page, or send the words to the buddy)
//   · the loop dial (bottom right: the six stages of the learning loop, the open one popped out, Mochi in the middle)
// Colour always means a loop stage (see design/loop.css).
import { esc } from './ui.js';

const LOOP = [
  { id: 'assess', label: 'Assess', href: '#diagnostic', c: 'var(--s-assess)', on: 'var(--ink)' },
  { id: 'personalise', label: 'Plan', href: '#plan', c: 'var(--s-personalise)', on: 'var(--cream)' },
  { id: 'learn', label: 'Learn', href: '#learn', c: 'var(--s-learn)', on: 'var(--ink)' },
  { id: 'practise', label: 'Practise', href: '#learn', c: 'var(--s-practise)', on: 'var(--ink)' },
  { id: 'adapt', label: 'Adapt', href: '#plan?focus=adapt', c: 'var(--s-adapt)', on: 'var(--ink)' },
  { id: 'mastery', label: 'Prove', href: '#progress', c: 'var(--s-mastery)', on: 'var(--ink)' },
];

// [href, name, what it is, loop stage, symbol]: the symbols match the sidebar
const PAGES = [
  ['#home', 'Home', 'Your next step, this week, trackers', 'home', '⌂'],
  ['#diagnostic', 'Check my level', 'Short adaptive questions', 'assess', '1'],
  ['#plan', 'My plan', 'Every semester, built for your goal', 'personalise', '2'],
  ['#plan?focus=adapt', 'If a quiz goes well or badly', 'See both futures before anything changes', 'adapt', '⇄'],
  ['#electives', 'Choose electives', 'Compare and pick', 'personalise', '+'],
  ['#learn', 'Learn & practise', 'What to study now, quick checks', 'learn', '3'],
  ['#progress', 'My progress', 'Courses passed, skills proven', 'mastery', '4'],
  ['#chat', 'Ask the buddy', 'Explain, change, remember', 'learn', '✉'],
  ['#pathways', 'Career pathways', 'Every route your goal can take', 'adapt', '⊞'],
  ['#onboard', 'Switch student', 'Try another sample profile', 'assess', '⇆'],
  ['#start', 'New profile', 'Five short steps', 'assess', '✚'],
];

let mounted = false;

// ------------------------------------------------------------------ degree scrubber
function scrubberHtml(profile) {
  if (!profile || !profile.current_semester) return '';
  const cur = Number(profile.current_semester);
  // how far into the current semester we are, from today's date (odd terms Jul-Nov, even terms Jan-Apr)
  const now = new Date();
  const m = now.getMonth();
  const start = cur % 2 ? new Date(now.getFullYear(), 6, 20) : new Date(now.getFullYear(), 0, 2);
  const frac = Math.max(0.06, Math.min(0.96, (now - start) / (1000 * 60 * 60 * 24 * 7 * 18)));
  const inTerm = cur % 2 ? (m >= 6 && m <= 11) : (m <= 4);
  const pct = Math.round((inTerm ? frac : 0.5) * 100);
  return Array.from({ length: 8 }, (_, i) => {
    const s = i + 1;
    const cls = s < cur ? 'done' : s === cur ? 'now' : 'ahead';
    const label = s < cur ? `Semester ${s}: done` : s === cur ? `Semester ${s}: you are here` : `Semester ${s}: ahead`;
    const title = s === cur ? `${label}, about ${pct}% through the term` : label;
    return `<a class="ds-seg ${cls}" href="#plan" title="${title}" aria-label="${title}"${s === cur ? ` style="--fill:${pct}%" aria-current="step"` : ''}>
      <span class="ds-n">S${s}</span><span class="ds-stop" aria-hidden="true">${s < cur ? '✓' : ''}</span>${s === cur ? '<b class="ds-you">You</b>' : ''}</a>`;
  }).join('');
}

// ------------------------------------------------------------------ loop dial
function dialSvg() {
  const C = 90, R = 86, r = 34;
  const pt = (rad, deg) => [C + rad * Math.cos((deg * Math.PI) / 180), C + rad * Math.sin((deg * Math.PI) / 180)];
  return LOOP.map((s, i) => {
    const a0 = -90 + i * 60 + 1, a1 = a0 + 58, mid = a0 + 29;
    const [x0, y0] = pt(R, a0), [x1, y1] = pt(R, a1), [x2, y2] = pt(r, a1), [x3, y3] = pt(r, a0);
    const [lx, ly] = pt((R + r) / 2 + 2, mid);
    const dx = Math.cos((mid * Math.PI) / 180).toFixed(3), dy = Math.sin((mid * Math.PI) / 180).toFixed(3);
    return `<a class="lp-wedge" href="${s.href}" data-stage="${s.id}" aria-label="${esc(s.label)}" style="--dx:${dx};--dy:${dy}">
      <path d="M${x0.toFixed(1)},${y0.toFixed(1)} A${R},${R} 0 0 1 ${x1.toFixed(1)},${y1.toFixed(1)} L${x2.toFixed(1)},${y2.toFixed(1)} A${r},${r} 0 0 0 ${x3.toFixed(1)},${y3.toFixed(1)} Z" fill="${s.c}"/>
      <text x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" fill="${s.on}" text-anchor="middle" dominant-baseline="middle">${esc(s.label.toUpperCase())}</text></a>`;
  }).join('');
}

function mountDial() {
  const el = document.createElement('nav');
  el.className = 'loop-dial';
  el.setAttribute('aria-label', 'The learning loop');
  el.innerHTML = `
    <button type="button" class="lp-toggle" aria-expanded="false" aria-label="Open the learning loop"><span class="lp-face" aria-hidden="true">&gt;‿&lt;</span></button>
    <svg viewBox="0 0 180 180" class="lp-svg" role="presentation">${dialSvg()}</svg>
    <a class="lp-hub" href="#home" aria-label="Home"><span aria-hidden="true">&gt;‿&lt;</span></a>
    <span class="lp-cap" aria-hidden="true">The loop</span>`;
  const scrim = document.createElement('div');
  scrim.className = 'lp-scrim';
  document.body.append(scrim, el);
  const toggle = el.querySelector('.lp-toggle');
  // while the dial is open the page behind blurs softly, so the six stages read clearly
  const set = (open) => { el.classList.toggle('open', open); document.body.classList.toggle('dial-open', open); toggle.setAttribute('aria-expanded', String(open)); };
  scrim.addEventListener('click', () => set(false));
  toggle.addEventListener('click', () => set(!el.classList.contains('open')));
  el.addEventListener('mouseenter', () => set(true));
  el.addEventListener('mouseleave', () => set(false));
  el.addEventListener('focusout', (e) => { if (!el.contains(e.relatedTarget)) set(false); });
  el.addEventListener('click', (e) => { if (e.target.closest('a')) set(false); });
}

// ------------------------------------------------------------------ ask or jump
function mountPalette() {
  const right = document.querySelector('.top-right');
  if (right) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'ask-jump';
    btn.id = 'ask-jump';
    btn.title = 'Ask the buddy or jump to a page (press /)';
    btn.innerHTML = '<span class="aj-ico" aria-hidden="true">⌕</span><span class="aj-t">Ask or jump</span><kbd>/</kbd>';
    right.insertBefore(btn, right.firstChild);
    btn.addEventListener('click', openPalette);
  }
  const dlg = document.createElement('dialog');
  dlg.className = 'palette';
  dlg.setAttribute('aria-label', 'Ask or jump');
  dlg.innerHTML = `<form method="dialog" class="pal-form">
      <div class="pal-in"><span aria-hidden="true">⌕</span><input id="pal-q" autocomplete="off" placeholder="Jump to a page, or ask the buddy anything…" aria-label="Ask or jump"><kbd>esc</kbd></div>
      <ul class="pal-list" id="pal-list" role="listbox"></ul>
      <div class="pal-foot"><span>↑ ↓ to move · enter to open</span><span>Mochi answers in <strong>Ask the buddy</strong></span></div>
    </form>`;
  document.body.appendChild(dlg);
  const q = dlg.querySelector('#pal-q');
  const list = dlg.querySelector('#pal-list');
  let sel = 0;
  const items = () => {
    const t = q.value.trim().toLowerCase();
    const pages = PAGES.filter(([, n, d]) => !t || n.toLowerCase().includes(t) || d.toLowerCase().includes(t));
    const out = pages.map(([href, n, d, st, ico]) => ({ href, n, d, st, ico }));
    if (t) out.push({ ask: q.value.trim(), n: `Ask the buddy: “${q.value.trim()}”`, d: 'Opens the chat with your question', st: 'learn', ico: '✉' });
    return out;
  };
  const draw = () => {
    const its = items();
    sel = Math.min(sel, Math.max(0, its.length - 1));
    list.innerHTML = its.map((it, i) => `<li role="option" aria-selected="${i === sel}" class="pal-item${i === sel ? ' on' : ''}" data-i="${i}" data-stage="${it.st}">
      <span class="pal-dot" aria-hidden="true">${esc(it.ico || '')}</span><span><strong>${esc(it.n)}</strong><small>${esc(it.d)}</small></span><span class="pal-go" aria-hidden="true">↵</span></li>`).join('');
  };
  const go = (it) => {
    if (!it) return;
    dlg.close();
    if (it.ask) {
      window.location.hash = '#chat';
      const fill = (n) => {
        const inp = document.getElementById('chat-input');
        if (inp) { inp.value = it.ask; inp.focus(); } else if (n > 0) setTimeout(() => fill(n - 1), 150);
      };
      setTimeout(() => fill(20), 150);
    } else window.location.hash = it.href;
  };
  q.addEventListener('input', () => { sel = 0; draw(); });
  q.addEventListener('keydown', (e) => {
    const n = items().length;
    if (e.key === 'ArrowDown') { sel = (sel + 1) % n; draw(); e.preventDefault(); }
    else if (e.key === 'ArrowUp') { sel = (sel - 1 + n) % n; draw(); e.preventDefault(); }
    else if (e.key === 'Enter') { go(items()[sel]); e.preventDefault(); }
  });
  list.addEventListener('click', (e) => { const li = e.target.closest('.pal-item'); if (li) go(items()[Number(li.dataset.i)]); });
  dlg.addEventListener('click', (e) => { if (e.target === dlg) dlg.close(); });
  function openPalette() { q.value = ''; sel = 0; draw(); dlg.showModal(); q.focus(); }
  document.addEventListener('keydown', (e) => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName) || document.activeElement?.isContentEditable;
    if (e.key === '/' && !typing && !dlg.open && !document.body.classList.contains('landing-mode')) { e.preventDefault(); openPalette(); }
  });
}

function mount() {
  if (mounted) return;
  mounted = true;
  const left = document.querySelector('.top-left');
  if (left) {
    const sc = document.createElement('nav');
    sc.className = 'deg-scrub';
    sc.id = 'deg-scrub';
    sc.setAttribute('aria-label', 'Your degree, semester by semester');
    left.after(sc);
  }
  mountPalette();
  mountDial();
}

// called on every route change and profile change
export function syncLoopNav(stage, profile) {
  mount();
  const sc = document.getElementById('deg-scrub');
  if (sc) { sc.innerHTML = scrubberHtml(profile); sc.hidden = !profile; }
  document.querySelectorAll('.loop-dial .lp-wedge').forEach((w) => {
    const on = w.dataset.stage === stage;
    w.classList.toggle('on', on);
    if (on) w.setAttribute('aria-current', 'page'); else w.removeAttribute('aria-current');
  });
}
