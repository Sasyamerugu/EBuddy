import { esc, needStudent } from '../ui.js';

// Reads a fetch response; on an error status it throws the server's message, so the screen shows an error
// instead of rendering "undefined" (or crashing on a missing field).
async function readJSON(res) {
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof body.detail === 'string' ? body.detail : `Request failed (HTTP ${res.status})`);
  return body;
}
const errorHtml = (err) => `<div class="alert alert-error">${esc(err && err.message ? err.message : err)}</div>`;

export function renderMBA(container, state, navigate) {
  // Uses the selected student's real profile; it used to fall back to an invented id with CGPA 8.0, Year 3, Sem 6.
  if (!state.studentId) { needStudent(container); return; }
  const studentId = state.studentId;
  const profile = state.profile || {};
  const cgpa = typeof profile.cgpa === 'number' ? profile.cgpa : undefined;  // undefined = server default
  const backlogs = typeof profile.backlogs === 'number' ? profile.backlogs : undefined;
  const semester = profile.current_semester || undefined;
  const year = profile.year || (semester ? Math.ceil(semester / 2) : undefined);
  const weeklyHours = profile.weekly_hours_cap || undefined;
  let activeTab = 'decide';
  let studentBranch = profile.programme_id === 'BTECH_MM' ? 'MM' : 'EE';

  container.innerHTML = `
    <div class="screen-card">
      <div class="screen-header flex-between" style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; border-bottom: 1px solid var(--border-color); padding-bottom: 16px;">
        <div>
          <h2>Core to MBA: Management Pathway & Prep Buddy</h2>
          <p class="subtitle" style="color: var(--text-muted); margin: 4px 0 0 0;">
            Guiding B.Tech EE & MM undergraduates considering management careers. Built around your engineering advantage.
          </p>
        </div>
        <div style="display: flex; gap: 8px;">
          <select id="mba-branch-select" class="form-select" style="padding: 6px 12px; border-radius: 6px; border: 1px solid var(--border-color);">
            <option value="EE" ${studentBranch === 'EE' ? 'selected' : ''}>B.Tech Electrical Engineering (EE)</option>
            <option value="MM" ${studentBranch === 'MM' ? 'selected' : ''}>B.Tech Metallurgical & Materials (MM)</option>
          </select>
        </div>
      </div>

      <!-- Navigation Tabs -->
      <div class="tab-nav" style="display: flex; gap: 8px; border-bottom: 2px solid var(--border-color); margin-bottom: 20px; overflow-x: auto;">
        <button class="tab-btn active" data-tab="decide" style="padding: 10px 16px; background: none; border: none; font-weight: 600; cursor: pointer; border-bottom: 2px solid var(--color-primary); color: var(--color-primary);">1. Decide (5 Options)</button>
        <button class="tab-btn" data-tab="careermap" style="padding: 10px 16px; background: none; border: none; font-weight: 600; cursor: pointer; color: var(--text-muted);">2. Career Map</button>
        <button class="tab-btn" data-tab="diagnostic" style="padding: 10px 16px; background: none; border: none; font-weight: 600; cursor: pointer; color: var(--text-muted);">3. Diagnostic & Profile</button>
        <button class="tab-btn" data-tab="guidance" style="padding: 10px 16px; background: none; border: none; font-weight: 600; cursor: pointer; color: var(--text-muted);">4. Weekly Guidance</button>
        <button class="tab-btn" data-tab="story" style="padding: 10px 16px; background: none; border: none; font-weight: 600; cursor: pointer; color: var(--text-muted);">5. Story Builder</button>
        <button class="tab-btn" data-tab="shortlist" style="padding: 10px 16px; background: none; border: none; font-weight: 600; cursor: pointer; color: var(--text-muted);">6. Mocks & Shortlist</button>
        <button class="tab-btn" data-tab="interview" style="padding: 10px 16px; background: none; border: none; font-weight: 600; cursor: pointer; color: var(--text-muted);">7. PI & WAT</button>
        <button class="tab-btn" data-tab="replan" style="padding: 10px 16px; background: none; border: none; font-weight: 600; cursor: pointer; color: var(--text-muted);">8. Re-Plan & Pivot</button>
      </div>

      <!-- Errors from buttons inside a tab (cleared when a tab loads) -->
      <div id="mba-error" aria-live="polite"></div>
      <!-- Tab Content Area -->
      <div id="mba-tab-content">
        <div class="loading-state">Loading Core to MBA pathway data...</div>
      </div>
    </div>
  `;

  // Button handlers run outside loadActiveTab's try/catch: show their failures instead of leaving "Loading..." forever
  const guarded = (fn) => async (...args) => {
    try { await fn(...args); }
    catch (err) {
      const box = document.getElementById('mba-error');
      if (box) box.innerHTML = errorHtml(err);
      container.querySelectorAll('#mba-tab-content .loading-state').forEach((el) => { el.remove(); });
    }
  };

  // Attach event listeners for tabs and branch selector
  const branchSelect = document.getElementById('mba-branch-select');
  branchSelect.addEventListener('change', (e) => {
    studentBranch = e.target.value;
    loadActiveTab();
  });

  const tabButtons = container.querySelectorAll('.tab-btn');
  tabButtons.forEach(btn => {
    btn.addEventListener('click', () => {
      tabButtons.forEach(b => {
        b.classList.remove('active');
        b.style.borderBottom = 'none';
        b.style.color = 'var(--text-muted)';
      });
      btn.classList.add('active');
      btn.style.borderBottom = '2px solid var(--color-primary)';
      btn.style.color = 'var(--color-primary)';
      activeTab = btn.getAttribute('data-tab');
      loadActiveTab();
    });
  });

  loadActiveTab();

  async function loadActiveTab() {
    const content = document.getElementById('mba-tab-content');
    const errBox = document.getElementById('mba-error');
    if (errBox) errBox.innerHTML = '';
    content.innerHTML = '<div class="loading-state">Loading...</div>';

    try {
      if (activeTab === 'decide') {
        await renderDecideTab(content);
      } else if (activeTab === 'careermap') {
        await renderCareerMapTab(content);
      } else if (activeTab === 'diagnostic') {
        await renderDiagnosticTab(content);
      } else if (activeTab === 'guidance') {
        await renderGuidanceTab(content);
      } else if (activeTab === 'story') {
        await renderStoryTab(content);
      } else if (activeTab === 'shortlist') {
        await renderShortlistTab(content);
      } else if (activeTab === 'interview') {
        await renderInterviewTab(content);
      } else if (activeTab === 'replan') {
        await renderReplanTab(content);
      }
    } catch (err) {
      content.innerHTML = errorHtml(err);
    }
  }

  // 1. Decide Tab
  async function renderDecideTab(target) {
    const res = await fetch('/api/mba/decision', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        student_id: studentId,
        student_year: year,
        student_sem: semester,
        student_branch: studentBranch,
        student_cgpa: cgpa,
        backlogs: backlogs
      })
    });
    const data = await readJSON(res);
    const options = data.options || [];

    let html = `
      <div style="margin-bottom: 16px;">
        <h3 style="color: var(--color-primary);">Side-by-Side Career Pathways Comparison</h3>
        <p style="color: var(--text-muted); font-size: 0.95rem;">
          Compare 5 distinct routes side by side. Timelines are team-written guidance; dates and cut-offs are unverified until confirmed at the official source.
          The buddy maintains strict neutrality and never pushes an MBA over core engineering.
        </p>
      </div>
      <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px;">
    `;

    options.forEach(opt => {
      html += `
        <div class="card" style="border: 1px solid var(--border-color); border-radius: 8px; padding: 16px; background: var(--bg-surface); display: flex; flex-direction: column; justify-content: space-between;">
          <div>
            <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 8px;">
              <h4 style="margin: 0; color: var(--color-primary); font-size: 1.05rem;">${esc(opt.name)}</h4>
              <span class="badge badge-info" style="font-size: 0.75rem;">${esc(opt.option)}</span>
            </div>
            <div style="background: var(--bg-subtle); padding: 10px; border-radius: 6px; margin: 8px 0; font-size: 0.85rem;">
              <strong>Current Phase:</strong> ${esc(opt.timeline.current_phase)}<br>
              <strong>Next Milestone:</strong> ${esc(opt.timeline.next_milestone)}<br>
              <strong>Capstone:</strong> ${esc(opt.timeline.capstone)}
            </div>
            <p style="font-size: 0.85rem; color: var(--text-main); margin: 8px 0;"><strong>Trade-offs:</strong> ${esc(opt.tradeoffs)}</p>
            <div style="font-size: 0.82rem; color: var(--text-muted);">
              <strong>Requirements:</strong>
              <ul style="margin: 4px 0; padding-left: 18px;">
                ${opt.requirements.map(r => `<li>${esc(r)}</li>`).join('')}
              </ul>
            </div>
            ${opt.clashes && opt.clashes.length ? `
              <div style="margin-top: 8px; padding: 6px 10px; background: var(--error-soft); border-left: 3px solid var(--color-error); border-radius: 4px; font-size: 0.8rem; color: var(--color-error);">
                <strong>Academic Clash Alert:</strong> ${esc(opt.clashes.join('; '))}
              </div>
            ` : ''}
          </div>
          <button class="btn btn-outline btn-sm record-choice-btn" data-choice="${esc(opt.option)}" style="margin-top: 14px; width: 100%;">Select & Generate Roadmap</button>
        </div>
      `;
    });

    html += `</div>`;
    target.innerHTML = html;

    target.querySelectorAll('.record-choice-btn').forEach(btn => {
      btn.addEventListener('click', guarded(async (e) => {
        const choice = e.target.getAttribute('data-choice');
        const rRes = await fetch('/api/mba/decision', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            student_id: studentId,
            student_branch: studentBranch,
            chosen_option: choice
          })
        });
        const rData = await readJSON(rRes);
        alert(`Decision recorded: ${choice}. Study plan regenerated!`);
        activeTab = 'guidance';
        loadActiveTab();
      }));
    });
  }

  // 2. Career Map Tab
  async function renderCareerMapTab(target) {
    const res = await fetch(`/api/mba/career-map?branch=${encodeURIComponent(studentBranch)}&include_general=true`);
    const data = await readJSON(res);
    const adv = data.engineering_advantage || {};

    let html = `
      <div style="background: var(--bg-subtle); border: 1px solid var(--border-color); border-radius: 8px; padding: 16px; margin-bottom: 20px;">
        <h4 style="margin: 0 0 6px 0; color: var(--color-primary);">Engineering Advantage: ${esc(adv.branch || studentBranch)}</h4>
        <p style="margin: 0 0 8px 0; font-size: 0.9rem; color: var(--text-main);">${esc(adv.management_translation || '')}</p>
        <div style="font-size: 0.85rem; color: var(--color-primary);">
          <strong>Core Strengths:</strong> ${esc((adv.core_strengths || []).join(' • '))}
        </div>
      </div>

      <h3 style="color: var(--color-primary); margin-bottom: 12px;">Management Career Pathways</h3>
      <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px;">
    `;

    (data.paths || []).forEach(p => {
      html += `
        <div class="card" style="border: 1px solid var(--border-color); border-radius: 8px; padding: 16px; background: var(--bg-surface);">
          <div style="display: flex; justify-content: space-between; align-items: flex-start;">
            <h4 style="margin: 0; color: var(--color-primary);">${esc(p.name)}</h4>
            <span class="badge badge-neutral" style="font-size: 0.75rem;">${esc(p.branch)}</span>
          </div>
          <p style="font-size: 0.88rem; color: var(--text-main); margin: 8px 0;">${esc(p.description)}</p>
          <div style="font-size: 0.82rem; margin-bottom: 6px;"><strong>Typical Roles:</strong> ${esc(p.typical_roles)}</div>
          <div style="font-size: 0.82rem; margin-bottom: 6px;"><strong>Valued Skills:</strong> ${esc(p.skills_valued)}</div>
          <div style="font-size: 0.82rem; color: var(--text-muted);"><strong>Sectors:</strong> ${esc(p.sectors)}</div>
          <div style="font-size: 0.75rem; color: var(--text-faint); margin-top: 8px; border-top: 1px solid var(--bg-subtle); padding-top: 6px;">${p.reviewed && p.reviewed_by ? 'Reviewed by: ' + esc(p.reviewed_by) : 'Team-written guidance, not yet reviewed'}</div>
        </div>
      `;
    });

    html += `</div>`;
    target.innerHTML = html;
  }

  // 3. Diagnostic & Profile Tab
  async function renderDiagnosticTab(target) {
    target.innerHTML = `
      <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 20px;">
        <div class="card" style="border: 1px solid var(--border-color); border-radius: 8px; padding: 16px; background: var(--bg-surface);">
          <h3 style="color: var(--color-primary); margin-top: 0;">Adaptive Aptitude Diagnostic</h3>
          <p style="font-size: 0.85rem; color: var(--text-muted);">
            Short, adaptive check across QA, DILR, and VARC (max 15 items). Evaluates verbal gap and calculates estimated percentile.
          </p>
          <div id="diag-run-area" style="margin-top: 16px;">
            <button id="btn-start-diag" class="btn btn-primary" style="width: 100%;">Start Adaptive Diagnostic Check</button>
          </div>
        </div>

        <div class="card" style="border: 1px solid var(--border-color); border-radius: 8px; padding: 16px; background: var(--bg-surface);">
          <h3 style="color: var(--color-primary); margin-top: 0;">Comprehensive Profile Audit</h3>
          <p style="font-size: 0.85rem; color: var(--text-muted);">
            Scores profile across 6 criteria against 4-level descriptive benchmarks in official rubrics.
          </p>
          <div id="profile-audit-results" style="margin-top: 16px;">
            <button id="btn-run-audit" class="btn btn-outline" style="width: 100%;">Evaluate Current Profile</button>
          </div>
        </div>
      </div>
    `;

    document.getElementById('btn-start-diag').addEventListener('click', guarded(async () => {
      const area = document.getElementById('diag-run-area');
      area.innerHTML = '<div class="loading-state">Initializing test session...</div>';
      const sRes = await fetch('/api/mba/diagnostic/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ student_id: studentId, exam_id: 'MBA-EX-CAT' })
      });
      const sData = await readJSON(sRes);
      renderDiagQuestion(area, sData);
    }));

    document.getElementById('btn-run-audit').addEventListener('click', guarded(async () => {
      const pArea = document.getElementById('profile-audit-results');
      pArea.innerHTML = '<div class="loading-state">Evaluating profile rubrics...</div>';
      const aRes = await fetch('/api/mba/profile-audit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          student_id: studentId,
          branch: studentBranch,
          cgpa: cgpa,
          backlogs: backlogs,
          // The profile has no project / internship records yet: these activities are a fixed sample (labelled in the result)
          projects: [{ title: 'Autonomous Power Flow Inverter', is_flagship: true }],
          internships: [{ title: 'Grid Operations Intern', duration_weeks: 8 }],
          leadership_roles: ['Technical Club Coordinator'],
          extracurriculars: ['Inter-college podium in Robotics'],
          work_ex_plan: 'Targeting 2-3 years in energy operations consulting before executive MBA'
        })
      });
      const aData = await readJSON(aRes);
      renderAuditReport(pArea, aData);
    }));

    function renderDiagQuestion(area, data) {
      if (data.completed) {
        area.innerHTML = `
          <div class="alert alert-success" style="padding: 12px; border-radius: 6px; font-size: 0.88rem;">
            <strong>Diagnostic completed</strong><br>
            Accuracy: ${esc(data.overall_accuracy)}% over ${esc(data.total_questions_taken)} questions<br>
            Indicative level: ${esc(data.indicative_level_range || '')}<br>
            Verbal Gap Flag: <strong>${data.verbal_gap_detected ? 'Active (Remediation Required)' : 'None'}</strong>
          </div>
          <p class="small muted" style="margin-top:8px;">${esc(data.percentile_note || '')} ${esc(data.item_status_note || '')}</p>
        `;
        return;
      }
      const q = data.next_question;
      if (!q) return;

      area.innerHTML = `
        <div style="background: var(--bg-subtle); padding: 12px; border-radius: 6px; font-size: 0.88rem;">
          <div style="display: flex; justify-content: space-between; margin-bottom: 6px;">
            <span class="badge badge-info">${esc(q.section)} • ${esc(q.topic)} • draft, not yet reviewed</span>
            <span style="font-size: 0.75rem; color: var(--text-muted);">Difficulty: ${esc(q.difficulty)}/3</span>
          </div>
          <p style="margin: 8px 0; font-weight: 500;">${esc(q.stem)}</p>
          ${q.option_a ? `
            <div style="display: flex; flex-direction: column; gap: 6px; margin: 10px 0;">
              <button class="btn btn-outline btn-sm diag-ans-btn" data-ans="a">A) ${esc(q.option_a)}</button>
              <button class="btn btn-outline btn-sm diag-ans-btn" data-ans="b">B) ${esc(q.option_b)}</button>
              <button class="btn btn-outline btn-sm diag-ans-btn" data-ans="c">C) ${esc(q.option_c)}</button>
              <button class="btn btn-outline btn-sm diag-ans-btn" data-ans="d">D) ${esc(q.option_d)}</button>
            </div>
          ` : `
            <div style="display: flex; gap: 8px; margin: 10px 0;">
              <input type="text" id="diag-numeric-input" class="form-input" placeholder="Enter answer..." style="padding: 6px 10px; border-radius: 4px; border: 1px solid var(--border-color); flex: 1;">
              <button id="btn-submit-numeric" class="btn btn-primary btn-sm">Submit</button>
            </div>
          `}
        </div>
      `;

      area.querySelectorAll('.diag-ans-btn').forEach(b => {
        b.addEventListener('click', guarded(async (e) => {
          await submitDiag(e.target.getAttribute('data-ans'));
        }));
      });

      const numBtn = document.getElementById('btn-submit-numeric');
      if (numBtn) {
        numBtn.addEventListener('click', guarded(async () => {
          const val = document.getElementById('diag-numeric-input').value;
          await submitDiag(val);
        }));
      }

      async function submitDiag(ans) {
        area.innerHTML = '<div class="loading-state">Evaluating answer...</div>';
        const aRes = await fetch('/api/mba/diagnostic/answer', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            session_id: data.session_id,
            question_id: q.id,
            user_answer: ans
          })
        });
        const nextData = await readJSON(aRes);
        renderDiagQuestion(area, nextData);
      }
    }

    function renderAuditReport(target, aData) {
      let h = `
        <div style="background: var(--bg-subtle); border-radius: 6px; padding: 12px; margin-bottom: 12px;">
          <div style="display: flex; justify-content: space-between; align-items: center;">
            <strong style="color: var(--color-primary);">Composite Profile Rating:</strong>
            <span class="badge badge-success">${esc(aData.total_score)} / ${esc(aData.max_score)}</span>
          </div>
          <div style="font-size: 0.85rem; color: var(--text-main); margin-top: 4px;"><strong>Tier:</strong> ${esc(aData.tier)}</div>
        </div>
        <div style="font-size: 0.8rem; display: grid; grid-template-columns: 1fr 1fr; gap: 8px;">
      `;
      for (const [crit, cinfo] of Object.entries(aData.criteria_scores || {})) {
        h += `
          <div style="border: 1px solid var(--border-color); border-radius: 4px; padding: 6px 8px; background: var(--bg-surface);">
            <strong>${esc(crit)}: Level ${esc(cinfo.level)}/4</strong>
            <div style="color: var(--text-muted); font-size: 0.75rem; margin-top: 2px;">${esc(cinfo.benchmark)}</div>
          </div>
        `;
      }
      h += `</div>`;
      h += `<p class="small muted" style="margin-top:8px;">Projects, internships and roles in this audit are a fixed sample; the student profile does not store them yet. CGPA, backlogs and branch are the selected student's.</p>`;
      target.innerHTML = h;
    }
  }

  // 4. Weekly Guidance Tab
  async function renderGuidanceTab(target) {
    const res = await fetch('/api/mba/plan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        student_id: studentId,
        branch: studentBranch,
        current_cgpa: cgpa,
        backlogs: backlogs,
        free_hours_per_week: weeklyHours,
        total_weeks: 16,
        verbal_gap: true
      })
    });
    const plan = await readJSON(res);
    const weeks = plan.weekly_schedule || [];

    let html = `
      <div style="margin-bottom: 16px;">
        <h3 style="color: var(--color-primary);">16-Week Balanced Preparation Plan (No Rigid Timetables)</h3>
        <p style="color: var(--text-muted); font-size: 0.9rem;">
          Weekly focus goals and hours budgets that automatically adjust around mid-sems and end-sems to protect your CGPA.
        </p>
      </div>
      <div style="display: flex; flex-direction: column; gap: 12px;">
    `;

    weeks.forEach(w => {
      const isExam = w.is_exam_week;
      const bColor = isExam ? 'var(--error-soft)' : 'var(--bg-surface)';
      const borderC = isExam ? 'var(--color-error)' : 'var(--border-color)';

      html += `
        <div class="card" style="border: 1px solid ${esc(borderC)}; border-radius: 8px; padding: 14px; background: ${esc(bColor)};">
          <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
            <strong style="color: var(--color-primary); font-size: 0.98rem;">Week ${esc(w.week_number)}: ${esc(w.phase_name)}</strong>
            ${isExam ? '<span class="badge badge-error" style="font-size: 0.75rem;">Exam Week (CGPA Protection)</span>' : '<span class="badge badge-info" style="font-size: 0.75rem;">Standard Week</span>'}
          </div>
          ${w.alert ? `<div style="background: var(--error-soft); color: var(--color-error); padding: 6px 10px; border-radius: 4px; font-size: 0.8rem; margin-bottom: 8px;">${esc(w.alert)}</div>` : ''}
          <div style="display: flex; gap: 16px; font-size: 0.85rem; color: var(--text-muted); margin-bottom: 8px; background: var(--bg-subtle); padding: 6px 10px; border-radius: 4px;">
            <span>Core Courses: <strong>${esc(w.hours_budget.core_courses)}h</strong></span>
            <span>QA: <strong>${esc(w.hours_budget.qa)}h</strong></span>
            <span>DILR: <strong>${esc(w.hours_budget.dilr)}h</strong></span>
            <span>VARC: <strong>${esc(w.hours_budget.varc)}h</strong></span>
            <span>Mocks: <strong>${esc(w.hours_budget.mocks)}h</strong></span>
          </div>
          <div style="font-size: 0.85rem;">
            <strong>Weekly Focus Goals:</strong>
            <ul style="margin: 4px 0; padding-left: 18px;">
              ${w.focus_goals.map(g => `<li>${esc(g)}</li>`).join('')}
            </ul>
          </div>
        </div>
      `;
    });

    html += `</div>`;
    target.innerHTML = html;
  }

  // 5. Story Builder Tab
  async function renderStoryTab(target) {
    target.innerHTML = `
      <div style="margin-bottom: 16px;">
        <h3 style="color: var(--color-primary);">Story Builder & Interview Narrative Coaching</h3>
        <p style="color: var(--text-muted); font-size: 0.9rem;">
          Turn technical projects into quantifiable business narratives.
          <strong>Strict Coaching Rule:</strong> The buddy scores and probes; you author your own narrative (zero ghostwriting).
        </p>
      </div>
      <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 20px;">
        <div>
          <label style="display: block; font-weight: 600; margin-bottom: 6px; font-size: 0.9rem;">Story Prompt</label>
          <select id="story-kind-select" class="form-select" style="width: 100%; padding: 8px; border-radius: 6px; margin-bottom: 12px; border: 1px solid var(--border-color);">
            <option value="why_mba">Why MBA after Engineering? (Motivation & Transition)</option>
            <option value="why_not_core">Why not stay in Core Engineering? (Domain Logic)</option>
            <option value="project_story">Engineering Project to Business Impact (STAR)</option>
          </select>
          <label style="display: block; font-weight: 600; margin-bottom: 6px; font-size: 0.9rem;">Your Draft</label>
          <textarea id="story-text-input" rows="8" class="form-input" style="width: 100%; padding: 10px; border-radius: 6px; border: 1px solid var(--border-color); font-family: inherit;" placeholder="Draft your story here... Include problem, action, tangible numbers, and engineering context."></textarea>
          <button id="btn-eval-story" class="btn btn-primary" style="margin-top: 10px; width: 100%;">Evaluate Draft & Get Probing Feedback</button>
        </div>
        <div id="story-eval-result" class="card" style="border: 1px solid var(--border-color); border-radius: 8px; padding: 16px; background: var(--bg-surface);">
          <div style="color: var(--text-muted); font-size: 0.9rem;">Submit a draft to receive rubric feedback and probing questions.</div>
        </div>
      </div>
    `;

    document.getElementById('btn-eval-story').addEventListener('click', guarded(async () => {
      const kind = document.getElementById('story-kind-select').value;
      const text = document.getElementById('story-text-input').value;
      const resArea = document.getElementById('story-eval-result');
      if (!text || text.trim().length < 10) {
        alert('Please enter at least a few sentences to evaluate.');
        return;
      }
      resArea.innerHTML = '<div class="loading-state">Scoring against interview rubric...</div>';

      const res = await fetch('/api/mba/story/evaluate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          student_id: studentId,
          kind: kind,
          text: text,
          branch: studentBranch
        })
      });
      const data = await readJSON(res);
      renderStoryFeedback(resArea, data);
    }));

    function renderStoryFeedback(target, d) {
      let h = `
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px;">
          <strong style="color: var(--color-primary);">Rubric Score: ${esc(d.total_score)} / ${esc(d.max_score)}</strong>
          <span class="badge badge-info">Version ${esc(d.version)}</span>
        </div>
        <div style="font-size: 0.82rem; margin-bottom: 12px; display: grid; grid-template-columns: 1fr 1fr; gap: 6px;">
      `;
      for (const [crit, sc] of Object.entries(d.scores || {})) {
        h += `<div style="background: var(--bg-subtle); padding: 4px 8px; border-radius: 4px;"><strong>${esc(crit)}:</strong> ${esc(sc)}/4</div>`;
      }
      h += `
        </div>
        <div style="background: var(--bg-subtle); border-left: 3px solid var(--color-primary); padding: 10px; border-radius: 4px; margin-bottom: 12px;">
          <strong style="color: var(--color-primary); font-size: 0.85rem;">Probing Questions to Answer in Next Draft:</strong>
          <ul style="margin: 6px 0; padding-left: 18px; font-size: 0.82rem; color: var(--text-main);">
            ${(d.probing_questions || []).map(q => `<li>${esc(q)}</li>`).join('')}
          </ul>
        </div>
        <div style="font-size: 0.78rem; color: var(--text-muted); border-top: 1px solid var(--border-color); padding-top: 8px;">
          ${esc(d.coaching_notice)}
        </div>
      `;
      target.innerHTML = h;
    }
  }

  // 6. Shortlist & Mocks Tab
  async function renderShortlistTab(target) {
    const sRes = await fetch(`/api/mba/shortlist/${encodeURIComponent(studentId)}?category=GEN&preliminary_percentile=94.0`);
    const sData = await readJSON(sRes);

    let html = `
      <div style="margin-bottom: 16px;">
        <h3 style="color: var(--color-primary);">Mocks & Shortlist Tiering</h3>
        <p style="color: var(--text-muted); font-size: 0.9rem;">
          A calibrated percentile band needs at least 2 full mocks. Tiers (Reach, Target, Safe) use verified cut-offs only; none is verified yet, so no programme is tiered.
        </p>
      </div>

      <div style="display: grid; grid-template-columns: 1fr 2fr; gap: 20px;">
        <div class="card" style="border: 1px solid var(--border-color); border-radius: 8px; padding: 16px; background: var(--bg-surface);">
          <h4 style="margin-top: 0; color: var(--color-primary);">Log Full Mock Result</h4>
          <input type="text" id="mock-name-input" class="form-input" placeholder="Mock Name (e.g. AIMCAT 2026-03)" style="width: 100%; padding: 6px 10px; margin-bottom: 8px; border: 1px solid var(--border-color); border-radius: 4px;">
          <input type="number" id="mock-score-input" class="form-input" placeholder="Raw Score (e.g. 85)" style="width: 100%; padding: 6px 10px; margin-bottom: 8px; border: 1px solid var(--border-color); border-radius: 4px;">
          <input type="number" id="mock-p-input" class="form-input" placeholder="Percentile (e.g. 96.5)" style="width: 100%; padding: 6px 10px; margin-bottom: 12px; border: 1px solid var(--border-color); border-radius: 4px;">
          <button id="btn-save-mock" class="btn btn-primary" style="width: 100%;">Record Mock & Recalibrate</button>
        </div>

        <div>
          <div style="background: var(--bg-subtle); border-radius: 6px; padding: 12px; margin-bottom: 16px; border: 1px solid var(--border-color);">
            <div style="display: flex; justify-content: space-between;">
              <span>Predicted Score Band: <strong>${esc(sData.estimated_band)}</strong></span>
              <span class="badge ${sData.calibrated ? 'badge-success' : 'badge-neutral'}">${sData.calibrated ? 'Calibrated (Empirical)' : 'Preliminary'}</span>
            </div>
            <div style="font-size: 0.78rem; color: var(--text-muted); margin-top: 4px;">${esc(sData.disclaimer)}</div>
          </div>

          <!-- Tiers -->
          <div style="display: flex; flex-direction: column; gap: 12px;">
            <div style="border-left: 4px solid var(--color-error); background: var(--bg-surface); padding: 10px 14px; border: 1px solid var(--border-color); border-radius: 6px;">
              <strong style="color: var(--color-error);">Reach Tier (High-Band Match):</strong>
              <div style="font-size: 0.85rem; margin-top: 6px;">
                ${(sData.reach || []).map(r => `<div>• <strong>${esc(r.institution_name)}</strong> (${esc(r.programme_name)}) - Cutoff: ${esc(r.cutoff_percentile)}%ile</div>`).join('') || 'None in range'}
              </div>
            </div>
            <div style="border-left: 4px solid var(--color-primary); background: var(--bg-surface); padding: 10px 14px; border: 1px solid var(--border-color); border-radius: 6px;">
              <strong style="color: var(--color-primary);">Target Tier (Band Spans Cutoff):</strong>
              <div style="font-size: 0.85rem; margin-top: 6px;">
                ${(sData.target || []).map(r => `<div>• <strong>${esc(r.institution_name)}</strong> (${esc(r.programme_name)}) - Cutoff: ${esc(r.cutoff_percentile)}%ile</div>`).join('') || 'None in range'}
              </div>
            </div>
            <div style="border-left: 4px solid var(--color-success); background: var(--bg-surface); padding: 10px 14px; border: 1px solid var(--border-color); border-radius: 6px;">
              <strong style="color: var(--color-success);">Safe Tier (Low-Band Exceeds Cutoff):</strong>
              <div style="font-size: 0.85rem; margin-top: 6px;">
                ${(sData.safe || []).map(r => `<div>• <strong>${esc(r.institution_name)}</strong> (${esc(r.programme_name)}) - Cutoff: ${esc(r.cutoff_percentile)}%ile</div>`).join('') || 'None in range'}
              </div>
            </div>
          </div>
        </div>
      </div>
    `;

    target.innerHTML = html;
    document.getElementById('btn-save-mock').addEventListener('click', guarded(async () => {
      const name = document.getElementById('mock-name-input').value;
      const score = parseFloat(document.getElementById('mock-score-input').value) || 0;
      const p = parseFloat(document.getElementById('mock-p-input').value) || 0;
      if (!p) {
        alert('Please enter percentile.');
        return;
      }
      await readJSON(await fetch('/api/mba/mocks/record', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          student_id: studentId,
          exam_id: 'MBA-EX-CAT',
          mock_name: name || 'Mock Test',
          raw_score: score,
          percentile: p
        })
      }));
      alert('Mock logged. Recalibrating band and shortlist...');
      renderShortlistTab(target);
    }));
  }

  // 7. Interview & WAT Tab
  async function renderInterviewTab(target) {
    const res = await fetch(`/api/mba/interview/topics?branch=${encodeURIComponent(studentBranch)}`);
    const data = await readJSON(res);

    let html = `
      <div style="margin-bottom: 16px;">
        <h3 style="color: var(--color-primary);">Branch Technical Viva & General Interview Preparation</h3>
        <p style="color: var(--text-muted); font-size: 0.9rem;">
          B-School panels expect engineers to understand fundamental engineering concepts in techno-commercial terms.
        </p>
      </div>

      <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 20px;">
        <div>
          <h4 style="color: var(--color-primary); margin-top: 0;">${esc(studentBranch)} Technical Interview Topics</h4>
          <div style="display: flex; flex-direction: column; gap: 8px;">
            ${(data.topics || []).map(t => `
              <div style="background: var(--bg-surface); border: 1px solid var(--border-color); border-radius: 6px; padding: 10px;">
                <strong style="color: var(--text-main); font-size: 0.9rem;">${esc(t.topic)}</strong>
                <div style="font-size: 0.8rem; color: var(--text-muted); margin-top: 2px;">${esc(t.subtopics || '')}</div>
                <div style="font-size: 0.78rem; color: var(--color-primary); margin-top: 4px;">${esc(t.interview_level_notes || '')}</div>
              </div>
            `).join('')}
          </div>
        </div>

        <div>
          <h4 style="color: var(--color-primary); margin-top: 0;">Written Ability Test (WAT) Practice</h4>
          <div style="display: flex; flex-direction: column; gap: 8px;">
            ${(data.wat_topics || []).map(w => `
              <div style="background: var(--bg-surface); border: 1px solid var(--border-color); border-radius: 6px; padding: 10px;">
                <strong style="font-size: 0.88rem;">${esc(w.question)}</strong>
                <div style="font-size: 0.8rem; color: var(--text-muted); margin-top: 4px;"><strong>Target Benchmark:</strong> ${esc(w.what_good_looks_like)}</div>
              </div>
            `).join('')}
          </div>
        </div>
      </div>
    `;
    target.innerHTML = html;
  }

  // 8. Re-Plan & Pivot Tab
  async function renderReplanTab(target) {
    target.innerHTML = `
      <div style="margin-bottom: 16px;">
        <h3 style="color: var(--color-primary);">Post-Result Analysis & Lateral Switch-Back to Core</h3>
        <p style="color: var(--text-muted); font-size: 0.9rem;">
          When entrance results arrive, formulate realistic paths without sugarcoating or despair.
          Or seamlessly pivot back to Core Engineering with <strong>100% of your diagnostic and test evidence preserved</strong>.
        </p>
      </div>

      <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 20px;">
        <div class="card" style="border: 1px solid var(--border-color); border-radius: 8px; padding: 16px; background: var(--bg-surface);">
          <h4 style="color: var(--color-primary); margin-top: 0;">Analyze Actual Exam Result</h4>
          <label style="display: block; font-size: 0.85rem; margin-bottom: 4px;">Actual CAT Percentile Achieved</label>
          <input type="number" id="actual-p-input" class="form-input" placeholder="e.g. 84.5" style="width: 100%; padding: 8px; border-radius: 4px; border: 1px solid var(--border-color); margin-bottom: 12px;">
          <button id="btn-eval-result" class="btn btn-outline" style="width: 100%;">Formulate Strategic Options</button>
          <div id="replan-result-area" style="margin-top: 14px;"></div>
        </div>

        <div class="card" style="border: 1px solid var(--border-color); border-radius: 8px; padding: 16px; background: var(--bg-surface);">
          <h4 style="color: var(--color-primary); margin-top: 0;">Lateral Switch-Back to Core Route</h4>
          <p style="font-size: 0.85rem; color: var(--text-muted);">
            Decided to prioritize core engineering campus placements or higher studies?
            The system switches your active track, shifts focus goals, and generates an official plan version diff.
          </p>
          <select id="switch-target-select" class="form-select" style="width: 100%; padding: 8px; border-radius: 4px; border: 1px solid var(--border-color); margin-bottom: 12px;">
            <option value="core_industry">Core Engineering Industry & PSU Placement Track</option>
            <option value="core_research">Core Research Mentorship Track</option>
            <option value="core_mtech">GATE -> M.Tech Higher Studies Track</option>
          </select>
          <button id="btn-switch-core" class="btn btn-primary" style="width: 100%;">Execute Switch (100% Evidence Preserved)</button>
          <div id="switch-diff-area" style="margin-top: 14px;"></div>
        </div>
      </div>
    `;

    document.getElementById('btn-eval-result').addEventListener('click', guarded(async () => {
      const p = parseFloat(document.getElementById('actual-p-input').value);
      if (!p) {
        alert('Enter actual percentile.');
        return;
      }
      const rArea = document.getElementById('replan-result-area');
      rArea.innerHTML = '<div class="loading-state">Analyzing options...</div>';
      const res = await fetch('/api/mba/replan/result', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          student_id: studentId,
          exam_id: 'MBA-EX-CAT',
          actual_percentile: p,
          category: 'GEN'
        })
      });
      const d = await readJSON(res);
      rArea.innerHTML = `
        <div style="background: var(--bg-subtle); padding: 12px; border-radius: 6px; font-size: 0.85rem;">
          <strong style="color: var(--color-primary);">${esc(d.status)}</strong>
          <p style="margin: 6px 0; color: var(--text-main);">${esc(d.recommendation)}</p>
          <div style="font-weight: 600; margin-top: 6px;">Strategic Actions:</div>
          <ul style="margin: 4px 0; padding-left: 18px;">
            ${(d.recommended_actions || []).map(a => `<li>${esc(a)}</li>`).join('')}
          </ul>
        </div>
      `;
    }));

    document.getElementById('btn-switch-core').addEventListener('click', guarded(async () => {
      const route = document.getElementById('switch-target-select').value;
      const sArea = document.getElementById('switch-diff-area');
      sArea.innerHTML = '<div class="loading-state">Pivoting track & generating version diff...</div>';
      const res = await fetch('/api/mba/replan/switch-back', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          student_id: studentId,
          target_route: route,
          current_plan_version: profile.plan_version || 1,
          reason: 'Student decided to prioritize core engineering placement after exam results.'
        })
      });
      const d = await readJSON(res);
      sArea.innerHTML = `
        <div class="alert alert-success" style="padding: 12px; border-radius: 6px; font-size: 0.85rem;">
          <strong>${esc(d.message)}</strong>
          <div style="margin-top: 6px; font-weight: 600;">Plan Version Diff (What Changed & Why):</div>
          <ul style="margin: 4px 0; padding-left: 18px;">
            ${((d.diff && d.diff.what_changed) || []).map(c => `<li>${esc(c)}</li>`).join('')}
          </ul>
        </div>
      `;
    }));
  }
}
