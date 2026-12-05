// Small load-in motion for app screens: rings draw to their value and numbers count up to theirs.
// Purpose: the eye lands on what changed. Calm mode and reduced motion show the final state at once.
import { isCalm } from './calm.js';

const still = () => isCalm() || window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const ease = (t) => 1 - Math.pow(1 - t, 3);

// <span data-count="12">12</span>: counts from data-from (default 0) to the value already printed
function countUp(el, ms) {
  const to = Number(el.dataset.count);
  const from = Number(el.dataset.from || 0);
  if (!Number.isFinite(to) || to === from) return;
  const t0 = performance.now();
  const tick = (now) => {
    if (!el.isConnected) return;
    const k = Math.min(1, (now - t0) / ms);
    el.textContent = String(Math.round(from + (to - from) * ease(k)));
    if (k < 1) requestAnimationFrame(tick);
  };
  el.textContent = String(from);
  requestAnimationFrame(tick);
}

// ring() prints its arc as a dasharray; start it at zero and let it run out to the printed length
function drawRing(ring, ms) {
  const arc = ring.querySelector('svg circle:nth-of-type(2)');
  const label = ring.querySelector('.ring-text strong');
  if (label && !label.hasAttribute('data-count')) {
    const n = parseInt(label.textContent, 10);
    if (Number.isFinite(n) && n > 0) {
      label.innerHTML = `<span data-count="${n}">${n}</span>%`;
      countUp(label.firstChild, ms);
    }
  }
  if (!arc) return;
  const full = arc.getAttribute('stroke-dasharray');
  if (!full) return;
  const total = full.split(/\s+/)[1];
  arc.style.transition = 'none';
  arc.setAttribute('stroke-dasharray', `0 ${total}`);
  arc.getBoundingClientRect();
  arc.style.transition = `stroke-dasharray ${ms}ms cubic-bezier(.2,.9,.2,1)`;
  requestAnimationFrame(() => arc.setAttribute('stroke-dasharray', full));
}

export function liven(root, { ms = 900 } = {}) {
  if (!root || still()) return;
  // numbers first: drawRing adds its own counter, which must not be started twice
  root.querySelectorAll('[data-count]').forEach((el) => countUp(el, ms));
  root.querySelectorAll('.ring').forEach((r) => drawRing(r, ms));
}
