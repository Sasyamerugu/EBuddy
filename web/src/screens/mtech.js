/**
 * Core to M.Tech Comprehensive Higher Studies Screen (§13)
 * Mobile-friendly, vanilla JS & CSS, zero external CDN scripts/fonts.
 */

import { api } from '../api/client.js';
import { esc, needStudent } from '../ui.js';

// The app keeps the selected student under state.profile; this screen used to read state.programmeId / state.cgpa,
// which do not exist, so every student was shown as EE with "CGPA: 7.5".
const profileOf = (state) => state.profile || {};
const branchOf = (state) => profileOf(state).programme_id || "BTECH_EE";
const cgpaOf = (state) => (typeof profileOf(state).cgpa === "number" ? profileOf(state).cgpa : null);
const yearOf = (state) => profileOf(state).year || (profileOf(state).current_semester ? Math.ceil(profileOf(state).current_semester / 2) : null);

// Tabs below still show fixed illustration figures: there is no student-facing M.Tech API for mocks, topic
// mastery or the shortlist yet. Say so on screen instead of presenting them as this student's results.
const SAMPLE_NOTE = `<div class="alert alert-warning" style="margin-bottom:14px;"><strong>Sample figures.</strong>
  The numbers on this tab are a fixed illustration, not computed from your evidence yet. Use the Adapt Simulator's
  M.Tech scenarios for computed results.</div>`;

function weeksUntil(isoDate) {
  const ms = new Date(isoDate + "T00:00:00") - new Date();
  return Math.max(0, Math.round(ms / (7 * 24 * 3600 * 1000)));
}

export function renderMTechScreen(container, state, navigate) {
  if (!state.studentId) { needStudent(container); return; }
  const branch = branchOf(state);
  const paperCode = branch.includes("EE") ? "EE" : "MT";
  const studentId = state.studentId;

  container.innerHTML = `
    <div class="screen-card">
      <div class="screen-header">
        <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;">
          <div>
            <h2>Core to M.Tech & Higher Studies Hub</h2>
            <p class="subtitle">Pathway: B.Tech ${branch.replace('BTECH_', '')} → GATE ${paperCode} → M.Tech / MS(R) / Direct PhD / PSU</p>
          </div>
          <span class="badge" style="background: var(--bg-subtle); color: var(--color-primary); border: 1px solid var(--border-color); font-size: 0.85rem; padding: 4px 10px; border-radius: 6px;">
            Target Cycle: GATE 2027 (~${weeksUntil("2027-02-06")} weeks to the 6 Feb 2027 date in the knowledge base; date not verified)
          </span>
        </div>
      </div>

      <!-- Navigation Tabs -->
      <div style="display: flex; gap: 8px; border-bottom: 2px solid var(--border-color); margin-bottom: 20px; overflow-x: auto; padding-bottom: 4px;">
        <button class="tab-btn active" data-tab="tab-overview" style="padding: 8px 16px; border: none; background: var(--color-primary); color: var(--on-accent); border-radius: 6px; cursor: pointer; font-weight: 500;">Weekly Plan & Focus</button>
        <button class="tab-btn" data-tab="tab-eligibility" style="padding: 8px 16px; border: none; background: var(--bg-subtle); color: var(--text-muted); border-radius: 6px; cursor: pointer; font-weight: 500;">Eligibility & Route Fit</button>
        <button class="tab-btn" data-tab="tab-mastery" style="padding: 8px 16px; border: none; background: var(--bg-subtle); color: var(--text-muted); border-radius: 6px; cursor: pointer; font-weight: 500;">Topic Mastery Map</button>
        <button class="tab-btn" data-tab="tab-mocks" style="padding: 8px 16px; border: none; background: var(--bg-subtle); color: var(--text-muted); border-radius: 6px; cursor: pointer; font-weight: 500;">Mocks & Score Band</button>
        <button class="tab-btn" data-tab="tab-shortlist" style="padding: 8px 16px; border: none; background: var(--bg-subtle); color: var(--text-muted); border-radius: 6px; cursor: pointer; font-weight: 500;">Programmes Shortlist</button>
        <button class="tab-btn" data-tab="tab-tracker" style="padding: 8px 16px; border: none; background: var(--bg-subtle); color: var(--text-muted); border-radius: 6px; cursor: pointer; font-weight: 500;">Tracker & Conflicts</button>
        <button class="tab-btn" data-tab="tab-interview" style="padding: 8px 16px; border: none; background: var(--bg-subtle); color: var(--text-muted); border-radius: 6px; cursor: pointer; font-weight: 500;">Interview & SOP</button>
        <button class="tab-btn" data-tab="tab-postresult" style="padding: 8px 16px; border: none; background: var(--bg-subtle); color: var(--text-muted); border-radius: 6px; cursor: pointer; font-weight: 500;">Post-Result Re-Plan</button>
      </div>

      <!-- Tab Content Area -->
      <div id="mtech-tab-content">
        <!-- Rendered dynamically -->
      </div>
    </div>
  `;

  const contentArea = container.querySelector("#mtech-tab-content");
  const tabButtons = container.querySelectorAll(".tab-btn");

  function switchTab(tabId) {
    tabButtons.forEach(btn => {
      if (btn.dataset.tab === tabId) {
        btn.style.background = "var(--color-primary)";
        btn.style.color = "var(--on-accent)";
      } else {
        btn.style.background = "var(--bg-subtle)";
        btn.style.color = "var(--text-muted)";
      }
    });

    if (tabId === "tab-overview") renderOverviewTab(contentArea, state);
    else if (tabId === "tab-eligibility") renderEligibilityTab(contentArea, state);
    else if (tabId === "tab-mastery") renderMasteryTab(contentArea, state);
    else if (tabId === "tab-mocks") renderMocksTab(contentArea, state);
    else if (tabId === "tab-shortlist") renderShortlistTab(contentArea, state);
    else if (tabId === "tab-tracker") renderTrackerTab(contentArea, state);
    else if (tabId === "tab-interview") renderInterviewTab(contentArea, state);
    else if (tabId === "tab-postresult") renderPostResultTab(contentArea, state);
  }

  tabButtons.forEach(btn => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  // Default to overview tab
  switchTab("tab-overview");
}

function renderOverviewTab(container, state) {
  const branch = branchOf(state);
  const paper = branch.includes("EE") ? "EE" : "MT";

  container.innerHTML = `${SAMPLE_NOTE}
    <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; margin-bottom: 20px;">
      <div style="background: var(--bg-subtle); border: 1px solid var(--border-color); border-radius: 8px; padding: 16px;">
        <span style="font-size: 0.8rem; font-weight: 600; color: var(--text-muted); text-transform: uppercase;">Study Budget Allocation</span>
        <div style="font-size: 1.5rem; font-weight: 700; color: var(--text-main); margin: 4px 0;">15.0 hrs / week</div>
        <p style="font-size: 0.85rem; color: var(--text-muted); margin: 0;">10.5 hrs GATE Core Prep | 4.5 hrs Semester Course Protection</p>
      </div>

      <div style="background: var(--bg-subtle); border: 1px solid var(--border-color); border-radius: 8px; padding: 16px;">
        <span style="font-size: 0.8rem; font-weight: 600; color: var(--text-muted); text-transform: uppercase;">Current Phase</span>
        <div style="font-size: 1.3rem; font-weight: 700; color: var(--text-main); margin: 4px 0;">Phase 1: Foundation & High-Yield Core</div>
        <p style="font-size: 0.85rem; color: var(--color-primary); margin: 0;">Checkpoint: Diagnostic mastery >= 0.50 on foundational concepts</p>
      </div>

      <div style="background: var(--bg-subtle); border: 1px solid var(--border-color); border-radius: 8px; padding: 16px;">
        <span style="font-size: 0.8rem; font-weight: 600; color: var(--text-muted); text-transform: uppercase;">Zero-Timetable Guarantee</span>
        <div style="font-size: 1.1rem; font-weight: 600; color: var(--color-success); margin: 4px 0;">Flexible Weekly Focus</div>
        <p style="font-size: 0.85rem; color: var(--text-muted); margin: 0;">No rigid daily time-slots. You choose when to accomplish weekly study goals.</p>
      </div>
    </div>

    <h3>This Week's Priority Guidance Cards</h3>
    <div style="display: flex; flex-direction: column; gap: 12px; margin-top: 12px;">
      <div style="border: 1px solid var(--border-color); border-left: 4px solid var(--color-primary); border-radius: 8px; padding: 16px; background: var(--bg-surface);">
        <div style="display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 8px;">
          <div>
            <span style="display: inline-block; padding: 2px 8px; background: var(--bg-subtle); color: var(--color-primary); border-radius: 4px; font-size: 0.75rem; font-weight: 600;">Core Subjects</span>
            <span style="display: inline-block; padding: 2px 8px; background: var(--success-soft); color: var(--color-success); border-radius: 4px; font-size: 0.75rem; font-weight: 600;">⚡ Double Benefit: Covers EE2L001 / ML2L001</span>
            <h4 style="margin: 6px 0 4px 0; color: var(--text-main);">${paper === 'EE' ? 'Electric Circuits & Network Theorems' : 'Thermodynamics & Solution Equilibria'}</h4>
          </div>
          <span style="font-weight: 700; color: var(--text-main); font-size: 0.9rem;">4.0 hrs suggested</span>
        </div>
        <p style="margin: 6px 0; font-size: 0.9rem; color: var(--text-main);"><strong>What:</strong> Master Thevenin/Norton conversions and maximum power transfer under sinusoidal excitation.</p>
        <p style="margin: 6px 0; font-size: 0.9rem; color: var(--text-muted);"><strong>How:</strong> Active recall on governing mesh equations, followed by 10 past GATE PYQs.</p>
        <p style="margin: 6px 0; font-size: 0.85rem; color: var(--text-muted);"><strong>Why:</strong> High frequency topic (9 marks 5-yr avg). Tested mastery currently at 45%.</p>
        <div style="display: flex; gap: 8px; margin-top: 10px;">
          <button disabled title="Not connected yet" style="opacity:0.6; cursor:not-allowed; padding: 6px 12px; background: var(--color-success); color: var(--on-accent); border: none; border-radius: 4px; cursor: pointer; font-size: 0.8rem;">✓ Mark Done</button>
          <button disabled title="Not connected yet" style="opacity:0.6; cursor:not-allowed; padding: 6px 12px; background: var(--bg-subtle); color: var(--text-muted); border: none; border-radius: 4px; cursor: pointer; font-size: 0.8rem;">Skip for Now</button>
          <button disabled title="Not connected yet" style="opacity:0.6; cursor:not-allowed; padding: 6px 12px; background: var(--bg-subtle); color: var(--text-muted); border: none; border-radius: 4px; cursor: pointer; font-size: 0.8rem;">Not Useful</button>
        </div>
      </div>

      <div style="border: 1px solid var(--border-color); border-left: 4px solid var(--color-primary); border-radius: 8px; padding: 16px; background: var(--bg-surface);">
        <div style="display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 8px;">
          <div>
            <span style="display: inline-block; padding: 2px 8px; background: var(--color-primary-light); color: var(--color-primary); border-radius: 4px; font-size: 0.75rem; font-weight: 600;">Engineering Mathematics</span>
            <h4 style="margin: 6px 0 4px 0; color: var(--text-main);">Linear Algebra & Eigenvalue Decomposition</h4>
          </div>
          <span style="font-weight: 700; color: var(--text-main); font-size: 0.9rem;">3.5 hrs suggested</span>
        </div>
        <p style="margin: 6px 0; font-size: 0.9rem; color: var(--text-main);"><strong>What:</strong> Solve characteristic equations, rank-nullity problems, and Cayley-Hamilton theorem calculations.</p>
        <p style="margin: 6px 0; font-size: 0.9rem; color: var(--text-muted);"><strong>How:</strong> Timed sectional problem set (25 mins for 10 problems) + NAT precision drill.</p>
        <p style="margin: 6px 0; font-size: 0.85rem; color: var(--text-muted);"><strong>Why:</strong> Foundational prerequisite for control/signals. Guaranteed 3-4 marks on paper.</p>
        <div style="display: flex; gap: 8px; margin-top: 10px;">
          <button disabled title="Not connected yet" style="opacity:0.6; cursor:not-allowed; padding: 6px 12px; background: var(--color-success); color: var(--on-accent); border: none; border-radius: 4px; cursor: pointer; font-size: 0.8rem;">✓ Mark Done</button>
          <button disabled title="Not connected yet" style="opacity:0.6; cursor:not-allowed; padding: 6px 12px; background: var(--bg-subtle); color: var(--text-muted); border: none; border-radius: 4px; cursor: pointer; font-size: 0.8rem;">Skip for Now</button>
        </div>
      </div>
    </div>
  `;
}

function renderEligibilityTab(container, state) {
  const branch = branchOf(state);
  const paper = branch.includes("EE") ? "EE" : "MT";
  const allowedSecond = branch.includes("EE") ? "IN, EC, DA" : "ME, XE, PI";
  const cgpa = cgpaOf(state);
  const year = yearOf(state);
  const eligibleNow = year !== null && year >= 3;

  container.innerHTML = `
    <h3>Deterministic Eligibility & Approved Route Fit</h3>
    ${eligibleNow
      ? `<div style="background: var(--success-soft); border: 1px solid var(--border-color); border-radius: 8px; padding: 16px; margin-bottom: 16px;">
          <h4 style="margin: 0 0 6px 0; color: var(--color-success);">✓ Year ${esc(year)}: eligible to sit GATE (3rd year or above)</h4>`
      : `<div style="background: var(--warning-soft); border: 1px solid var(--border-color); border-radius: 8px; padding: 16px; margin-bottom: 16px;">
          <h4 style="margin: 0 0 6px 0; color: var(--color-warning);">${year ? `Year ${esc(year)}: not eligible yet` : 'Year not recorded'}. GATE needs a student in the 3rd year or above.</h4>`}
      <p style="margin: 0; font-size: 0.9rem; color: var(--text-muted);">
        Rule used by this app: 3rd year or above. Confirm against the official GATE 2027 information brochure. The two-paper list below is sample data.
      </p>
    </div>

    <table style="width: 100%; border-collapse: collapse; margin-top: 10px;">
      <thead>
        <tr style="background: var(--bg-subtle); text-align: left; font-size: 0.85rem;">
          <th style="padding: 10px; border: 1px solid var(--border-color);">Route / Paper Dimension</th>
          <th style="padding: 10px; border: 1px solid var(--border-color);">Your Profile Criteria</th>
          <th style="padding: 10px; border: 1px solid var(--border-color);">Official Rule Status</th>
          <th style="padding: 10px; border: 1px solid var(--border-color);">Rule Citation</th>
        </tr>
      </thead>
      <tbody style="font-size: 0.85rem;">
        <tr>
          <td style="padding: 10px; border: 1px solid var(--border-color);"><strong>Primary Paper</strong></td>
          <td style="padding: 10px; border: 1px solid var(--border-color);">GATE ${paper}</td>
          <td style="padding: 10px; border: 1px solid var(--border-color); color: ${eligibleNow ? 'var(--color-success)' : 'var(--color-warning)'}; font-weight: 600;">${eligibleNow ? 'Eligible now' : 'From 3rd year'}</td>
          <td style="padding: 10px; border: 1px solid var(--border-color);">gate2027.iitm.ac.in/papers</td>
        </tr>
        <tr>
          <td style="padding: 10px; border: 1px solid var(--border-color);"><strong>Two-Paper Combination</strong></td>
          <td style="padding: 10px; border: 1px solid var(--border-color);">Allowed: ${allowedSecond}</td>
          <td style="padding: 10px; border: 1px solid var(--border-color); color: var(--color-success); font-weight: 600;">Permitted Combination</td>
          <td style="padding: 10px; border: 1px solid var(--border-color);">gate2027.iitm.ac.in/two_paper_combinations</td>
        </tr>
        <tr>
          <td style="padding: 10px; border: 1px solid var(--border-color);"><strong>Direct PhD Route</strong></td>
          <td style="padding: 10px; border: 1px solid var(--border-color);">CGPA: ${cgpa === null ? 'not recorded' : esc(cgpa.toFixed(2))}</td>
          <td style="padding: 10px; border: 1px solid var(--border-color); color: ${cgpa !== null && cgpa >= 8.0 ? 'var(--color-success)' : 'var(--color-warning)'}; font-weight: 600;">
            ${cgpa === null ? 'Cannot assess without a CGPA' : (cgpa >= 8.0 ? 'Meets the 8.0 guideline used here' : 'Below the 8.0 guideline used here (M.Tech first recommended)')}
          </td>
          <td style="padding: 10px; border: 1px solid var(--border-color);">iisc.ac.in/admissions/phd</td>
        </tr>
        <tr>
          <td style="padding: 10px; border: 1px solid var(--border-color);"><strong>PSU Recruitment</strong></td>
          <td style="padding: 10px; border: 1px solid var(--border-color);">Discipline: ${esc(branch)}</td>
          <td style="padding: 10px; border: 1px solid var(--border-color); color: var(--color-success); font-weight: 600;">Eligible (POWERGRID, NTPC, SAIL)</td>
          <td style="padding: 10px; border: 1px solid var(--border-color);">careers.psu.gov.in</td>
        </tr>
      </tbody>
    </table>
  `;
}

function renderMasteryTab(container, state) {
  const branch = branchOf(state);
  const paper = branch.includes("EE") ? "EE" : "MT";

  container.innerHTML = `
${SAMPLE_NOTE}
    <h3>GATE ${paper} Syllabus Topic Mastery & Weightage Map</h3>
    <p style="font-size: 0.85rem; color: var(--text-muted);">
      Mastery is calculated via multi-weight Bayesian evidence. Self-declaration (0.2 weight) alone cannot achieve mastery.
    </p>

    <div style="overflow-x: auto; margin-top: 12px;">
      <table style="width: 100%; border-collapse: collapse; font-size: 0.85rem;">
        <thead>
          <tr style="background: var(--bg-subtle); text-align: left;">
            <th style="padding: 8px; border: 1px solid var(--border-color);">Syllabus Section</th>
            <th style="padding: 8px; border: 1px solid var(--border-color);">Topic Name</th>
            <th style="padding: 8px; border: 1px solid var(--border-color);">5-Yr Weightage</th>
            <th style="padding: 8px; border: 1px solid var(--border-color);">Tested Mastery</th>
            <th style="padding: 8px; border: 1px solid var(--border-color);">Evidence Confidence</th>
            <th style="padding: 8px; border: 1px solid var(--border-color);">Curriculum Link</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td style="padding: 8px; border: 1px solid var(--border-color);">General Aptitude</td>
            <td style="padding: 8px; border: 1px solid var(--border-color);">Quantitative & Verbal Reasoning</td>
            <td style="padding: 8px; border: 1px solid var(--border-color);">15.0 Marks</td>
            <td style="padding: 8px; border: 1px solid var(--border-color);"><span style="color: var(--color-success); font-weight: 600;">72% (Proficient)</span></td>
            <td style="padding: 8px; border: 1px solid var(--border-color);">88% (Tested)</td>
            <td style="padding: 8px; border: 1px solid var(--border-color);">General Foundation</td>
          </tr>
          <tr>
            <td style="padding: 8px; border: 1px solid var(--border-color);">Engineering Maths</td>
            <td style="padding: 8px; border: 1px solid var(--border-color);">Linear Algebra & Calculus</td>
            <td style="padding: 8px; border: 1px solid var(--border-color);">13.0 Marks</td>
            <td style="padding: 8px; border: 1px solid var(--border-color);"><span style="color: var(--color-primary); font-weight: 600;">64% (Developing)</span></td>
            <td style="padding: 8px; border: 1px solid var(--border-color);">75% (Tested)</td>
            <td style="padding: 8px; border: 1px solid var(--border-color);">MA1L001 / MA1L002</td>
          </tr>
          <tr>
            <td style="padding: 8px; border: 1px solid var(--border-color);">Core Technical</td>
            <td style="padding: 8px; border: 1px solid var(--border-color);">${paper === 'EE' ? 'Electric Circuits & Network Analysis' : 'Thermodynamics & Kinetics'}</td>
            <td style="padding: 8px; border: 1px solid var(--border-color);">${paper === 'EE' ? '9.5 Marks' : '14.0 Marks'}</td>
            <td style="padding: 8px; border: 1px solid var(--border-color);"><span style="color: var(--color-warning); font-weight: 600;">48% (Focus Needed)</span></td>
            <td style="padding: 8px; border: 1px solid var(--border-color);">60% (Mixed)</td>
            <td style="padding: 8px; border: 1px solid var(--border-color);">${paper === 'EE' ? 'EE2L001' : 'ML2L001'} (Full Match)</td>
          </tr>
          <tr>
            <td style="padding: 8px; border: 1px solid var(--border-color);">Core Technical</td>
            <td style="padding: 8px; border: 1px solid var(--border-color);">${paper === 'EE' ? 'Power Electronics & Drives' : 'Physical Metallurgy & Transformations'}</td>
            <td style="padding: 8px; border: 1px solid var(--border-color);">${paper === 'EE' ? '9.0 Marks' : '15.0 Marks'}</td>
            <td style="padding: 8px; border: 1px solid var(--border-color);"><span style="color: var(--color-error); font-weight: 600;">35% (Weak)</span></td>
            <td style="padding: 8px; border: 1px solid var(--border-color);">50% (Tested)</td>
            <td style="padding: 8px; border: 1px solid var(--border-color);">${paper === 'EE' ? 'EE3L004' : 'ML2L002'}</td>
          </tr>
        </tbody>
      </table>
    </div>
  `;
}

function renderMocksTab(container, state) {
  container.innerHTML = `
${SAMPLE_NOTE}
    <h3>Mock Performance & Predicted Score Band</h3>
    
    <div style="background: var(--bg-subtle); border: 1px solid var(--border-color); border-radius: 8px; padding: 16px; margin-bottom: 20px;">
      <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;">
        <div>
          <span style="font-size: 0.8rem; font-weight: 600; color: var(--text-muted); text-transform: uppercase;">Calibrated Score Band Estimate</span>
          <div style="font-size: 1.8rem; font-weight: 800; color: var(--color-primary);">670 – 745</div>
        </div>
        <span style="background: var(--info-soft); color: var(--color-primary); padding: 4px 10px; border-radius: 6px; font-size: 0.85rem; font-weight: 600;">Derived from 3 Full Mocks</span>
      </div>
      <p style="font-size: 0.85rem; color: var(--text-muted); margin-top: 8px;">
        <em>Uncertainty Note:</em> Score band is an advisory estimate derived from historical mock-to-actual calibration. 
        Actual GATE score depends on exam-day normalization and distribution. Never an admission guarantee.
      </p>
    </div>

    <h4>Error Log Mistake Breakdown</h4>
    <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 10px; margin-top: 10px;">
      <div style="background: var(--error-soft); border: 1px solid var(--border-color); padding: 12px; border-radius: 6px; text-align: center;">
        <div style="font-size: 1.3rem; font-weight: 700; color: var(--color-error);">18%</div>
        <span style="font-size: 0.75rem; color: var(--color-error); font-weight: 600;">Conceptual Gaps</span>
      </div>
      <div style="background: var(--warning-soft); border: 1px solid var(--warning-soft); padding: 12px; border-radius: 6px; text-align: center;">
        <div style="font-size: 1.3rem; font-weight: 700; color: var(--color-warning);">42%</div>
        <span style="font-size: 0.75rem; color: var(--color-warning); font-weight: 600;">Calculation / NAT Slip</span>
      </div>
      <div style="background: var(--bg-subtle); border: 1px solid var(--border-color); padding: 12px; border-radius: 6px; text-align: center;">
        <div style="font-size: 1.3rem; font-weight: 700; color: var(--text-main);">24%</div>
        <span style="font-size: 0.75rem; color: var(--text-muted); font-weight: 600;">Question Misreading</span>
      </div>
      <div style="background: var(--bg-subtle); border: 1px solid var(--border-color); padding: 12px; border-radius: 6px; text-align: center;">
        <div style="font-size: 1.3rem; font-weight: 700; color: var(--text-main);">16%</div>
        <span style="font-size: 0.75rem; color: var(--text-muted); font-weight: 600;">Time Pressure</span>
      </div>
    </div>
  `;
}

function renderShortlistTab(container, state) {
  container.innerHTML = `
${SAMPLE_NOTE}
    <h3>Reach, Target & Safe Programme Shortlist</h3>
    <p style="font-size: 0.85rem; color: var(--text-muted);">
      Tiering is computed by comparing your calibrated score band [670 - 745] against official past closing ranges.
      Unverified demonstration rows are explicitly tagged.
    </p>

    <div style="display: flex; flex-direction: column; gap: 12px; margin-top: 14px;">
      <!-- Reach -->
      <div style="border: 1px solid var(--border-color); background: var(--warning-soft); border-radius: 8px; padding: 14px;">
        <div style="display: flex; justify-content: space-between; align-items: center;">
          <h4 style="margin: 0; color: var(--color-warning);">[Reach] Indian Institute of Science Bangalore - Signal Processing / Microelectronics</h4>
          <span style="background: var(--warning-soft); color: var(--color-warning); padding: 2px 8px; border-radius: 4px; font-size: 0.75rem; font-weight: 700;">Closing: 840–860</span>
        </div>
        <p style="margin: 6px 0; font-size: 0.85rem; color: var(--text-main);">
          Ambitious target. Closing range is above current score band. Requires ~90-point increase on full mocks.
        </p>
        <div style="font-size: 0.75rem; color: var(--color-warning);">Selection: Direct GATE score via COAP | Source: coap.iitm.ac.in (2024–2026 data)</div>
      </div>

      <!-- Target -->
      <div style="border: 1px solid var(--border-color); background: var(--info-soft); border-radius: 8px; padding: 14px;">
        <div style="display: flex; justify-content: space-between; align-items: center;">
          <h4 style="margin: 0; color: var(--color-primary);">[Target] IIT Bombay - Power Electronics & Power Systems</h4>
          <span style="background: var(--info-soft); color: var(--color-primary); padding: 2px 8px; border-radius: 4px; font-size: 0.75rem; font-weight: 700;">Closing: 730–775</span>
        </div>
        <p style="margin: 6px 0; font-size: 0.85rem; color: var(--color-primary);">
          Strongly competitive. Your score band directly overlaps historical closing rounds. High conversion chance.
        </p>
        <div style="font-size: 0.75rem; color: var(--color-primary);">Selection: COAP | Verified Deadline: Not confirmed yet (Check gate.iitb.ac.in)</div>
      </div>

      <!-- Safe -->
      <div style="border: 1px solid var(--border-color); background: var(--success-soft); border-radius: 8px; padding: 14px;">
        <div style="display: flex; justify-content: space-between; align-items: center;">
          <h4 style="margin: 0; color: var(--color-success);">[Safe] NIT Tiruchirappalli - Power Systems Engineering</h4>
          <span style="background: var(--success-soft); color: var(--color-success); padding: 2px 8px; border-radius: 4px; font-size: 0.75rem; font-weight: 700;">Closing: 620–660</span>
        </div>
        <p style="margin: 6px 0; font-size: 0.85rem; color: var(--color-success);">
          High certainty backup. Current score band comfortably exceeds past round cutoffs.
        </p>
        <div style="font-size: 0.75rem; color: var(--color-success);">Selection: CCMT Counselling | MHRD Assistantship: Rs. 12,400/month</div>
      </div>
    </div>
  `;
}

function renderTrackerTab(container, state) {
  container.innerHTML = `
${SAMPLE_NOTE}
    <h3>Application Tracker & Conflict Detection</h3>

    <div style="background: var(--error-soft); border-left: 4px solid var(--color-error); border-radius: 6px; padding: 14px; margin-bottom: 16px;">
      <h4 style="margin: 0 0 4px 0; color: var(--color-error);">⚠️ Active Conflict Alert: Campus Placements vs. Mock Testing</h4>
      <p style="margin: 0 0 8px 0; font-size: 0.85rem; color: var(--color-error);">
        Semester weeks 6-10 coincide with campus recruitment drives. Study hours risk fragmentation.
      </p>
      <div style="background: var(--bg-surface); border-radius: 4px; padding: 8px; font-size: 0.8rem; color: var(--text-main);">
        <strong>Recommended Strategy:</strong> Adopt Dual Track (12 hrs placement prep + 8 hrs high-weightage GATE topics). 
        Do not attempt full 3-hour mocks until placement testing window closes.
      </div>
    </div>

    <h4>Key Upcoming Milestones</h4>
    <ul style="font-size: 0.85rem; line-height: 1.8; color: var(--text-main); padding-left: 20px;">
      <li><strong>2027-01-08:</strong> GATE 2027 Admit Card Download (GOAPS portal)</li>
      <li><strong>2027-02-06 to 2027-02-14:</strong> GATE 2027 Examination Weekend Sessions</li>
      <li><strong>2027-03-19:</strong> Official GATE 2027 Results & Scorecards Announcement</li>
      <li><strong>2027-05-12:</strong> COAP 2027 Round 1 Seat Allotment</li>
    </ul>
  `;
}

function renderInterviewTab(container, state) {
  container.innerHTML = `
    <h3>MS(R) / PhD Interview & SOP Practice</h3>
    <p style="font-size: 0.85rem; color: var(--text-muted);">
      Practice technical interview questions and receive rubric feedback on your research statements.
    </p>

    <div style="border: 1px solid var(--border-color); border-radius: 8px; padding: 16px; background: var(--bg-surface);">
      <h4>Interactive Technical Interview Prompt</h4>
      <p style="font-size: 0.9rem; color: var(--text-main); background: var(--bg-subtle); padding: 10px; border-radius: 6px;">
        <strong>Question:</strong> "Explain how the reactive power flow affects bus voltage stability in an interconnected transmission line. What is the governing equation?"
      </p>
      <textarea id="interview-resp" rows="3" style="width: 100%; border: 1px solid var(--border-color); border-radius: 4px; padding: 8px; font-size: 0.85rem;" placeholder="Type your technical reasoning here..."></textarea>
      <button id="btn-eval-interview" style="margin-top: 8px; padding: 8px 16px; background: var(--color-primary); color: var(--on-accent); border: none; border-radius: 4px; cursor: pointer; font-size: 0.85rem;">Submit for Rubric Evaluation</button>
      <div id="interview-feedback-box" style="margin-top: 12px; display: none;"></div>
    </div>
  `;

  const btn = container.querySelector("#btn-eval-interview");
  const fbox = container.querySelector("#interview-feedback-box");
  // Scores the typed answer with the deterministic GATE interview rubric on the server (it used to show a fixed 86/100)
  btn.addEventListener("click", async () => {
    const answer = container.querySelector("#interview-resp").value.trim();
    fbox.style.display = "block";
    if (!answer) { fbox.innerHTML = `<div class="alert alert-warning">Type an answer first.</div>`; return; }
    fbox.innerHTML = `<div class="loading-state">Scoring against the rubric...</div>`;
    btn.disabled = true;
    try {
      const r = await api.mtechInterview(state.studentId, "REACTIVE_POWER_VOLTAGE_STABILITY", answer);
      const b = r.rubric_breakdown || {};
      fbox.innerHTML = `
        <div style="background: var(--success-soft); border: 1px solid var(--border-color); padding: 12px; border-radius: 6px;">
          <h4 style="margin: 0 0 6px 0; color: var(--color-success);">Rubric score: ${esc(r.total_score)} / 100</h4>
          <ul style="font-size: 0.8rem; color: var(--color-success); padding-left: 18px; margin: 4px 0;">
            <li>Technical accuracy: ${esc(b.technical_accuracy)}/25 | Mathematical rigour: ${esc(b.mathematical_rigor)}/25</li>
            <li>Practical application: ${esc(b.practical_application)}/25 | Clarity: ${esc(b.clarity_of_expression)}/25</li>
          </ul>
          <ul style="font-size: 0.8rem; color: var(--color-success); padding-left: 18px; margin: 4px 0;">
            ${(r.feedback || []).map((f) => `<li>${esc(f)}</li>`).join('')}
          </ul>
          <p class="small muted" style="margin:4px 0 0;">Keyword-based rubric: it checks for technical terms, governing laws, an engineering example and length, not correctness.</p>
        </div>`;
    } catch (err) {
      fbox.innerHTML = `<div class="alert alert-error">${esc(err.message || err)}</div>`;
    } finally {
      btn.disabled = false;
    }
  });
}

function renderPostResultTab(container, state) {
  container.innerHTML = `
${SAMPLE_NOTE}
    <h3>Post-Result Re-Planner</h3>
    <p style="font-size: 0.85rem; color: var(--text-muted);">
      Enter your official GATE score to recalculate realistic options and explore trade-offs.
    </p>

    <div style="display: flex; gap: 12px; align-items: flex-end; margin-bottom: 20px;">
      <div>
        <label style="display: block; font-size: 0.8rem; font-weight: 600; color: var(--text-muted); margin-bottom: 4px;">Actual GATE Score (out of 1000)</label>
        <input type="number" id="actual-score-input" value="510" style="padding: 8px; border: 1px solid var(--border-color); border-radius: 4px; width: 140px;" />
      </div>
      <div>
        <label style="display: block; font-size: 0.8rem; font-weight: 600; color: var(--text-muted); margin-bottom: 4px;">All India Rank (AIR)</label>
        <input type="number" id="actual-rank-input" value="2650" style="padding: 8px; border: 1px solid var(--border-color); border-radius: 4px; width: 140px;" />
      </div>
      <button id="btn-replan" disabled title="Not connected yet: use the Adapt Simulator's M.Tech result scenario" style="opacity:0.6; cursor:not-allowed; "padding: 9px 18px; background: var(--color-primary); color: var(--on-accent); border: none; border-radius: 4px; cursor: pointer; font-size: 0.85rem; font-weight: 600;">Recompute Pathways</button>
    </div>

    <div id="replan-results-box">
      <div style="background: var(--warning-soft); border: 1px solid var(--warning-soft); border-radius: 8px; padding: 14px;">
        <h4 style="margin: 0 0 6px 0; color: var(--color-warning);">Realistic Alternatives Analysis (Score: 510)</h4>
        <p style="font-size: 0.85rem; color: var(--color-warning); margin: 0 0 8px 0;">
          Your score is below traditional cutoffs for top-5 IIT M.Tech TA programmes. Realistic pathways available:
        </p>
        <ul style="font-size: 0.8rem; color: var(--color-warning); padding-left: 18px; margin: 0;">
          <li><strong>MS (Research) Route:</strong> Written test & interview account for 30-50% selection weightage (IIT BBS, IIT Mandi, IIT Ropar).</li>
          <li><strong>Interdisciplinary Programmes:</strong> Energy Studies, Materials Nanotech, Reliability Engineering.</li>
          <li><strong>NIT Central Counselling (CCMT):</strong> VNIT Nagpur, NIT Rourkela, NIT Silchar.</li>
          <li><strong>Retake Strategy:</strong> Score remains valid for 3 years; prepare for GATE 2028 with 12-month template while holding backup admission.</li>
        </ul>
      </div>
    </div>
  `;
}
