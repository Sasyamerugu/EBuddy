import { buddy } from './buddy.js';
// Small shared rendering helpers (no dependencies).

// Browser storage can be blocked (private windows, strict settings): never let that stop the app from loading.
export const store = {
  get(key) { try { return localStorage.getItem(key); } catch (e) { return null; } },
  set(key, value) { try { localStorage.setItem(key, value); } catch (e) { /* storage unavailable */ } },
  remove(key) { try { localStorage.removeItem(key); } catch (e) { /* storage unavailable */ } },
};
export const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const plural = (n, one, many = one + 's') => `${n} ${Number(n) === 1 ? one : many}`;
const PROPOSAL_LABEL = { goal_pivot: 'Change your goal', workload_reduction: 'Lighter week', credit_overload: 'Extra credits',
  schedule_adjustment: 'Schedule change', resource_swap: 'Different resource', remediation_insertion: 'Extra practice' };
export const proposalLabel = (p) => PROPOSAL_LABEL[p && p.proposal_type] || String((p && p.proposal_type) || 'Change').replace(/_/g, ' ');
// the reasoning is written for the audit log ("Student requested ..."); show the student's own words instead
export const proposalWhy = (p) => String((p && p.reasoning) || '')
  .replace(/^Student requested target goal modification: '(.*)'\.?$/s, (m, q) => `You asked: "${q.replace(/ -> /g, ' → ')}"`)
  .replace(/^Student requested workload reduction due to examination\/time constraints \('(.*)'\)\.?$/s, (m, q) => `You asked: "${q}"`);
let SKILL_NAMES = {};
export const setSkillNames = (m) => { SKILL_NAMES = m || {}; };
let RESOURCE_NAMES = {};
export const setResourceNames = (m) => { RESOURCE_NAMES = m || {}; };
// real name when known (loaded once at start-up), otherwise a readable form of the id
export const skillName = (s) => SKILL_NAMES[s] || String(s || '').replace('SKILL_', '').replace(/_/g, ' ').toLowerCase();
export const skill = (s) => esc(skillName(s));
// Engine labels and reasons are kept as they are (tests and the audit trail use them); this only makes them readable.
const PROG_NAMES = { BTECH_EE: 'B.Tech EE', BTECH_MM: 'B.Tech MME' };
// institute rules by id, in words (others: the id without RULE_, in lower case)
const RULE_NAMES = {
  RULE_SEM_CREDIT_CAP_REGULAR: 'the semester credit limit', RULE_SEM_CREDIT_CAP_PROBATION: 'the credit limit on probation',
  RULE_MINOR_ELIGIBILITY: 'the minor eligibility rule', RULE_ONLINE_CREDIT_NPTEL: 'the NPTEL online-credit rule',
  RULE_NO_ACTIVE_BACKLOGS: 'the no-active-backlog rule', RULE_MIN_QUALIFYING_CGPA: 'the minimum CGPA rule',
  RULE_GATE_YEAR_ELIGIBILITY: 'the GATE year-of-study rule', RULE_GATE_ELIGIBLE: 'GATE eligibility',
  RULE_DIRECT_PHD_MIN_CGPA: 'the direct-PhD CGPA rule', RULE_PSU_MIN_PERCENTAGE: 'the PSU minimum-marks rule'
};
const WARN_WORDS = { unsourced_baseline: 'limit not yet confirmed by the Institute' };
export const SOURCE_WORDS = {
  timed_quiz: 'timed test', quiz: 'quiz', diagnostic: 'level check', course_grade: 'course grade', exercise: 'practice exercise',
  project_rubric: 'graded project', mock_interview: 'mock interview', self_declaration: 'self-rating', topic_test: 'topic test',
  full_mock: 'full mock', official_gate: 'official GATE score'
};
const PROPOSAL_WORDS = { remediation_insertion: 'extra practice', course_rejection: 'drop a course', goal_switch: 'goal change',
  pacing_adjustment: 'pace change', course_addition: 'add a course' };
// an ALL_CAPS label such as OUTCOME_CHECK, in words ("Outcome check")
const CODE_WORDS = { TIMED_TEST_PLUS_EXERCISE: 'Timed test + exercise', BUILD_OR_SHIP: 'Build or ship', MCQ: 'Multiple choice' };
export const codeLabel = (t) => {
  const k = String(t || '');
  if (CODE_WORDS[k]) return CODE_WORDS[k];
  if (!/^[A-Z0-9_]+$/.test(k)) return k.replace(/_/g, ' ');
  const w = k.replace(/_/g, ' ').toLowerCase();
  return w.charAt(0).toUpperCase() + w.slice(1);
};
export const plainText = (t) => String(t || '')
  .replace(/\bSKILL_[A-Z0-9_]+\b/g, (id) => SKILL_NAMES[id] || id.replace('SKILL_', '').replace(/_/g, ' ').toLowerCase())
  .replace(/\b([A-Z]{2}\d[A-Z]\d{3})_(?:CORE|ELEC)\b/g, '$1')
  .replace(/\bRULE_[A-Z0-9_]+\b/g, (id) => RULE_NAMES[id] || id.replace(/^RULE_/, '').replace(/_/g, ' ').toLowerCase())
  // plan item ids in older change summaries: named from the skill in the id where there is one
  .replace(/\bITEM_REM_PREREQ_(SKILL_[A-Z0-9_]+?)_S\d+\b/g, (m, sk) => `catch-up: ${skillName(sk)}`)
  .replace(/\bITEM_EX_[A-Z0-9_]*?_(SKILL_[A-Z0-9_]+)\b/g, (m, sk) => `practice: ${skillName(sk)}`)
  .replace(/\bITEM_REM_[0-9a-f]{6,}\b/g, 'an extra-practice block')
  .replace(/\bITEM_[A-Za-z0-9_]+\b/g, 'a plan item')
  .replace(/\bYou approved an? ([a-z_]+) proposal from [a-z0-9_ ]+?:/g, (m, k) => `You approved a suggestion (${PROPOSAL_WORDS[k] || k.replace(/_/g, ' ')}):`)
  .replace(/\bNew ([a-z_]+) evidence \((\w+) reliability\)/g, (m, k) => `New ${SOURCE_WORDS[k] || k.replace(/_/g, ' ')} result`)
  .replace(/\b(timed_quiz|project_rubric|mock_interview|self_declaration|course_grade|topic_test|full_mock|official_gate)\b/g, (m) => SOURCE_WORDS[m])
  .replace(/\bother_eligible\b/g, 'the other eligible list')
  .replace(/\bRS\d{2,}\b/g, (id) => (RESOURCE_NAMES[id] ? `“${RESOURCE_NAMES[id]}”` : id))
  .replace(/\s*\(link_verified=(?:true|false)\)/g, '')
  .replace(/\bfrom future_options\b/g, 'in later semesters')
  .replace(/\bfuture_options\b/g, 'later semesters')
  .replace(/\[WARNING: ([a-z_]+)\]\s*:?\s*/g, (m, w) => `Note (${WARN_WORDS[w] || w.replace(/_/g, ' ')}): `)
  .replace(/Note \(([^)]+)\):\s*:/g, 'Note ($1):')
  .replace(/(?<![\w/.=?&#:-])(?=[A-Za-z0-9_]*[a-z])[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+){2,}\b(?![/.]\w)/g, (m) => m.replace(/_/g, ' '))
  .replace(/\bBTECH_(EE|MM)\b/g, (id) => PROG_NAMES[id])
  .replace(/\bslot (?:SLOT_SEM\d+_|MM_)?(ELECTIVE|LATERAL|BREADTH)_?\d*\b/gi, (m, k) => `${{ elective: 'an elective', lateral: 'a lateral', breadth: 'a breadth' }[k.toLowerCase()]} slot`)
  .replace(/\s*\[Status: [^\]]*\]/g, '')
  .replace(/\(([^:()]+): \1\)/g, '($1)');
export const intentLabel = (intent) => {
  const t = String(intent || '');
  let m;
  if (/^Branch Core Degree Requirement/.test(t)) return 'Compulsory course for your branch';
  if (/^Core Course Practice/.test(t)) return 'Practice for a compulsory course';
  if (/^Elective Practice/.test(t)) return 'Practice for an elective';
  if ((m = t.match(/^Recommended Elective \((.+)\)$/))) return `Suggested elective · ${m[1]}`;
  if ((m = t.match(/^Open Breadth Slot \((.+)\)$/))) return `Breadth slot · ${m[1]}`;
  if (/^Goal Milestone/.test(t)) return 'Goal milestone';
  if ((m = t.match(/^Career Track Phase \((.+)\)$/))) return `${m[1]} track step`;
  if ((m = t.match(/^\[Phase \d+: Foundation[^\]]*\]\s*(.*)$/))) {
    const rest = m[1];
    if ((m = rest.match(/^Address Interest vs\. Evidence Gap in (.+)$/))) return `Basics first · ${plainText(m[1])}`;
    if ((m = rest.match(/^Weak assessed result: catch-up for (.+)$/))) return `Catch-up after a low test result · ${plainText(m[1])}`;
    return `Catch-up first · ${plainText(rest)}`;
  }
  return plainText(t);
};
export const badge = (text, kind = 'neutral') => `<span class="badge badge-${kind}">${esc(text)}</span>`;
export const TAG_LABELS = {
  ACTIVE_BACKLOG: 'Active backlog', CGPA_ON_MINOR_CUTOFF: 'CGPA on minor cutoff', CGPA_ON_OVERLOAD_CUTOFF: 'CGPA on overload cutoff',
  INTEREST_EVIDENCE_CLASH: 'Interest vs evidence clash', MID_DEGREE_GOAL_SWITCH: 'Mid-degree goal switch',
  TIGHT_WEEKLY_HOURS: 'Tight weekly hours', TIGHT_CREDIT_CAP: 'Tight credit cap'
};
export const tagBadges = (tags) => (tags || []).map((t) => badge(TAG_LABELS[t] || t, 'warning')).join(' ');
export const needStudent = (container) => {
  container.innerHTML = `<div class="screen-card"><h3>Tell us about yourself first</h3><p class="muted" style="margin-top:4px;">This screen needs a profile. Sign up in a few steps, or explore one of the sample students.</p>
    <p class="filters" style="margin-top:12px;"><a class="btn btn-primary" href="#start">Create my profile</a><a class="btn btn-outline" href="#onboard">Explore a sample student</a></p></div>`;
};
export const link = (url, label) => url ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)} ↗</a>` : `<span class="text-muted">${esc(label)} (no link in knowledge base)</span>`;
export const errorBox = (err) => `<div class="alert alert-error"><p>${esc(err.message || err)}</p></div>`;
export const md = (text) => esc(text).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/\n/g, '<br/>');

function inlineMarkdown(rawLine) {
  let s = esc(rawLine);
  s = s.replace(/`([^`\n]+?)`/g, '<code>$1</code>');
  s = s.replace(/\*\*([^\n]+?)\*\*/g, '<strong>$1</strong>');
  s = s.replace(/(^|[\s(>])\*([^*\n]+?)\*(?=[\s.,;:!?)]|$)/g, '$1<em>$2</em>');
  return s;
}

/**
 * XSS-safe Markdown renderer for chat bubbles: escapes HTML first, then renders
 * headings, bullet/numbered lists, paragraphs, line breaks, **bold**, *italic*, and `code`.
 */
export function renderMarkdown(text) {
  const lines = String(text ?? '').replace(/\r\n?/g, '\n').split('\n');
  const out = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i += 1; continue; }
    if (/^\s*[-*•]\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) {
        items.push(`<li>${inlineMarkdown(lines[i].replace(/^\s*[-*•]\s+/, ''))}</li>`);
        i += 1;
      }
      out.push(`<ul>${items.join('')}</ul>`);
      continue;
    }
    if (/^\s*\d+\.\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(`<li>${inlineMarkdown(lines[i].replace(/^\s*\d+\.\s+/, ''))}</li>`);
        i += 1;
      }
      out.push(`<ol>${items.join('')}</ol>`);
      continue;
    }
    const para = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^\s*[-*•]\s+/.test(lines[i]) &&
      !/^\s*\d+\.\s+/.test(lines[i])
    ) {
      const cur = lines[i].replace(/^#{1,3}\s+/, '');
      para.push(inlineMarkdown(cur));
      i += 1;
    }
    out.push(`<p>${para.join('<br/>')}</p>`);
  }
  return out.join('') || '<p></p>';
}
// Notes from the official sources (course_note.csv). The duplicate-code warning is shown on the visible line;
// codeWarning() returns just that warning, courseNotes() renders every note for a course's details.
export const codeWarning = (notes) => (notes || []).filter((n) => n.type === 'code_conflict')
  .map((n) => `<div class="alert alert-warning small" style="margin:4px 0;">⚠ ${esc(n.text)}</div>`).join('');
export const courseNotes = (notes) => (notes || []).filter((n) => n.type !== 'code_conflict')
  .map((n) => `<details class="more-dd curriculum-note"><summary>Note from the official curriculum</summary><div class="more-body small">${esc(n.text)}</div></details>`).join('');
const TIER_WORD = { strong: 'tested', medium: 'practice', weak: 'self-rated', mixed: 'tested' };
export const tierBadge = (tier) => badge(TIER_WORD[tier] || tier, tier === 'strong' || tier === 'mixed' ? 'success' : (tier === 'weak' ? 'warning' : 'info'));

// The learning loop of the problem statement. Learn and Practise share one screen.
export const STAGES = [
  { id: 'assess', label: 'Assess', hint: 'adaptive diagnostic', href: '#diagnostic' },
  { id: 'personalise', label: 'Personalise', hint: 'validated roadmap', href: '#plan' },
  { id: 'learn', label: 'Learn', hint: 'resources', href: '#learn' },
  { id: 'practise', label: 'Practise', hint: 'graded checks', href: '#learn', same: 'learn' },
  { id: 'mastery', label: 'Mastery', hint: 'demonstrated', href: '#progress' }
];

// ------------------------------------------------------------------ layout helpers (design system)
export const pageHeader = ({ eyebrow = '', title = '', subtitle = '', actions = '' }) => `
  <header class="page-head">
    <div class="page-head-text">${eyebrow ? `<div class="eyebrow">${eyebrow}</div>` : ''}<h2>${title}</h2>${subtitle ? `<p class="subtitle">${subtitle}</p>` : ''}</div>
    ${actions ? `<div class="page-head-actions">${actions}</div>` : ''}
  </header>`;

export const section = (title, body, sub = '') => `
  <section class="section"><div class="section-head"><h3>${title}</h3>${sub ? `<span class="small muted">${sub}</span>` : ''}</div>${body}</section>`;

// marks a block as part of the Academic path or Career goal view of the workspace tab (workspace.js); a plain wrapper elsewhere
export const wsPart = (group, label, html) => html ? `<div class="ws-part" data-ws="${group}" data-ws-label="${esc(label)}">${html}</div>` : '';

export const stat = (label, value, sub = '') => `<div class="stat"><div class="label">${label}</div><div class="value">${value}</div>${sub ? `<div class="sub">${sub}</div>` : ''}</div>`;

export const empty = (text) => `<div class="empty with-buddy">${buddy('idle', 40)}<span>${esc(text)}</span></div>`;

// Progress ring (SVG). pct 0-100; colours come from CSS variables through the style attribute.
export const ring = (pct, label = '', size = 96) => {
  const p = Math.max(0, Math.min(100, Number(pct) || 0));
  const r = 42; const c = 2 * Math.PI * r;
  return `<div class="ring" style="width:${size}px;height:${size}px;" role="img" aria-label="${esc(label)} ${Math.round(p)}%">
    <svg viewBox="0 0 100 100" width="${size}" height="${size}">
      <circle cx="50" cy="50" r="${r}" style="fill:none;stroke:var(--bg-subtle);stroke-width:9;"></circle>
      ${p > 0 ? `<circle cx="50" cy="50" r="${r}" style="fill:none;stroke:var(--color-primary);stroke-width:9;stroke-linecap:round;"
        stroke-dasharray="${(c * p / 100).toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 50 50)"></circle>` : ''}
    </svg><div class="ring-text"><strong>${Math.round(p)}%</strong>${label ? `<span>${esc(label)}</span>` : ''}</div></div>`;
};

// Horizontal stacked bar: parts = [{label, value, cls}]
export const stackBar = (parts) => {
  const total = parts.reduce((a, p) => a + (Number(p.value) || 0), 0) || 1;
  return `<div class="stack" role="img" aria-label="${esc(parts.map((p) => `${p.label} ${p.value}`).join(', '))}">${parts.map((p) => (Number(p.value) || 0) > 0
    ? `<span class="${p.cls}" style="width:${(100 * p.value / total).toFixed(1)}%" title="${esc(p.label)}: ${esc(p.value)}"></span>` : '').join('')}</div>
    <div class="stack-legend">${parts.map((p) => `<span><i class="${p.cls}"></i>${esc(p.label)} <strong>${esc(p.value)}</strong></span>`).join('')}</div>`;
};

// Simple tabs: tabs = [{id, label, html}]; call wireTabs(root) after inserting.
export const tabs = (id, list) => `<div class="tabs" data-tabs="${id}">
  <div class="tab-list" role="tablist">${list.map((t, i) => `<button role="tab" class="tab${i === 0 ? ' active' : ''}" data-tab="${t.id}" aria-selected="${i === 0}">${t.label}</button>`).join('')}</div>
  ${list.map((t, i) => `<div class="tab-panel" role="tabpanel" data-panel="${t.id}" ${i === 0 ? '' : 'hidden'}>${t.html}</div>`).join('')}</div>`;
export const wireTabs = (root) => root.querySelectorAll('[data-tabs]').forEach((box) => {
  box.querySelectorAll(':scope > .tab-list .tab').forEach((b) => b.addEventListener('click', () => {
    box.querySelectorAll(':scope > .tab-list .tab').forEach((x) => { x.classList.toggle('active', x === b); x.setAttribute('aria-selected', x === b); });
    box.querySelectorAll(':scope > .tab-panel').forEach((p) => { p.hidden = p.dataset.panel !== b.dataset.tab; });
  }));
});


// ------------------------------------------------------------------ "Mark as done" (the student's own checklist)
// Kept per student in this browser. It never changes the plan or proves a skill: only test results do that.
// Any element made with doneBtn() works on every screen; app.js handles the clicks in one place.
let DONE_SID = null;
export const setDoneStudent = (sid) => { DONE_SID = sid || null; };
const doneStoreKey = () => `ebuddy_done_${DONE_SID || 'guest'}`;
export function doneSet() {
  try { return new Set(JSON.parse(localStorage.getItem(doneStoreKey()) || '[]')); } catch (e) { return new Set(); }
}
export function setDone(key, on) {
  const s = doneSet(); if (on) s.add(key); else s.delete(key);
  try { localStorage.setItem(doneStoreKey(), JSON.stringify([...s])); } catch (e) { /* storage blocked */ }
  return s.size;
}
export const isDone = (key) => doneSet().has(key);

// One item can have a tick in several places: a course in My plan (plan:ITEM…) and in Learn (course:EE3L004), a goal
// resource in My plan and in Learn (res:<url>), a track step in its table (track:<phase>). Those keys are "twins":
// ticking one ticks them all, so every screen, the weekly list and every progress tracker agree.
const twinStoreKey = () => `ebuddy_twins_${DONE_SID || 'guest'}`;
let twinCache = null; let twinFor;
function twinMap() {
  if (!twinCache || twinFor !== DONE_SID) {
    twinFor = DONE_SID;
    try { twinCache = JSON.parse(localStorage.getItem(twinStoreKey()) || '{}') || {}; } catch (e) { twinCache = {}; }
  }
  return twinCache;
}
export function registerTwins(groups) {
  const m = twinMap(); let changed = false;
  groups.forEach((g) => {
    const keys = [...new Set((g || []).filter(Boolean))];
    if (keys.length < 2) return;
    const all = new Set(keys); keys.forEach((k) => (m[k] || []).forEach((x) => all.add(x)));
    const arr = [...all].sort(); const sig = arr.join('');
    arr.forEach((k) => { if ((m[k] || []).join('') !== sig) { m[k] = arr; changed = true; } });
  });
  if (changed) { try { localStorage.setItem(twinStoreKey(), JSON.stringify(m)); } catch (e) { /* storage blocked */ } }
}
export const twinsOf = (key) => twinMap()[key] || [key];
export const isDoneAny = (key) => { const s = doneSet(); return twinsOf(key).some((k) => s.has(k)); };
/** Things marked done, counting an item ticked in two places once. */
export function doneCount() { const seen = new Set(); doneSet().forEach((k) => seen.add(twinsOf(k)[0])); return seen.size; }
export function paintDone(x, on) {
  x.classList.toggle('on', on); x.setAttribute('aria-pressed', String(on));
  x.title = on ? 'Done. Tap to undo' : 'Mark as done';
  const t = x.querySelector('.done-txt'); if (t) t.textContent = on ? 'Done' : 'Mark as done';
  const scope = x.closest('.done-scope'); if (scope) scope.classList.toggle('is-done', on);
}
/** Redraws every tick on screen from what is saved (e.g. after new twins are learnt). */
export function syncDoneButtons(root = document) { root.querySelectorAll('[data-done]').forEach((x) => paintDone(x, isDoneAny(x.dataset.done))); }
// class for the element that holds the button, so the whole card or row can look finished
export const doneScope = (key) => ` done-scope${isDoneAny(key) ? ' is-done' : ''}`;
export const doneBtn = (key, label = '') => {
  const on = isDoneAny(key);
  return `<button type="button" class="done-btn${on ? ' on' : ''}" data-done="${esc(key)}" data-done-label="${esc(label)}" aria-pressed="${on}"
    title="${on ? 'Done. Tap to undo' : 'Mark as done'}"><span class="done-tick" aria-hidden="true">✓</span><span class="done-txt">${on ? 'Done' : 'Mark as done'}</span></button>`;
};
// a short "Why?" / "More" dropdown for long text, so screens show the headline and keep detail one tap away
export const more = (text, label = 'More') => (text ? `<details class="more-dd"><summary>${esc(label)}</summary><div class="more-body">${text}</div></details>` : '');


// ------------------------------------------------------------------ readable names for plan items
// Some stored items (extra practice approved under an older version) have no title, only an internal id such as
// ITEM_REM_acd2ce. Name them from what they are for: the skill they target, or the course they revise.
export function itemTitle(it) {
  if (!it) return '';
  if (it.title) return plainText(it.title);
  const skills = ((it.reason || {}).target_skills || []).filter((x) => x && x !== 'REMEDIATION');
  const what = skills.map(skillName).join(', ');
  switch (it.item_type) {
    case 'remediation': return what ? `Extra practice: ${what}` : (it.course_id ? `Catch-up: revise ${it.course_id}` : 'Catch-up practice');
    case 'exercise': return what ? `Practice: ${what}` : 'Practice set';
    case 'resource': return what ? `Study material: ${what}` : 'Study material';
    case 'milestone': return what ? `Milestone: ${what}` : 'Milestone';
    case 'track_phase': return what ? `Career-track step: ${what}` : 'Career-track step';
    default: return it.course_id || what || 'Plan step';
  }
}
// "(set 2 of 4)" for items that would otherwise show the same name, keyed by item_id
export function repeatLabels(items) {
  const groups = {};
  (items || []).forEach((it) => { const t = itemTitle(it); (groups[t] = groups[t] || []).push(it.item_id); });
  const out = {};
  Object.values(groups).forEach((ids) => { if (ids.length > 1) ids.forEach((id, i) => { out[id] = ` (set ${i + 1} of ${ids.length})`; }); });
  return out;
}

// ------------------------------------------------------------------ CSV export (no library)
// columns = [{ label, get(row) }]. Cells that start like a spreadsheet formula are prefixed with ' so they open as text.
export function toCsv(columns, rows) {
  const cell = (v) => {
    let s = v == null ? '' : (Array.isArray(v) ? v.join('; ') : String(v));
    if (typeof v !== 'number' && /^[=+\-@\t\r]/.test(s)) s = `'${s}`;
    return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return [columns.map((c) => cell(c.label)).join(','), ...rows.map((r) => columns.map((c) => cell(c.get(r))).join(','))].join('\r\n');
}
export function downloadCsv(filename, text) {
  const url = URL.createObjectURL(new Blob(['\ufeff', text], { type: 'text/csv;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// ------------------------------------------------------------------ SDE adaptive routing UI helpers
export function renderAdaptiveTierBadge(adaptiveState) {
  if (!adaptiveState || adaptiveState.is_tiered === false || !adaptiveState.tier) return '';
  const tier = adaptiveState.tier;
  const kind = tier === 'A' ? 'info' : (tier === 'B' ? 'warning' : 'success');
  return badge(adaptiveState.tier_label || `Tier ${tier}`, kind);
}

export function renderAdaptiveOfferCard(offer) {
  if (!offer || offer.status !== 'pending') return '';
  const p = offer.payload || {};
  let title = 'Recommended adjustment';
  let acceptLabel = 'Accept recommendation';
  let declineLabel = 'Not now, keep my plan';
  let alertCls = 'alert-info';
  let whyLine = p.reason || '';

  if (offer.kind === 'switch') {
    const t = p.target_tier || 'B';
    title = `Switch to ${p.target_tier_label || `Tier ${t}`}`;
    acceptLabel = `Switch to Tier ${t}`;
    if (!whyLine) {
      const side = t === 'B' ? 'conceptual' : 'applied';
      const desc = t === 'B' ? 'concept-focused videos' : 'practice-focused videos';
      whyLine = `Your recent tests were below 50%, mostly in ${side} questions. Tier ${t} has ${desc}.`;
    }
  } else if (offer.kind === 'return') {
    title = 'Go back to Tier A';
    acceptLabel = 'Go back to Tier A';
    alertCls = 'alert-success';
    if (!whyLine) {
      const retMark = Math.round(Number(p.return_at_or_above || 60));
      whyLine = p.streak_count
        ? `Your last ${p.streak_count} tests scored ${retMark}%+ on Tier ${p.from_tier || 'B'}. Tier A resumes the standard intro track.`
        : `Your recent tests scored ${retMark}%+ on Tier ${p.from_tier || 'B'}. Tier A resumes the standard intro track.`;
    }
  } else if (offer.kind === 'relearn') {
    title = `Relearn weak topics${offer.step_number ? ` · Step ${offer.step_number}` : ''}`;
    acceptLabel = 'Relearn weak topics';
    declineLabel = 'Move ahead';
    if (!whyLine) {
      whyLine = `You scored ${Math.round(Number(p.score_percentage || 0))}% on Step ${offer.step_number || p.step_number || ''}. Revise these topics before moving ahead.`;
    }
  }

  const weak = Array.isArray(p.weak_subtopics) ? p.weak_subtopics : [];
  return `<div class="alert ${alertCls} adaptive-offer-card" data-offer-box="${esc(offer.offer_id)}" style="margin-top:12px;">
    <div class="pill-row" style="margin-bottom:4px;">${badge('Recommended for you', offer.kind === 'return' ? 'success' : 'info')}<strong>${esc(title)}</strong></div>
    ${whyLine ? `<p class="small" style="margin:4px 0;">${esc(whyLine)}</p>` : ''}
    ${weak.length ? `<div class="pill-row small" style="margin:6px 0;"><span class="muted">Focus topics:</span>${weak.map((w) => `<span class="chip">${esc(w)}</span>`).join('')}</div>` : ''}
    <div class="filters" style="margin-top:8px;">
      <button type="button" class="btn btn-primary btn-sm" data-offer-accept="${esc(offer.offer_id)}">${esc(acceptLabel)}</button>
      <button type="button" class="btn btn-outline btn-sm" data-offer-decline="${esc(offer.offer_id)}">${esc(declineLabel)}</button>
    </div>
    <div class="small" data-offer-msg="${esc(offer.offer_id)}" style="margin-top:6px;"></div>
  </div>`;
}

export function renderActiveRevisionBanner(rev) {
  if (!rev || rev.status !== 'active') return '';
  const weak = Array.isArray(rev.weak_subtopics) ? rev.weak_subtopics : [];
  const revTrack = rev.track_id || '';
  return `<div class="alert alert-warning adaptive-revision-banner" data-revision-box="${esc(rev.step_number)}" style="margin-top:10px;">
    <div class="pill-row">${badge('Revision', 'warning')}<strong>Step ${esc(rev.step_number)} is under revision — later steps are On hold</strong></div>
    ${weak.length ? `<div class="pill-row small" style="margin-top:6px;"><span class="muted">Focus on:</span>${weak.map((w) => `<span class="chip">${esc(w)}</span>`).join('')}</div>` : ''}
    <div class="filters" style="margin-top:8px;">
      <button type="button" class="btn btn-primary btn-sm" data-rev-complete="done_revising" data-rev-step="${esc(rev.step_number)}" data-rev-track="${esc(revTrack)}">Done revising, continue</button>
      <button type="button" class="btn btn-outline btn-sm" data-rev-complete="move_ahead" data-rev-step="${esc(rev.step_number)}" data-rev-track="${esc(revTrack)}">Move ahead</button>
    </div>
  </div>`;
}

export function wireAdaptiveActions(rootEl, api, studentId, onUpdated) {
  if (!rootEl) return;
  rootEl.querySelectorAll('[data-offer-accept], [data-offer-decline]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const isAccept = btn.hasAttribute('data-offer-accept');
      const offerId = isAccept ? btn.dataset.offerAccept : btn.dataset.offerDecline;
      const box = rootEl.querySelector(`[data-offer-box="${CSS.escape(offerId)}"]`);
      const msgEl = rootEl.querySelector(`[data-offer-msg="${CSS.escape(offerId)}"]`);
      if (box) box.querySelectorAll('button').forEach((b) => { b.disabled = true; });
      try {
        const res = isAccept
          ? await api.acceptOffer(studentId, offerId)
          : await api.declineOffer(studentId, offerId);
        if (msgEl) msgEl.textContent = res.message || (isAccept ? 'Applied.' : 'Declined.');
        if (typeof onUpdated === 'function') onUpdated(res);
      } catch (err) {
        if (msgEl) msgEl.innerHTML = `<span class="text-error">${esc(err.message || err)}</span>`;
        if (box) box.querySelectorAll('button').forEach((b) => { b.disabled = false; });
      }
    });
  });
  rootEl.querySelectorAll('[data-rev-complete]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const action = btn.dataset.revComplete;
      const stepNum = btn.dataset.revStep ? Number(btn.dataset.revStep) : null;
      const trackId = btn.dataset.revTrack || null;
      const box = btn.closest('.adaptive-revision-banner');
      if (box) box.querySelectorAll('button').forEach((b) => { b.disabled = true; });
      try {
        const res = await api.completeRevision(studentId, stepNum, action, trackId);
        if (typeof onUpdated === 'function') onUpdated(res);
      } catch (err) {
        if (box) {
          box.querySelectorAll('button').forEach((b) => { b.disabled = false; });
          box.insertAdjacentHTML('beforeend', `<div class="small text-error" style="margin-top:6px;">${esc(err.message || err)}</div>`);
        }
      }
    });
  });
}
