// Calm mode: fewer moving parts for a student who is tired or overwhelmed.
// It stops the companion floating and spinning, turns page motion into instant changes and stops looping text.
// Saved on this device and applied app-wide through <html data-calm="on">; index.html applies it before first paint.
const KEY = 'ebuddy_calm';
export const CALM_MOODS = ['tired', 'stressed'];

export function isCalm() {
  try { return localStorage.getItem(KEY) === 'on'; } catch (e) { return false; }
}

export function setCalm(on) {
  try { localStorage.setItem(KEY, on ? 'on' : 'off'); } catch (e) { /* storage blocked */ }
  document.documentElement.dataset.calm = on ? 'on' : 'off';
  window.dispatchEvent(new CustomEvent('ebuddy:calm', { detail: { on: !!on } }));
}
