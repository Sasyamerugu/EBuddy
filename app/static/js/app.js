/* ==============================================================================
   EBuddy Web UI Shell — Frontend Vanilla JS
   Zero Outbound / Relative Paths Only / Traceable KB Codes
   ============================================================================== */

const EBuddy = {
  // Active student management
  getActiveStudentId() {
    return localStorage.getItem("ebuddy_active_student_id") || "CONF_STU_EE_POWER_01";
  },

  setActiveStudentId(studentId) {
    localStorage.setItem("ebuddy_active_student_id", studentId);
    window.location.reload();
  },

  async initNavbar() {
    const selector = document.getElementById("nav-student-select");
    if (!selector) return;

    try {
      const res = await fetch("/api/students");
      const data = await res.json();
      const current = this.getActiveStudentId();

      selector.innerHTML = "";
      (data.students || []).forEach(stu => {
        const opt = document.createElement("option");
        opt.value = stu.student_id;
        opt.textContent = `${stu.display_name} (${stu.programme_id}, Sem ${stu.current_semester})`;
        if (stu.student_id === current) opt.selected = true;
        selector.appendChild(opt);
      });

      selector.addEventListener("change", (e) => {
        this.setActiveStudentId(e.target.value);
      });
    } catch (err) {
      console.error("Failed to populate student selector:", err);
    }
  },

  // ---------------------------------------------------------------------------
  // Page 1: Home
  // ---------------------------------------------------------------------------
  async initHome() {
    const studentId = this.getActiveStudentId();
    const infoEl = document.getElementById("student-profile-info");
    const coursesEl = document.getElementById("completed-courses-list");
    if (!infoEl) return;

    try {
      const res = await fetch(`/api/students/${studentId}`);
      if (!res.ok) throw new Error("Student not found");
      const data = await res.json();

      infoEl.innerHTML = `
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 16px;">
          <div>
            <div style="font-size: 0.8rem; color: var(--text-muted); font-weight: 700;">STUDENT ID</div>
            <div style="font-size: 1.1rem; font-weight: 700; font-family: var(--font-mono);">${data.student_id}</div>
          </div>
          <div>
            <div style="font-size: 0.8rem; color: var(--text-muted); font-weight: 700;">NAME</div>
            <div style="font-size: 1.1rem; font-weight: 600;">${data.display_name}</div>
          </div>
          <div>
            <div style="font-size: 0.8rem; color: var(--text-muted); font-weight: 700;">PROGRAMME</div>
            <div><span class="badge badge-info">${data.programme_id}</span></div>
          </div>
          <div>
            <div style="font-size: 0.8rem; color: var(--text-muted); font-weight: 700;">SEMESTER</div>
            <div style="font-size: 1.1rem; font-weight: 600;">Semester ${data.current_semester}</div>
          </div>
          <div>
            <div style="font-size: 0.8rem; color: var(--text-muted); font-weight: 700;">CGPA</div>
            <div style="font-size: 1.1rem; font-weight: 700; color: #15803d;">${data.cgpa || 8.0}</div>
          </div>
          <div>
            <div style="font-size: 0.8rem; color: var(--text-muted); font-weight: 700;">ACTIVE BACKLOGS</div>
            <div style="font-size: 1.1rem; font-weight: 600;">${data.backlogs || 0}</div>
          </div>
          <div>
            <div style="font-size: 0.8rem; color: var(--text-muted); font-weight: 700;">ACTIVE GOAL</div>
            <div style="font-size: 1.0rem; font-weight: 600;">
              ${data.active_goal && data.active_goal.name ? `<span class="badge badge-info">${data.active_goal.name}</span>` : `<a href="/goals">Choose a goal</a>`}
            </div>
          </div>
        </div>
      `;

      if (coursesEl) {
        if (!data.completed_courses || data.completed_courses.length === 0) {
          coursesEl.innerHTML = `<span style="color: var(--text-muted);">None recorded (First Year Common Curriculum completed)</span>`;
        } else {
          coursesEl.innerHTML = data.completed_courses.map(c => `
            <span class="badge badge-code" style="margin: 4px; display: inline-block;">
              ✓ ${c}
            </span>
          `).join(" ");
        }
      }
    } catch (err) {
      infoEl.innerHTML = `<div class="alert alert-danger">Error loading student profile: ${err.message}</div>`;
    }
  },

  // ---------------------------------------------------------------------------
  // Page 2: Goals
  // ---------------------------------------------------------------------------
  async initGoals() {
    const studentId = this.getActiveStudentId();
    const container = document.getElementById("goals-container");
    if (!container) return;

    try {
      const sRes = await fetch(`/api/students/${encodeURIComponent(studentId)}`);
      if (!sRes.ok) {
        container.innerHTML = `<div class="alert alert-danger">Student profile not found.</div>`;
        return;
      }
      const student = await sRes.json();
      const prog = student.programme_id;
      const activeGoalId = student.active_goal ? student.active_goal.goal_id : null;

      const gRes = await fetch(`/api/goals?programme_id=${encodeURIComponent(prog)}`);
      const gData = await gRes.json();

      const trackLabels = {
        core_course: "Core Engineering",
        mba: "MBA (CAT Route)",
        research: "Research & Higher Studies",
        sde_data: "SDE & Data Science",
        upsc: "UPSC Civil Services",
        startup: "Entrepreneurship & Startups",
        mtech: "M.Tech / GATE",
      };
      const grouped = {};
      (gData.goals || []).forEach((g) => {
        const t = g.track || "core_course";
        if (!grouped[t]) grouped[t] = [];
        grouped[t].push(g);
      });

      container.innerHTML = Object.entries(grouped).map(([trackKey, trackGoals]) => `
        <div class="goal-track-group" data-track="${trackKey}" style="margin-bottom: 24px;">
          <h3 style="font-size: 1.05rem; color: var(--color-primary); border-bottom: 1px solid var(--border-light); padding-bottom: 6px; margin-bottom: 12px;">
            ${trackLabels[trackKey] || trackKey}
          </h3>
          ${trackGoals.map((g) => {
            const isSelected = activeGoalId !== null && g.goal_id === activeGoalId;
            return `
            <div class="card goal-option-card" style="margin-bottom: 16px; border: 2px solid ${isSelected ? 'var(--color-accent)' : 'var(--border-light)'};">
              <label style="display: flex; gap: 16px; cursor: pointer; align-items: flex-start;">
                <input type="radio" name="selected_goal" value="${g.goal_id}" ${isSelected ? 'checked' : ''} style="margin-top: 6px; width: 18px; height: 18px;">
                <div style="flex: 1;">
                  <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 6px;">
                    <span class="badge badge-code">${g.goal_id}</span>
                    <span class="badge badge-${g.status === 'verified' ? 'verified' : 'draft'}">${g.status}</span>
                    <span class="badge badge-info">${g.track || g.category}</span>
                    ${isSelected ? '<span class="badge badge-verified">Active Goal</span>' : ''}
                  </div>
                  <h3 style="font-size: 1.15rem; color: var(--color-primary); margin-bottom: 4px;">${g.name}</h3>
                  <p style="color: var(--text-secondary); font-size: 0.9rem; margin-bottom: 8px;">${g.description}</p>
                  <div style="font-size: 0.8rem; color: var(--text-muted);">
                    Target Skill Requirements: <strong>${g.skill_requirements_count}</strong> | Source: <code>${g.source_id}</code>
                  </div>
                </div>
              </label>
            </div>
          `;
          }).join("")}
        </div>
      `).join("");

      const saveGoal = async (goalId) => {
        const putRes = await fetch(`/api/students/${encodeURIComponent(studentId)}/active-goal`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ goal_id: goalId })
        });
        if (!putRes.ok) {
          const err = await putRes.json().catch(() => ({}));
          throw new Error(err.detail || "Failed to save active goal");
        }
        return putRes.json();
      };

      const saveBtn = document.getElementById("btn-save-goal");
      const statusEl = document.getElementById("goal-save-status");
      if (saveBtn) {
        saveBtn.onclick = async () => {
          const checked = document.querySelector('input[name="selected_goal"]:checked');
          if (!checked) return alert("Please select a target goal.");
          saveBtn.disabled = true;
          try {
            const saved = await saveGoal(checked.value);
            if (statusEl && saved.active_goal) {
              statusEl.textContent = `Saved active goal: ${saved.active_goal.goal_id}`;
            }
            window.location.href = "/roadmap";
          } catch (e) {
            alert("Error saving goal: " + e.message);
            saveBtn.disabled = false;
          }
        };
      }

      const btn = document.getElementById("btn-build-roadmap");
      if (btn) {
        btn.onclick = async () => {
          const checked = document.querySelector('input[name="selected_goal"]:checked');
          if (!checked) return alert("Please select a target goal.");
          const goalId = checked.value;

          btn.disabled = true;
          btn.textContent = "Saving Goal & Building Roadmap...";

          try {
            await saveGoal(goalId);
            const buildRes = await fetch("/api/roadmap/generate", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ student_id: studentId, goal_id: goalId })
            });
            if (!buildRes.ok) {
              const err = await buildRes.json().catch(() => ({}));
              throw new Error(err.detail || "Failed to generate plan");
            }
            window.location.href = "/roadmap";
          } catch (e) {
            alert("Error building roadmap: " + e.message);
            btn.disabled = false;
            btn.textContent = "🚀 Build My Roadmap";
          }
        };
      }
    } catch (err) {
      container.innerHTML = `<div class="alert alert-danger">Error loading goals: ${err.message}</div>`;
    }
  },

  // ---------------------------------------------------------------------------
  // Page 3: Roadmap
  // ---------------------------------------------------------------------------
  async initRoadmap() {
    const studentId = this.getActiveStudentId();
    const container = document.getElementById("roadmap-container");
    const warningsEl = document.getElementById("roadmap-warnings");
    const proposalsEl = document.getElementById("roadmap-proposals");
    if (!container) return;

    try {
      const stuRes = await fetch(`/api/students/${encodeURIComponent(studentId)}`);
      if (!stuRes.ok) {
        container.innerHTML = `<div class="alert alert-danger">Student not found.</div>`;
        return;
      }
      const stuData = await stuRes.json();
      if (!(stuData.active_goal && stuData.active_goal.goal_id)) {
        container.innerHTML = `
          <div class="card" style="text-align: center; padding: 40px;">
            <h3>No Active Goal Selected</h3>
            <p style="color: var(--text-muted); margin: 12px 0;">Choose a goal first before generating your roadmap.</p>
            <a href="/goals" class="btn btn-primary">Choose a Goal</a>
          </div>
        `;
        return;
      }

      const res = await fetch(`/api/roadmap/${encodeURIComponent(studentId)}`);
      if (!res.ok) {
        container.innerHTML = `
          <div class="card" style="text-align: center; padding: 40px;">
            <h3>No Roadmap Generated Yet</h3>
            <p style="color: var(--text-muted); margin: 12px 0;">Choose a goal first or build your personalized curriculum roadmap.</p>
            <a href="/goals" class="btn btn-primary">Choose a Goal</a>
          </div>
        `;
        return;
      }
      const data = await res.json();

      // Warnings
      if (warningsEl) {
        const warns = data.warnings || [];
        if (warns.length > 0) {
          warningsEl.innerHTML = warns.map(w => `
            <div class="alert alert-warning" style="margin-bottom: 8px;">
              <strong>⚠️ Advisory Notice:</strong> ${w}
            </div>
          `).join("");
        } else {
          warningsEl.innerHTML = "";
        }
      }

      // Version badge
      const verEl = document.getElementById("roadmap-version-badge");
      if (verEl) {
        const rawDate = data.last_updated || data.created_at;
        const formattedDate = rawDate
          ? new Date(rawDate).toLocaleDateString("en-IN", { year: "numeric", month: "short", day: "numeric" })
          : "N/A";
        verEl.innerHTML = `
          <span class="badge badge-info" style="font-size: 0.9rem; padding: 6px 12px;">
            Plan for: ${data.goal_name || data.goal_id} · version ${data.version} · last updated ${formattedDate}
          </span>
          <span style="font-size: 0.85rem; color: var(--text-muted); margin-left: 12px;">
            Total Planned Credits: <strong>${data.total_credits}</strong> across ${data.total_items} items
          </span>
        `;
      }

      // Pending proposals
      if (proposalsEl) {
        const props = data.pending_proposals || [];
        if (props.length > 0) {
          proposalsEl.innerHTML = `
            <div class="alert alert-info" style="display: flex; justify-content: space-between; align-items: center;">
              <div>
                <strong>⚖ ${props.length} Pending Change Proposal(s) awaiting your decision.</strong>
              </div>
              <a href="/approvals" class="btn btn-sm btn-primary">Review Proposals</a>
            </div>
          `;
        } else {
          proposalsEl.innerHTML = "";
        }
      }

      // Semesters
      container.innerHTML = (data.semesters || []).map(sem => `
        <div class="card" style="margin-bottom: 24px;">
          <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--border-light); padding-bottom: 12px; margin-bottom: 16px;">
            <h3 style="font-size: 1.2rem; color: var(--color-primary);">Semester ${sem.semester_number}</h3>
            <span class="badge badge-info" style="font-size: 0.85rem;">
              Credits: ${sem.semester_credits}
            </span>
          </div>

          <div style="display: flex; flex-direction: column; gap: 12px;">
            ${sem.items.map(it => {
              const hasWeeks = it.week_start !== null && it.week_start !== undefined && it.week_end !== null && it.week_end !== undefined;
              const weekLabel = hasWeeks
                ? (it.week_start === it.week_end ? `Week ${it.week_start}` : `Weeks ${it.week_start}–${it.week_end}`)
                : `${it.credits} Credits`;
              const kbRefs = it.kb_refs || [];
              return `
              <div style="border: 1px solid var(--border-light); border-radius: var(--radius-md); padding: 14px; background: #fafafa;">
                <div style="display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 8px;">
                  <div>
                    <span class="badge badge-code" style="font-size: 0.85rem;">${it.kb_code}</span>
                    <span class="badge badge-${it.status === 'verified' ? 'verified' : 'draft'}">${it.status}</span>
                    ${hasWeeks ? `<span class="badge badge-info">${weekLabel}</span>` : ''}
                    <strong style="font-size: 1.05rem; margin-left: 8px; color: var(--text-primary);">${it.title}</strong>
                  </div>
                  <span style="font-size: 0.85rem; font-weight: 700; color: var(--text-secondary);">${hasWeeks ? `${it.prep_hours_weekly || it.estimated_hours || 0} hrs/wk` : `${it.credits} Credits`}</span>
                </div>

                <div style="margin-top: 8px; font-size: 0.875rem; color: var(--text-secondary); line-height: 1.5;">
                  <strong>Why:</strong> ${it.reason?.why_this || it.reason?.intent || 'Curriculum Requirement'}
                </div>

                ${kbRefs.length ? `
                  <div style="margin-top: 6px; font-size: 0.8rem; color: var(--text-muted);">
                    KB Refs: ${kbRefs.map(r => `<code>${r}</code>`).join(", ")}
                  </div>
                ` : ''}

                ${it.reason?.target_skills?.length ? `
                  <div style="margin-top: 6px; font-size: 0.8rem; color: var(--text-muted);">
                    Skills: ${it.reason.target_skills.map(s => `<code>${s}</code>`).join(", ")}
                  </div>
                ` : ''}
              </div>
            `;
            }).join("")}
          </div>
        </div>
      `).join("");

    } catch (err) {
      container.innerHTML = `<div class="alert alert-danger">Error loading roadmap: ${err.message}</div>`;
    }
  },

  // ---------------------------------------------------------------------------
  // Page 4: Diagnostic
  // ---------------------------------------------------------------------------
  async initDiagnostic() {
    const studentId = this.getActiveStudentId();
    const container = document.getElementById("diagnostic-container");
    if (!container) return;

    // Fetch canonical skill display names from kb.skill
    let skillMap = {};
    try {
      const sRes = await fetch("/api/skills");
      if (sRes.ok) {
        skillMap = await sRes.json();
      }
    } catch (_) {}

    // Helper: format skill ID using kb.skill name (fallback to id)
    const formatSkillName = (s) => {
      if (!s) return "";
      return skillMap[s] || s;
    };

    // Helper: extract option key (A, B, C, D)
    const getOptionKey = (opt) => {
      if (!opt) return "";
      const str = String(opt).trim();
      if (str.includes(":")) return str.split(":")[0].trim().toUpperCase();
      if (str.includes(")")) return str.split(")")[0].trim().toUpperCase();
      return str.charAt(0).toUpperCase();
    };

    // Helper: render completion view
    const renderCompletion = async (sessionId, statusData) => {
      const reasonCode = statusData.completion_reason || "completed";
      let reasonText = "Assessment concluded successfully.";
      if (reasonCode === "confidence_reached") {
        reasonText = "Target ability confidence achieved across candidate domain skills.";
      } else if (reasonCode === "max_items") {
        reasonText = "Maximum assessment question limit reached (8/8 items answered).";
      } else if (reasonCode === "item_pool_exhausted") {
        reasonText = "All available questions in the question bank have been completed.";
      }

      const skillsWithout = statusData.skills_without_items || [];
      const skillsWithoutHtml = skillsWithout.length > 0 ? `
        <div class="alert alert-warning" style="margin: 16px 0; text-align: left; background: #fff3cd; color: #856404; border: 1px solid #ffeeba; border-radius: var(--radius-md); padding: 12px 16px;">
          <strong>Notice:</strong> No practice questions are available yet for: 
          <strong>${skillsWithout.map(formatSkillName).join(", ")}</strong>.
        </div>
      ` : "";

      container.innerHTML = `
        <div class="card" style="text-align: center; padding: 36px; max-width: 720px; margin: 0 auto;">
          <span class="badge badge-complete" style="font-size: 1rem; padding: 6px 16px; margin-bottom: 16px;">
            ✓ ASSESSMENT COMPLETE
          </span>
          <h2 style="margin: 16px 0; color: var(--color-primary);">Adaptive Diagnostic Finished</h2>
          <p style="font-size: 1.05rem; color: var(--text-secondary); margin-bottom: 20px;">
            ${reasonText}
          </p>
          ${skillsWithoutHtml}
          <div style="display: flex; justify-content: center; gap: 12px; margin-top: 24px; flex-wrap: wrap;">
            <button id="btn-review-answers" class="btn btn-secondary">Review Answers</button>
            <button id="btn-restart-diag" class="btn btn-primary">Start a New Diagnostic</button>
            <a href="/roadmap" class="btn btn-secondary">View Roadmap</a>
          </div>
          <div id="diag-review-container" style="margin-top: 28px; text-align: left;"></div>
        </div>
      `;

      const restartBtn = document.getElementById("btn-restart-diag");
      if (restartBtn) {
        restartBtn.onclick = () => {
          sessionStorage.removeItem("ebuddy_diag_session_id");
          sessionStorage.removeItem("ebuddy_diag_student_id");
          startNewSession();
        };
      }

      const reviewBtn = document.getElementById("btn-review-answers");
      if (reviewBtn) {
        reviewBtn.onclick = async () => {
          reviewBtn.disabled = true;
          reviewBtn.textContent = "Loading Review...";
          const revContainer = document.getElementById("diag-review-container");
          try {
            const revRes = await fetch(`/api/diagnostic/${sessionId}/review?student_id=${encodeURIComponent(studentId)}`);
            if (!revRes.ok) {
              const err = await revRes.json();
              revContainer.innerHTML = `<div class="alert alert-danger" style="margin-top: 12px;">Failed to load review: ${err.detail || revRes.statusText}</div>`;
              reviewBtn.disabled = false;
              reviewBtn.textContent = "Review Answers";
              return;
            }
            const revData = await revRes.json();
            
            // Render Skill Summary
            const skillSummary = revData.skill_summary || {};
            const skillSummaryHtml = Object.keys(skillSummary).length > 0 ? `
              <div style="margin-bottom: 24px; padding: 16px; background: #f8f9fa; border-radius: var(--radius-md); border: 1px solid var(--border-light);">
                <h4 style="margin: 0 0 12px 0; font-size: 1rem; color: var(--text-primary);">Skill Performance Summary</h4>
                <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px;">
                  ${Object.entries(skillSummary).map(([sk, info]) => `
                    <div style="padding: 10px 14px; background: white; border: 1px solid var(--border-light); border-radius: 6px;">
                      <div style="font-weight: 600; font-size: 0.9rem; margin-bottom: 4px;">${formatSkillName(sk)}</div>
                      <div style="font-size: 0.85rem; color: var(--text-secondary);">
                        Score: <strong>${info.correct}/${info.answered}</strong> (${Math.round((info.correct / (info.answered || 1)) * 100)}%)
                      </div>
                    </div>
                  `).join("")}
                </div>
              </div>
            ` : "";

            // Render Questions List
            const itemsHtml = (revData.items || []).map((it, idx) => `
              <div style="padding: 16px; margin-bottom: 16px; background: white; border: 1px solid var(--border-light); border-left: 4px solid ${it.is_correct ? '#28a745' : '#dc3545'}; border-radius: 6px;">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
                  <span style="font-weight: 700; font-size: 0.9rem; color: var(--text-secondary);">Item ${idx + 1} (${it.exercise_id})</span>
                  <span class="badge badge-${it.is_correct ? 'correct' : 'incorrect'}" style="font-weight: 600;">
                    ${it.is_correct ? '✓ Correct' : '✗ Incorrect'}
                  </span>
                </div>
                <div style="font-size: 0.85rem; color: var(--color-primary); margin-bottom: 6px; font-weight: 500;">
                  ${formatSkillName(it.skill_id)}
                </div>
                <div style="font-size: 0.95rem; margin-bottom: 12px; color: var(--text-primary); line-height: 1.5;">
                  ${it.question_text}
                </div>
                <div style="font-size: 0.88rem; margin-bottom: 6px;">
                  <strong>Your Answer:</strong> <span style="color: ${it.is_correct ? '#28a745' : '#dc3545'};">${it.answer || "(None)"}</span>
                </div>
                <div style="font-size: 0.88rem; color: #155724; background: #d4edda; padding: 6px 10px; border-radius: 4px; display: inline-block;">
                  <strong>Correct Answer:</strong> ${it.correct_option}
                </div>
              </div>
            `).join("");

            revContainer.innerHTML = `
              <hr style="margin: 24px 0; border: none; border-top: 1px solid var(--border-light);" />
              <h3 style="font-size: 1.2rem; margin-bottom: 16px; color: var(--text-primary);">Detailed Assessment Review</h3>
              ${skillSummaryHtml}
              ${itemsHtml}
            `;
            reviewBtn.style.display = "none";
          } catch (e) {
            revContainer.innerHTML = `<div class="alert alert-danger" style="margin-top: 12px;">Error retrieving review: ${e.message}</div>`;
            reviewBtn.disabled = false;
            reviewBtn.textContent = "Review Answers";
          }
        };
      }
    };

    // Helper: render question card
    const renderQuestion = (sessionId, question, progress, itemStatus) => {
      const qNum = (progress.answered || 0) + 1;
      const maxItems = progress.max_items || 8;
      const statusBadge = `<span class="badge" style="background: #fff3cd; color: #856404; border: 1px solid #ffeeba; font-size: 0.8rem; padding: 3px 8px; border-radius: 4px; font-weight: 600;">Draft – not yet reviewed</span>`;
      const isNumeric = question.exercise_type === "numeric";

      container.innerHTML = `
        <div class="card" style="max-width: 760px; margin: 0 auto;">
          <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; border-bottom: 1px solid var(--border-light); padding-bottom: 12px; flex-wrap: wrap; gap: 8px;">
            <div style="display: flex; gap: 8px; align-items: center; flex-wrap: wrap;">
              <span class="badge badge-code">${question.exercise_id}</span>
              ${statusBadge}
              <span class="badge badge-info">${formatSkillName(question.skill_id)}</span>
            </div>
            <span style="font-weight: 700; font-size: 0.95rem; color: var(--text-secondary);">
              Question ${qNum} of ${maxItems}
            </span>
          </div>

          <h3 style="font-size: 1.15rem; line-height: 1.6; margin-bottom: 20px; color: var(--text-primary); font-weight: 600;">
            ${question.question_text}
          </h3>

          ${isNumeric ? `
            <div id="diag-numeric-group" style="margin-bottom: 24px;">
              <label for="diag-numeric-input" style="display: block; font-size: 0.9rem; font-weight: 600; color: var(--text-secondary); margin-bottom: 8px;">
                Type your numeric answer (TITA / exact value):
              </label>
              <input id="diag-numeric-input" type="text" inputmode="decimal" autocomplete="off" placeholder="Enter numeric value (e.g. 24 or -4)" style="width: 100%; max-width: 320px; padding: 12px 14px; font-size: 1rem; border: 1px solid var(--border-light); border-radius: var(--radius-md); background: #fafafa;">
            </div>
          ` : `
            <div id="diag-options-group" style="display: flex; flex-direction: column; gap: 12px; margin-bottom: 24px;">
              ${(question.options || []).map((opt) => {
                const optKey = getOptionKey(opt);
                return `
                  <label style="display: flex; gap: 12px; align-items: flex-start; padding: 12px 16px; border: 1px solid var(--border-light); border-radius: var(--radius-md); cursor: pointer; background: #fafafa; transition: border-color 0.15s ease;">
                    <input type="radio" name="diag_opt" value="${optKey}" style="margin-top: 3px; width: 18px; height: 18px; cursor: pointer;">
                    <span style="font-size: 0.95rem; line-height: 1.5; color: var(--text-primary);">${opt}</span>
                  </label>
                `;
              }).join("")}
            </div>
          `}

          <div id="diag-error-box"></div>
          <div id="diag-feedback-box" style="margin-bottom: 16px;"></div>

          <div style="display: flex; justify-content: space-between; align-items: center; border-top: 1px solid var(--border-light); padding-top: 16px;">
            <span style="font-size: 0.85rem; color: var(--text-muted);">
              Selection: Strict deterministic evaluation
            </span>
            <button id="btn-submit-answer" class="btn btn-primary" disabled>Submit Answer</button>
          </div>
        </div>
      `;

      const submitBtn = document.getElementById("btn-submit-answer");
      const radioInputs = container.querySelectorAll('input[name="diag_opt"]');
      const numericInput = document.getElementById("diag-numeric-input");
      const errorBox = document.getElementById("diag-error-box");
      const feedbackBox = document.getElementById("diag-feedback-box");

      if (isNumeric && numericInput) {
        numericInput.addEventListener("input", () => {
          const val = numericInput.value.trim();
          submitBtn.disabled = val.length === 0;
          errorBox.innerHTML = "";
        });
        numericInput.addEventListener("keydown", (e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            if (numericInput.value.trim().length > 0 && !submitBtn.disabled) {
              submitBtn.click();
            } else if (numericInput.value.trim().length === 0) {
              errorBox.innerHTML = `<div class="alert alert-danger" style="margin-bottom: 16px;">Please enter a numeric answer before submitting.</div>`;
            }
          }
        });
      } else {
        // Enable submit button once an option is chosen
        radioInputs.forEach(radio => {
          radio.addEventListener("change", () => {
            submitBtn.disabled = false;
            errorBox.innerHTML = "";
          });
        });
      }

      submitBtn.onclick = async () => {
        let chosenKey = "";
        if (isNumeric && numericInput) {
          chosenKey = numericInput.value.trim();
          if (!chosenKey) {
            errorBox.innerHTML = `<div class="alert alert-danger" style="margin-bottom: 16px;">Please enter a numeric answer before submitting.</div>`;
            return;
          }
        } else {
          const checked = container.querySelector('input[name="diag_opt"]:checked');
          if (!checked) {
            errorBox.innerHTML = `<div class="alert alert-danger" style="margin-bottom: 16px;">Please choose an answer before submitting.</div>`;
            return;
          }
          chosenKey = checked.value;
        }

        submitBtn.disabled = true;
        submitBtn.textContent = "Submitting...";
        errorBox.innerHTML = "";

        try {
          const ansRes = await fetch("/api/diagnostic/answer", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              student_id: studentId,
              session_id: sessionId,
              exercise_id: question.exercise_id,
              answer: chosenKey
            })
          });

          if (!ansRes.ok) {
            const errData = await ansRes.json().catch(() => ({}));
            const detail = String(errData.detail || "");

            if (ansRes.status === 422 || detail === "empty_answer") {
              errorBox.innerHTML = `<div class="alert alert-danger" style="margin-bottom: 16px;">Please select an option before submitting.</div>`;
              submitBtn.disabled = false;
              submitBtn.textContent = "Submit Answer";
              return;
            }

            if (detail.includes("not_current_exercise") || detail.includes("already_answered")) {
              errorBox.innerHTML = `<div class="alert alert-warning" style="margin-bottom: 16px;">This question is no longer current. Reloading current question...</div>`;
              setTimeout(() => loadActiveSession(sessionId), 1000);
              return;
            }

            if (detail.includes("session_not_found") || detail.includes("session_not_active")) {
              errorBox.innerHTML = `
                <div class="alert alert-danger" style="margin-bottom: 16px;">
                  Session expired or inactive.
                  <button id="btn-start-new-inline" class="btn btn-secondary btn-sm" style="margin-left: 8px;">Start a new diagnostic</button>
                </div>
              `;
              const btnNew = document.getElementById("btn-start-new-inline");
              if (btnNew) btnNew.onclick = () => {
                sessionStorage.removeItem("ebuddy_diag_session_id");
                sessionStorage.removeItem("ebuddy_diag_student_id");
                startNewSession();
              };
              return;
            }

            if (ansRes.status === 503 || detail.includes("database_unavailable")) {
              errorBox.innerHTML = `<div class="alert alert-danger" style="margin-bottom: 16px;">Service unavailable, try again.</div>`;
              submitBtn.disabled = false;
              submitBtn.textContent = "Submit Answer";
              return;
            }

            errorBox.innerHTML = `<div class="alert alert-danger" style="margin-bottom: 16px;">Error: ${detail || ansRes.statusText}</div>`;
            submitBtn.disabled = false;
            submitBtn.textContent = "Submit Answer";
            return;
          }

          const ansData = await ansRes.json();
          feedbackBox.innerHTML = `
            <div class="alert ${ansData.is_correct ? 'alert-info' : 'alert-warning'}" style="padding: 10px 16px;">
              <strong>${ansData.is_correct ? '✓ Correct' : '✗ Incorrect'}</strong>
            </div>
          `;

          setTimeout(() => {
            if (ansData.status === "completed" || !ansData.next_question) {
              renderCompletion(sessionId, ansData);
            } else {
              renderQuestion(sessionId, ansData.next_question, ansData.progress, ansData.next_question.item_status || ansData.item_status);
            }
          }, 800);

        } catch (err) {
          errorBox.innerHTML = `<div class="alert alert-danger" style="margin-bottom: 16px;">Network error: ${err.message}</div>`;
          submitBtn.disabled = false;
          submitBtn.textContent = "Submit Answer";
        }
      };
    };

    // Helper: load active session via GET /api/diagnostic/next
    const loadActiveSession = async (sessionId) => {
      try {
        const nextRes = await fetch(`/api/diagnostic/next?session_id=${encodeURIComponent(sessionId)}&student_id=${encodeURIComponent(studentId)}`);
        if (!nextRes.ok) {
          sessionStorage.removeItem("ebuddy_diag_session_id");
          sessionStorage.removeItem("ebuddy_diag_student_id");
          await startNewSession();
          return;
        }

        const nextData = await nextRes.json();
        if (nextData.status === "completed" || !nextData.question) {
          renderCompletion(sessionId, nextData);
        } else {
          renderQuestion(sessionId, nextData.question, nextData.progress, nextData.question.item_status);
        }
      } catch (err) {
        container.innerHTML = `<div class="alert alert-danger">Error retrieving question: ${err.message}</div>`;
      }
    };

    // Helper: start new session via POST /api/diagnostic/start
    const startNewSession = async () => {
      container.innerHTML = `<div style="color: var(--text-muted); padding: 40px 0; text-align: center;">Starting diagnostic assessment...</div>`;
      try {
        const stuRes = await fetch(`/api/students/${encodeURIComponent(studentId)}`);
        if (!stuRes.ok) {
          container.innerHTML = `<div class="alert alert-danger">Student profile not found.</div>`;
          return;
        }
        const stuData = await stuRes.json();
        const goalId = stuData.active_goal ? stuData.active_goal.goal_id : null;
        if (!goalId) {
          container.innerHTML = `
            <div class="card" style="text-align: center; padding: 40px;">
              <h3>No Active Goal Selected</h3>
              <p style="color: var(--text-muted); margin: 12px 0;">Choose a goal first before starting your diagnostic assessment.</p>
              <a href="/goals" class="btn btn-primary">Choose a Goal</a>
            </div>
          `;
          return;
        }

        const startPayload = { student_id: studentId, goal_id: goalId };

        const startRes = await fetch("/api/diagnostic/start", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(startPayload)
        });

        if (startRes.status === 409) {
          container.innerHTML = `
            <div class="card" style="text-align: center; padding: 40px;">
              <h3>No Active Goal Selected</h3>
              <p style="color: var(--text-muted); margin: 12px 0;">Choose a goal first before starting your diagnostic assessment.</p>
              <a href="/goals" class="btn btn-primary">Choose a Goal</a>
            </div>
          `;
          return;
        }
        if (!startRes.ok) {
          const errData = await startRes.json().catch(() => ({}));
          container.innerHTML = `<div class="alert alert-danger">Failed to start diagnostic: ${errData.detail || startRes.statusText}</div>`;
          return;
        }

        const startData = await startRes.json();
        sessionStorage.setItem("ebuddy_diag_session_id", startData.session_id);
        sessionStorage.setItem("ebuddy_diag_student_id", studentId);

        if (startData.status === "completed" || !startData.question) {
          renderCompletion(startData.session_id, startData);
        } else {
          renderQuestion(startData.session_id, startData.question, startData.progress, startData.question.item_status);
        }
      } catch (err) {
        container.innerHTML = `<div class="alert alert-danger">Failed to start assessment: ${err.message}</div>`;
      }
    };

    // Entry point: check existing session in sessionStorage
    const savedSessionId = sessionStorage.getItem("ebuddy_diag_session_id");
    const savedStudentId = sessionStorage.getItem("ebuddy_diag_student_id");

    if (savedSessionId && savedStudentId === studentId) {
      await loadActiveSession(savedSessionId);
    } else {
      await startNewSession();
    }
  },

  // ---------------------------------------------------------------------------
  // Page 5: Tutor Chat
  // ---------------------------------------------------------------------------
  async initChat() {
    const studentId = this.getActiveStudentId();
    const messagesEl = document.getElementById("chat-messages");
    const inputEl = document.getElementById("chat-input");
    const sendBtn = document.getElementById("btn-chat-send");
    if (!messagesEl || !inputEl || !sendBtn) return;

    const appendMessage = (sender, text, meta = null) => {
      const bubble = document.createElement("div");
      bubble.className = `chat-bubble ${sender}`;

      let metaHtml = "";
      if (meta && meta.cited_codes && meta.cited_codes.length > 0) {
        metaHtml = `
          <div style="margin-top: 8px; padding-top: 6px; border-top: 1px dashed rgba(0,0,0,0.15); font-size: 0.8rem;">
            <strong>Cited KB Entities:</strong> ${meta.cited_codes.map(c => `<span class="badge badge-code">${c}</span>`).join(" ")}
          </div>
        `;
      }

      if (meta && meta.intent) {
        metaHtml = `
          <div style="margin-bottom: 4px; font-size: 0.75rem; color: var(--text-muted); text-transform: uppercase;">
            Intent: <strong>${meta.intent}</strong>
          </div>
        ` + metaHtml;
      }

      bubble.innerHTML = `<div>${text.replace(/\n/g, '<br>')}</div>${metaHtml}`;
      messagesEl.appendChild(bubble);
      messagesEl.scrollTop = messagesEl.scrollHeight;
    };

    // Welcome greeting
    appendMessage("buddy", "Hello! I am your IIT Bhubaneswar academic learning buddy. Ask me questions regarding your course requirements, prerequisites, study schedule adjustments, or workload constraints.");

    const sendMessage = async () => {
      const text = inputEl.value.trim();
      if (!text) return;

      appendMessage("student", text);
      inputEl.value = "";
      sendBtn.disabled = true;

      try {
        const res = await fetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ student_id: studentId, message: text })
        });
        const data = await res.json();
        appendMessage("buddy", data.response || "No response generated.", {
          intent: data.inferred_intent,
          cited_codes: data.cited_kb_codes
        });
      } catch (err) {
        appendMessage("buddy", "Error connecting to tutor service: " + err.message);
      } finally {
        sendBtn.disabled = false;
      }
    };

    sendBtn.onclick = sendMessage;
    inputEl.onkeydown = (e) => {
      if (e.key === "Enter") sendMessage();
    };

    // Quick prompt buttons
    document.querySelectorAll(".quick-prompt-btn").forEach(b => {
      b.onclick = () => {
        inputEl.value = b.getAttribute("data-prompt");
        sendMessage();
      };
    });
  },

  // ---------------------------------------------------------------------------
  // Page 6: Approvals
  // ---------------------------------------------------------------------------
  async initApprovals() {
    const studentId = this.getActiveStudentId();
    const container = document.getElementById("approvals-container");
    if (!container) return;

    try {
      const res = await fetch(`/api/proposals/${studentId}`);
      const data = await res.json();
      const proposals = data.proposals || [];

      if (proposals.length === 0) {
        container.innerHTML = `
          <div class="card" style="text-align: center; padding: 40px;">
            <h3>No Pending Change Proposals</h3>
            <p style="color: var(--text-muted); margin-top: 8px;">
              Proposals created by Agent 2 (Learning Resources), Agent 3 (Assessment Remediation), or Agent 4 (Workload/Credit Adjustments) will appear here for your approval.
            </p>
          </div>
        `;
        return;
      }

      container.innerHTML = proposals.map(p => `
        <div class="card" style="margin-bottom: 20px;">
          <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 12px;">
            <div>
              <span class="badge badge-code">${p.proposal_id}</span>
              <span class="badge badge-draft">AWAITING APPROVAL</span>
              <span class="badge badge-info">${p.proposer_agent}</span>
            </div>
            <span style="font-size: 0.85rem; font-weight: 700; color: var(--color-primary);">${p.proposal_type}</span>
          </div>

          <h3 style="font-size: 1.1rem; color: var(--color-primary); margin-bottom: 6px;">${p.impact_summary}</h3>
          <p style="color: var(--text-secondary); font-size: 0.95rem; margin-bottom: 12px; line-height: 1.5;">
            <strong>Reasoning:</strong> ${p.reasoning}
          </p>

          <div style="background: var(--bg-subtle); padding: 12px; border-radius: var(--radius-sm); font-size: 0.85rem; margin-bottom: 16px;">
            <strong>Proposed Modifications:</strong>
            <pre style="margin-top: 4px; font-family: var(--font-mono); white-space: pre-wrap;">${JSON.stringify(p.proposed_modifications, null, 2)}</pre>
          </div>

          <div style="display: flex; gap: 12px; justify-content: flex-end;">
            <button class="btn btn-danger btn-sm btn-reject-prop" data-id="${p.proposal_id}">✗ Reject</button>
            <button class="btn btn-success btn-sm btn-approve-prop" data-id="${p.proposal_id}">✓ Approve (Re-plan via Agent 1)</button>
          </div>
        </div>
      `).join("");

      // Action Handlers
      container.querySelectorAll(".btn-approve-prop").forEach(btn => {
        btn.onclick = async () => {
          const propId = btn.getAttribute("data-id");
          btn.disabled = true;
          btn.textContent = "Agent 1 Re-planning...";

          try {
            const decRes = await fetch(`/api/proposals/${studentId}/${propId}/decide`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ approve: true, feedback: "Approved via Web UI" })
            });
            const decData = await decRes.json();
            alert(decData.message || "Proposal approved! New roadmap version committed.");
            window.location.reload();
          } catch (e) {
            alert("Error: " + e.message);
            btn.disabled = false;
          }
        };
      });

      container.querySelectorAll(".btn-reject-prop").forEach(btn => {
        btn.onclick = async () => {
          const propId = btn.getAttribute("data-id");
          btn.disabled = true;

          try {
            await fetch(`/api/proposals/${studentId}/${propId}/decide`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ approve: false, feedback: "Rejected via Web UI" })
            });
            alert("Proposal rejected. Current roadmap remains unchanged.");
            window.location.reload();
          } catch (e) {
            alert("Error: " + e.message);
            btn.disabled = false;
          }
        };
      });

    } catch (err) {
      container.innerHTML = `<div class="alert alert-danger">Error loading proposals: ${err.message}</div>`;
    }
  },

  // ---------------------------------------------------------------------------
  // Page 7: Admin
  // ---------------------------------------------------------------------------
  async initAdmin() {
    const statusEl = document.getElementById("admin-status-panel");
    const tableSelect = document.getElementById("admin-table-select");
    const previewEl = document.getElementById("admin-table-preview");
    const reloadBtn = document.getElementById("btn-reload-seed");
    if (!statusEl) return;

    // Load status
    const loadStatus = async () => {
      try {
        const res = await fetch("/api/admin/status");
        const data = await res.json();
        
        statusEl.innerHTML = `
          <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px;">
            <div>
              <div style="font-size: 0.8rem; color: var(--text-muted); font-weight: 700;">DATABASE HEALTH</div>
              <div><span class="badge badge-${data.db_healthy ? 'verified' : 'draft'}">${data.db_healthy ? 'HEALTHY & CONNECTED' : 'DEGRADED'}</span></div>
            </div>
            <div>
              <div style="font-size: 0.8rem; color: var(--text-muted); font-weight: 700;">LLM CONFIGURATION</div>
              <div><span class="badge badge-${data.llm_configured ? 'verified' : 'draft'}">${data.llm_configured ? 'CONFIGURED' : 'UNCONFIGURED (PLACEHOLDER)'}</span></div>
            </div>
            <div>
              <div style="font-size: 0.8rem; color: var(--text-muted); font-weight: 700;">CONFIGURED MODEL</div>
              <div style="font-family: var(--font-mono); font-size: 0.95rem;">${data.configured_llm_model}</div>
            </div>
            <div>
              <div style="font-size: 0.8rem; color: var(--text-muted); font-weight: 700;">ADMINER PORT</div>
              <div style="font-family: var(--font-mono); font-size: 0.95rem;">${data.adminer_port || 8080}</div>
            </div>
          </div>

          <div style="margin-top: 20px; border-top: 1px solid var(--border-light); padding-top: 16px;">
            <div style="font-size: 0.85rem; font-weight: 700; color: var(--text-secondary); margin-bottom: 8px;">CORE ROW COUNTS:</div>
            <div style="display: flex; flex-wrap: wrap; gap: 8px;">
              ${Object.entries(data.counts || {}).map(([k, v]) => `
                <span class="badge badge-code">${k}: <strong>${v}</strong></span>
              `).join(" ")}
            </div>
          </div>
        `;
      } catch (err) {
        statusEl.innerHTML = `<div class="alert alert-danger">Error loading status: ${err.message}</div>`;
      }
    };

    loadStatus();

    // Table viewer
    if (tableSelect && previewEl) {
      const loadTableData = async (tbl) => {
        previewEl.innerHTML = `<div style="padding: 20px; color: var(--text-muted);">Loading ${tbl}...</div>`;
        try {
          const res = await fetch(`/api/admin/tables/${tbl}`);
          const data = await res.json();
          
          if (!data.rows || data.rows.length === 0) {
            previewEl.innerHTML = `<div style="padding: 20px; color: var(--text-muted);">Table ${tbl} is empty.</div>`;
            return;
          }

          const cols = data.columns || [];
          previewEl.innerHTML = `
            <div style="padding: 12px; font-size: 0.85rem; color: var(--text-muted); border-bottom: 1px solid var(--border-light);">
              Showing first <strong>${data.count}</strong> rows of <code>${data.table}</code>
            </div>
            <div class="table-responsive">
              <table>
                <thead>
                  <tr>${cols.map(c => `<th>${c}</th>`).join("")}</tr>
                </thead>
                <tbody>
                  ${data.rows.map(row => `
                    <tr>${cols.map(c => `<td>${row[c] !== null ? String(row[c]).slice(0, 80) : '<em style="color:#94a3b8">null</em>'}</td>`).join("")}</tr>
                  `).join("")}
                </tbody>
              </table>
            </div>
          `;
        } catch (err) {
          previewEl.innerHTML = `<div class="alert alert-danger">Error fetching table data: ${err.message}</div>`;
        }
      };

      tableSelect.addEventListener("change", (e) => {
        loadTableData(e.target.value);
      });

      loadTableData(tableSelect.value);
    }

    // Reload seed button
    if (reloadBtn) {
      reloadBtn.onclick = async () => {
        if (!confirm("Are you sure you want to reset and reload all knowledge base seeds?")) return;
        reloadBtn.disabled = true;
        reloadBtn.textContent = "Reloading Seeds...";

        try {
          const res = await fetch("/api/admin/reload-seed", { method: "POST" });
          const data = await res.json();
          alert(data.message || "Seed reset successful.");
          loadStatus();
          if (tableSelect) tableSelect.dispatchEvent(new Event("change"));
        } catch (err) {
          alert("Error reloading seeds: " + err.message);
        } finally {
          reloadBtn.disabled = false;
          reloadBtn.textContent = "Reload Seed Data";
        }
      };
    }
  }
};

// Initialize on DOM load
document.addEventListener("DOMContentLoaded", () => {
  EBuddy.initNavbar();
});
