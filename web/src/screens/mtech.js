import { api } from '../api/client.js';
import { esc, badge, needStudent, errorBox, link, pageHeader, section, stat, tabs, wireTabs, empty, ring, doneBtn, doneScope, more } from '../ui.js';

const INTERVIEW = {
  EE: { topic: 'REACTIVE_POWER_VOLTAGE_STABILITY', q: 'Explain how reactive power flow affects bus voltage stability in an interconnected transmission network. What is the governing relation, and give one engineering example.' },
  MT: { topic: 'FE_C_PHASE_TRANSFORMATIONS', q: 'Explain how cooling rate decides whether austenite transforms to pearlite, bainite or martensite. Which diagram governs it, and give one industrial example.' }
};
const STATUS_KIND = { eligible: 'success', eligible_later: 'info', ineligible: 'error' };
const CHECK_KIND = { MET: 'success', MISSING: 'warning', NOT_ASSESSED: 'neutral' };
const sampleName = (t) => String(t || '').replace(/^SAMPLE-/, '');

function overview(d) {
  const g = d.weekly_guidance; const hb = g.hours_budget || {};
  return `
    <div class="stat-row" style="margin-top:0;">
      ${stat('Weeks to GATE', d.weeks_remaining, esc(d.weeks_basis))}
      ${stat('This week', `Week ${g.week_number}`, `${esc(g.week_type)} · calendar factor ${g.calendar_factor}`)}
      ${stat('GATE prep this week', `${(hb.gate_prep_hours ?? 0).toFixed(1)} h`, `of ${(hb.calendar_adjusted_total ?? 0).toFixed(1)} h free`)}
      ${stat('Plan template', esc(sampleName(d.template.template_id)), `${d.template.speed_months}-month pace`)}
    </div>
    ${g.cgpa_protection_active ? `<div class="alert alert-warning"><strong>CGPA protection is on.</strong> ${esc(g.trade_off_explanation || '')}</div>` : ''}
    ${d.template.warning ? `<div class="alert alert-warning">${esc(d.template.warning)} ${esc(d.template.best_valid_option || '')}</div>` : ''}
    ${section('Focus this week', (g.weekly_focus_items || []).map((f) => { const dk = `gate:${g.week_number}:${f.topic_name || f.what}`; return `<div class="card${doneScope(dk)}" style="margin-bottom:8px;">
        <div class="flex-between"><strong class="done-title">${esc(sampleName(f.topic_name || f.what))}</strong><span class="pill-row">${f.suggested_hours != null ? `<span class="chip">${f.suggested_hours} h</span>` : ''}${doneBtn(dk, sampleName(f.topic_name || f.what))}</span></div>
        <div class="small" style="margin-top:4px;"><strong>What:</strong> ${esc(sampleName(f.what))}</div>
        ${more(`${f.how ? `<div class="small"><strong>How:</strong> ${esc(f.how)}</div>` : ''}<div class="small muted" style="margin-top:4px;">Why: ${esc(f.why)}</div>`, f.how ? 'How and why' : 'Why?')}</div>`; }).join('') || empty('No GATE focus items this week.'), 'weekly goals and hours, never times of day')}
    ${(d.conflicts || []).length ? section('Clashes to decide on', d.conflicts.map((c) => `<div class="alert ${c.severity === 'high' ? 'alert-warning' : 'alert-info'}">
        <strong>${esc(c.title)}</strong> <span class="small muted">${esc(c.date_window)}</span>
        <ul style="margin:8px 0 0 20px;">${(c.options || []).map((o) => `<li class="small">${esc(o)}</li>`).join('')}</ul>
        ${c.trade_off_description ? `<div class="small" style="margin-top:4px;">${esc(c.trade_off_description)}</div>` : ''}</div>`).join('')) : ''}`;
}

function eligibility(d) {
  const e = d.eligibility;
  return `
    <div class="card"><div class="flex-between"><div><div class="eyebrow">GATE ${esc(d.paper_code)} paper</div>
        <h3 style="margin:4px 0;">${e.status === 'eligible' ? 'Eligible to sit GATE' : (e.status === 'eligible_later' ? `Eligible later${e.when_eligible ? `: ${esc(e.when_eligible)}` : ''}` : 'Not eligible with this paper')}</h3></div>
        ${badge(e.status.replace('_', ' '), STATUS_KIND[e.status] || 'neutral')}</div>
      <p class="small" style="margin-top:8px;">${esc(e.rule_text)}</p>
      ${(e.reasons || []).length ? `<ul style="margin:8px 0 0 20px;">${e.reasons.map((r) => `<li class="small">${esc(r)}</li>`).join('')}</ul>` : ''}
      ${e.best_valid_option ? `<p class="small" style="margin-top:8px;"><strong>Best option:</strong> ${esc(e.best_valid_option)}</p>` : ''}
      <p class="small muted" style="margin-top:8px;">Rule source: ${esc(e.rule_source || 'not stated')}. Confirm in the official GATE brochure.</p></div>
    ${section('Routes after the degree', `<div class="grid-2">${d.routes.map((r) => `<div class="card">
        <div class="flex-between"><strong>${esc(r.label)}</strong>${badge(r.status.replace('_', ' '), STATUS_KIND[r.status] || 'neutral')}</div>
        <ul style="margin:8px 0 0 20px;">${(r.reasons || []).map((x) => `<li class="small">${esc(x)}</li>`).join('')}</ul>
        ${r.best_valid_option ? `<div class="small muted" style="margin-top:4px;">${esc(r.best_valid_option)}</div>` : ''}</div>`).join('')}</div>`, 'from your year, CGPA and backlogs')}`;
}

function studyPlan(d) {
  const t = d.template;
  return `
    ${section('Phases', `<div class="timeline">${t.phases.map((p) => `<div class="tl-sem"><div class="sem-block${doneScope(`gatephase:${p.name}`)}">
        <div class="sem-head"><h4 class="done-title">${esc(p.name)}</h4><span class="pill-row"><span class="chip">${p.duration_weeks} week(s)</span>${doneBtn(`gatephase:${p.name}`, p.name)}</span></div>
        <div class="small">${esc(p.activities)}</div>${more(`<span class="small muted">Checkpoint: ${esc(p.checkpoint)}</span>`, 'Checkpoint')}</div></div>`).join('')}</div>`,
      `${t.weeks_remaining} weeks left · ${t.speed_months}-month template`)}
    ${section('Topic priorities', `<p class="small muted" style="margin-bottom:8px;">${esc(d.topic_note)}</p>
      <div style="overflow-x:auto;"><table class="table"><thead><tr><th>Topic</th><th>Section</th><th>Avg marks</th><th>Priority</th><th>Linked course</th></tr></thead><tbody>
      ${d.topic_priorities.map((p) => `<tr><td>${esc(sampleName(p.topic_name))}</td><td class="small">${esc(p.section)}</td><td>${p.average_weightage}</td>
        <td><div class="progress" style="width:90px;"><span style="width:${Math.min(100, p.priority_score * 7)}%"></span></div><span class="small muted">${p.priority_score}</span></td>
        <td class="small">${p.mapped_course ? `<span class="code">${esc(p.mapped_course)}</span>${p.double_benefit ? ' ' + badge('double benefit', 'success') : ''}` : '—'}</td></tr>`).join('')}</tbody></table></div>`, 'weightage × gap × prerequisites')}`;
}

function mocks(d) {
  const r = d.readiness; const met = r.checklist.filter((c) => c.status === 'MET').length;
  const b = d.score_band;
  return `
    <div class="two-ledgers">
      <div class="card"><h3>Log a full-length mock</h3>
        <p class="small muted">A score band appears after 2 mocks; readiness needs at least 3. Mistake counts feed the conceptual-mistake check.</p>
        <div class="form-grid" style="margin-top:12px;">
          <div class="form-group"><label for="mk-name">Mock name</label><input id="mk-name" placeholder="e.g. Full mock 3" /></div>
          <div class="form-group"><label for="mk-score">GATE score (0-1000)</label><input id="mk-score" type="number" min="0" max="1000" /></div>
          <div class="form-group"><label for="mk-concept">Conceptual mistakes</label><input id="mk-concept" type="number" min="0" value="0" /></div>
          <div class="form-group"><label for="mk-other">Other mistakes</label><input id="mk-other" type="number" min="0" value="0" /></div>
        </div>
        <div class="filters"><button class="btn btn-primary" id="mk-save">Save mock</button><span class="small" id="mk-msg"></span></div>
        ${d.mocks.length ? `<table class="table" style="margin-top:8px;"><thead><tr><th>Mock</th><th>Score</th><th>Mistakes</th></tr></thead><tbody>${d.mocks.map((m) => `<tr><td>${esc(m.name)}</td><td>${m.score}</td><td class="small">${m.concept_mistakes} concept · ${m.other_mistakes} other</td></tr>`).join('')}</tbody></table>` : ''}</div>
      <div class="card"><div class="ledger">${ring(100 * met / r.checklist.length, 'ready', 104)}
          <div><div class="eyebrow">Predicted score band</div>
            ${b ? `<h3>${Math.round(b.min_score)} – ${Math.round(b.max_score)}</h3><p class="small muted">${esc(b.uncertainty_note)}</p>` : `<h3>Not enough mocks yet</h3><p class="small muted">${esc(d.score_band_note)}</p>`}</div></div>
        <div class="criteria" style="margin-top:12px;">${r.checklist.map((c) => `<div class="criterion"><span>${esc(c.criterion)}<div class="small muted">${esc(c.detail)}</div></span>${badge(c.status.replace('_', ' ').toLowerCase(), CHECK_KIND[c.status] || 'neutral')}</div>`).join('')}</div>
        <p class="small" style="margin-top:12px;">${esc(r.summary_recommendation)}</p></div>
    </div>`;
}

function excludedNote(d) {
  const ex = d.excluded_programmes || [];
  if (!ex.length) return '';
  const groups = {};
  ex.forEach((e) => { (groups[e.reason] = groups[e.reason] || []).push(e); });
  return section(`Not eligible (${ex.length})`, Object.entries(groups).map(([reason, list]) => `<div class="alert alert-info">
      <strong>${list.length} programme(s):</strong> ${esc(reason)}
      <details style="margin-top:4px;"><summary class="small">Which ones</summary><div class="small" style="margin-top:4px;">${list.map((e) => esc(`${sampleName(e.institution)} · ${e.degree}`)).join('; ')}</div></details></div>`).join(''),
    'left out of the tiers by the eligibility rules');
}

function shortlist(d) {
  if (!d.shortlist) return `<div class="empty">A shortlist needs a score band, which needs at least 2 logged mocks (Mocks &amp; readiness tab).</div>${excludedNote(d)}`;
  const tier = (name, list, kind) => section(`${name} (${list.length})`, list.length ? `<div class="grid-2">${list.map((p) => `<div class="card">
      <div class="flex-between"><strong>${esc(sampleName(p.institution_name))}</strong>${badge(name, kind)}</div>
      <div class="small">${esc(p.degree)} · ${esc(sampleName(p.specialisation))}</div>
      <div class="small muted" style="margin-top:4px;">Past closing range: ${esc(p.past_closing_range)}</div>
      <div class="small" style="margin-top:4px;">${esc(p.fit_reason)}</div>
      <div class="pill-row" style="margin-top:8px;">${badge('sample data', 'warning')}${p.selection_mode ? `<span class="chip">${esc(p.selection_mode)}</span>` : ''}</div></div>`).join('')}</div>` : empty(`No ${name.toLowerCase()} programme for your band.`));
  return `<div class="alert alert-warning small">Every programme and cut-off below is SAMPLE data (names are prefixed SAMPLE- in the seed). The tiers show how the rule works; they are not a real shortlist.</div>
    ${tier('Target', d.shortlist.target, 'info')}${tier('Safe', d.shortlist.safe, 'success')}${tier('Reach', d.shortlist.reach, 'warning')}${excludedNote(d)}`;
}

function timeline(d) {
  return section('GATE 2027 milestones', `<div class="timeline">${d.milestones.map((m) => `<div class="tl-sem"><div class="sem-block${doneScope(`gatems:${m.event}`)}">
      <div class="sem-head"><h4 class="done-title">${esc(m.event)}</h4><span class="pill-row">${m.verified ? badge('verified', 'success') : badge('not verified', 'warning')}${doneBtn(`gatems:${m.event}`, m.event)}</span></div>
      <div class="small">${esc(m.dates)}</div>${m.source ? `<div class="small muted">Source: ${esc(m.source)}</div>` : ''}</div></div>`).join('')}</div>`,
    'dates as published; confirm on the official site');
}

function interview(d) {
  const q = INTERVIEW[d.paper_code] || INTERVIEW.EE;
  return `<div class="card"><div class="eyebrow">MS(R) / PhD technical interview practice</div>
      <p style="margin:8px 0;" class="stem">${esc(q.q)}</p>
      <textarea id="iv-answer" rows="5" style="width:100%;" placeholder="Type your answer…"></textarea>
      <div class="filters"><button class="btn btn-primary" id="iv-go" data-topic="${q.topic}">Score my answer</button></div>
      <div id="iv-out"></div>
      <p class="small muted">Keyword-based rubric: it checks for technical terms, governing laws, an engineering example and length, not correctness.</p></div>`;
}

function afterResult() {
  return `<div class="card"><h3>Got your GATE result?</h3>
      <p class="small muted">Enter the official score to see realistic options, including MS(R), other institutes and the PSU / core-industry route when the score is below every Target programme.</p>
      <div class="filters"><input id="pr-score" type="number" min="0" max="1000" placeholder="GATE score" class="inline-input" style="width:130px;" aria-label="GATE score">
        <input id="pr-rank" type="number" min="1" placeholder="All-India rank (optional)" class="inline-input" style="width:200px;" aria-label="Rank">
        <button class="btn btn-primary" id="pr-go">Re-plan</button></div><div id="pr-out"></div></div>`;
}

export function renderMTechScreen(container, state) {
  if (!state.studentId) return needStudent(container);
  container.innerHTML = '<div class="screen-card"><div class="loading-state">Loading the M.Tech pathway…</div></div>';
  load();

  async function load(active = 'week', flash = '') {
    try {
      const d = await api.mtech(state.studentId);
      container.innerHTML = `
        ${pageHeader({
          eyebrow: `Pathway · Higher Studies · GATE ${esc(d.paper_code)}`,
          title: 'Core to M.Tech, MS(R) and PhD',
          subtitle: 'GATE preparation that fits around your degree: when you can take it, what to study each week, how your mocks are going, and which programmes fit your score.',
          actions: '<a class="btn btn-outline" href="#pathways">All pathways</a>'
        })}
        <div class="alert alert-warning small"><strong>Sample data.</strong> ${esc(d.data_note)}</div>
        ${flash}
        ${tabs('mtech', [
          { id: 'week', label: 'This week', html: overview(d) },
          { id: 'elig', label: 'Can I take it?', html: eligibility(d) },
          { id: 'plan', label: 'Study plan', html: studyPlan(d) },
          { id: 'mocks', label: `My mocks (${d.mocks.length})`, html: mocks(d) },
          { id: 'short', label: 'Programmes', html: shortlist(d) },
          { id: 'time', label: 'Key dates', html: timeline(d) },
          { id: 'iv', label: 'Interview practice', html: interview(d) },
          { id: 'result', label: 'After the result', html: afterResult() }
        ])}`;
      wireTabs(container);
      const tab = container.querySelector(`.tab[data-tab="${active}"]`); if (tab) tab.click();

      document.getElementById('mk-save').addEventListener('click', async (ev) => {
        const score = parseFloat(document.getElementById('mk-score').value); const msg = document.getElementById('mk-msg');
        if (Number.isNaN(score)) { msg.textContent = 'Enter the mock score.'; return; }
        ev.target.disabled = true;
        try {
          await api.mtechMock(state.studentId, { name: document.getElementById('mk-name').value.trim() || `Full mock ${d.mocks.length + 1}`, score,
            concept_mistakes: parseInt(document.getElementById('mk-concept').value, 10) || 0, other_mistakes: parseInt(document.getElementById('mk-other').value, 10) || 0 });
          await load('mocks', '<div class="alert alert-success">Mock saved. Band, readiness and shortlist were recomputed.</div>');
        } catch (err) { msg.innerHTML = errorBox(err); ev.target.disabled = false; }
      });
      document.getElementById('iv-go').addEventListener('click', async (ev) => {
        const out = document.getElementById('iv-out'); const ans = document.getElementById('iv-answer').value.trim();
        if (!ans) { out.innerHTML = '<p class="small muted">Type an answer first.</p>'; return; }
        ev.target.disabled = true;
        try {
          const r = await api.mtechInterview(state.studentId, ev.target.dataset.topic, ans); const b = r.rubric_breakdown || {};
          out.innerHTML = `<div class="card" style="margin-top:8px;"><div class="ledger">${ring(r.total_score, 'rubric', 88)}<div>
            <div class="criteria">${[['Technical accuracy', b.technical_accuracy], ['Mathematical rigour', b.mathematical_rigor], ['Practical application', b.practical_application], ['Clarity', b.clarity_of_expression]]
              .map(([k, v]) => `<div class="criterion"><span>${k}</span><span>${esc(v)} / 25</span></div>`).join('')}</div></div></div>
            ${(r.feedback || []).length ? `<ul style="margin:8px 0 0 20px;">${r.feedback.map((f) => `<li class="small">${esc(f)}</li>`).join('')}</ul>` : ''}</div>`;
        } catch (err) { out.innerHTML = errorBox(err); }
        ev.target.disabled = false;
      });
      document.getElementById('pr-go').addEventListener('click', async (ev) => {
        const out = document.getElementById('pr-out'); const score = parseFloat(document.getElementById('pr-score').value);
        const rank = parseInt(document.getElementById('pr-rank').value, 10);
        if (Number.isNaN(score)) { out.innerHTML = '<p class="small muted">Enter the GATE score.</p>'; return; }
        ev.target.disabled = true;
        try {
          const r = await api.mtechResult(state.studentId, { score, rank: Number.isNaN(rank) ? null : rank });
          out.innerHTML = `${r.score_below_target_warning ? '<div class="alert alert-warning">This score is below every Target programme on record, so the options below matter.</div>' : '<div class="alert alert-success">At least one Target or Safe programme is within reach of this score.</div>'}
            ${section('Realistic options', (r.alternatives || []).map((a) => `<div class="card" style="margin-bottom:8px;"><strong>${esc(a.title || a.kind || 'Option')}</strong>
              <div class="small">${esc(a.description || '')}</div>
              ${(a.programmes || []).length ? `<ul style="margin:8px 0 0 20px;">${a.programmes.map((x) => `<li class="small">${esc(String(x).replace(/SAMPLE-/g, ''))} ${badge('sample', 'warning')}</li>`).join('')}</ul>` : ''}</div>`).join('') || empty('No alternative listed.'))}
            ${(r.trade_offs || []).length ? section('Trade-offs', `<ul style="margin-left:20px;">${r.trade_offs.map((t) => `<li class="small">${esc(typeof t === 'string' ? t : JSON.stringify(t))}</li>`).join('')}</ul>`) : ''}
            ${(r.eligible_psus || []).length ? section('PSUs that recruit through GATE', `<div class="pill-row">${r.eligible_psus.map((p) => `<span class="chip" title="${esc(p.status || '')}">${esc(sampleName(p.name))}${p.past_cutoff ? ` · past cut-off ${p.past_cutoff}` : ''}</span>`).join('')}</div>`, 'sample data') : ''}`;
        } catch (err) { out.innerHTML = errorBox(err); }
        ev.target.disabled = false;
      });
    } catch (err) { container.innerHTML = errorBox(err); }
  }
}
