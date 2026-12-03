// eBuddy inside the app: a light SVG version of the landing-page mascot (no 3D, no extra downloads).
// It wears the colours of the student's career path (body[data-look], see theme.css) and has four moods:
//   idle (floats and blinks) · wave (says hello) · think (while something is being worked out) · cheer (good news)
// celebrate() adds a short confetti burst and a cheering eBuddy with a message, for real progress only.

const reduced = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const escHtml = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export function buddy(mood = 'idle', size = 64, label = '') {
  const aria = label ? `role="img" aria-label="${escHtml(label)}"` : 'aria-hidden="true"';
  return `<span class="buddy ${mood}" style="--bd-size:${size}px" ${aria}>
  <svg viewBox="0 0 120 150" width="${size}" height="${Math.round(size * 1.25)}" focusable="false">
    <g class="bd-body">
      <g class="bd-legs"><rect x="44" y="124" width="12" height="14" rx="6" class="s"/><rect x="64" y="124" width="12" height="14" rx="6" class="s"/>
        <ellipse cx="50" cy="140" rx="11" ry="5" class="t"/><ellipse cx="70" cy="140" rx="11" ry="5" class="t"/></g>
      <g class="bd-arm bd-arm-l"><rect x="22" y="92" width="11" height="28" rx="5.5" class="s"/><circle cx="27.5" cy="122" r="6" class="j"/></g>
      <g class="bd-arm bd-arm-r"><rect x="87" y="92" width="11" height="28" rx="5.5" class="s"/><circle cx="92.5" cy="122" r="6" class="j"/></g>
      <rect x="34" y="86" width="52" height="42" rx="20" class="s"/>
      <ellipse cx="60" cy="104" rx="15" ry="11" class="f2"/>
      <circle cx="60" cy="104" r="5" class="t"/>
      <rect x="52" y="80" width="16" height="8" rx="3" class="j"/>
      <g class="bd-head">
        <line x1="34" y1="26" x2="24" y2="8" class="ant"/><line x1="86" y1="26" x2="96" y2="8" class="ant"/>
        <circle cx="24" cy="7" r="5" class="t"/><circle cx="96" cy="7" r="5" class="t"/>
        <circle cx="13" cy="48" r="10" class="t"/><circle cx="107" cy="48" r="10" class="t"/>
        <circle cx="12" cy="48" r="6" class="s"/><circle cx="108" cy="48" r="6" class="s"/>
        <ellipse cx="60" cy="48" rx="47" ry="38" class="s"/>
        <ellipse cx="60" cy="52" rx="34" ry="25" class="f"/>
        <g class="bd-eyes"><circle cx="47" cy="50" r="7.5" class="eye"/><circle cx="73" cy="50" r="7.5" class="eye"/>
          <circle cx="47" cy="50" r="3" class="pupil"/><circle cx="73" cy="50" r="3" class="pupil"/></g>
        <path d="M51 63 Q60 71 69 63" class="mouth"/>
        <ellipse cx="44" cy="28" rx="10" ry="5" class="shine"/>
      </g>
    </g>
    <g class="bd-think-dots"><circle cx="104" cy="20" r="3"/><circle cx="112" cy="11" r="2.4"/><circle cx="118" cy="3" r="1.8"/></g>
  </svg></span>`;
}

// Plays a mood for a moment on an existing buddy element, then goes back to what it was.
export function play(el, mood, ms = 1600) {
  if (!el) return;
  const prev = el.dataset.mood || [...el.classList].find((c) => ['idle', 'wave', 'think', 'cheer'].includes(c)) || 'idle';
  el.dataset.mood = prev;
  el.classList.remove('idle', 'wave', 'think', 'cheer'); el.classList.add(mood);
  clearTimeout(el._bdTimer);
  el._bdTimer = setTimeout(() => { el.classList.remove(mood); el.classList.add(prev); }, ms);
}

let toastTimer = 0;
export function celebrate({ title, text = '', confetti: withConfetti = true }) {
  document.querySelectorAll('.bd-toast').forEach((x) => x.remove());
  const toast = document.createElement('div');
  toast.className = 'bd-toast';
  toast.setAttribute('role', 'status');
  toast.innerHTML = `${buddy('cheer', 54)}<div><strong>${escHtml(title)}</strong>${text ? `<p>${escHtml(text)}</p>` : ''}</div>
    <button type="button" class="bd-close" aria-label="Close">×</button>`;
  document.body.appendChild(toast);
  const close = () => { toast.classList.add('out'); setTimeout(() => toast.remove(), 300); };
  toast.querySelector('.bd-close').addEventListener('click', close);
  clearTimeout(toastTimer); toastTimer = setTimeout(close, 5200);
  if (withConfetti && !reduced()) confetti();
}

function confetti() {
  const layer = document.createElement('div');
  layer.className = 'bd-confetti'; layer.setAttribute('aria-hidden', 'true');
  const colours = ['var(--glow)', 'var(--glow2)', 'var(--bd-trim)', 'var(--bd-shell)'];
  for (let i = 0; i < 70; i++) {
    const p = document.createElement('i');
    const x = 50 + (Math.random() - 0.5) * 70, drift = (Math.random() - 0.5) * 220;
    p.style.cssText = `left:${x}vw;background:${colours[i % colours.length]};--dx:${drift}px;--rot:${Math.round(Math.random() * 720 - 360)}deg;`
      + `animation-delay:${Math.random() * 0.25}s;animation-duration:${1.6 + Math.random() * 1.1}s;width:${6 + Math.random() * 6}px;height:${8 + Math.random() * 8}px;`;
    layer.appendChild(p);
  }
  document.body.appendChild(layer);
  setTimeout(() => layer.remove(), 3200);
}

// "Seen" memory per student, so a celebration happens once (the first visit only records, it does not celebrate).
export function firstTimeOnly(studentId, key, items) {
  const k = `ebuddy_seen_${key}_${studentId}`;
  let seen = null;
  try { seen = JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { /* storage blocked */ }
  try { localStorage.setItem(k, JSON.stringify([...new Set([...(seen || []), ...items])])); } catch (e) { /* storage blocked */ }
  if (seen === null) return [];
  return items.filter((x) => !seen.includes(x));
}

// Skills that were not proven on this browser's last look and are proven now.
export function celebrateNewlyProven(studentId, skills, nameOf = (s) => s.skill_name) {
  const proven = (skills || []).filter((s) => s.status === 'demonstrated');
  const fresh = firstTimeOnly(studentId, 'proven', proven.map((s) => s.skill_id));
  if (!fresh.length) return false;
  const names = proven.filter((s) => fresh.includes(s.skill_id)).map(nameOf);
  celebrate({
    title: fresh.length === 1 ? `You proved ${names[0]}!` : `You proved ${fresh.length} skills!`,
    text: fresh.length === 1 ? 'A test result shows you have it. Your plan has moved on.' : `${names.join(', ')}. Your plan has moved on.`
  });
  return true;
}

// Catch-up blocks (one per skill) that were in the plan last time and are gone now.
export function celebrateClearedCatchUps(studentId, plan, nameOf) {
  const now = {};
  for (const s of plan.semesters || []) {
    for (const it of s.remediation || []) {
      for (const sk of ((it.reason || {}).target_skills || [])) now[sk] = nameOf(sk);
    }
  }
  const k = `ebuddy_catchup_${studentId}`;
  let before = null;
  try { before = JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { /* storage blocked */ }
  try { localStorage.setItem(k, JSON.stringify(now)); } catch (e) { /* storage blocked */ }
  if (!before) return false;
  const cleared = Object.keys(before).filter((sk) => !(sk in now));
  if (!cleared.length) return false;
  celebrate({
    title: cleared.length === 1 ? 'Catch-up cleared!' : `${cleared.length} catch-ups cleared!`,
    text: cleared.length === 1 ? `${before[cleared[0]]} no longer needs extra work.` : `${cleared.map((sk) => before[sk]).join(' and ')} no longer need extra work.`
  });
  return true;
}
