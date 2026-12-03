import { api } from '../api/client.js';
import { esc, badge, skill, needStudent, errorBox, md } from '../ui.js';

export function renderDiagnostic(container, state) {
  if (!state.studentId) return needStudent(container);
  container.innerHTML = `
    <div class="screen-card">
      <div class="screen-header"><h2>Check my level</h2>
        <p class="subtitle">5 to 8 short questions, one at a time. Get one right and the next is a bit harder; get one wrong and it is a bit easier. Your past results set the starting point.</p></div>
      <div class="filters"><button class="btn btn-primary btn-lg" id="dg-start">Start</button></div>
      <div id="dg-body"></div>
    </div>`;
  const body = document.getElementById('dg-body');
  document.getElementById('dg-start').addEventListener('click', async () => {
    const btn = document.getElementById('dg-start');
    btn.textContent = 'Start again';  // a restart is possible, but no longer the main action
    btn.className = 'btn btn-outline btn-sm';
    try { await api.startDiagnostic(state.studentId); next(); } catch (err) { body.innerHTML = errorBox(err); }
  });

  async function next(lastFeedback = '') {
    body.innerHTML = '<div class="loading-state">Selecting the next question...</div>';
    try {
      const d = await api.nextDiagnostic(state.studentId);
      const st = d.state; const pr = d.prior || {};
      const priorBox = `<details class="small muted" style="margin:8px 0;"><summary>Where does it start, and why?</summary>
        <div style="margin-top:4px;">Starting difficulty ${pr.start_difficulty} out of 100, ${(pr.used || []).length ? `based on your past results in ${pr.used.map((u) => skill(u.skill_id)).join(', ')}` : 'because there are no past test results yet'}. Self-ratings are not used.
        ${(d.uncovered_skills || []).length ? `<br/>No questions exist yet for: ${d.uncovered_skills.map(skill).join(', ')}, so they are not tested here.` : ''}</div></details>`;
      if (d.complete) {
        body.innerHTML = `${lastFeedback}${priorBox}<div class="alert alert-success"><strong>All done.</strong> You answered ${st.answers_count} questions. Your plan has been updated with these results.</div>
          <div class="filters"><a class="btn btn-primary" href="#plan">See my plan</a><a class="btn btn-outline" href="#progress">My progress</a></div>`;
        return;
      }
      const ex = d.exercise;
      body.innerHTML = `${lastFeedback}${priorBox}
        <div class="card"><div class="progress" style="margin-bottom:10px;" aria-label="Diagnostic progress"><span style="width:${Math.round(100 * st.answers_count / st.max_items)}%"></span></div>
          <div class="pill-row">${badge(`Question ${st.answers_count + 1}`, 'info')} <span class="chip">${skill(ex.skill_id)}</span></div>
          <p style="margin:12px 0;font-size:1.02rem;">${esc(ex.question_text)}</p>
          ${ex.options.map((o) => `<label class="option"><input type="radio" name="dg-opt" value="${esc(o)}"> <span>${esc(o)}</span></label>`).join('')}
          <div class="filters"><button class="btn btn-primary" id="dg-submit">Submit answer</button></div></div>`;
      document.getElementById('dg-submit').addEventListener('click', async () => {
        const sel = body.querySelector('input[name="dg-opt"]:checked');
        if (!sel) return;
        try {
          const r = await api.answerDiagnostic(state.studentId, ex.exercise_id, ex.skill_id, sel.value);
          const fb = `<div class="alert ${r.is_correct ? 'alert-success' : 'alert-error'} small">${r.is_correct ? 'Correct - the next question is harder.' : 'Incorrect - the next question is easier.'} ${r.feedback && !/^(correct|incorrect)\.?$/i.test(r.feedback.trim()) ? esc(r.feedback) : ''}
            ${r.replanned ? `<br/><strong>Your plan was updated (version ${r.replanned.version}).</strong><br/>${md(r.replanned.what_changed_and_why || '')}` : ''}</div>`;
          next(fb);
        } catch (err) { body.insertAdjacentHTML('beforeend', errorBox(err)); }
      });
    } catch (err) { body.innerHTML = errorBox(err); }
  }
}
