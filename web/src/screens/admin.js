import { api, adminToken } from '../api/client.js';
import { esc, badge, errorBox, md, tagBadges, TAG_LABELS, SOURCE_WORDS, codeLabel, plainText, skillName, setSkillNames, pageHeader, stat, empty, toCsv, downloadCsv } from '../ui.js';

// Admin console: one tab loads only when first opened, and each tab owns its loading, empty and error state.
// Token handling stays in api/client.js; this screen only supplies the in-page dialog that client.js asks through.

const TAB_KEY = 'ebuddy.adminTab';
const loading = (text) => `<div class="loading-state">${esc(text)}</div>`;
const result = (r) => `<div class="alert alert-success"><strong>Re-processed immediately:</strong> plan version ${esc(r.old_version)} → ${esc(r.new_version)} ${r.validation_passed === false ? badge('checks failed', 'error') : badge('checks passed', 'success')}<br/>${md(r.what_changed_and_why || r.summary || '')}</div>`;
const affectedList = (list) => (list || []).length
  ? `<ul class="small admin-affected">${list.map((a) => `<li>${esc(a.student_id)}: plan version ${esc(a.old_version)} → ${esc(a.new_version)}${a.validation_passed === false ? ` ${badge('checks failed', 'error')}` : ''}${a.summary ? `. ${esc(plainText(a.summary))}` : ''}</li>`).join('')}</ul>`
  : '<div class="small muted">No loaded student plan uses it, so no plan changed.</div>';
const SOURCE = { INST_EE_CURRICULUM_2016_17: 'EE curriculum 2016-17', INST_MME_CURRICULUM_2016_17: 'MME curriculum 2016-17', UNSOURCED_BASELINE: 'no source yet' };
const sourceLabel = (id) => (id ? (SOURCE[id] || codeLabel(id)) : 'added here');
const statusBadge = (st) => (st === 'verified' ? badge('verified', 'success') : st === 'unsourced_baseline' ? badge('not yet confirmed by the Institute', 'warning') : badge(codeLabel(st || 'unknown'), 'warning'));
const PROGRAMME = { BTECH_EE: 'B.Tech EE', BTECH_MM: 'B.Tech MME' };
const programme = (p) => PROGRAMME[p] || p || '-';
const TRACK = { sde: 'Software engineering', da: 'Data analyst', aiml: 'AI / ML' };
const num = (v) => (v == null || v === '' ? '-' : esc(v));
const readTab = () => { try { return localStorage.getItem(TAB_KEY); } catch (e) { return null; } };
const saveTab = (id) => { try { localStorage.setItem(TAB_KEY, id); } catch (e) { /* storage unavailable */ } };

export function renderAdmin(container, state) {
  const TABS = [
    { id: 'overview', label: 'Overview', load: loadOverview },
    { id: 'students', label: 'Students', load: loadStudents },
    { id: 'reviews', label: 'Core reviews', load: loadReviews },
    { id: 'courses', label: 'Courses', load: loadCourses },
    { id: 'rules', label: 'Rules', load: loadRules },
    { id: 'faculty', label: 'Faculty & papers', load: loadFaculty },
    { id: 'career', label: 'Career data', load: loadCareer },
    { id: 'system', label: 'System', load: loadSystem },
  ];
  container.innerHTML = `
    <div class="screen-card admin">
      ${pageHeader({ eyebrow: 'Staff', title: 'Admin', subtitle: 'Look after student profiles and the data behind every plan. Edits re-run the planner at once and store a new plan version with the reason.' })}
      <div id="ad-auth"></div>
      <div class="tabs">
        <div class="tab-list" role="tablist">${TABS.map((t) => `<button role="tab" class="tab" id="ad-tab-${t.id}" data-tab="${t.id}" aria-controls="ad-panel-${t.id}" aria-selected="false">${esc(t.label)}</button>`).join('')}</div>
        ${TABS.map((t) => `<div class="tab-panel" role="tabpanel" id="ad-panel-${t.id}" aria-labelledby="ad-tab-${t.id}" hidden></div>`).join('')}
      </div>
      <dialog id="ad-reviewer-dlg" class="admin-dialog" aria-labelledby="ad-reviewer-title">
        <form method="dialog">
          <h3 id="ad-reviewer-title">Mark as verified</h3>
          <p class="small muted" id="ad-reviewer-what"></p>
          <div class="form-group"><label for="ad-reviewer-input">Reviewer name (who checked it against the official source)</label><input id="ad-reviewer-input" autocomplete="name" minlength="2" maxlength="120" required /></div>
          <div class="filters"><button class="btn btn-outline" value="cancel" formnovalidate>Cancel</button><button class="btn btn-primary" value="ok">Mark verified</button></div>
        </form>
      </dialog>
      <dialog id="ad-token-dlg" class="admin-dialog" aria-labelledby="ad-token-title">
        <form method="dialog">
          <h3 id="ad-token-title">Admin token</h3>
          <p class="small muted">This server asks for its admin token (the ADMIN_TOKEN value) before it shows or changes admin data. It is kept in this browser only.</p>
          <div class="form-group"><label for="ad-token-input">Token</label><input id="ad-token-input" type="password" autocomplete="off" required /></div>
          <div class="filters"><button class="btn btn-outline" value="cancel" formnovalidate>Cancel</button><button class="btn btn-primary" value="ok">Save token</button></div>
        </form>
      </dialog>
    </div>`;

  const $ = (id) => document.getElementById(id);
  const loaded = new Set();
  let active = null;

  // ------------------------------------------------------------------ token dialog and status
  const dlg = $('ad-token-dlg');
  function openTokenDialog() {
    if (!dlg.isConnected) return Promise.resolve(undefined); // screen left: client.js falls back to the browser prompt
    $('ad-token-input').value = '';
    return new Promise((resolve) => {
      dlg.addEventListener('close', () => resolve(dlg.returnValue === 'ok' ? $('ad-token-input').value.trim() || null : null), { once: true });
      dlg.returnValue = '';
      dlg.showModal();
      $('ad-token-input').focus();
    });
  }
  adminToken.setHandler(openTokenDialog);

  async function renderAuth() {
    const box = $('ad-auth');
    try {
      const s = await api.adminAuthStatus();
      if (!s.token_required) {
        box.innerHTML = '<div class="alert alert-warning"><strong>Admin is open to anyone who can reach this server.</strong> Set ADMIN_TOKEN in the server environment to require a token.</div>';
        return;
      }
      box.innerHTML = `<div class="alert alert-info admin-auth"><span><strong>Admin token required.</strong> ${adminToken.has() ? 'A token is saved in this browser.' : 'No token saved in this browser yet.'}</span>
        <span class="admin-auth-actions"><button class="btn btn-outline btn-sm" data-act="enter">${adminToken.has() ? 'Change token' : 'Enter token'}</button>${adminToken.has() ? '<button class="btn btn-outline btn-sm" data-act="forget">Forget token</button>' : ''}</span></div>`;
      box.querySelector('[data-act="enter"]').addEventListener('click', enterToken);
      const f = box.querySelector('[data-act="forget"]');
      if (f) f.addEventListener('click', () => { adminToken.clear(); renderAuth(); });
    } catch (err) {
      box.innerHTML = `<div class="alert alert-warning small">Could not check whether this server needs an admin token: ${esc(err.message)}</div>`;
    }
  }
  async function enterToken() {
    const t = await openTokenDialog();
    if (!t) return;
    adminToken.save(t);
    renderAuth();
    loaded.clear();
    if (active) activate(active);
  }

  // Error state for a tab: the server's words, plus the way out (token or retry).
  function tabError(panel, err, retry) {
    panel.innerHTML = `${errorBox(err)}<div class="filters">${err.status === 401 ? '<button class="btn btn-primary btn-sm" data-act="token">Enter admin token</button>' : ''}<button class="btn btn-outline btn-sm" data-act="retry">Try again</button></div>`;
    const t = panel.querySelector('[data-act="token"]');
    if (t) t.addEventListener('click', enterToken);
    panel.querySelector('[data-act="retry"]').addEventListener('click', retry);
  }

  // ------------------------------------------------------------------ tabs (lazy)
  function activate(id) {
    const tab = TABS.find((t) => t.id === id) || TABS[0];
    active = tab.id; saveTab(tab.id);
    TABS.forEach((t) => {
      const on = t.id === tab.id;
      $(`ad-tab-${t.id}`).classList.toggle('active', on);
      $(`ad-tab-${t.id}`).setAttribute('aria-selected', String(on));
      $(`ad-panel-${t.id}`).hidden = !on;
    });
    if (!loaded.has(tab.id)) {
      loaded.add(tab.id);
      const panel = $(`ad-panel-${tab.id}`);
      Promise.resolve().then(() => tab.load(panel)).catch((err) => tabError(panel, err, () => { loaded.delete(tab.id); activate(tab.id); }));
    }
  }
  container.querySelectorAll('.tab-list .tab').forEach((b) => b.addEventListener('click', () => activate(b.dataset.tab)));

  // ------------------------------------------------------------------ Overview (only fields /overview and /stats return)
  async function loadOverview(panel) {
    panel.innerHTML = loading('Loading the system overview...');
    const [ov, st, lg, ad] = await Promise.allSettled([api.adminOverview(), api.adminStats(), api.adminReprocessLog(5), api.adminAddedCourses()]);
    if (ov.status === 'rejected' && st.status === 'rejected') throw ov.reason;
    const o = ov.status === 'fulfilled' ? ov.value : null;
    const s = st.status === 'fulfilled' ? st.value : null;
    const lgv = lg.status === 'fulfilled' ? lg.value : null;
    const adv = ad.status === 'fulfilled' ? ad.value : null;
    const refresh = `<div class="filters"><button class="btn btn-outline btn-sm" data-act="refresh">Refresh</button><a class="btn btn-outline btn-sm" href="/adminer" target="_blank" rel="noopener">Open Adminer (database) ↗</a><a class="btn btn-outline btn-sm" href="/docs" target="_blank" rel="noopener">API docs ↗</a>
      <span class="small muted">Updated ${esc(new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }))}</span></div>`;
    // Needs attention: built only from fields the endpoints return
    const notes = [];
    if (o && !(o.database || {}).available) notes.push(['warning', 'The database is not reachable: the app runs from the seed files and edits are not stored.']);
    if (o && (o.llm || {}).circuit_breaker_open) notes.push(['warning', 'Language model calls are paused after repeated failures.']);
    if (o && (o.embeddings || {}).stale) notes.push(['info', `${o.embeddings.stale} search item(s) are out of date: run scripts/build_embeddings.py.`]);
    if (adv && (adv.unmapped || []).length) notes.push(['warning', `${adv.unmapped.length} added course(s) fit no skill and are never recommended. See Courses.`]);
    if (lgv && lgv.recent.some((e) => e.validation_passed === false)) notes.push(['warning', 'A recent re-process produced a plan that failed its checks. See System.']);
    let html = refresh + (notes.length ? `<h3>Needs attention</h3>${notes.map(([k, t]) => `<div class="alert alert-${k} small">${esc(t)}</div>`).join('')}` : '');
    if (o) {
      const db = o.database || {}; const llm = o.llm || {}; const emb = o.embeddings || {};
      const prof = o.profiles || {}; const mem = o.memory || {}; const kb = o.kb || {};
      html += `<h3>System</h3><div class="grid-3">
        <div class="card"><div class="muted small">Database</div><div>${db.available ? badge('connected', 'success') : badge('not reachable: running from seed files', 'warning')}</div>
          <div class="small muted">Edits ${db.sync_enabled ? 'are written to the database' : 'stay in memory only'} · Adminer on port ${num(db.adminer_port)} (this machine only)</div></div>
        <div class="card"><div class="muted small">Language model</div><div>${llm.mode === 'live' ? badge(`live: ${llm.model}`, 'success') : badge('offline mode (no model calls)', 'warning')}</div>
          <div class="small muted">Key ${llm.api_key_set ? 'set' : 'not set'} · timeout ${num(llm.timeout_seconds)} s · ${num(llm.max_retries)} retries · ${llm.circuit_breaker_open ? 'paused after repeated failures' : 'no recent failures'}</div></div>
        <div class="card"><div class="muted small">Search and course tagging</div><div>${emb.in_use ? badge(`meaning search: ${emb.model}`, 'success') : badge('keyword search', 'warning')}</div>
          <div class="small muted">${num(emb.vectors)} of ${num(emb.items)} items embedded${emb.stale ? ` · ${esc(emb.stale)} out of date` : ''}${emb.built_at ? ` · built ${esc(String(emb.built_at).slice(0, 10))}` : ''}${emb.reason ? ` · ${esc(emb.reason)}` : ''}</div></div>
      </div>
      <h3>Students and plans</h3><div class="stat-row">
        ${stat('Sample profiles', num(prof.total_profiles), prof.by_programme ? Object.entries(prof.by_programme).map(([k, v]) => `${esc(programme(k))} ${esc(v)}`).join(' · ') : '')}
        ${stat('Loaded now', num(mem.students_loaded), 'profiles in memory')}
        ${stat('Plans built', num(mem.plans), 'since the last start or reset')}
      </div>
      ${prof.edge_case_counts ? `<p class="small muted">Edge cases in the sample: ${Object.entries(prof.edge_case_counts).map(([k, v]) => `${esc(TAG_LABELS[k] || k)} ${esc(v)}`).join(' · ')}</p>` : ''}`;
    }
    html += '<h3>Knowledge base</h3><div class="stat-row">';
    if (o) html += `${stat('Courses', num(o.kb.courses))}${stat('Skills', num(o.kb.skills))}${stat('Goals', num(o.kb.goals))}${stat('Personas', num(o.kb.personas))}`;
    if (s) html += `${stat('Faculty', num(s.total_faculty))}${stat('Papers', num(s.total_papers))}${stat('Research areas', num(s.total_research_areas))}${stat('Industry milestones', num(s.total_industry_milestones))}`;
    html += '</div>';
    if (!o) html += `<div class="alert alert-warning small">System details could not be loaded: ${esc(ov.reason.message)}</div>`;
    if (!s) html += `<div class="alert alert-warning small">Faculty and paper counts could not be loaded: ${esc(st.reason.message)}</div>`;
    if (o) {
      const tracks = Object.entries(o.tracks || {});
      if (tracks.length) {
        html += `<h3>Career tracks</h3><div class="table-wrap"><table class="table"><tr><th>Track</th><th>Phases</th><th>Resources</th><th>Checkpoints</th><th>Projects</th><th>Events</th><th>Questions</th><th>Hours</th></tr>
          ${tracks.map(([k, v]) => `<tr><td>${esc(TRACK[k] || k)}</td><td>${num(v.phases)}</td><td>${num(v.resources)}</td><td>${num(v.checkpoints)}</td><td>${num(v.projects)}</td><td>${num(v.events)}</td><td>${num(v.questions)}</td><td>${num(v.total_est_hours)}</td></tr>`).join('')}</table></div>`;
      }
      const rc = Object.entries((o.database || {}).row_counts || {});
      html += `<details class="more-dd"><summary>Database row counts</summary><div class="more-body">${rc.length
        ? `<div class="table-wrap"><table class="table"><tr><th>Table</th><th>Rows</th></tr>${rc.map(([k, v]) => `<tr><td><code>${esc(k)}</code></td><td>${num(v)}</td></tr>`).join('')}</table></div>`
        : '<span class="small muted">No counts: the database is not reachable.</span>'}</div></details>`;
    }
    html += `<h3>Recent activity</h3>${lgv ? (lgv.recent.length ? logTable(lgv.recent) : empty('No edits since the last start or reset.')) : `<div class="alert alert-warning small">The activity log could not be loaded: ${esc(lg.reason.message)}</div>`}
      <div class="filters"><button class="btn btn-outline btn-sm" data-goto="system">Full log and reset</button></div>`;
    panel.innerHTML = html;
    panel.querySelectorAll('[data-goto]').forEach((b) => b.addEventListener('click', () => activate(b.dataset.goto)));
    panel.querySelector('[data-act="refresh"]').addEventListener('click', () => loadOverview(panel).catch((err) => tabError(panel, err, () => loadOverview(panel))));
  }

  // ------------------------------------------------------------------ Students
  let roster = [];
  let goalNames = {};
  let allSkills = {};
  const CSV_COLUMNS = [
    { label: 'Student ID', get: (r) => r.student_id }, { label: 'Name', get: (r) => r.name },
    { label: 'Programme', get: (r) => programme(r.programme_id) }, { label: 'Year', get: (r) => r.year },
    { label: 'Semester', get: (r) => r.current_semester }, { label: 'CGPA', get: (r) => r.cgpa },
    { label: 'Active backlogs', get: (r) => r.backlogs }, { label: 'Goal', get: (r) => goalNames[r.goal_id] || r.goal_id },
    { label: 'Weekly hours cap', get: (r) => r.weekly_hours_cap }, { label: 'Credit cap', get: (r) => r.credit_cap },
    { label: 'Plan version', get: (r) => r.plan_version }, { label: 'Loaded', get: (r) => (r.loaded ? 'yes' : 'no') },
    { label: 'Edge cases', get: (r) => (r.edge_case_tags || []).map((t) => TAG_LABELS[t] || t) },
  ];

  async function loadStudents(panel) {
    panel.innerHTML = loading('Loading students...');
    const [d, g, sk] = await Promise.all([api.adminStudents(), api.listGoals().catch(() => ({ goals: [] })), api.skillNames().catch(() => null)]);
    if (sk) { setSkillNames(sk.skills); allSkills = sk.skills || {}; }
    roster = d.students || [];
    goalNames = Object.fromEntries((g.goals || []).map((x) => [x.goal_id, x.name]));
    if (!roster.length) { panel.innerHTML = empty('No student profiles yet.'); return; }
    panel.innerHTML = `
      <div class="filters">
        <input id="st-q" class="inline-input" type="search" placeholder="Search name or ID" aria-label="Search students" />
        <select id="st-prog" aria-label="Programme"><option value="">All programmes</option>${[...new Set(roster.map((r) => r.programme_id).filter(Boolean))].map((p) => `<option value="${esc(p)}">${esc(programme(p))}</option>`).join('')}</select>
        <button class="btn btn-outline btn-sm" id="st-csv">Export CSV</button>
        <button class="btn btn-outline btn-sm" id="st-refresh">Refresh</button>
      </div>
      <div id="st-list"></div>
      <div id="st-detail"></div>`;
    const filtered = () => {
      const q = $('st-q').value.trim().toLowerCase(); const p = $('st-prog').value;
      return roster.filter((r) => (!p || r.programme_id === p) && (!q || `${r.name} ${r.student_id}`.toLowerCase().includes(q)));
    };
    const draw = () => {
      const rows = filtered();
      $('st-csv').textContent = `Export CSV (${rows.length})`;
      $('st-list').innerHTML = rows.length ? `<div class="table-wrap admin-list"><table class="table"><tr><th>Name</th><th>Programme</th><th>Sem</th><th>CGPA</th><th>Backlogs</th><th>Goal</th><th>Plan</th><th></th></tr>
        ${rows.map((r) => `<tr${r.student_id === openId ? ' class="is-selected"' : ''}><td><strong>${esc(r.name)}</strong><br/><span class="small muted">${esc(r.student_id)}</span></td><td>${esc(programme(r.programme_id))}</td><td>${num(r.current_semester)}</td><td>${num(r.cgpa)}</td>
          <td>${r.backlogs ? badge(r.backlogs, 'error') : '0'}</td><td class="small">${esc(goalNames[r.goal_id] || r.goal_id || '-')}</td><td>${r.plan_version ? `v${esc(r.plan_version)}` : '<span class="muted small">not built</span>'}</td>
          <td><button class="btn btn-outline btn-sm" data-open="${esc(r.student_id)}">Open</button></td></tr>`).join('')}</table></div>
        <p class="small muted">${rows.length} of ${roster.length} students.</p>` : empty('No student matches this search.');
      $('st-list').querySelectorAll('[data-open]').forEach((b) => b.addEventListener('click', () => openStudent(b.dataset.open)));
    };
    $('st-q').addEventListener('input', draw);
    $('st-prog').addEventListener('change', draw);
    $('st-csv').addEventListener('click', () => {
      const rows = filtered();
      downloadCsv(`students-${new Date().toISOString().slice(0, 10)}.csv`, toCsv(CSV_COLUMNS, rows));
    });
    $('st-refresh').addEventListener('click', () => refreshRoster().then(draw).catch((err) => { $('st-list').innerHTML = errorBox(err); }));
    redrawList = draw;
    draw();
    const start = openId || (roster.some((r) => r.student_id === state.studentId) ? state.studentId : null);
    if (start) openStudent(start);
  }
  let openId = null;
  let redrawList = () => {};
  async function refreshRoster() { roster = (await api.adminStudents()).students || []; }

  async function openStudent(id, msg = '') {
    openId = id; redrawList();
    const box = $('st-detail');
    box.innerHTML = loading('Loading the student...');
    let d; let goals;
    try { [d, goals] = await Promise.all([api.adminStudent(id), api.listGoals()]); }
    catch (err) { box.innerHTML = errorBox(err); return; }
    const s = d.student;
    const versions = (d.versions || []).slice().reverse();
    box.innerHTML = `${msg}<div class="card admin-detail">
      <div class="pill-row"><strong>${esc(s.name)}</strong> <span class="small muted">${esc(s.student_id)}</span> ${badge(programme(s.programme_id))} ${d.plan_version ? badge(`plan version ${d.plan_version}`) : ''} ${tagBadges(s.edge_case_tags)}</div>
      <div class="form-grid" style="margin-top:10px;">
        <div class="form-group"><label for="e-name">Name</label><input id="e-name" value="${esc(s.name || '')}" /></div>
        <div class="form-group"><label for="e-cgpa">CGPA</label><input id="e-cgpa" type="number" step="0.01" min="0" max="10" value="${s.cgpa ?? ''}" /></div>
        <div class="form-group"><label for="e-back">Active backlogs</label><input id="e-back" type="number" min="0" max="10" value="${s.backlogs ?? 0}" /></div>
        <div class="form-group"><label for="e-sem">Current semester</label><input id="e-sem" type="number" min="1" max="8" value="${s.current_semester ?? ''}" /></div>
        <div class="form-group"><label for="e-hours">Weekly hours cap</label><input id="e-hours" type="number" min="1" max="60" value="${d.weekly_hours_cap ?? ''}" /></div>
        <div class="form-group"><label for="e-cap">Credit cap (blank = none)</label><input id="e-cap" type="number" min="8" max="32" value="${d.credit_cap ?? ''}" /></div>
        <div class="form-group"><label for="e-goal">Goal</label><select id="e-goal">${(goals.goals || []).filter((g) => !g.legacy || g.goal_id === d.goal_id).map((g) => `<option value="${esc(g.goal_id)}" ${g.goal_id === d.goal_id ? 'selected' : ''}>${esc(g.family)} - ${esc(g.name)}</option>`).join('')}</select></div>
        <div class="form-group"><label for="e-aims">Aims &amp; aspirations</label><input id="e-aims" value="${esc(d.aims || s.aims || '')}" /></div>
        <div class="form-group"><label for="e-interests">Interests (comma-separated)</label><input id="e-interests" value="${esc((d.interests || []).map((i) => i.topic).join(', '))}" placeholder="e.g. VLSI, Power Electronics" /></div>
      </div>
      <div class="filters"><button class="btn btn-primary" id="e-save">Save and re-process</button></div>
    </div>
    <details class="more-dd" open><summary>Scores (${d.evidence.length})</summary><div class="more-body">${d.evidence.length
      ? `<div class="table-wrap" style="max-height:340px;overflow-y:auto;"><table class="table"><tr><th>Skill</th><th>Source</th><th>Reliability</th><th>Score</th><th></th></tr>
        ${d.evidence.map((e) => `<tr><td>${esc(e.skill_name)}${e.notes ? `<br/><span class="small muted">${esc(e.notes)}</span>` : ''}</td><td>${esc(SOURCE_WORDS[e.source_type] || e.source_type)}</td><td>${badge(e.reliability_tier, e.reliability_tier === 'strong' ? 'success' : 'warning')}</td>
          <td><input type="number" min="0" max="100" step="0.1" value="${esc(e.score)}" class="inline-input" style="width:84px;" aria-label="Score for ${esc(e.skill_name)}" data-ev="${esc(e.evidence_id)}" /></td><td><button class="btn btn-outline btn-sm" data-save-ev="${esc(e.evidence_id)}">Save</button></td></tr>`).join('')}</table></div>`
      : empty('No scores yet for this student.')}
      <div class="filters" style="margin-top:10px;">
        <select id="add-ev-skill" aria-label="Skill">${Object.entries(allSkills).sort((a, b) => a[1].localeCompare(b[1])).map(([sid, sname]) => `<option value="${esc(sid)}">${esc(sname)} (${esc(sid)})</option>`).join('')}</select>
        <select id="add-ev-src" aria-label="Source">${['diagnostic', 'timed_quiz', 'quiz', 'project_rubric', 'mock_interview', 'course_grade', 'exercise', 'self_declaration'].map((t) => `<option value="${t}">${esc(SOURCE_WORDS[t] || codeLabel(t))}</option>`).join('')}</select>
        <input id="add-ev-score" type="number" min="0" max="100" step="0.1" value="75" class="inline-input" style="width:84px;" aria-label="New score" />
        <button class="btn btn-outline btn-sm" id="add-ev-btn">Add score</button>
      </div></div></details>
    <details class="more-dd"><summary>Transcript (${d.transcript.length})</summary><div class="more-body small">
      <div id="tr-rows">${d.transcript.length
        ? `<div class="table-wrap" style="max-height:240px;overflow-y:auto;"><table class="table"><tr><th>Course</th><th>Grade</th><th>Sem</th><th>Backlog</th><th></th></tr>
          ${d.transcript.map((t, idx) => `<tr><td>${esc(t.course_id)}</td><td>${esc(t.grade)}</td><td>${esc(t.semester)}</td><td>${t.is_backlog ? badge('backlog', 'error') : 'no'}</td><td><button class="btn btn-outline btn-sm" data-rm-tr="${idx}">Remove</button></td></tr>`).join('')}</table></div>`
        : 'No transcript rows (new or first-semester student).'}</div>
      <div class="filters" style="margin-top:8px;">
        <input id="tr-cid" class="inline-input" placeholder="Course code (e.g. EE2L001)" style="width:150px;" />
        <input id="tr-grade" class="inline-input" placeholder="Grade" value="A" style="width:72px;" />
        <input id="tr-sem" type="number" min="1" max="8" value="${Math.max(1, (s.current_semester || 2) - 1)}" class="inline-input" style="width:72px;" />
        <label class="small"><input id="tr-back" type="checkbox" /> Backlog</label>
        <button class="btn btn-outline btn-sm" id="tr-add">Add &amp; re-process</button>
      </div></div></details>
    <details class="more-dd" id="e-sim"><summary>Try a quiz result (preview)</summary><div class="more-body">
      <p class="small muted">Shows this student's plan after a strong and after a weak mid-semester quiz in one skill. Nothing is saved unless you apply one.</p>
      <div class="filters">
        <select id="sim-skill" aria-label="Skill"><option value="">Let the planner pick a skill</option>${(d.skill_states || []).map((k) => `<option value="${esc(k.skill_id)}">${esc(skillName(k.skill_id))}</option>`).join('')}</select>
        <label class="small">Strong <input id="sim-strong" class="inline-input" type="number" min="85" max="100" value="92" style="width:72px;" /></label>
        <label class="small">Weak <input id="sim-weak" class="inline-input" type="number" min="0" max="39" value="28" style="width:72px;" /></label>
        <button class="btn btn-outline btn-sm" id="sim-run">Compare</button>
      </div>
      <div id="sim-out"></div></div></details>
    <details class="more-dd"><summary>Plan versions (${versions.length})</summary><div class="more-body">${versions.length
      ? `<div class="table-wrap"><table class="table"><tr><th>Version</th><th>When</th><th>Why</th><th>Courses</th><th>Checks</th></tr>${versions.map((v) => `<tr><td>v${esc(v.version)}</td><td class="small">${esc(String(v.created_at || '').replace('T', ' ').slice(0, 16))}</td>
          <td class="small">${esc(codeLabel(v.trigger))}${v.summary ? `<br/>${esc(v.summary)}` : ''}</td><td>${num(v.total_credits)} cr</td><td>${v.validation_passed === false ? badge('failed', 'error') : badge('passed', 'success')}</td></tr>`).join('')}</table></div>`
      : empty('No plan built yet.')}
      <div class="filters"><input id="e-reason" class="inline-input" style="flex:1;min-width:200px;" placeholder="Reason for re-running the plan" aria-label="Reason" /><button class="btn btn-outline btn-sm" id="e-rerun">Re-run plan</button></div></div></details>`;

    // after any edit: re-fetch the student and the list from the server, never patch local state
    const after = async (r) => {
      if (id === state.studentId) { try { state.profile = await api.getOverview(id); state.refreshPill(); } catch (e) { /* the pill keeps its old text */ } }
      try { await refreshRoster(); } catch (e) { /* list keeps its old rows; the detail below is fresh */ }
      await openStudent(id, r ? result(r) : '');
    };
    const fail = (err) => { box.insertAdjacentHTML('afterbegin', errorBox(err)); };
    $('e-save').addEventListener('click', async (ev) => {
      const val = (k) => { const v = $(k).value; return v === '' ? null : parseFloat(v); };
      const interests = $('e-interests').value.split(',').map((x) => x.trim()).filter(Boolean);
      const payload = {
        name: $('e-name').value.trim() || null,
        cgpa: val('e-cgpa'), backlogs: val('e-back'), current_semester: val('e-sem'),
        weekly_hours_cap: val('e-hours'), goal_id: $('e-goal').value,
        aims: $('e-aims').value.trim(), interests,
      };
      if (val('e-cap') !== null) payload.credit_cap = val('e-cap'); else if (d.credit_cap != null) payload.clear_credit_cap = true;
      ev.target.disabled = true;
      try { const r = await api.adminEditStudent(id, payload); await after(r.reprocess); } catch (err) { ev.target.disabled = false; fail(err); }
    });
    $('add-ev-btn').addEventListener('click', async (ev) => {
      const skill_id = $('add-ev-skill').value;
      const source_type = $('add-ev-src').value;
      const score = parseFloat($('add-ev-score').value);
      if (!skill_id || !(score >= 0 && score <= 100)) { fail(new Error('Pick a skill and enter a score from 0 to 100.')); return; }
      ev.target.disabled = true;
      try { const r = await api.adminEditEvidence(id, { skill_id, source_type, score }); await after(r.reprocess); } catch (err) { ev.target.disabled = false; fail(err); }
    });
    box.querySelectorAll('button[data-rm-tr]').forEach((b) => b.addEventListener('click', async () => {
      const idx = Number(b.dataset.rmTr);
      const updated = d.transcript.filter((_, i) => i !== idx);
      b.disabled = true;
      try { const r = await api.adminEditStudent(id, { completed_courses: updated }); await after(r.reprocess); } catch (err) { b.disabled = false; fail(err); }
    }));
    $('tr-add').addEventListener('click', async (ev) => {
      const cid = $('tr-cid').value.trim().toUpperCase();
      const grade = $('tr-grade').value.trim() || 'B';
      const semester = parseInt($('tr-sem').value, 10) || 1;
      const is_backlog = $('tr-back').checked;
      if (!cid) { fail(new Error('Enter a course code first.')); return; }
      const updated = [...d.transcript.filter((t) => t.course_id !== cid), { course_id: cid, grade, semester, is_backlog }];
      ev.target.disabled = true;
      try { const r = await api.adminEditStudent(id, { completed_courses: updated }); await after(r.reprocess); } catch (err) { ev.target.disabled = false; fail(err); }
    });
    box.querySelectorAll('button[data-save-ev]').forEach((b) => b.addEventListener('click', async () => {
      const inp = box.querySelector(`input[data-ev="${b.dataset.saveEv}"]`);
      b.disabled = true;
      try { const r = await api.adminEditEvidence(id, { evidence_id: b.dataset.saveEv, score: parseFloat(inp.value) }); await after(r.reprocess); } catch (err) { b.disabled = false; fail(err); }
    }));
    $('e-rerun').addEventListener('click', async (ev) => {
      const reason = $('e-reason').value.trim();
      if (!reason) { fail(new Error('Write a short reason first; it is stored with the new plan version.')); return; }
      ev.target.disabled = true;
      try { const r = await api.adminReprocess(id, reason); await after(r.plan_update && r.plan_update.new_version ? r.plan_update : null); } catch (err) { ev.target.disabled = false; fail(err); }
    });
    $('sim-run').addEventListener('click', () => simulate(id, after));
  }

  // Strong vs weak quiz, side by side (POST /api/sim/{id}/compare/quiz, preview only); applying uses the quiz presets.
  const planBox = (title, t, extra = '') => `<div class="card"><h4>${title}</h4>
    <div class="small">${esc(t.items)} items · ${esc(t.credits)} course credits · ${esc(t.practice_items)} practice items · ${esc(t.extra_study_hours)} h practice and catch-up this semester</div>${extra}</div>`;
  const changeRows = (rows, sign) => (rows || []).map((x) => `<li><strong>${sign} ${esc(plainText(x.item))}</strong>${x.semester ? ` <span class="muted">(Sem ${esc(x.semester)})</span>` : ''}${x.why ? `<br/><span class="muted">${esc(plainText(x.why))}</span>` : ''}</li>`).join('');
  async function simulate(id, after) {
    const out = $('sim-out');
    const strong = parseFloat($('sim-strong').value); const weak = parseFloat($('sim-weak').value);
    if (!(strong >= 85 && strong <= 100) || !(weak >= 0 && weak < 40)) { out.innerHTML = errorBox(new Error('Use a strong score of 85 to 100 and a weak score below 40.')); return; }
    const body = { strong_score: strong, weak_score: weak };
    if ($('sim-skill').value) body.skill_id = $('sim-skill').value;
    out.innerHTML = loading('Building both versions of the plan...');
    let c;
    try { c = await api.compareQuiz(id, body); } catch (err) { out.innerHTML = errorBox(err); return; }
    const branch = (b, label) => planBox(`${label}: ${esc(b.score)}%`, b.this_semester, `
      <div class="small" style="margin-top:6px;">Level after ${esc(b.level_after ?? 'not assessed')}${c.target_level ? ` (goal needs ${esc(c.target_level)})` : ''} ${b.meets_target ? badge('meets the goal', 'success') : ''} ${b.needs_remediation ? badge('catch-up added', 'warning') : ''}</div>
      ${(b.added || []).length + (b.removed || []).length ? `<ul class="small admin-affected">${changeRows(b.added, '+')}${changeRows(b.removed, '−')}</ul>` : '<div class="small muted">Nothing changes.</div>'}
      <div class="filters"><button class="btn btn-outline btn-sm" data-apply="${b.kind}">Apply this result for real</button></div>`);
    out.innerHTML = `<p class="small">Skill: <strong>${esc(c.skill_name)}</strong> · level now ${esc(c.level_before ?? 'not assessed')} · plan version ${esc(c.current_version)}</p>
      <div class="cmp-cols">${planBox('Now', c.current_this_semester)}${branch(c.strong, 'Strong quiz')}${branch(c.weak, 'Weak quiz')}</div>
      <div class="alert alert-info" style="margin-top:10px;">${esc(c.summary)}</div><p class="small muted">${esc(c.note)}</p>`;
    out.querySelectorAll('[data-apply]').forEach((btn) => btn.addEventListener('click', async () => {
      const isStrong = btn.dataset.apply === 'strong';
      const score = isStrong ? c.strong.score : c.weak.score;
      if (!window.confirm(`Save a quiz score of ${score}% in ${c.skill_name} for this student? This stores the score and creates a new plan version.`)) return;
      btn.disabled = true;
      try {
        const r = await api.runPreset(id, isStrong ? 'strong_quiz' : 'weak_quiz', { skill_id: c.skill_id, score });
        await after({ old_version: r.old_version, new_version: r.new_version, validation_passed: r.validation ? r.validation.passed : null, what_changed_and_why: (r.why || []).map(plainText).join('\n') });
      } catch (err) { btn.disabled = false; out.insertAdjacentHTML('afterbegin', errorBox(err)); }
    }));
  }

  // ------------------------------------------------------------------ Core reviews (mentor scores; only reviewed work counts for the gate)
  const KIND_WORD = { taster_task: 'Taster task', paper_summary: 'Paper summary' };
  const REVIEWER_KEY = 'ebuddy.lastReviewer';
  const lastReviewer = () => { try { return localStorage.getItem(REVIEWER_KEY) || ''; } catch (e) { return ''; } };
  const keepReviewer = (n) => { try { localStorage.setItem(REVIEWER_KEY, n); } catch (e) { /* storage unavailable */ } };
  async function loadReviews(panel) {
    const VIEWS = [{ id: 'awaiting_review', label: 'Waiting for review' }, { id: 'reviewed', label: 'Reviewed' }, { id: 'all', label: 'All' }];
    let view = 'awaiting_review';
    let q = '';
    panel.innerHTML = `<p class="small muted">Students' taster tasks and paper summaries. A named mentor scores each one from 0 to 100; only reviewed scores count towards the Core to Core readiness gate.</p>
      <div class="admin-seg" role="group" aria-label="Show">${VIEWS.map((v) => `<button class="btn btn-sm ${v.id === view ? 'btn-primary' : 'btn-outline'}" data-view="${v.id}" aria-pressed="${v.id === view}">${esc(v.label)}</button>`).join('')}</div>
      <div class="filters"><input id="rv-q" class="inline-input" type="search" placeholder="Search student or title" aria-label="Search submissions" /><button class="btn btn-outline btn-sm" id="rv-refresh">Refresh</button><span class="small muted" id="rv-count"></span></div>
      <div id="rv-list"></div>`;
    let rows = [];
    const form = (r) => `<div class="admin-review-form" data-form="${esc(r.submission_id)}" ${r.status === 'reviewed' ? 'hidden' : ''}>
      <div class="form-grid">
        <div class="form-group"><label>Score (0 to 100)<input class="inline-input" type="number" min="0" max="100" step="0.5" data-score value="${r.score ?? ''}" /></label></div>
        <div class="form-group"><label>Reviewer name<input class="inline-input" autocomplete="name" minlength="2" maxlength="120" data-reviewer value="${esc(r.reviewer || lastReviewer())}" /></label></div>
      </div>
      <div class="form-group" style="margin-top:8px;"><label>Note for the student (optional)<textarea class="inline-input" rows="2" maxlength="1000" data-note>${esc(r.review_note || '')}</textarea></label></div>
      <div class="filters"><button class="btn btn-primary btn-sm" data-save>${r.status === 'reviewed' ? 'Save new review' : 'Save review'}</button></div></div>`;
    const draw = (msg = '') => {
      const shown = rows.filter((r) => !q || `${r.student_name || ''} ${r.student_id} ${r.title || ''}`.toLowerCase().includes(q));
      $('rv-count').textContent = `${shown.length} shown`;
      $('rv-list').innerHTML = msg + (shown.length ? shown.map((r) => `<div class="card admin-record" data-sub="${esc(r.submission_id)}" data-sid="${esc(r.student_id)}">
        <div class="pill-row"><strong>${esc(KIND_WORD[r.kind] || codeLabel(r.kind))}</strong> ${r.status === 'reviewed' ? badge(`scored ${r.score} by ${r.reviewer}`, 'success') : badge('waiting for review', 'warning')}</div>
        <div class="small">${esc(r.title || r.ref_id)}</div>
        <div class="small muted">${esc(r.student_name || 'Student')} · ${esc(r.student_id)} · sent ${esc(logWhen(r.submitted_at).slice(0, 16))} UTC · ${esc(r.word_count)} words${r.reviewed_at ? ` · reviewed ${esc(logWhen(r.reviewed_at).slice(0, 16))} UTC` : ''}</div>
        <details class="more-dd" ${r.status === 'reviewed' ? '' : 'open'}><summary>Read the submission</summary><div class="more-body small admin-submission">${esc(r.text)}</div></details>
        ${r.review_note ? `<div class="small" style="margin-top:6px;"><strong>Note:</strong> ${esc(r.review_note)}</div>` : ''}
        ${r.status === 'reviewed' ? '<div class="filters"><button class="btn btn-outline btn-sm" data-change>Change review</button></div>' : ''}
        ${form(r)}</div>`).join('') : empty(view === 'awaiting_review' ? (rows.length ? 'Nothing matches this search.' : 'Nothing is waiting for review.') : 'No submissions match.'));
      $('rv-list').querySelectorAll('[data-change]').forEach((b) => b.addEventListener('click', () => {
        b.closest('.admin-record').querySelector('[data-form]').hidden = false; b.hidden = true;
      }));
      $('rv-list').querySelectorAll('[data-save]').forEach((b) => b.addEventListener('click', async () => {
        const card = b.closest('.admin-record');
        const row = rows.find((x) => x.submission_id === card.dataset.sub);
        const score = parseFloat(card.querySelector('[data-score]').value);
        const reviewer = card.querySelector('[data-reviewer]').value.trim();
        const note = card.querySelector('[data-note]').value.trim();
        const bad = !(score >= 0 && score <= 100) ? 'Give a score from 0 to 100.' : (reviewer.length < 2 || reviewer.length > 120 ? 'Reviewer name required: 2 to 120 characters.' : '');
        if (bad) { card.insertAdjacentHTML('afterbegin', errorBox(new Error(bad))); return; }
        if (row.status === 'reviewed' && !window.confirm(`Replace the review (${row.score} by ${row.reviewer}) with ${score} by ${reviewer}?`)) return;
        b.disabled = true;
        try {
          const r = await api.reviewSubmission(row.student_id, row.submission_id, score, reviewer, note || null);
          keepReviewer(reviewer);
          await refresh(`<div class="alert alert-success small"><strong>Review saved:</strong> ${esc(KIND_WORD[r.kind] || r.kind)} by ${esc(row.student_name || row.student_id)} scored ${esc(r.score)} by ${esc(r.reviewer)}. It now counts towards their readiness gate.</div>`);
        } catch (err) { b.disabled = false; card.insertAdjacentHTML('afterbegin', errorBox(err)); }
      }));
    };
    async function refresh(msg = '') {
      $('rv-list').innerHTML = loading('Loading submissions...');
      try {
        const d = await api.adminCoreSubmissions(view);
        rows = d.submissions || [];
        const pend = panel.querySelector('[data-view="awaiting_review"]');
        pend.textContent = `Waiting for review (${d.pending})`;
        draw(msg);
      } catch (err) {
        $('rv-list').innerHTML = errorBox(err);
      }
    }
    panel.querySelectorAll('[data-view]').forEach((b) => b.addEventListener('click', () => {
      view = b.dataset.view;
      panel.querySelectorAll('[data-view]').forEach((x) => { const on = x === b; x.classList.toggle('btn-primary', on); x.classList.toggle('btn-outline', !on); x.setAttribute('aria-pressed', String(on)); });
      refresh();
    }));
    $('rv-q').addEventListener('input', () => { q = $('rv-q').value.trim().toLowerCase(); draw(); });
    $('rv-refresh').addEventListener('click', () => refresh());
    await refresh();
  }

  // ------------------------------------------------------------------ Courses
  const PAGE = 25;
  const skillChips = (skills) => (skills || []).map((k) => `<span class="badge badge-info" title="${esc((k.matched_words || []).join(', '))}">${esc(skillName(k.skill_id))}</span>`).join(' ');
  async function loadCourses(panel) {
    panel.innerHTML = `
      <h3>Find and edit</h3>
      <form class="filters" id="co-form"><input id="co-q" class="inline-input" type="search" placeholder="Course code or title" aria-label="Search courses" /><button class="btn btn-outline btn-sm">Search</button></form>
      <div id="co-list"></div>
      <div id="co-detail"></div>
      <h3>Add a new course</h3>
      <p class="small muted">Only this course is processed: it is tagged to skills from its title and syllabus, linked to its prerequisites and elective slot, and the plans of students it can affect are rebuilt. A course that fits no skill is kept as <strong>unmapped</strong> and is never recommended until a skill is added for it. Reset removes added courses.</p>
      <div class="card add-course">
        <div class="add-course-grid">
          <label>Course code<input id="nc-id" class="inline-input" placeholder="EE4L091" /></label>
          <label>Title<input id="nc-title" class="inline-input" placeholder="Electric Vehicle Powertrains" /></label>
          <label>Credits<input id="nc-credits" type="number" min="0.5" max="12" step="0.5" value="3" class="inline-input" /></label>
          <label>Prerequisites (codes, comma separated)<input id="nc-prereq" class="inline-input" placeholder="EE2L003" /></label>
          <label>Offered in elective slot<select id="nc-slot"><option value="">Not in an elective slot</option></select></label>
        </div>
        <label>Syllabus<textarea id="nc-syllabus" rows="3" class="inline-input" placeholder="Topics the course covers"></textarea></label>
        <label>Learning objectives (optional)<textarea id="nc-obj" rows="2" class="inline-input"></textarea></label>
        <details id="nc-skill-box"><summary class="small">No skill fits? Extend the skill list</summary>
          <div class="add-course-grid"><label>New skill name<input id="nc-skill-name" class="inline-input" placeholder="Music Appreciation" /></label>
          <label>Area<input id="nc-skill-domain" class="inline-input" placeholder="Humanities" /></label>
          <label>Description<input id="nc-skill-desc" class="inline-input" /></label></div></details>
        <div class="filters"><button class="btn btn-outline" id="nc-preview">Preview skill tags</button><button class="btn btn-primary" id="nc-add">Add and process</button></div>
        <div id="nc-result"></div>
      </div>
      <h3>Added here since the last reset</h3><div id="co-added"></div>
      <h3>Elective slots</h3><div id="co-slots"></div>`;
    let offset = 0;
    async function list(msg = '') {
      const box = $('co-list');
      box.innerHTML = loading('Loading courses...');
      let d;
      try { d = await api.adminCourses($('co-q').value.trim(), offset, PAGE); } catch (err) { box.innerHTML = errorBox(err); return; }
      if (!d.courses.length) { box.innerHTML = msg + empty('No course matches this search.'); return; }
      box.innerHTML = `${msg}<div class="table-wrap"><table class="table"><tr><th>Code</th><th>Title</th><th>Credits</th><th>Source</th><th></th></tr>
        ${d.courses.map((c) => `<tr><td><strong>${esc(c.display_code || c.course_id)}</strong>${c.display_code && c.display_code !== c.course_id ? `<br/><span class="small muted">${esc(c.course_id)}</span>` : ''}</td>
          <td><input class="inline-input" style="min-width:180px;width:100%;" value="${esc(c.title)}" aria-label="Title of ${esc(c.course_id)}" data-t="${esc(c.course_id)}" /></td>
          <td><input type="number" min="0.5" max="12" step="0.5" value="${esc(c.credits)}" class="inline-input" style="width:76px;" aria-label="Credits of ${esc(c.course_id)}" data-c="${esc(c.course_id)}" /></td>
          <td class="small">${esc(sourceLabel(c.source_id))}<br/>${c.added_by_admin ? badge('added here', 'info') : statusBadge(c.status)}</td>
          <td><button class="btn btn-outline btn-sm" data-save="${esc(c.course_id)}">Save</button> <button class="btn btn-outline btn-sm" data-edit-c="${esc(c.course_id)}">Details</button></td></tr>`).join('')}</table></div>
        <div class="filters"><button class="btn btn-outline btn-sm" data-page="-1" ${offset ? '' : 'disabled'}>Previous</button>
          <span class="small muted">${offset + 1}-${offset + d.courses.length} of ${d.count}</span>
          <button class="btn btn-outline btn-sm" data-page="1" ${offset + d.courses.length < d.count ? '' : 'disabled'}>Next</button></div>`;
      box.querySelectorAll('[data-page]').forEach((b) => b.addEventListener('click', () => { offset = Math.max(0, offset + Number(b.dataset.page) * PAGE); list(); }));
      box.querySelectorAll('[data-save]').forEach((b) => b.addEventListener('click', async () => {
        const cid = b.dataset.save;
        const row = d.courses.find((x) => x.course_id === cid);
        const title = box.querySelector(`input[data-t="${cid}"]`).value.trim();
        const credits = parseFloat(box.querySelector(`input[data-c="${cid}"]`).value);
        const body = {};
        if (title !== row.title) body.title = title;
        if (credits !== row.credits) body.credits = credits;
        if (!Object.keys(body).length) { box.insertAdjacentHTML('afterbegin', '<div class="alert alert-info small">Nothing changed in this row.</div>'); return; }
        b.disabled = true;
        try {
          const r = await api.adminEditCourse(cid, body);
          const what = Object.entries(r.changes || {}).map(([k, v]) => `${esc(k)} ${esc(v[0])} → ${esc(v[1])}`).join(', ') || 'no change';
          await list(`<div class="alert alert-success"><strong>${esc(cid)} saved</strong> (${what}). ${esc(r.students_reprocessed)} student plan(s) re-processed.${affectedList(r.affected)}</div>`);
          loaded.delete('overview');
        } catch (err) { b.disabled = false; box.insertAdjacentHTML('afterbegin', errorBox(err)); }
      }));
      box.querySelectorAll('[data-edit-c]').forEach((b) => b.addEventListener('click', () => openCourseDetail(b.dataset.editC)));
    }
    async function openCourseDetail(cid, msg = '') {
      const det = $('co-detail');
      det.innerHTML = loading(`Loading ${cid}...`);
      let c;
      try { c = await api.adminCourse(cid); } catch (err) { det.innerHTML = errorBox(err); return; }
      const offs = (c.offerings || []).map((o) => `${o.semester_number}:${o.parity}`).join(', ');
      det.innerHTML = `${msg}<div class="card admin-detail" style="margin-top:12px;">
        <div class="pill-row"><strong>Edit ${esc(c.course_id)}</strong> <span class="small muted">${esc(c.title)}</span> ${statusBadge(c.status)}</div>
        <div class="add-course-grid" style="margin-top:8px;">
          <label>Title<input id="cd-title" class="inline-input" value="${esc(c.title)}" /></label>
          <label>Credits<input id="cd-credits" type="number" min="0.5" max="12" step="0.5" class="inline-input" value="${esc(c.credits)}" /></label>
          <label>Prerequisites (comma codes)<input id="cd-prereq" class="inline-input" value="${esc((c.prerequisites || []).join(', '))}" placeholder="EE2L001, EE2L003" /></label>
          <label>Skill IDs (comma IDs)<input id="cd-skills" class="inline-input" value="${esc((c.skill_ids || []).join(', '))}" placeholder="SKILL_POWER_ELECTRONICS" /></label>
          <label>Elective slots (comma IDs)<input id="cd-slots" class="inline-input" value="${esc((c.elective_slots || []).join(', '))}" placeholder="SLOT_SEM7_ELECTIVE_1" /></label>
          <label>Offerings (sem:odd|even)<input id="cd-offs" class="inline-input" value="${esc(offs)}" placeholder="7:odd" /></label>
        </div>
        <label>Syllabus<textarea id="cd-syl" rows="3" class="inline-input">${esc(c.syllabus_text || '')}</textarea></label>
        <label>Learning objectives<textarea id="cd-obj" rows="2" class="inline-input">${esc(c.learning_objectives || '')}</textarea></label>
        <div class="filters"><button class="btn btn-primary btn-sm" id="cd-save">Save course details &amp; re-process</button><button class="btn btn-outline btn-sm" id="cd-close">Close</button></div>
      </div>`;
      $('cd-close').addEventListener('click', () => { det.innerHTML = ''; });
      $('cd-save').addEventListener('click', async (ev) => {
        const splitCsv = (v) => v.split(',').map((x) => x.trim()).filter(Boolean);
        const rawOffs = splitCsv($('cd-offs').value);
        const offerings = [];
        for (const item of rawOffs) {
          const [s, p] = item.split(':').map((x) => x.trim());
          const sem = parseInt(s, 10);
          if (!(sem >= 1 && sem <= 8) || (p !== 'odd' && p !== 'even')) {
            det.insertAdjacentHTML('afterbegin', errorBox(new Error(`Invalid offering "${item}". Use sem:odd or sem:even.`)));
            return;
          }
          offerings.push({ semester_number: sem, parity: p });
        }
        const body = {
          title: $('cd-title').value.trim(),
          credits: parseFloat($('cd-credits').value),
          syllabus_text: $('cd-syl').value,
          learning_objectives: $('cd-obj').value,
          prerequisites: splitCsv($('cd-prereq').value),
          skill_ids: splitCsv($('cd-skills').value),
          elective_slots: splitCsv($('cd-slots').value),
          offerings: rawOffs.length ? offerings : [],
        };
        ev.target.disabled = true;
        try {
          const r = await api.adminEditCourse(cid, body);
          const what = Object.keys(r.changes || {}).join(', ') || 'no change';
          loaded.delete('overview');
          await list();
          await openCourseDetail(cid, `<div class="alert alert-success"><strong>${esc(cid)} updated</strong> (${esc(what)}). ${esc(r.students_reprocessed)} student plan(s) re-processed.${affectedList(r.affected)}</div>`);
        } catch (err) { ev.target.disabled = false; det.insertAdjacentHTML('afterbegin', errorBox(err)); }
      });
    }
    async function addedList() {
      const box = $('co-added');
      try {
        const d = await api.adminAddedCourses();
        box.innerHTML = d.added.length ? `<div class="table-wrap"><table class="table"><tr><th>Course</th><th>Status</th><th>Skills</th><th>Slot</th></tr>
          ${d.added.map((c) => `<tr><td><strong>${esc(c.course_id)}</strong> ${esc(c.title)}</td><td>${c.status === 'unmapped' ? badge('unmapped: never recommended', 'warning') : badge('mapped', 'success')}</td><td>${skillChips(c.skills) || '<span class="muted small">none</span>'}</td><td class="small">${esc(c.elective_slot ? codeLabel(c.elective_slot) : '-')}</td></tr>`).join('')}</table></div>
          ${d.unmapped.length ? `<p class="small muted">${d.unmapped.length} unmapped: add syllabus words that name a skill, or extend the skill list, then add it again after a reset.</p>` : ''}`
          : empty('No course added here yet.');
      } catch (err) { box.innerHTML = errorBox(err); }
    }
    async function slotList() {
      const box = $('co-slots');
      try {
        const d = await api.adminSlots();
        $('nc-slot').insertAdjacentHTML('beforeend', d.slots.map((x) => `<option value="${esc(x.slot_id)}">${esc(codeLabel(x.slot_id))} (${esc(x.options)} options)</option>`).join(''));
        box.innerHTML = d.slots.length ? `<div class="table-wrap"><table class="table"><tr><th>Slot</th><th>Courses offered</th></tr>${d.slots.map((x) => `<tr><td>${esc(codeLabel(x.slot_id))}<br/><span class="small muted">${esc(x.slot_id)}</span></td><td>${esc(x.options)}</td></tr>`).join('')}</table></div>` : empty('No elective slots in the knowledge base.');
      } catch (err) { box.innerHTML = errorBox(err); }
    }
    const courseForm = () => {
      const sk = $('nc-skill-name').value.trim();
      return {
        course_id: $('nc-id').value.trim().toUpperCase(), title: $('nc-title').value.trim(), credits: parseFloat($('nc-credits').value),
        prerequisites: $('nc-prereq').value.split(',').map((x) => x.trim()).filter(Boolean),
        elective_slot: $('nc-slot').value || null, syllabus: $('nc-syllabus').value, learning_objectives: $('nc-obj').value,
        new_skill: sk ? { name: sk, domain: $('nc-skill-domain').value.trim() || null, description: $('nc-skill-desc').value.trim() || null } : null,
      };
    };
    $('co-form').addEventListener('submit', (e) => { e.preventDefault(); offset = 0; list(); });
    $('nc-preview').addEventListener('click', async () => {
      const box = $('nc-result');
      box.innerHTML = loading('Checking skill tags...');
      try {
        const r = await api.adminPreviewCourseTags(courseForm());
        box.innerHTML = r.skills.length
          ? `<div class="alert alert-info"><strong>Would be tagged to:</strong> ${skillChips(r.skills)}<div class="small muted">Hover a tag to see the words that matched.</div></div>`
          : '<div class="alert alert-warning"><strong>No skill matches this course.</strong> Adding it now stores it as unmapped. Add syllabus text that names what it teaches, or open "Extend the skill list".</div>';
        if (!r.skills.length) $('nc-skill-box').open = true;
      } catch (err) { box.innerHTML = errorBox(err); }
    });
    $('nc-add').addEventListener('click', async (ev) => {
      const box = $('nc-result');
      ev.target.disabled = true;
      box.innerHTML = loading('Processing the course...');
      try {
        const r = await api.adminAddCourse(courseForm());
        box.innerHTML = `<div class="alert ${r.status === 'unmapped' ? 'alert-warning' : 'alert-success'}"><strong>${esc(r.course_id)}: ${r.status === 'unmapped' ? 'stored as unmapped' : 'added'}.</strong> ${esc(plainText(r.message))}
          ${r.skills.length ? `<div style="margin-top:6px;">${skillChips(r.skills)}</div>` : ''}${affectedList(r.affected)}</div>`;
        loaded.delete('overview');
        addedList(); list();
      } catch (err) { box.innerHTML = errorBox(err); }
      ev.target.disabled = false;
    });
    try { setSkillNames((await api.skillNames()).skills); } catch (e) { /* chips fall back to readable ids */ }
    list(); addedList(); slotList();
  }

  // ------------------------------------------------------------------ Rules
  async function loadRules(panel, msg = '') {
    panel.innerHTML = loading('Loading academic rules...');
    const d = await api.adminRules();
    if (!d.rules.length) { panel.innerHTML = msg + empty('No academic rules in the knowledge base.'); return; }
    const field = (rid, k, v) => {
      const lab = esc(k.replace(/_/g, ' '));
      if (typeof v === 'boolean') return `<label class="form-group"><span>${lab}</span><input type="checkbox" data-rp="${esc(rid)}" data-k="${esc(k)}" data-type="bool" ${v ? 'checked' : ''} /></label>`;
      if (typeof v === 'number') return `<label class="form-group"><span>${lab}</span><input type="number" min="0" step="any" class="inline-input" data-rp="${esc(rid)}" data-k="${esc(k)}" data-type="num" value="${esc(v)}" /></label>`;
      return `<div class="form-group"><span>${lab}</span><span class="small muted">${esc(JSON.stringify(v))} (not editable here)</span></div>`;
    };
    panel.innerHTML = `${msg}<p class="small muted">Limits the planner checks every plan against. Saving a rule re-runs every loaded student plan.</p>
      ${d.rules.map((r) => `<div class="card" style="margin-bottom:10px;">
        <div class="pill-row"><strong>${esc(codeLabel(r.rule_type || r.rule_id))}</strong> ${statusBadge(r.status)} <span class="small muted">Source: ${esc(sourceLabel(r.source_id))}</span></div>
        <div class="small" style="margin:6px 0;">${esc(r.human_text)}</div>
        <div class="form-grid">${Object.entries(r.parameters || {}).map(([k, v]) => field(r.rule_id, k, v)).join('')}</div>
        <div class="filters"><button class="btn btn-outline btn-sm" data-save-r="${esc(r.rule_id)}">Save and re-process all</button><span class="small muted">${esc(r.rule_id)}</span></div></div>`).join('')}`;
    panel.querySelectorAll('[data-save-r]').forEach((b) => b.addEventListener('click', async () => {
      const rid = b.dataset.saveR;
      const rule = d.rules.find((x) => x.rule_id === rid);
      const changed = {};
      for (const inp of panel.querySelectorAll(`[data-rp="${CSS.escape(rid)}"]`)) {
        const k = inp.dataset.k; const old = rule.parameters[k];
        const v = inp.dataset.type === 'bool' ? inp.checked : parseFloat(inp.value);
        if (inp.dataset.type === 'num' && !(v >= 0)) { b.insertAdjacentHTML('afterend', `<div class="alert alert-error small">${esc(k.replace(/_/g, ' '))} must be a number of 0 or more.</div>`); return; }
        if (v !== old) changed[k] = v;
      }
      if (!Object.keys(changed).length) { b.insertAdjacentHTML('afterend', '<span class="small muted">Nothing changed.</span>'); return; }
      const what = Object.entries(changed).map(([k, v]) => `${k.replace(/_/g, ' ')}: ${rule.parameters[k]} → ${v}`).join('\n');
      if (!window.confirm(`Change this rule and re-run every loaded student plan?\n\n${what}`)) return;
      b.disabled = true;
      try {
        const r = await api.adminEditRule(rid, changed);
        const diff = Object.keys(changed).map((k) => `${esc(k.replace(/_/g, ' '))} ${esc(r.old_parameters[k])} → ${esc(r.new_parameters[k])}`).join(', ');
        loaded.delete('overview');
        await loadRules(panel, `<div class="alert alert-success"><strong>Rule saved</strong> (${diff}). ${esc(r.students_reprocessed)} student plan(s) re-processed.${affectedList(r.affected)}</div>`);
      } catch (err) { b.disabled = false; panel.insertAdjacentHTML('afterbegin', errorBox(err)); }
    }));
  }

  // ------------------------------------------------------------------ reviewer dialog (verifying always names a person)
  function askReviewer(what) {
    const d = $('ad-reviewer-dlg');
    if (!d || !d.isConnected) return Promise.resolve(null);
    $('ad-reviewer-what').textContent = what;
    $('ad-reviewer-input').value = '';
    return new Promise((resolve) => {
      d.addEventListener('close', () => {
        const n = $('ad-reviewer-input').value.trim();
        resolve(d.returnValue === 'ok' && n.length >= 2 && n.length <= 120 ? n : null);
      }, { once: true });
      d.returnValue = '';
      d.showModal();
      $('ad-reviewer-input').focus();
    });
  }
  const verifiedBadge = (on, by, at) => (on ? badge(`verified${by ? ` by ${by}` : ''}${at ? ` on ${String(at).slice(0, 10)}` : ''}`, 'success') : badge('not verified', 'warning'));
  const srcLine = (r) => [r.source_type ? codeLabel(r.source_type) : '', r.retrieved_on ? `retrieved ${r.retrieved_on}` : ''].filter(Boolean).join(' · ');
  const srcLink = (url) => (url ? ` · <a href="${esc(url)}" target="_blank" rel="noopener noreferrer">source ↗</a>` : '');

  // Editable record cards with search, Save, Mark verified / Mark unverified; every change re-fetches the list.
  // cfg: { load, key, title, meta, fields:[{k,label,type}], save(row, body), verify(row, name), unverify(row), verifiedOf(row), done(resp), emptyText }
  function recordList(box, cfg) {
    let rows = [];
    let q = '';
    const draw = (msg = '') => {
      const shown = rows.filter((r) => !q || `${cfg.key(r)} ${cfg.titleText(r)}`.toLowerCase().includes(q));
      box.innerHTML = `${msg}${cfg.note || ''}<div class="filters"><input class="inline-input" type="search" placeholder="Search" aria-label="Search" data-q value="${esc(q)}" /><span class="small muted">${shown.length} of ${rows.length}</span></div>
        ${shown.length ? shown.map((r) => {
          const v = cfg.verifiedOf ? cfg.verifiedOf(r) : null;
          return `<div class="card admin-record" data-key="${esc(cfg.key(r))}">
            <div class="pill-row"><strong>${cfg.title(r)}</strong> ${v ? verifiedBadge(v.on, v.by, v.at) : ''}</div>
            <div class="small muted">${cfg.meta(r)}</div>
            ${cfg.fields.length ? `<div class="form-grid" style="margin-top:8px;">${cfg.fields.map((f) => `<div class="form-group"><label>${esc(f.label)}<input class="inline-input" ${f.type === 'number' ? 'type="number" min="0" step="any"' : ''} data-f="${esc(f.k)}" value="${esc(r[f.k] ?? '')}" /></label></div>`).join('')}</div>` : ''}
            ${cfg.extra ? cfg.extra(r) : ''}
            <div class="filters">${cfg.fields.length ? '<button class="btn btn-primary btn-sm" data-act="save">Save</button>' : ''}
              ${v ? (v.on ? '<button class="btn btn-outline btn-sm" data-act="unverify">Mark unverified</button>' : '<button class="btn btn-outline btn-sm" data-act="verify">Mark verified</button>') : ''}</div></div>`;
        }).join('') : empty(rows.length ? 'Nothing matches this search.' : cfg.emptyText)}`;
      const qi = box.querySelector('[data-q]');
      qi.addEventListener('input', () => { q = qi.value.trim().toLowerCase(); const pos = qi.selectionStart; draw(); const n = box.querySelector('[data-q]'); n.focus(); n.setSelectionRange(pos, pos); });
      box.querySelectorAll('.admin-record').forEach((card) => {
        const row = rows.find((r) => String(cfg.key(r)) === card.dataset.key);
        const run = async (btn, fn) => {
          btn.disabled = true;
          try { const resp = await fn(); await refresh(`<div class="alert alert-success small">${cfg.done ? cfg.done(resp, row) : 'Saved.'}</div>`); }
          catch (err) { btn.disabled = false; card.insertAdjacentHTML('afterbegin', errorBox(err)); }
        };
        const save = card.querySelector('[data-act="save"]');
        if (save) save.addEventListener('click', () => {
          const body = {};
          for (const inp of card.querySelectorAll('[data-f]')) {
            const f = cfg.fields.find((x) => x.k === inp.dataset.f);
            const raw = inp.value.trim();
            if (f.type === 'number') {
              if (raw === '') continue;
              const n = parseFloat(raw);
              if (!(n >= 0)) { card.insertAdjacentHTML('afterbegin', errorBox(new Error(`${f.label} must be a number of 0 or more.`))); return; }
              if (n !== row[f.k]) body[f.k] = n;
            } else if (raw !== String(row[f.k] ?? '')) body[f.k] = raw;
          }
          if (!Object.keys(body).length) { card.insertAdjacentHTML('afterbegin', '<div class="alert alert-info small">Nothing changed.</div>'); return; }
          run(save, () => cfg.save(row, body));
        });
        const ver = card.querySelector('[data-act="verify"]');
        if (ver) ver.addEventListener('click', async () => {
          const name = await askReviewer(`${cfg.titleText(row)}: confirm you checked it against the official source.`);
          if (!name) return;
          run(ver, () => cfg.verify(row, name));
        });
        const unv = card.querySelector('[data-act="unverify"]');
        if (unv) unv.addEventListener('click', () => {
          if (!window.confirm(`Mark "${cfg.titleText(row)}" as not verified? Students will see it flagged as unconfirmed.`)) return;
          run(unv, () => cfg.unverify(row));
        });
      });
    };
    async function refresh(msg = '') {
      box.innerHTML = loading('Loading...');
      try { rows = await cfg.load(); draw(msg); } catch (err) { box.innerHTML = errorBox(err); }
    }
    return refresh();
  }

  // ------------------------------------------------------------------ Faculty & papers
  async function loadFaculty(panel) {
    panel.innerHTML = `<h3>Faculty</h3>
      <p class="small muted">Used to match students with research mentors. A reset (or a server restart) undoes edits here.</p>
      <div class="filters"><select id="fa-dept" aria-label="Department"><option value="">All departments</option></select></div>
      <div id="fa-list"></div>
      <h3>Papers</h3>
      <form class="filters" id="pa-form"><input id="pa-q" class="inline-input" type="search" placeholder="Title or venue" aria-label="Search papers" /><button class="btn btn-outline btn-sm">Search</button></form>
      <div id="pa-list"></div>`;
    const all = await api.adminFaculty();
    $('fa-dept').insertAdjacentHTML('beforeend', [...new Set(all.faculty.map((f) => f.department).filter(Boolean))].sort().map((d) => `<option value="${esc(d)}">${esc(d)}</option>`).join(''));
    const UG = { yes: 'Takes UG students', no: 'Does not take UG students', unknown: 'Not known if they take UG students' };
    const facultyList = () => recordList($('fa-list'), {
      load: async () => (await api.adminFaculty($('fa-dept').value)).faculty,
      key: (r) => r.id, titleText: (r) => r.name,
      title: (r) => `${esc(r.name)} <span class="small muted">${esc(r.designation)} · ${esc(r.department)}</span>`,
      meta: (r) => `${esc(UG[r.takes_ug_students] || r.takes_ug_students)} · ${r.verified ? 'profile checked' : 'profile not checked'} · retrieved ${esc(r.retrieved_on)}${srcLink(r.source_url)}`,
      fields: [{ k: 'lab_name', label: 'Lab' }, { k: 'profile_url', label: 'Profile link' }],
      extra: (r) => `<div class="form-group" style="margin-top:8px;max-width:260px;"><label>Takes UG students<select data-ug>${['yes', 'no', 'unknown'].map((o) => `<option value="${o}" ${o === r.takes_ug_students ? 'selected' : ''}>${o}</option>`).join('')}</select></label></div>`,
      save: (r, body) => api.adminEditFaculty(r.id, body),
      done: (resp) => `${esc(resp.faculty.name)} saved.`,
      emptyText: 'No faculty in this department.',
    });
    // the UG select is part of the card; fold it into Save via a delegated change handler
    $('fa-list').addEventListener('change', async (e) => {
      if (!e.target.matches('[data-ug]')) return;
      const card = e.target.closest('.admin-record');
      e.target.disabled = true;
      try { await api.adminEditFaculty(card.dataset.key, { takes_ug_students: e.target.value }); await facultyList(); }
      catch (err) { e.target.disabled = false; card.insertAdjacentHTML('afterbegin', errorBox(err)); }
    });
    $('fa-dept').addEventListener('change', facultyList);
    facultyList();

    let offset = 0;
    async function papers() {
      const box = $('pa-list');
      box.innerHTML = loading('Loading papers...');
      let d;
      try { d = await api.adminPapers($('pa-q').value.trim(), offset, 20); } catch (err) { box.innerHTML = errorBox(err); return; }
      if (!d.papers.length) { box.innerHTML = empty('No paper matches this search.'); return; }
      box.innerHTML = `<div class="table-wrap"><table class="table"><tr><th>Paper</th><th>Year</th><th>Access</th><th>Source</th></tr>
        ${d.papers.map((p) => `<tr><td><strong>${esc(p.title)}</strong><br/><span class="small muted">${esc(p.venue)}</span>${p.doi_or_url ? `<br/><a class="small" href="${esc(p.doi_or_url)}" target="_blank" rel="noopener noreferrer">open ↗</a>` : ''}</td>
          <td>${esc(p.year)}</td><td>${p.open_access ? badge('open access', 'success') : badge('closed', 'neutral')}</td>
          <td class="small">${p.verified ? badge('checked', 'success') : badge('not checked', 'warning')}<br/>retrieved ${esc(p.retrieved_on)}</td></tr>`).join('')}</table></div>
        <div class="filters"><button class="btn btn-outline btn-sm" data-page="-1" ${offset ? '' : 'disabled'}>Previous</button>
          <span class="small muted">${d.offset + 1}-${d.offset + d.count} of ${d.total}</span>
          <button class="btn btn-outline btn-sm" data-page="1" ${d.offset + d.count < d.total ? '' : 'disabled'}>Next</button></div>`;
      box.querySelectorAll('[data-page]').forEach((b) => b.addEventListener('click', () => { offset = Math.max(0, offset + Number(b.dataset.page) * 20); papers(); }));
    }
    $('pa-form').addEventListener('submit', (e) => { e.preventDefault(); offset = 0; papers(); });
    papers();
  }

  // ------------------------------------------------------------------ Career data (MBA and M.Tech)
  async function loadCareer(panel) {
    const SETS = [
      { id: 'mba-prog', label: 'MBA programmes' }, { id: 'mba-stats', label: 'MBA cut-offs' }, { id: 'mba-items', label: 'MBA practice items' },
      { id: 'mt-prog', label: 'M.Tech programmes' }, { id: 'mt-cycles', label: 'Exam cycles' },
    ];
    panel.innerHTML = `<p class="small muted">Rows students see on the MBA and M.Tech screens. Marking a row verified records who checked it and when. A reset (or a server restart) undoes edits and verifications here.</p>
      <div class="admin-seg" role="group" aria-label="Data set">${SETS.map((x, i) => `<button class="btn btn-sm ${i ? 'btn-outline' : 'btn-primary'}" data-set="${x.id}" aria-pressed="${!i}">${esc(x.label)}</button>`).join('')}</div>
      <div id="cd-body"></div>`;
    const reprocessed = (resp) => (resp.reprocessed_students_count != null ? ` ${esc(resp.reprocessed_students_count)} loaded student plan(s) re-checked.` : '');
    const show = (id) => {
      panel.querySelectorAll('[data-set]').forEach((b) => { const on = b.dataset.set === id; b.classList.toggle('btn-primary', on); b.classList.toggle('btn-outline', !on); b.setAttribute('aria-pressed', String(on)); });
      const box = $('cd-body');
      if (id === 'mba-prog') return recordList(box, {
        load: async () => (await api.adminMbaProgrammes()).programmes,
        key: (r) => r.id, titleText: (r) => r.programme_name,
        title: (r) => `${esc(r.programme_name)} <span class="small muted">${esc(r.institution_id)}</span>`,
        meta: (r) => `${esc(r.exams_accepted || 'exams not listed')} · ${esc(srcLine(r))}${srcLink(r.source_url || r.official_url)}`,
        fields: [{ k: 'application_deadline', label: 'Application deadline' }, { k: 'fees', label: 'Fees' }],
        verifiedOf: (r) => ({ on: r.verified, by: r.verified_by, at: r.verified_at }),
        save: (r, body) => api.adminEditMbaProgramme(r.id, body),
        verify: (r, name) => api.adminEditMbaProgramme(r.id, { verified: true, verified_by: name }),
        unverify: (r) => api.adminEditMbaProgramme(r.id, { verified: false }),
        done: (resp) => `${esc(resp.programme.programme_name)} saved.`, emptyText: 'No MBA programmes in the knowledge base.',
      });
      if (id === 'mba-stats') return recordList(box, {
        load: async () => (await api.adminMbaStats()).admission_stats,
        key: (r) => `${r.programme_id}|${r.category}`, titleText: (r) => `${r.programme_id} ${r.category}`,
        title: (r) => `${esc(r.programme_id)} · ${esc(r.category)}`,
        meta: (r) => `${esc(r.year)} · ${esc(codeLabel(r.stage))} · ${esc(codeLabel(r.cutoff_type))} · ${esc(srcLine(r))}${srcLink(r.source_url)}`,
        fields: [{ k: 'cutoff_value', label: 'Cut-off', type: 'number' }],
        verifiedOf: (r) => ({ on: r.verified, by: r.verified_by, at: r.verified_at }),
        save: (r, body) => api.adminEditMbaStat(r.programme_id, r.category, body),
        verify: (r, name) => api.adminEditMbaStat(r.programme_id, r.category, { verified: true, verified_by: name }),
        unverify: (r) => api.adminEditMbaStat(r.programme_id, r.category, { verified: false }),
        done: (resp) => `Cut-off for ${esc(resp.admission_stat.programme_id)} ${esc(resp.admission_stat.category)} saved.`, emptyText: 'No MBA cut-offs in the knowledge base.',
      });
      if (id === 'mba-items') return recordList(box, {
        load: async () => (await api.adminMbaPractice()).practice_items,
        key: (r) => r.id, titleText: (r) => `${r.section} ${r.topic} ${r.stem}`,
        title: (r) => `${esc(r.section)} · ${esc(r.topic)}`,
        meta: (r) => `${r.reviewed ? badge(r.reviewed_by ? `reviewed by ${r.reviewed_by}` : 'reviewed', 'success') : badge('draft: not reviewed', 'warning')} · difficulty ${esc(r.difficulty)} · ${esc(codeLabel(r.type))} · ${esc(codeLabel(r.source_type))}`,
        fields: [],
        extra: (r) => `<details class="more-dd"><summary>Question and answer</summary><div class="more-body small"><p>${esc(r.stem)}</p>
          ${['a', 'b', 'c', 'd'].filter((k) => r[`option_${k}`]).map((k) => `<div>${k.toUpperCase()}. ${esc(r[`option_${k}`])}</div>`).join('')}
          <p><strong>Answer:</strong> ${esc(r.answer)}</p>${r.explanation ? `<p class="muted">${esc(r.explanation)}</p>` : ''}</div></details>`,
        emptyText: 'No MBA practice items in the knowledge base.',
        note: '<div class="alert alert-info small">View only: there is no endpoint yet to mark a practice item reviewed.</div>',
      });
      if (id === 'mt-prog') return recordList(box, {
        load: async () => (await api.adminMtechProgrammes()).programmes,
        key: (r) => r.id, titleText: (r) => `${r.degree} ${r.specialisation} ${r.institution_id}`,
        title: (r) => `${esc(r.degree)} ${esc(r.specialisation)} <span class="small muted">${esc(r.institution_id)} · ${esc(r.department)}</span>`,
        meta: (r) => `${esc(r.application_portal)} · ${esc(r.cycle || 'cycle not set')} · ${esc(srcLine(r))}${srcLink(r.source_url)}`,
        fields: [{ k: 'application_deadline', label: 'Application deadline' }, { k: 'min_qualifying_criteria', label: 'Minimum criteria' },
          { k: 'selection_mode', label: 'Selection' }, { k: 'fees', label: 'Fees', type: 'number' }, { k: 'stipend_or_assistantship', label: 'Stipend or assistantship' }],
        verifiedOf: (r) => ({ on: r.verified, by: r.verified_by, at: r.verified_at }),
        save: (r, body) => api.adminEditMtechProgramme(r.id, body),
        verify: (r, name) => api.adminEditMtechProgramme(r.id, { verified_by: name }),
        unverify: (r) => api.adminEditMtechProgramme(r.id, { verified_by: '' }),
        done: (resp) => `${esc(resp.programme.degree)} ${esc(resp.programme.specialisation)} saved.${reprocessed(resp)}`, emptyText: 'No M.Tech programmes in the knowledge base.',
      });
      return recordList(box, {
        load: async () => (await api.adminExamCycles()).cycles,
        key: (r) => r.id, titleText: (r) => `${r.exam_id} ${r.cycle}`,
        title: (r) => `${esc(r.exam_id)} ${esc(r.cycle)} <span class="small muted">${esc(r.organiser || '')}</span>`,
        meta: (r) => `Registration ${esc(r.reg_open || '?')} to ${esc(r.reg_close || '?')} · results ${esc(r.result_date || 'not set')} · ${esc(srcLine(r))}${srcLink(r.source_url)}`,
        fields: [{ k: 'exam_dates', label: 'Exam dates' }, { k: 'reg_close', label: 'Registration closes' }, { k: 'fee', label: 'Fee', type: 'number' }],
        verifiedOf: (r) => ({ on: r.verified, by: r.verified_by, at: r.verified_at }),
        save: (r, body) => api.adminEditExamCycle(r.id, body),
        verify: (r, name) => api.adminEditExamCycle(r.id, { verified_by: name }),
        unverify: (r) => api.adminEditExamCycle(r.id, { verified_by: '' }),
        done: (resp) => `${esc(resp.exam_cycle.exam_id)} ${esc(resp.exam_cycle.cycle)} saved.`, emptyText: 'No exam cycles in the knowledge base.',
      });
    };
    panel.querySelectorAll('[data-set]').forEach((b) => b.addEventListener('click', () => show(b.dataset.set)));
    await show('mba-prog');
  }

  // ------------------------------------------------------------------ re-processing log (Overview and System)
  const KIND = { student: 'Student', course: 'Course', rule: 'Rule', system: 'System' };
  const logWhen = (at) => String(at || '').replace('T', ' ').slice(0, 19);
  const logResult = (e) => (e.new_version ? `plan version ${e.old_version} → ${e.new_version}${e.summary ? `. ${plainText(e.summary)}` : ''}`
    : (e.students_reprocessed != null ? `${e.students_reprocessed} plan(s) rebuilt` : ''));
  const logTable = (rows) => `<div class="table-wrap"><table class="table"><tr><th>When (UTC)</th><th>Where</th><th>What</th><th>Result</th></tr>
    ${rows.map((e) => `<tr><td class="small">${esc(logWhen(e.at))}</td><td>${badge(e.source === 'api' ? 'this app' : codeLabel(e.source))}<br/><span class="small">${esc(KIND[e.kind] || codeLabel(e.kind))}: ${esc(e.target)}</span></td>
      <td class="small">${esc(plainText(e.detail))}</td><td class="small">${esc(logResult(e))}${e.validation_passed === false ? ` ${badge('checks failed', 'error')}` : ''}</td></tr>`).join('')}</table></div>`;
  const LOG_CSV = [
    { label: 'When (UTC)', get: (e) => e.at }, { label: 'Source', get: (e) => e.source }, { label: 'Kind', get: (e) => e.kind },
    { label: 'Target', get: (e) => e.target }, { label: 'Detail', get: (e) => e.detail },
    { label: 'Old plan version', get: (e) => e.old_version }, { label: 'New plan version', get: (e) => e.new_version },
    { label: 'Plans rebuilt', get: (e) => e.students_reprocessed }, { label: 'Checks passed', get: (e) => (e.validation_passed == null ? '' : (e.validation_passed ? 'yes' : 'no')) },
    { label: 'Summary', get: (e) => e.summary },
  ];

  // ------------------------------------------------------------------ System
  async function loadSystem(panel, msg = '') {
    panel.innerHTML = `${msg}
      <h3>Re-processing log</h3>
      <div class="filters"><button class="btn btn-outline btn-sm" id="sy-log-refresh">Refresh</button><button class="btn btn-outline btn-sm" id="sy-log-csv" disabled>Export CSV</button></div>
      <div id="sy-log">${loading('Loading the log...')}</div>
      <h3>Reset to the original seed</h3>
      <div id="sy-reset">${loading('Counting what a reset would remove...')}</div>`;
    let rows = [];
    async function log() {
      const box = $('sy-log');
      try {
        const d = await api.adminReprocessLog(60);
        rows = d.recent || [];
        $('sy-log-csv').disabled = !rows.length;
        $('sy-log-csv').textContent = `Export CSV (${rows.length})`;
        box.innerHTML = `<p class="small muted">Latest ${rows.length} of up to 60 kept in memory since the last start · background worker for database edits ${d.worker_running ? 'running' : 'not running'} (checks every ${esc(d.poll_seconds)} s) · database ${d.db_available ? 'connected' : 'not reachable'}</p>
          ${rows.length ? logTable(rows) : empty('No edits since the last start or reset.')}
          ${(d.db_queue || []).length ? `<details class="more-dd"><summary>Database edit queue (latest ${d.db_queue.length})</summary><div class="more-body"><div class="table-wrap"><table class="table"><tr><th>#</th><th>What</th><th>Action</th><th>Status</th><th>Result</th></tr>${d.db_queue.map((q) => `<tr><td>${esc(q.event_id)}</td><td>${esc(codeLabel(q.entity_type))}</td><td>${esc(q.action)}</td><td>${badge(q.status)}</td><td class="small">${esc(q.result || '')}</td></tr>`).join('')}</table></div></div></details>` : ''}`;
      } catch (err) { box.innerHTML = errorBox(err); }
    }
    async function resetBox() {
      const box = $('sy-reset');
      const [ov, ad, lg] = await Promise.allSettled([api.adminOverview(), api.adminAddedCourses(), api.adminReprocessLog(60)]);
      const o = ov.status === 'fulfilled' ? ov.value : null;
      const lost = [];
      if (o) {
        const rc = (o.database || {}).row_counts || {};
        lost.push(`${o.memory.students_loaded} loaded student profile(s) go back to their seed values, and the ${o.memory.plans} plan(s) built since the last start are discarded.`);
        if (rc['plan.plan'] != null) lost.push(`${rc['plan.plan']} stored plan version(s) in the database are replaced by the seed.`);
        if (rc['student.skill_evidence'] != null) lost.push(`All score edits and new results: ${rc['student.skill_evidence']} score row(s) are reloaded from the seed.`);
        if (rc['student.student'] != null) lost.push(`Profiles created on this server are removed (${rc['student.student']} profile row(s) now, ${o.profiles.total_profiles ?? 'the sample'} after the reset).`);
      } else {
        lost.push('Every student profile, score and plan goes back to the seed.');
      }
      if (ad.status === 'fulfilled') lost.push(ad.value.added.length ? `${ad.value.added.length} course(s) added here are removed.` : 'No added courses to remove.');
      lost.push('Course and rule edits are undone, and so are faculty, MBA and M.Tech edits, including rows marked verified.');
      lost.push('Core to Core submissions and mentor reviews, M.Tech mock results and pending plan proposals are cleared.');
      if (lg.status === 'fulfilled') lost.push(`The re-processing log (${lg.value.recent.length} entr${lg.value.recent.length === 1 ? 'y' : 'ies'}) is kept until the server restarts; a reset entry is added.`);
      box.innerHTML = `<div class="card admin-danger">
        <p><strong>This drops the database, reloads the seed and clears everything in memory. It cannot be undone.</strong></p>
        <ul class="small admin-affected">${lost.map((t) => `<li>${esc(t)}</li>`).join('')}</ul>
        ${o ? '' : `<div class="alert alert-warning small">The current counts could not be loaded: ${esc(ov.reason.message)}</div>`}
        <div class="form-group" style="max-width:320px;margin-top:10px;"><label for="sy-confirm">Type RESET to confirm</label><input id="sy-confirm" class="inline-input" autocomplete="off" spellcheck="false" /></div>
        <div class="filters"><button class="btn btn-danger" id="sy-reset-btn" disabled>Reset everything</button></div></div>`;
      $('sy-confirm').addEventListener('input', () => { $('sy-reset-btn').disabled = $('sy-confirm').value.trim() !== 'RESET'; });
      $('sy-reset-btn').addEventListener('click', async (ev) => {
        if ($('sy-confirm').value.trim() !== 'RESET') return;
        ev.target.disabled = true; $('sy-confirm').disabled = true;
        ev.target.textContent = 'Resetting...';
        try {
          const r = await api.adminReset();
          state.profile = null;
          ['overview', 'students', 'courses', 'rules'].forEach((t) => loaded.delete(t)); openId = null;
          const ok = !r.database.attempted || r.database.ok;
          await loadSystem(panel, `<div class="alert alert-${ok ? 'success' : 'warning'}"><strong>${ok ? 'Reset complete.' : 'Memory reset; the database reload had a problem.'}</strong> ${esc(r.students_in_seed)} sample profiles available. Database: ${esc(r.database.detail)}</div>`);
        } catch (err) { ev.target.disabled = false; $('sy-confirm').disabled = false; ev.target.textContent = 'Reset everything'; box.insertAdjacentHTML('afterbegin', errorBox(err)); }
      });
    }
    $('sy-log-refresh').addEventListener('click', () => { $('sy-log').innerHTML = loading('Loading the log...'); log(); });
    $('sy-log-csv').addEventListener('click', () => downloadCsv(`reprocess-log-${new Date().toISOString().slice(0, 10)}.csv`, toCsv(LOG_CSV, rows)));
    log(); resetBox().catch((err) => { $('sy-reset').innerHTML = errorBox(err); });
  }

  renderAuth();
  activate(readTab() || 'overview');
}
