import { api } from '../api/client.js';
import { esc, badge, skill, needStudent, errorBox, md } from '../ui.js';
import { buddy, celebrate } from '../buddy.js';

// Skill levels before the level check, kept so the end screen can show what moved.
const levels = (pg) => Object.fromEntries(((pg && pg.proficiency && pg.proficiency.skills) || []).map((s) => [s.skill_id, s]));

function beforeAfterHtml(before, after) {
  const rows = Object.values(after).map((s) => ({ s, b: before[s.skill_id] ? Number(before[s.skill_id].estimated_level) || 0 : 0, a: Number(s.estimated_level) || 0 }));
  const moved = rows.filter((r) => Math.round(r.a) !== Math.round(r.b));
  const show = (moved.length ? moved : rows).sort((x, y) => (y.a - y.b) - (x.a - x.b)).slice(0, 8);
  if (!show.length) return '';
  return `<div class="card" style="margin:12px 0;"><h3 style="margin:0 0 4px;">${moved.length ? 'What moved' : 'Your levels'}</h3>
    <div class="ba-legend"><span><i style="background:color-mix(in oklab, var(--ink) 28%, transparent)"></i>before</span><span><i style="background:var(--glow)"></i>after</span></div>
    <div class="ba-list">${show.map((r) => {
      const d = Math.round(r.a - r.b);
      return `<div class="ba-row"><div class="ba-name">${esc(r.s.skill_name)}</div>
        <div class="ba-bars" title="before ${Math.round(r.b)}, after ${Math.round(r.a)} out of 100"><span class="ba-before" style="width:${Math.min(100, r.b)}%"></span><span class="ba-after" data-w="${Math.min(100, r.a)}"></span></div>
        <div class="ba-delta ${d > 0 ? 'up' : ''}">${d > 0 ? '+' : ''}${d === 0 ? 'same' : d}</div></div>`;
    }).join('')}</div></div>`;
}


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
  let before = {};
  document.getElementById('dg-start').addEventListener('click', async () => {
    const btn = document.getElementById('dg-start');
    btn.textContent = 'Start again';  // a restart is possible, but no longer the main action
    btn.className = 'btn btn-outline btn-sm';
    before = levels(await api.getProgress(state.studentId).catch(() => null));
    try { await api.startDiagnostic(state.studentId); next(); } catch (err) { body.innerHTML = errorBox(err); }
  });

  async function next(lastFeedback = '') {
    body.innerHTML = `${lastFeedback}<div class="loading-state with-buddy">${buddy('think', 44)}<span>Choosing the next question…</span></div>`;
    try {
      const d = await api.nextDiagnostic(state.studentId);
      const st = d.state; const pr = d.prior || {};
      const priorBox = `<details class="small muted" style="margin:8px 0;"><summary>Where does it start, and why?</summary>
        <div style="margin-top:4px;">Starting difficulty ${pr.start_difficulty} out of 100, ${(pr.used || []).length ? `based on your past results in ${pr.used.map((u) => skill(u.skill_id)).join(', ')}` : 'because there are no past test results yet'}. Self-ratings are not used.
        ${(d.uncovered_skills || []).length ? `<br/>No questions exist yet for: ${d.uncovered_skills.map(skill).join(', ')}, so they are not tested here.` : ''}</div></details>`;
      if (d.complete) {
        const after = levels(await api.getProgress(state.studentId).catch(() => null));
        const ups = Object.values(after).filter((x) => before[x.skill_id] && Math.round(x.estimated_level) > Math.round(before[x.skill_id].estimated_level)).length;
        body.innerHTML = `${lastFeedback}${priorBox}<div class="alert alert-success"><strong>All done.</strong> You answered ${st.answers_count} questions. Your plan has been updated with these results.</div>
          ${Object.keys(before).length ? beforeAfterHtml(before, after) : ''}
          <div class="filters"><a class="btn btn-primary" href="#plan">See my plan</a><a class="btn btn-outline" href="#progress">My progress</a></div>`;
        requestAnimationFrame(() => requestAnimationFrame(() => body.querySelectorAll('.ba-after').forEach((b) => { b.style.width = `${b.dataset.w}%`; })));
        celebrate({ title: 'Level check done!', confetti: ups > 0, text: ups ? `${ups === 1 ? '1 skill' : `${ups} skills`} went up. Your plan now uses your real level.` : 'Your plan now uses your real level, not just your course list.' });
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
