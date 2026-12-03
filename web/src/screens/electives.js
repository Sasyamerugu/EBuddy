import { api } from '../api/client.js';
import { plural, esc, badge, needStudent, errorBox, link, md, pageHeader, section, empty } from '../ui.js';

const courseCard = (c, kind, inPlan = new Set()) => `<article class="course-tile">
  <div class="pill-row"><span class="code">${esc(c.course_code || c.course_id)}</span>${c.credits != null ? `<span class="chip">${c.credits} credits</span>` : ''}
    ${c.semester ? `<span class="chip">Semester ${c.semester}</span>` : ''}${kind === 'rec' ? badge('good fit', 'success') : ''}${inPlan.has(c.course_id) || inPlan.has(c.course_code) ? badge('already in your plan', 'info') : ''}</div>
  <h4>${esc(c.title)}</h4>
  ${(c.matched_skills || []).length || (c.matched_terms || []).length ? `<div class="small muted">Matches: ${esc([...(c.matched_skills || []), ...(c.matched_terms || [])].slice(0, 5).join(', '))}</div>` : ''}
  ${(c.missing_prerequisites || []).length ? `<div class="small" style="color:var(--color-warning);">Needs first: ${esc(c.missing_prerequisites.join(', '))}</div>` : ''}
  ${c.primary_resource && c.primary_resource.url ? `<div class="res">${link(c.primary_resource.url, c.primary_resource.title)}<div class="small muted">${esc(c.primary_resource.provider || '')}</div></div>` : ''}
</article>`;

export function renderElectives(container, state) {
  if (!state.studentId) return needStudent(container);
  container.innerHTML = '<div class="screen-card"><div class="loading-state">Finding electives that fit you…</div></div>';
  load();

  async function load(query = '') {
    try {
      const [r, planRes] = await Promise.all([api.recommendations(state.studentId, query), api.getPlanV2(state.studentId).catch(() => null)]);
      // courses the plan already has this semester (the planner fills the slots; this screen explains the options)
      const cur = planRes && (planRes.semesters || []).find((s) => s.is_current);
      const inPlan = new Set(cur ? (cur.courses || []).flatMap((it) => [it.course_id, it.display_code]).filter(Boolean) : []);
      const d = r.data; const cb = d.credit_budget || {}; const inp = r.inputs;
      container.innerHTML = `
        ${pageHeader({
          eyebrow: 'Choose electives',
          title: `Electives for Semester ${esc(inp.semester)}`,
          subtitle: 'Suggestions from the courses you can actually take this semester, based on your goal, what you have passed and your credit limit. Tell it what interests you to get better matches.'
        })}

        <form class="card ask-card" id="el-form">
          <label for="el-q">What would you like to focus on? <span class="muted">(optional)</span></label>
          <div class="filters" style="margin:6px 0 0;"><input id="el-q" value="${esc(query)}" placeholder="e.g. machine learning, power electronics, materials for batteries" style="flex:1 1 260px;">
            <button class="btn btn-primary" type="submit">Suggest electives</button></div>
          <div class="small muted" style="margin-top:6px;">Using: ${d.intent && d.intent.source === 'profile_goal' ? `your goal (${esc(inp.goal)})` : `your words ("${esc(d.intent ? d.intent.text : query)}")`}</div>
        </form>

        <div class="stat-row">
          <div class="stat"><div class="label">Room for electives</div><div class="value">${cb.headroom ?? '—'} credits</div><div class="sub">${plural(cb.open_slots ?? 0, 'elective slot')} this semester</div></div>
          <div class="stat"><div class="label">Core courses</div><div class="value">${cb.core_credits ?? '—'} credits</div><div class="sub">${(cb.core_courses || []).length} compulsory courses</div></div>
          <div class="stat"><div class="label">Your credit limit</div><div class="value">${cb.limit ?? '—'}</div><div class="sub">${cb.slot_credit_status === 'sufficient' ? 'enough room for your slots' : esc(cb.slot_credit_status || '')}</div></div>
        </div>

        ${section('Recommended for you', d.recommendations.length ? `<div class="course-grid">${d.recommendations.map((c) => courseCard(c, 'rec', inPlan)).join('')}</div>`
          : `<div class="alert alert-info">Nothing this semester strongly matches ${d.intent && d.intent.source === 'profile_goal' ? 'your goal' : 'what you typed'}. Try describing what you want to focus on above, or look at the other options below.</div>`,
          d.recommendations.length ? plural(d.recommendations.length, 'course') : '')}

        ${d.other_eligible.length ? section('Other electives you can take', `<div class="course-grid">${d.other_eligible.map((c) => courseCard(c, 'other', inPlan)).join('')}</div>`, 'eligible, but not matched to your goal') : ''}
        ${d.future_options.length ? section('Coming up in later semesters', `<div class="course-grid">${d.future_options.map((c) => courseCard(c, 'future')).join('')}</div>`, 'worth keeping in mind') : ''}
        ${(d.rejected || []).length ? `<details class="card details-card"><summary><strong>Courses you cannot take yet (${d.rejected.length})</strong></summary>
          <ul style="margin:8px 0 0 18px;">${d.rejected.map((x) => `<li class="small"><span class="code">${esc(x.course_code || x.course_id)}</span> ${esc(x.title || '')}: ${esc(x.reason || (x.missing_prerequisites || []).join(', ') || 'not eligible')}</li>`).join('')}</ul></details>` : ''}

        <details class="card details-card"><summary><strong>The buddy's explanation</strong> <span class="small muted">tap to read</span> ${r.llm_used ? badge('written by AI', 'info') : badge('written from a template', 'neutral')}</summary>
          <div class="small" style="margin-top:10px;white-space:normal;">${md(r.answer)}</div>
          <p class="small muted" style="margin-top:8px;">Which courses you can take, the credits and the ranking come from the rules and course data. ${r.llm_used ? 'The AI only wrote this text, and it is checked so it cannot name a course outside the list.' : (r.llm_error ? 'No AI model is set up, so a fixed template wrote this text.' : '')}</p>
        </details>`;
      document.getElementById('el-form').addEventListener('submit', (e) => {
        e.preventDefault();
        const q = document.getElementById('el-q').value.trim();  // read before the screen is replaced
        container.innerHTML = '<div class="screen-card"><div class="loading-state">Finding electives that fit you…</div></div>';
        load(q);
      });
    } catch (err) { container.innerHTML = errorBox(err); }
  }
}
