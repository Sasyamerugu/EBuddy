import { api } from '../api/client.js';
import { esc, badge, errorBox, pageHeader } from '../ui.js';

// Every pathway the buddy supports. `families` are the goal families of /api/v2/goals that belong to it.
export const PATHWAYS = [
  { id: 'core', name: 'Core to Core', icon: '◎', families: ['Core'], href: '#core', cta: 'Open Core to Core',
    who: 'Students staying in their own discipline: EE power, VLSI; MME process, advanced, bio and energy materials.',
    does: ['Research route: faculty matching, guided paper reading, taster tasks, a readiness gate before approaching a professor',
           'Industry route: GATE phases, design tools, PSU and core internships', 'CGPA protection in exam weeks'] },
  { id: 'noncore', name: 'Core to Non-core', icon: '⌘', families: ['SDE', 'Data Analyst', 'AI / ML'], href: '#learn', cta: 'Open track in Learn',
    who: 'EE and MME students moving into software, data or AI/ML careers alongside the B.Tech.',
    does: ['Phase-by-phase career track on the roadmap, paced by weekly hours', 'Graded quick checks that count as assessed evidence',
           'Resources, practice problems and hackathons that unlock as phases are demonstrated'] },
  { id: 'mtech', name: 'Higher Studies / M.Tech', icon: '◇', families: ['Higher Studies'], href: '#mtech', cta: 'Open Core to M.Tech',
    who: 'Students aiming for GATE → M.Tech / MS(R) / PhD or PSU recruitment.',
    does: ['Eligibility and paper mapping, adaptive GATE diagnostic', 'Mock-based score band and Reach / Target / Safe tiers',
           'Interview practice with a rubric; placement-window conflict checks'], note: 'All M.Tech seed data is sample data and labelled so.' },
  { id: 'mba', name: 'Core to MBA', icon: '◆', families: ['MBA'], href: '#mba', cta: 'Open Core to MBA',
    who: 'Students considering management careers through CAT and other entrance routes.',
    does: ['Five routes compared side by side (no route is pushed)', 'Aptitude self-check across QA, DILR, VARC and a profile audit',
           'Weekly plan that protects CGPA; mocks, interview practice, re-planning'], note: 'MBA data is team-written and unverified; screens say so.' },
  { id: 'upsc', name: 'UPSC', icon: '§', families: ['UPSC'], href: '#learn', cta: 'Open UPSC roadmap',
    who: 'Students preparing for the Civil Services while finishing the degree.',
    does: ['Semester-wise milestones balanced with degree requirements', 'General Studies preparation outside the course catalogue', 'Career fallback kept visible'] },
  { id: 'startup', name: 'Student Startup', icon: '✦', families: ['Startup'], href: '#learn', cta: 'Open startup roadmap',
    who: 'Students building a venture during the degree, from idea to first pilot.',
    does: ['Stage-wise milestones from customer discovery to pilot', 'Institute incubation and Startup India pointers', 'Academic load kept within the weekly-hours cap'] }
];

export const pathwayOf = (family) => PATHWAYS.find((p) => p.families.includes(family || 'Core')) || PATHWAYS[0];

export function renderPathways(container, state, navigate, focus = null) {
  container.innerHTML = '<div class="screen-card"><div class="loading-state">Loading pathways…</div></div>';
  load();

  async function load() {
    try {
      const prog = state.profile && state.profile.programme_id;
      const goals = (await api.listGoals(prog)).goals.filter((g) => !g.legacy);
      const current = state.profile ? pathwayOf(state.profile.goal_family) : null;
      container.innerHTML = `
        ${pageHeader({
          eyebrow: 'Pathways',
          title: 'Every route a B.Tech EE or MME student can take',
          subtitle: 'Each pathway runs through the same learning loop (assess, personalise, learn, practise, adapt, demonstrate). Switching pathway keeps every course and piece of evidence; only the goal and the plan built on it change.'
        })}
        <div class="pathway-grid">${PATHWAYS.map((p) => {
          const pg = goals.filter((g) => p.families.includes(g.family || 'Core'));
          const isCurrent = current && current.id === p.id;
          return `<article class="pathway${isCurrent ? ' current' : ''}${focus === p.id ? ' focus' : ''}" id="pw-card-${p.id}">
            <div class="flex-between"><div class="pathway-title"><span class="pw-ico" aria-hidden="true">${p.icon}</span><h3>${esc(p.name)}</h3></div>
              ${isCurrent ? badge('your pathway', 'info') : ''}</div>
            <p class="small muted">${esc(p.who)}</p>
            <ul class="pw-does">${p.does.map((d) => `<li>${esc(d)}</li>`).join('')}</ul>
            ${p.note ? `<p class="small" style="color:var(--color-warning);">ⓘ ${esc(p.note)}</p>` : ''}
            <div class="pw-goals">${pg.length ? `<label class="small muted" for="pg-${p.id}">Goals in this pathway (${pg.length})</label>
              <select id="pg-${p.id}">${pg.map((g) => `<option value="${esc(g.goal_id)}" ${state.profile && state.profile.goal_id === g.goal_id ? 'selected' : ''}>${esc(g.name)}</option>`).join('')}</select>`
              : '<span class="small muted">No goal of this pathway is offered for this branch.</span>'}</div>
            <div class="pw-actions">
              ${state.studentId && pg.length ? `<button class="btn btn-outline btn-sm" data-switch="${p.id}" ${isCurrent && pg.some((g) => g.goal_id === state.profile.goal_id) ? 'title="Already your goal"' : ''}>Make this my goal</button>` : ''}
              <a class="btn btn-primary btn-sm" href="${p.href}">${esc(p.cta)} →</a>
            </div>
            <div class="small" data-msg="${p.id}"></div>
          </article>`;
        }).join('')}</div>
        ${state.studentId ? '' : '<div class="alert alert-info" style="margin-top:16px;">Choose a student profile to switch pathway or see personalised content.</div>'}`;

      if (focus) { const el = document.getElementById(`pw-card-${focus}`); if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' }); }
      container.querySelectorAll('[data-switch]').forEach((b) => b.addEventListener('click', async () => {
        const id = b.dataset.switch;
        const goalId = document.getElementById(`pg-${id}`).value;
        const msg = container.querySelector(`[data-msg="${id}"]`);
        b.disabled = true;
        msg.innerHTML = '<span class="muted">Switching goal and re-planning…</span>';
        try {
          state.profile = await api.selectStudent(state.studentId, goalId);
          state.refreshPill();
          load();
        } catch (err) { msg.innerHTML = errorBox(err); b.disabled = false; }
      }));
    } catch (err) { container.innerHTML = errorBox(err); }
  }
}
