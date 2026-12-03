import { api } from '../api/client.js';
import { esc, badge, needStudent, errorBox, md, plainText } from '../ui.js';

const PRESETS = [
  { id: 'strong_quiz', title: 'I aced a quiz', text: 'Scored 92% on a key skill. Watch practice you no longer need drop away.' },
  { id: 'weak_quiz', title: 'I struggled in a quiz', text: 'Scored 28% on a key skill. Watch a catch-up block appear before the harder topics.' },
  { id: 'course_rejection', title: "I don't want this course", text: 'Drop a suggested elective. The next best option for that slot takes its place.' },
  { id: 'goal_switch', title: 'I want a different goal', text: 'Change goal mid-degree. Your passed courses and results are kept.' }
];
const label = (it) => it.item_type === 'course' && it.course_id ? `${it.course_id} ${it.title || ''}` : (it.title || it.course_id || it.item_id);

export function renderAdapt(container, state) {
  if (!state.studentId) return needStudent(container);
  container.innerHTML = `
    <div class="screen-card">
      <div class="screen-header"><h2>What if…?</h2>
        <p class="subtitle">Pick something that could happen. Your plan is rebuilt and every change comes with a reason.</p></div>
      <div class="card compare-card">
        <div class="compare-head"><div><h3 style="margin:0;">Strong vs weak mid-semester quiz</h3>
          <p class="small muted" style="margin:4px 0 0;">See both outcomes for the same skill side by side before anything changes. Nothing is saved.</p></div>
          <button class="btn btn-primary" id="cmp-run">Compare</button></div>
        <div id="cmp-out"></div>
      </div>
      <h3 style="margin-top:16px;">Or make one thing happen</h3>
      <div class="preset-grid">${PRESETS.map((p) => `<button class="preset-btn" data-preset="${p.id}"><strong>${esc(p.title)}</strong><span class="small">${esc(p.text)}</span></button>`).join('')}</div>
      <details style="margin-top:12px;"><summary class="small">Customise (optional)</summary>
        <div class="filters"><input id="ov-skill" class="inline-input" placeholder="skill id (quiz presets)" /><input id="ov-score" class="inline-input" type="number" min="0" max="100" placeholder="score" />
          <input id="ov-course" class="inline-input" placeholder="course code (rejection)" /><select id="ov-goal" class="inline-input"><option value="">goal (switch): automatic</option></select></div></details>
      <div id="sim-out" style="margin-top:16px;"></div>
    </div>`;
  api.listGoals(state.profile && state.profile.programme_id).then((g) => {
    document.getElementById('ov-goal').insertAdjacentHTML('beforeend', g.goals.filter((x) => !x.legacy).map((x) => `<option value="${x.goal_id}">${esc(x.family)} - ${esc(x.name)}</option>`).join(''));
  }).catch(() => {});

  container.querySelectorAll('.preset-btn').forEach((b) => b.addEventListener('click', () => {
    const body = {};
    const sk = document.getElementById('ov-skill').value.trim(); const sc = document.getElementById('ov-score').value;
    const co = document.getElementById('ov-course').value.trim().toUpperCase(); const go = document.getElementById('ov-goal').value;
    if (sk) body.skill_id = sk; if (sc !== '') body.score = parseFloat(sc); if (co) body.course_id = co; if (go) body.goal_id = go;
    runPreset(b.dataset.preset, body);
  }));

  const cmpList = (rows, sign) => rows.length ? rows.map((x) => `<div class="item-row"><strong>${sign} ${esc(x.item)}</strong> <span class="muted small">Sem ${x.semester ?? '-'}</span><div class="why">${esc(plainText(x.why))}</div></div>`).join('') : '';
  const cmpCol = (b, kind, d) => {
    const good = kind === 'strong';
    const status = good ? (b.meets_target ? badge('meets the goal level', 'success') : badge('closer to the goal level', 'info'))
      : (b.needs_remediation ? badge('catch-up block added', 'warning') : badge('extra practice', 'warning'));
    const changes = cmpList(b.removed, '−') + cmpList(b.added, '+');
    return `<div class="card cmp-col ${good ? 'cmp-strong' : 'cmp-weak'}">
      <div class="cmp-score">${b.score.toFixed(0)}%</div><div class="small muted">${good ? 'Strong' : 'Weak'} quiz in ${esc(d.skill_name)}</div>
      <div style="margin:6px 0;">${status}</div>
      <div class="cmp-stats"><div><span class="muted small">Skill level</span><strong>${d.level_before ?? '-'} → ${b.level_after ?? '-'}</strong></div>
        <div><span class="muted small">Practice and catch-up this semester</span><strong>${b.this_semester.extra_study_hours} h</strong></div>
        <div><span class="muted small">Plan changes</span><strong>${b.added.length} added · ${b.removed.length} removed</strong></div></div>
      <h4 style="margin-top:10px;">What changes</h4>${changes || '<p class="muted small">Nothing changes.</p>'}
      <div class="filters"><button class="btn btn-outline btn-sm" data-apply="${kind}">Apply this result for real</button></div></div>`;
  };

  document.getElementById('cmp-run').addEventListener('click', async () => {
    const out = document.getElementById('cmp-out');
    out.innerHTML = '<div class="loading-state">Building both versions of your plan...</div>';
    const sk = document.getElementById('ov-skill').value.trim();
    try {
      const d = await api.compareQuiz(state.studentId, sk ? { skill_id: sk } : {});
      out.innerHTML = `<p class="small" style="margin-top:10px;">Skill: <strong>${esc(d.skill_name)}</strong> · your level now ${d.level_before ?? 'not assessed'}${d.target_level ? ` · your goal needs ${d.target_level}` : ''} · practice and catch-up now ${d.current_this_semester.extra_study_hours} h this semester</p>
        <div class="cmp-cols">${cmpCol(d.strong, 'strong', d)}${cmpCol(d.weak, 'weak', d)}</div>
        <div class="alert alert-info" style="margin-top:10px;">${esc(d.summary)}</div>
        <p class="small muted">${esc(d.note)}</p>`;
      out.querySelectorAll('button[data-apply]').forEach((b) => b.addEventListener('click', () => {
        const strong = b.dataset.apply === 'strong';
        runPreset(strong ? 'strong_quiz' : 'weak_quiz', { skill_id: d.skill_id, score: strong ? d.strong.score : d.weak.score });
        document.getElementById('sim-out').scrollIntoView({ behavior: 'smooth', block: 'start' });
      }));
    } catch (err) { out.innerHTML = errorBox(err); }
  });

  async function runPreset(preset, body) {
    const out = document.getElementById('sim-out');
    out.innerHTML = '<div class="loading-state">Applying event and re-planning...</div>';
    try {
      const r = await api.runPreset(state.studentId, preset, body);
      const d = r.plan_diff || { added_items: [], removed_items: [], modified_items: [] };
      const ev = r.event;
      const evText = ev.skill_id ? `${esc(ev.skill_name)}: timed quiz ${ev.score}% (strong evidence; level before ${ev.level_before ?? 'no evidence'})`
        : (ev.course_id ? `Rejected ${esc(ev.course_id)} ${esc(ev.title || '')} (Semester ${ev.semester})` : `${esc(ev.from_goal_name)} → ${esc(ev.to_goal_name)}`);
      if (r.preset === 'goal_switch') { state.profile = await api.getOverview(state.studentId); state.refreshPill(); }
      out.innerHTML = `
        <div class="card"><h3>${esc(r.label)}</h3>
          <p><strong>What happened:</strong> ${evText}</p>
          <p class="pill-row" style="margin-top:6px;">${badge('+' + r.diff_counts.added + ' added', 'success')} ${badge('−' + r.diff_counts.removed + ' removed', 'error')} ${badge(r.diff_counts.modified + ' moved or re-timed', 'warning')} <span class="small muted">plan version ${r.old_version} → ${r.new_version}${r.validation.passed ? '' : ' · needs attention'}</span></p>
          <h4 style="margin-top:8px;">Why the plan changed</h4><ul style="margin-left:18px;">${r.why.map((w) => `<li>${esc(plainText(w))}</li>`).join('')}</ul>
          ${r.diff_counts.added + r.diff_counts.removed + r.diff_counts.modified === 0 ? '<div class="alert alert-info">Nothing needed to change: your plan already covered this (for example, a catch-up block was already there). The new result is saved.</div>' : ''}
        </div>
        <div class="diff-cols">
          <div class="card diff-add"><h4>Added (${d.added_items.length})</h4>${d.added_items.map((it) => `<div class="item-row"><strong>${esc(label(it))}</strong> <span class="muted small">Sem ${it.semester_number ?? '-'} • ${esc(it.item_type)}</span><div class="why">${esc(plainText(it.reason.why_this))}</div></div>`).join('') || '<p class="muted">None</p>'}</div>
          <div class="card diff-rem"><h4>Removed (${d.removed_items.length})</h4>${d.removed_items.map((it) => { const w = (r.why_items.find((x) => x.change === 'removed' && x.item === label(it).trim()) || {}).why;
            return `<div class="item-row"><strong>${esc(label(it))}</strong> <span class="muted small">Sem ${it.semester_number ?? '-'} • ${esc(it.item_type)}</span><div class="why">${esc(plainText(w || 'No longer needed.'))}</div></div>`; }).join('') || '<p class="muted">None</p>'}</div>
          <div class="card diff-mod"><h4>Moved or re-timed (${d.modified_items.length})</h4>${d.modified_items.slice(0, 14).map((m) => `<div class="item-row"><strong>${esc(m.label)}</strong><div class="why">${Object.entries(m.changes).map(([k, v]) => `${esc(k)}: ${esc(v[0])} → ${esc(v[1])}`).join('; ')}</div></div>`).join('') || '<p class="muted">None</p>'}</div>
        </div>
        ${r.mismatch_warning ? `<div class="alert alert-warning">${esc(r.mismatch_warning.explanation)}</div>` : ''}
        <div class="filters"><a class="btn btn-primary" href="#plan">See my updated plan</a></div>`;
    } catch (err) { out.innerHTML = errorBox(err); }
  }
}
