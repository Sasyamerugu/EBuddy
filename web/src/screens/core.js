import { api } from '../api/client.js';
import { esc, badge, skill, needStudent, errorBox, link, pageHeader, section, tabs, wireTabs, empty, ring, doneBtn, doneScope, more, plainText } from '../ui.js';

const pct = (x) => Math.round((Number(x) || 0) * 100);

function gateCard(g, areaName) {
  const fs = Object.entries(g.foundation_skills_details || {});
  const crit = [
    { name: 'Basic skills tested at level 75 or more', met: g.foundation_skills_met, detail: `${fs.filter(([, d]) => d.passed).length} of ${fs.length}` },
    { name: 'Two small research tasks scored 60+ by a mentor', met: g.taster_tasks_met, detail: `${g.taster_tasks_completed} of 2` },
    { name: 'One paper summary scored 60+ by a mentor', met: g.paper_summary_met, detail: g.paper_summary_met ? 'done' : '0 of 1' }
  ];
  const done = crit.filter((c) => c.met).length;
  return `<div class="card gate">
    <div class="ledger">${ring(100 * done / 3, 'criteria met', 104)}
      <div><div class="eyebrow">Readiness gate · ${esc(areaName)}</div>
        <h3>${g.passed ? 'Ready to approach a professor' : 'Not ready to approach a professor yet'}</h3>
        <p class="small muted">Three things are needed. Written work counts once a mentor has scored it.</p></div></div>
    <div class="criteria" style="margin-top:12px;">${crit.map((c) => `<div class="criterion"><span>${c.met ? '✓' : '○'} ${esc(c.name)}</span><span>${esc(c.detail)} ${c.met ? badge('met', 'success') : badge('open', 'warning')}</span></div>`).join('')}</div>
    ${fs.length ? `<div style="margin-top:12px;">${fs.map(([sid, d]) => `<div class="skill-row">
        <div class="name">${skill(sid)}</div>
        <div><div class="bar"><span style="width:${Math.min(100, d.current_level)}%"></span><i style="left:${Math.min(100, d.required_level)}%"></i></div>
          <div class="nums"><span>level ${d.current_level}</span><span>required ${d.required_level}</span></div></div>
        <div>${d.passed ? badge('met', 'success') : (d.has_tested_evidence ? badge('below target', 'warning') : badge('no assessed evidence', 'neutral'))}</div></div>`).join('')}</div>` : ''}
    ${(g.reasons || []).length ? `<details style="margin-top:10px;"><summary class="small">What is missing (${g.reasons.length})</summary><ul style="margin:6px 0 0 18px;">${g.reasons.map((r) => `<li class="small">${esc(plainText(r))}</li>`).join('')}</ul></details>` : ''}
  </div>`;
}

// "Projects" dropdown under a professor (additive): their research projects from the institute project lists.
const ROLE = { PI: 'Principal investigator', 'Co-PI': 'Co-investigator', team: 'Team member', unspecified: '' };
const projectsDropdown = (list) => {
  if (!list || !list.length) return '';
  return `<details class="fac-projects"><summary>Projects (${list.length})</summary>
    <ul class="proj-list">${list.map((p) => `<li>
      <div class="proj-title">${esc(p.title)}</div>
      <div class="pill-row small" style="margin-top:4px;">
        ${p.start_year ? `<span class="chip">${p.start_year}${p.end_year && p.end_year !== p.start_year ? `–${p.end_year}` : ''}</span>` : ''}
        ${ROLE[p.role] ? `<span class="chip">${esc(ROLE[p.role])}</span>` : ''}
        ${p.funding_agency ? `<span class="chip">${esc(p.funding_agency)}</span>` : ''}
        ${p.grant_lakhs != null ? `<span class="chip">₹${p.grant_lakhs} lakh${p.amount_suspect ? ' (may be misread)' : ''}</span>` : ''}
        ${p.source_confidence === 'official_primary' ? badge('institute list', 'info') : badge('compiled, not verified', 'warning')}
      </div>
      ${p.summary && p.detail_level !== 'title_only' ? `<details class="small" style="margin-top:4px;"><summary>About this project</summary><p style="margin-top:4px;">${esc(p.summary)}</p></details>` : ''}
    </li>`).join('')}</ul></details>`;
};

const facultyCard = (m, projects) => `<div class="card fac">
  <div class="flex-between"><div><strong>${esc(m.name)}</strong><div class="small muted">${esc(m.department)} · ${m.takes_ug_students === 'yes' ? 'takes UG students' : 'UG mentoring not stated'}</div></div>
    <div class="fac-score" title="match score">${pct(m.match_score)}<span>%</span></div></div>
  <div class="pill-row" style="margin:8px 0;">${(m.overlapping_areas || []).map((a) => `<span class="chip">${esc(a.replace('AREA_', '').replace(/_/g, ' ').toLowerCase())}</span>`).join('')}</div>
  <div class="fac-break">${Object.entries(m.score_breakdown || {}).map(([k, v]) => `<div><span>${esc(k.replace(/_/g, ' '))}</span><div class="progress"><span style="width:${pct(v)}%"></span></div></div>`).join('')}</div>
  <p class="small" style="margin-top:8px;">${esc(m.match_reason)}</p>
  ${projectsDropdown(projects)}
</div>`;

const taskCard = (t, subs) => {
  const mine = subs.filter((s) => s.ref_id === t.id);
  const last = mine[mine.length - 1];
  return `<div class="q-card" data-task="${esc(t.id)}">
    <div class="pill-row"><span class="chip">${esc(t.kind.replace(/_/g, ' '))}</span><span class="chip">~${t.est_minutes} min</span>
      ${last ? (last.status === 'reviewed' ? badge(`reviewed: ${last.score} by ${last.reviewer}`, last.score >= 60 ? 'success' : 'warning') : badge('awaiting mentor review', 'info')) : ''}</div>
    <p class="stem">${esc(t.prompt)}</p>
    <details><summary class="small">Rubric the mentor will use</summary><p class="small muted" style="margin-top:4px;">${esc(t.rubric)}</p></details>
    <textarea rows="4" style="width:100%;margin-top:8px;" placeholder="Your answer (a mentor scores it against the rubric)" aria-label="Answer for ${esc(t.id)}"></textarea>
    <div class="filters"><button class="btn btn-primary btn-sm" data-submit-task="${esc(t.id)}">Submit for review</button><span class="small muted" data-task-msg></span></div>
  </div>`;
};

export function renderCore(container, state) {
  if (!state.studentId) return needStudent(container);
  container.innerHTML = '<div class="screen-card"><div class="loading-state">Loading the Core to Core pathway…</div></div>';
  let areaId = null;
  load();

  async function load(flash = '') {
    try {
      const sid = state.studentId;
      const areas = await api.researchAreas(sid);
      areaId = areaId || areas.default_area_id;
      const area = areas.areas.find((a) => a.area_id === areaId) || areas.areas[0] || { name: areaId, area_id: areaId };
      const [gate, fac, tasks, prog, papers, ind, wk] = await Promise.all([
        api.readinessGate(sid, areaId), api.facultyMatches(sid, areaId), api.tasterTasks(sid, areaId), api.coreProgress(sid),
        api.papers(sid, areaId), api.industryRoadmap(sid), api.weeklyFocus(sid).catch(() => null)
      ]);
      // professors' projects for the "Projects" dropdowns; the screen works without them if this call fails
      const projectMap = (fac.matches || []).length
        ? await api.facultyProjects(sid, fac.matches.map((m) => m.faculty_id)).then((r) => r.projects || {}).catch(() => ({})) : {};
      const subs = prog.submissions || [];
      const pending = subs.filter((s) => s.status === 'awaiting_review');

      const research = `
        <div class="filters"><label for="cc-area" class="small muted">Research area</label>
          <select id="cc-area">${areas.areas.map((a) => `<option value="${esc(a.area_id)}" ${a.area_id === areaId ? 'selected' : ''}>${esc(a.name)}${a.taster_tasks ? '' : ' (no taster tasks yet)'}</option>`).join('')}</select></div>
        ${area.description ? `<p class="small muted" style="margin-bottom:10px;">${esc(area.description)}</p>` : ''}
        ${gateCard(gate, area.name)}

        ${section('Faculty who work in this area', `
          <details class="alert alert-warning small"><summary><strong>Check before you write to anyone</strong> <span class="chev" aria-hidden="true">▾</span></summary><div style="margin-top:4px;">Faculty names and areas come from the institute directory, but lab names, e-mail addresses and profile URLs in this dataset follow a generated pattern and are not shown. Confirm details in the official Institute faculty directory before writing to anyone.</div></details>
          ${(fac.matches || []).length ? `<div class="grid-2">${fac.matches.map((m) => facultyCard(m, projectMap[m.faculty_id])).join('')}</div>` : empty('No faculty match for this area.')}`, 'ranked deterministically: area, skill fit, UG availability, publications')}

        ${section('Taster tasks', (tasks.tasks || []).length ? tasks.tasks.map((t) => taskCard(t, subs)).join('') : empty(tasks.note || 'No taster task for this area yet.'), 'two scored ≥ 60 are needed')}

        ${section('Guided paper reading', `
          <p class="small muted" style="margin-bottom:8px;">${esc(papers.note)}</p>
          <div class="filters"><select id="cc-paper">${papers.papers.map((p) => `<option value="${esc(p.paper_id)}">${p.open_access ? '● ' : '○ '}${esc(p.title.slice(0, 90))} (${p.year})</option>`).join('')}</select>
            <button class="btn btn-outline btn-sm" id="cc-open-paper">Open paper</button></div>
          <div id="cc-paper-body">${papers.papers.length ? '' : empty('No paper in the library for this area.')}</div>`, '● open access · ○ abstract only')}

        ${section('Mentor review', `
          ${more('<span class="small muted">A mentor or faculty member scores written work against the rubric. Each review records the reviewer&rsquo;s name, and only reviewed scores count towards the gate. Needs admin access when the server sets an admin token.</span>', 'How review works')}
          ${pending.length ? pending.map((s) => `<div class="card" style="margin-bottom:8px;" data-review="${esc(s.submission_id)}">
              <div class="pill-row">${badge(s.kind.replace('_', ' '), 'info')}<span class="small muted">${s.word_count} words · ${esc(s.submitted_at.slice(0, 16).replace('T', ' '))}</span></div>
              <div class="small" style="margin:6px 0;"><strong>${esc(s.title)}</strong></div>
              <blockquote class="small quote">${esc(s.text)}</blockquote>
              <div class="filters"><input type="number" min="0" max="100" placeholder="Score" class="inline-input" style="width:90px;" data-score aria-label="Score">
                <input placeholder="Reviewer name" class="inline-input" data-reviewer aria-label="Reviewer name">
                <button class="btn btn-primary btn-sm" data-do-review>Save review</button></div><div class="small" data-review-msg></div></div>`).join('')
            : empty('Nothing is waiting for review.')}
          ${subs.filter((s) => s.status === 'reviewed').length ? `<details style="margin-top:8px;"><summary class="small">Reviewed work (${subs.filter((s) => s.status === 'reviewed').length})</summary>
            <table class="table" style="margin-top:6px;"><tbody>${subs.filter((s) => s.status === 'reviewed').map((s) => `<tr><td>${esc(s.kind.replace('_', ' '))}</td><td class="small">${esc(s.title)}</td><td>${s.score}</td><td class="small">${esc(s.reviewer)}</td></tr>`).join('')}</tbody></table></details>` : ''}`)}`;

      const indGroups = [
        ['GATE preparation', ind.gate_preparation_phases], ['Design and simulation tools', ind.simulation_and_design_tools],
        ['Project clubs and competitions', ind.project_clubs_and_competitions], ['Core internships and PSUs', ind.core_internships_and_psus]
      ];
      const industry = `
        <div class="card"><div class="eyebrow">${esc(ind.track)}</div><p style="margin-top:4px;">${esc(ind.summary)}</p></div>
        ${indGroups.map(([title, items]) => section(title, (items || []).length ? `<div class="grid-2">${items.map((m) => `<div class="card${doneScope(`ind:${m.name}`)}">
            <div class="done-row"><strong class="done-title">${esc(m.name)}</strong>${doneBtn(`ind:${m.name}`, m.name)}</div><div class="pill-row" style="margin:6px 0;"><span class="chip">${esc(m.kind.replace('_', ' '))}</span><span class="chip">${esc(m.typical_timing)}</span></div>
            ${m.source_url ? `<div class="small">${link(m.source_url, 'Official source')}</div>` : ''}</div>`).join('')}</div>` : empty('Nothing listed for this branch yet.'))).join('')}`;

      const week = wk ? `
        <div class="stat-row" style="margin-top:0;">
          <div class="stat"><div class="label">Week</div><div class="value">${wk.week_number}</div><div class="sub">${esc(wk.week_type)} · starts ${esc(wk.week_start)}</div></div>
          <div class="stat"><div class="label">Study budget</div><div class="value">${wk.budget_hours} h</div><div class="sub">calendar factor ${wk.calendar_factor}</div></div>
          <div class="stat"><div class="label">CGPA protection</div><div class="value">${wk.cgpa_protection_active ? 'On' : 'Off'}</div><div class="sub">${esc(wk.cgpa_protection_reason)}</div></div>
        </div>
        ${section('Focus this week', (wk.focus_items || []).map((f) => `<div class="card${doneScope(`focus:${wk.week_number}:${f.title}`)}" style="margin-bottom:8px;"><div class="flex-between"><strong class="done-title">${esc(f.title)}</strong><span class="pill-row"><span class="chip">${f.suggested_hours} h</span>${doneBtn(`focus:${wk.week_number}:${f.title}`, f.title)}</span></div>
          <div class="small" style="margin-top:4px;">${esc(f.activity)}</div>${more(`<span class="small muted">${esc(f.why)}</span>`, 'Why?')}</div>`).join('') || empty('No focus items this week.'), 'weekly goals and hours, never times of day')}` : empty('Weekly focus is not available.');

      container.innerHTML = `
        ${pageHeader({
          eyebrow: 'Pathway · Core to Core',
          title: 'Stay core: research or industry',
          subtitle: 'Two ways to stay in your field: research (get ready to work with a professor) or industry (GATE, tools and core internships).',
          actions: '<a class="btn btn-outline" href="#pathways">All pathways</a>'
        })}
        ${flash}
        ${tabs('core', [
          { id: 'research', label: 'Research', html: research },
          { id: 'industry', label: 'Industry', html: industry },
          { id: 'week', label: 'This week', html: week }
        ])}`;
      wireTabs(container);

      document.getElementById('cc-area').addEventListener('change', (e) => { areaId = e.target.value; load(); });
      container.querySelectorAll('[data-submit-task]').forEach((b) => b.addEventListener('click', async () => {
        const card = b.closest('[data-task]'); const text = card.querySelector('textarea').value.trim();
        const msg = card.querySelector('[data-task-msg]');
        if (!text) { msg.textContent = 'Write your answer first.'; return; }
        b.disabled = true;
        try { const r = await api.submitTaster(sid, b.dataset.submitTask, text); await load(`<div class="alert alert-success">${esc(r.message)}</div>`); }
        catch (err) { msg.innerHTML = errorBox(err); b.disabled = false; }
      }));
      container.querySelectorAll('[data-review]').forEach((card) => card.querySelector('[data-do-review]').addEventListener('click', async (ev) => {
        const score = parseFloat(card.querySelector('[data-score]').value); const reviewer = card.querySelector('[data-reviewer]').value.trim();
        const msg = card.querySelector('[data-review-msg]');
        if (Number.isNaN(score) || !reviewer) { msg.textContent = 'Enter a score (0-100) and the reviewer\'s name.'; return; }
        ev.target.disabled = true;
        try { await api.reviewSubmission(sid, card.dataset.review, score, reviewer); await load('<div class="alert alert-success">Review saved. The readiness gate has been re-evaluated.</div>'); }
        catch (err) { msg.innerHTML = errorBox(err); ev.target.disabled = false; }
      }));
      const openPaper = document.getElementById('cc-open-paper');
      if (openPaper) openPaper.addEventListener('click', () => showPaper(document.getElementById('cc-paper').value));
    } catch (err) { container.innerHTML = errorBox(err); }
  }

  async function showPaper(paperId) {
    const box = document.getElementById('cc-paper-body');
    box.innerHTML = '<div class="loading-state">Opening paper…</div>';
    try {
      const p = await api.paper(state.studentId, paperId);
      box.innerHTML = `<div class="card paper">
        <div class="pill-row">${p.open_access ? badge('open access', 'success') : badge('abstract only (not open access)', 'neutral')}<span class="chip">${esc(p.venue)} · ${p.year}</span></div>
        <h3 style="margin:8px 0 4px;">${esc(p.title)}</h3>
        <div class="small">${link(p.doi_or_url, 'DOI / publisher page')}</div>
        ${section('Sections', p.annotated_sections.map((s) => `<blockquote class="quote small">${esc(s.text_snippet)}<footer class="muted">${esc(s.citation)}</footer>${s.notice ? `<div class="muted">${esc(s.notice)}</div>` : ''}</blockquote>`).join(''))}
        ${p.glossary.length ? section('Glossary', `<dl class="gloss">${p.glossary.map((g) => `<dt>${esc(g.term)}</dt><dd class="small">${esc(g.definition)}</dd>`).join('')}</dl>`) : ''}
        ${p.required_skills.length ? section('Skills this paper assumes', `<div class="pill-row">${p.required_skills.map((s) => `<span class="chip">${skill(s.skill_id)} ≥ ${s.required_level}</span>`).join('')}</div>`) : ''}
        ${section('Comprehension self-check', `<p class="small muted" style="margin-bottom:8px;">Generic team-written questions: graded against their key, recorded as a self-check, and never counted towards the gate.</p>
          ${p.comprehension_quiz.map((q) => `<div class="q-card"><p class="stem">${esc(q.question)}</p>
            ${q.options.map((o) => `<label class="option"><input type="radio" name="${esc(q.question_id)}" value="${esc(o.slice(0, 1))}"> <span>${esc(o)}</span></label>`).join('')}</div>`).join('')}
          <div class="filters"><button class="btn btn-outline btn-sm" id="pp-check">Check my answers</button><span class="small" id="pp-check-msg"></span></div>`)}
        ${section('Summary for mentor review', `<textarea id="pp-summary" rows="5" style="width:100%;" placeholder="In your own words: the problem, the method, the main result, one limitation."></textarea>
          <div class="filters"><button class="btn btn-primary btn-sm" id="pp-submit">Submit summary for review</button><span class="small" id="pp-sum-msg"></span></div>`, 'counts towards the gate once scored ≥ 60')}
      </div>`;
      document.getElementById('pp-check').addEventListener('click', async () => {
        const answers = {};
        p.comprehension_quiz.forEach((q) => { const sel = box.querySelector(`input[name="${CSS.escape(q.question_id)}"]:checked`); if (sel) answers[q.question_id] = sel.value; });
        const msg = document.getElementById('pp-check-msg');
        if (Object.keys(answers).length < p.comprehension_quiz.length) { msg.textContent = 'Answer every question first.'; return; }
        try { const r = await api.paperQuiz(state.studentId, paperId, answers); msg.innerHTML = `${r.correct} of ${r.total} correct (${r.score}%). <span class="muted">${esc(r.feedback)}</span>`; }
        catch (err) { msg.innerHTML = errorBox(err); }
      });
      document.getElementById('pp-submit').addEventListener('click', async (ev) => {
        const text = document.getElementById('pp-summary').value.trim(); const msg = document.getElementById('pp-sum-msg');
        if (!text) { msg.textContent = 'Write the summary first.'; return; }
        ev.target.disabled = true;
        try { await api.paperSummary(state.studentId, paperId, text); await load('<div class="alert alert-success">Summary submitted for mentor review. It appears under Mentor review.</div>'); }
        catch (err) { msg.innerHTML = errorBox(err); ev.target.disabled = false; }
      });
    } catch (err) { box.innerHTML = errorBox(err); }
  }
}
