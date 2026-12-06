import { celebrateNewlyProven } from '../buddy.js';
import { api } from '../api/client.js';
import { pathwayLink } from '../workspace.js';
import { registerPlanTwins } from '../tracker.js';
import { plural, esc, badge, skill, needStudent, errorBox, link, md, codeWarning, courseNotes, pageHeader, section, tabs, wireTabs, empty, ring, doneBtn, doneScope, more, itemTitle, repeatLabels, plainText, codeLabel, wsPart, syncDoneButtons, renderAdaptiveTierBadge, renderAdaptiveOfferCard, renderActiveRevisionBanner, wireAdaptiveActions } from '../ui.js';

// Books the official syllabus lists for a course (additive). No holdings data exists, so nothing claims "in the library".
const bookList = (title, list) => list.length ? `<div class="small muted" style="margin-top:8px;">${title}</div>
  <ol class="book-list">${list.map((b) => `<li>${esc(b)}</li>`).join('')}</ol>` : '';
const textbooksDropdown = (b) => {
  if (!b) return '';
  const n = (b.textbooks || []).length + (b.references || []).length;
  if (!n) return '<div class="small muted" style="margin-top:8px;">No textbook list for this course in the syllabus source.</div>';
  return `<details class="books-dd"><summary>Textbooks (${n})</summary>${bookList('Text books', b.textbooks || [])}${bookList('Reference books', b.references || [])}</details>`;
};
const goalBookCard = (r) => `<article class="course-tile">
  <div class="pill-row"><span class="code">${esc(r.course_code)}</span>${r.semester ? `<span class="chip">Semester ${r.semester}</span>` : ''}</div>
  <h4>${esc(r.title)}</h4>
  ${(r.goal_skills || []).length ? `<div class="small muted">Builds for your goal: ${esc(r.goal_skills.join(', '))}</div>` : ''}
  ${bookList('Text books', r.textbooks || [])}${bookList('Reference books', r.references || [])}
</article>`;
const instituteBook = (b) => `<li class="iit-book">
  <div class="proj-title">${esc(b.title)}</div>
  <div class="small muted">${esc(b.authors)}${b.book_title && b.document_type === 'Book Chapter' ? ` · in <em>${esc(b.book_title)}</em>` : ''}</div>
  <div class="pill-row small" style="margin-top:4px;"><span class="chip">${esc(b.document_type)}</span><span class="chip chip-long">${esc(b.school)}</span>${b.doi ? link(b.doi, 'Publisher page') : ''}</div>
  <div class="small muted" style="margin-top:4px;">Matched words: ${esc((b.matched_words || []).join(', '))}</div></li>`;

function booksSection(bk) {
  if (!bk) return '';
  const later = bk.for_your_goal.filter((r) => r.textbooks.length || r.references.length);
  return section('Books', `
    <details class="alert alert-info small"><summary><strong>Where to find them</strong> <span class="chev" aria-hidden="true">▾</span></summary><div style="margin-top:4px;">${esc(bk.library_note)}</div></details>
    ${bk.coverage_note ? `<div class="alert alert-warning small">${esc(bk.coverage_note)}</div>` : ''}
    <p class="small muted" style="margin-bottom:8px;">Books for this semester's courses are under each course above (<strong>Textbooks</strong>).</p>
    ${tabs('books', [
      { id: 'goal', label: `For your goal (${later.length})`, html: later.length
        ? `<p class="small muted" style="margin-bottom:8px;">Upcoming courses in your plan that build skills ${esc(bk.goal_name)} needs, with the books their syllabus lists.</p><div class="course-grid">${later.map(goalBookCard).join('')}</div>`
        : empty('No upcoming course for your goal has a textbook list in the syllabus source.') },
      { id: 'institute', label: `Written at the Institute (${bk.written_at_institute.length})`, html: bk.written_at_institute.length
        ? `<p class="small muted" style="margin-bottom:8px;">Books and book chapters by Institute authors whose titles share words with your goal (a keyword match, so check that each one is relevant).</p><ul class="proj-list" style="max-height:none;">${bk.written_at_institute.map(instituteBook).join('')}</ul>`
        : empty('No book or chapter by Institute authors matches your goal.') }
    ])}`, 'from your course syllabus and the library');
}

// every other resource the KB links to this course, all in view
const altLinks = (list) => {
  if (!list || !list.length) return '';
  const row = (r) => `<li>${link(r.url, r.title)}<span class="small muted"> · ${esc(r.provider || '')}</span></li>`;
  return `<div class="alt-res"><div class="eyebrow">Also for this course (${list.length})</div><ul>${list.map(row).join('')}</ul></div>`;
};

// Resources for each skill the goal needs, weakest first: found through the courses that teach the skill.
const SKILL_STATUS = {
  demonstrated: ['Proven', 'success'], course_completed_only: ['Course passed, not tested', 'warning'],
  in_progress: ['In progress', 'info'], self_declared_only: ['Self-rated only', 'neutral'], no_evidence: ['Not started', 'neutral']
};
const skillResCard = (g) => {
  const [label, tone] = SKILL_STATUS[g.status] || ['Not started', 'neutral'];
  const req = Math.round(g.required_level || 0); const lvl = Math.round(g.estimated_level || 0);
  const pct = req ? Math.min(100, Math.round((100 * lvl) / req)) : 0;
  // rows carry only what differs from row to row; where they come from is said once, as the group's heading
  const row = (r) => `<li class="sr-row${doneScope(`res:${r.url || r.title}`)}">
      <div class="sr-main"><div class="sr-title">${r.url ? link(r.url, r.title) : `<strong>${esc(r.title)}</strong> ${badge('not confirmed yet', 'warning')}`}</div>
        <div class="sr-meta">${esc(r.provider || '')}${r.tier ? ` · ${['A', 'B', 'C'].includes(r.tier) ? `Tier ${esc(r.tier)}` : esc(codeLabel(r.tier))}` : ''}</div>
        ${(r.also_for || []).length ? `<div class="sr-tags">${r.also_for.map((n) => `<span class="chip chip-long">also ${esc(n)}</span>`).join('')}</div>` : ''}</div>
      ${doneBtn(`res:${r.url || r.title}`, r.title)}</li>`;
  const groups = [];
  g.resources.forEach((r) => {
    const key = r.via_track_phase || (r.via_course_id ? `${r.via_display_code || r.via_course_id} ${r.via_course_title || ''}`.trim() : 'Tagged with this skill');
    let grp = groups.find((x) => x.key === key);
    if (!grp) { grp = { key, plan: r.in_your_plan && r.plan_semester ? r.plan_semester : null, rows: [] }; groups.push(grp); }
    grp.rows.push(r);
  });
  const groupHtml = (grp) => `<div class="sr-group"><div class="sr-src"><span class="sr-src-name">${esc(grp.key)}</span>${grp.plan ? `<span class="sr-plan">in your plan · Sem ${grp.plan}</span>` : ''}<span class="sr-src-n">${grp.rows.length}</span></div>
    <ul class="sr-list">${grp.rows.map(row).join('')}</ul></div>`;
  return `<article class="card sr-card st-${esc(g.status || 'no_evidence')}${g.status === 'demonstrated' ? ' is-proven' : ''}">
    <div class="sr-head"><h4>${esc(g.skill_name)}</h4>${badge(label, tone)}</div>
    ${req ? `<div class="sr-level"><div class="progress" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}" aria-label="${esc(g.skill_name)}: level ${lvl} of ${req} needed"><span style="width:${pct}%"></span></div>
      <span class="small muted">level ${lvl} of ${req} needed</span></div>` : ''}
    ${g.resources.length ? `<div class="small muted">${plural(g.resources.length, 'resource')} from ${plural(groups.length, 'source')}</div>${groups.map(groupHtml).join('')}`
      : '<p class="small muted">No resource in the knowledge base teaches this skill yet.</p>'}
  </article>`;
};
const goalSkillSection = (d) => {
  const list = d.goal_skill_resources || [];
  if (!list.length) return '';
  const n = new Set(list.flatMap((g) => g.resources.map((r) => r.resource_id))).size;
  return section('Resources for your goal skills', `
    <p class="small muted" style="margin-bottom:12px;">Each skill ${esc(d.goal_name)} needs, weakest first, with every resource the knowledge base links to it: your track's resources first, then courses (those in your plan first). A link that helps several skills is tagged with the others.</p>
    <div class="sr-grid">${list.map(skillResCard).join('')}</div>`,
    `${plural(n, 'resource')} across ${plural(list.length, 'skill')}`);
};

const courseTile = (c, books) => `<article class="course-tile${doneScope(`course:${c.course_id}`)}">
  <div class="tile-head"><span class="code">${esc(c.display_code || c.course_id || '')}</span>${c.credits != null ? `<span class="chip">${c.credits} cr</span>` : ''}${c.weekly_hours != null ? `<span class="chip">${c.weekly_hours} h/wk</span>` : ''}</div>
  <h4 class="done-title">${esc(c.title || '')}</h4>
  ${codeWarning(c.course_notes)}${courseNotes(c.course_notes)}
  ${(c.skills || []).length ? `<div class="pill-row">${c.skills.map((s) => `<span class="chip chip-long">${skill(s)}</span>`).join('')}</div>` : ''}
  <div class="res">${c.primary
    ? `<div>${link(c.primary.url, c.primary.title)}</div><div class="small muted">${esc(c.primary.provider)} · ${esc(c.primary.coverage_status)}</div>`
    : '<span class="small muted">No lecture resource in the knowledge base for this course.</span>'}
    ${altLinks(c.backups)}
    ${books !== undefined ? textbooksDropdown(books) : ''}</div>
  <div class="tile-foot">${doneBtn(`course:${c.course_id}`, c.title || c.course_id)}</div>
</article>`;

const questionCard = (q) => `<div class="q-card" id="q-${esc(q.question_id)}">
  <div class="pill-row"><span class="chip">${esc(q.skill)}</span><span class="chip">difficulty ${q.difficulty_num}/3</span>${badge('counts as a test', 'info')}</div>
  <p class="stem">${esc(q.stem)}</p>
  ${q.options.map((o) => `<label class="option"><input type="radio" name="${esc(q.question_id)}" value="${esc(o)}"> <span>${esc(o)}</span></label>`).join('')}
  <div class="filters"><button class="btn btn-primary btn-sm" data-q="${esc(q.question_id)}">Check my answer</button></div><div class="fb small"></div></div>`;

// "Take the quiz" on a resource card that has one (AI/ML bank); the quiz opens in its own tab
const quizLink = (r, quizzes) => {
  const q = quizzes && r.resource_id && quizzes[r.resource_id];
  if (!q || !q.n_questions) return '';
  return `<div class="quiz-link-row"><a class="btn btn-outline btn-sm quiz-link" href="./quiz.html?resource=${encodeURIComponent(r.resource_id)}" target="_blank" rel="noopener">Take the quiz (${q.n_questions} questions) ↗<span class="sr-only"> (opens in a new tab)</span></a></div>`;
};

function _videoTestCtaMeta(vt) {
  const vid = vt.effective_video_id || vt.video_id;
  if (vt.in_progress_attempt_id) {
    return {
      label: 'Resume test',
      href: `#video-test?video=${encodeURIComponent(vid)}&start=1`,
      cls: 'btn btn-primary btn-sm',
    };
  }
  if (vt.attempt_count > 0 && vt.latest_submitted_attempt_id) {
    const scoreStr = vt.latest_score != null ? ` (${Math.round(vt.latest_score)}%)` : '';
    return {
      label: `Completed${scoreStr}`,
      href: `#video-test?review=${encodeURIComponent(vt.latest_submitted_attempt_id)}&video=${encodeURIComponent(vid)}`,
      cls: 'btn btn-outline btn-sm',
    };
  }
  return {
    label: 'Open test',
    href: `#video-test?video=${encodeURIComponent(vid)}`,
    cls: 'btn btn-primary btn-sm',
  };
}

function renderVideoTestAction(vt, cardResId = null) {
  if (!vt) return '';
  const actionKey = cardResId || vt.effective_video_id || vt.video_id;
  if (!vt.is_published) {
    return `<div class="vt-res-cta" data-vt-action="${esc(actionKey)}"><span class="badge badge-neutral" title="${esc(vt.unpublished_reason || 'No MCQ test configured for this step')}">No test for this step</span></div>`;
  }
  const cta = _videoTestCtaMeta(vt);
  const scorePill = vt.best_score != null
    ? badge(`Best ${Math.round(vt.best_score)}%`, vt.best_score >= (vt.pass_percentage || 70) ? 'success' : 'warning')
    : badge(`${vt.question_count} MCQs`, 'info');
  return `<div class="vt-res-cta" data-vt-action="${esc(actionKey)}"><a class="${cta.cls}" href="${cta.href}" target="_blank" rel="noopener noreferrer">${cta.label}</a>${scorePill}</div>`;
}

function renderVideoQuizCardInner(vt) {
  const cta = _videoTestCtaMeta(vt);
  const resTitle = vt.effective_resource_title || vt.resource_title;
  const effVid = vt.effective_video_id || vt.video_id;
  const effUrl = vt.effective_video_url || vt.video_url;
  return `
    <div class="vt-cat-top"><strong>${esc(vt.topic_skill || effVid)}</strong><span class="pill-row">${vt.revision_active ? badge('Revision', 'warning') : ''}${vt.on_hold ? badge('On hold', 'neutral') : ''}${!vt.is_published ? badge('No test for this step', 'neutral') : (vt.best_score != null ? badge(`Best ${Math.round(vt.best_score)}%`, vt.best_score >= (vt.pass_percentage || 70) ? 'success' : 'warning') : badge(`${vt.question_count} MCQs`, 'info'))}</span></div>
    <div class="small muted">${esc(resTitle)} · ${esc(effVid)}${vt.step_number ? ` · Step ${vt.step_number}` : ''}</div>
    ${vt.revision_active && (vt.weak_subtopics || []).length ? `<div class="small muted" style="margin-top:4px;">Weak sub-topics: ${esc(vt.weak_subtopics.join(', '))}</div>` : ''}
    ${vt.latest_score != null ? `<div class="small" style="margin-top:4px;">Latest: <strong>${Math.round(vt.latest_score)}%</strong> · Attempts: ${vt.attempt_count}</div>` : ''}
    <div class="vt-cat-actions">
      ${vt.is_published ? `<a class="${cta.cls}" href="${cta.href}" target="_blank" rel="noopener noreferrer">${cta.label}</a>` : `<span class="small muted">${esc(vt.unpublished_reason || 'No MCQ test for this step.')}</span>`}
      ${effUrl ? `<a class="btn btn-outline btn-sm" href="${esc(effUrl)}" target="_blank" rel="noopener noreferrer">Watch ↗</a>` : ''}
    </div>`;
}

function trackSection(t, quizzes, videoTests = []) {
  const ph = t.current_phase;
  if (!ph) return section(`${esc(t.track_name)} track`, '<div class="alert alert-success">Every phase of this track is demonstrated.</div>');
  const vtByVid = {};
  videoTests.forEach((vt) => {
    if (vt.video_id) vtByVid[vt.video_id] = vt;
  });
  videoTests.forEach((vt) => {
    if (vt.effective_video_id && !vtByVid[vt.effective_video_id]) vtByVid[vt.effective_video_id] = vt;
    (vt.playlist_video_ids || []).forEach((pid) => { if (!vtByVid[pid]) vtByVid[pid] = vt; });
  });
  const phaseResIds = new Set(ph.resources.map((r) => r.resource_id).filter(Boolean));
  const seenPhaseTestIds = new Set();
  const phaseTests = phaseResIds.size
    ? ph.resources
        .map((r) => (r.resource_id ? vtByVid[r.resource_id] : null))
        .filter((vt) => {
          if (!vt) return false;
          const k = vt.test_id || vt.video_id;
          if (seenPhaseTestIds.has(k)) return false;
          seenPhaseTestIds.add(k);
          return true;
        })
    : videoTests.filter((vt) => vt.phase_id === ph.phase_id);
  const doneResSet = new Set(t.done_resource_ids || []);
  const wp = t.weekly_plan || null;
  const thisWeekList = (wp && Array.isArray(wp.this_week)) ? wp.this_week.filter((x) => !x.on_hold) : [];
  const thisWeekMap = {};
  thisWeekList.forEach((x) => { if (x.resource_id) thisWeekMap[x.resource_id] = x; });
  const renderResCard = (r, isMovedUp = false) => {
    const vt = r.resource_id ? vtByVid[r.resource_id] : null;
    const wpItem = r.resource_id ? thisWeekMap[r.resource_id] : null;
    const isResDone = Boolean(r.done || (wpItem && wpItem.done) || (r.resource_id && doneResSet.has(r.resource_id)));
    const movedBadge = (isMovedUp || r.pulled_forward || (wpItem && wpItem.pulled_forward)) ? badge('moved up', 'info') : '';
    const carriedBadge = (r.carried_over || (wpItem && wpItem.carried_over)) ? badge('carried over', 'warning') : '';
    const revWeak = r.revision_active && Array.isArray(r.weak_subtopics) && r.weak_subtopics.length
      ? `<div class="small" style="margin-top:4px;color:var(--color-warning);">Revise: ${esc(r.weak_subtopics.join(', '))}</div>`
      : '';
    return `<div class="card res-card done-scope${isResDone ? ' is-done' : ''}"><div class="done-row"><strong class="done-title">${esc(r.title)}</strong>${isResDone ? badge('Done', 'success') : ''}</div>
      <div class="small muted">${esc(r.provider || 'provider not stated')}${r.topic ? ` · ${esc(r.topic)}` : ''} ${t.tier && r.tier ? badge(`Tier ${r.tier}`) : ''} ${movedBadge} ${carriedBadge} ${r.revision_active ? badge('Revision', 'warning') : ''} ${r.on_hold ? badge('On hold', 'neutral') : ''}</div>
      ${revWeak}
      <div class="vt-res-links">${link(r.url, vt ? 'Watch video' : 'Open')}${r.resource_id && !r.on_hold ? ` <button type="button" class="btn btn-sm ${isResDone ? 'btn-success' : 'btn-outline'}" data-res-done="${esc(r.resource_id)}" data-res-state="${isResDone ? '1' : '0'}">${isResDone ? 'Done ✓' : 'Mark as done'}</button>` : ''}</div>${quizLink(r, quizzes)}${renderVideoTestAction(vt, r.resource_id)}${r.usage_guidance ? more(`<span class="small">${esc(plainText(r.usage_guidance))}</span>`, 'How to use it') : ''}</div>`;
  };
  const resources = ph.resources.map((r) => renderResCard(r, false)).join('');
  const wpNotes = [
    wp && wp.carry_over && wp.carry_over.reason ? `<div class="alert alert-info" style="margin-bottom:8px;">${esc(wp.carry_over.reason)}</div>` : '',
    wp && wp.pull_forward && wp.pull_forward.reason ? `<div class="alert alert-success" style="margin-bottom:8px;">${esc(wp.pull_forward.reason)}</div>` : '',
    wp && wp.target_date_note ? `<div class="alert alert-warning" style="margin-bottom:8px;">${esc(wp.target_date_note)}</div>` : '',
  ].join('');
  const thisWeekHtml = thisWeekList.length
    ? `<div class="sr-block" style="margin-bottom:16px;" data-this-week><h4>This week (${thisWeekList.length})</h4>${wpNotes}<div class="grid-2">${thisWeekList.map((r) => renderResCard(r, !!r.pulled_forward)).join('')}</div></div>`
    : (wpNotes ? `<div class="sr-block" style="margin-bottom:16px;" data-this-week>${wpNotes}</div>` : '');
  // the rest of this phase (other levels of the same steps), then a look at the next phase: links only, no tests
  const others = ph.other_resources || [];
  const tiered = others.some((r) => ['A', 'B', 'C'].includes(r.tier));
  const resRow = (r) => `<li class="sr-row${doneScope(`res:${r.url || r.title}`)}"><div class="sr-main"><div>${link(r.url, r.title)}</div>
      <div class="small muted">${esc(r.provider || 'provider not stated')}${r.topic ? ` · ${esc(r.topic)}` : ''}${r.tier ? ` · ${['A', 'B', 'C'].includes(r.tier) ? `Tier ${esc(r.tier)}` : esc(codeLabel(r.tier))}` : ''}</div></div>${doneBtn(`res:${r.url || r.title}`, r.title)}</li>`;
  const moreRes = others.length ? `<div class="sr-block"><h4>${tiered ? `Same steps at other levels (${others.length})` : `More for this phase (${others.length})`}</h4>
      ${tiered ? '<p class="small muted">Your level is picked from your tests (cards above). These cover the same steps, easier or harder, for a second explanation.</p>' : ''}<ul class="sr-list">${others.map(resRow).join('')}</ul></div>` : '';
  // the whole track, phase by phase: every curated row, so the full library is visible
  const lib = t.library || [];
  const libCount = lib.reduce((a, p) => a + p.resources.length, 0);
  const STATUS_WORD = { demonstrated: 'done', in_progress: 'in progress', not_started: 'not started' };
  const library = lib.map((p) => `<div class="sr-block${p.phase_id === ph.phase_id ? ' is-current' : ''}"><h4>Phase ${p.order}: ${esc(p.name)} <span class="small muted">· ${plural(p.resources.length, 'resource')}${p.phase_id === ph.phase_id ? ' · current' : (p.status && STATUS_WORD[p.status] ? ` · ${STATUS_WORD[p.status]}` : '')}</span></h4>
      <ul class="sr-list">${p.resources.map(resRow).join('')}</ul></div>`).join('');
  const videoQuizGrid = phaseTests.length ? `<div class="grid-2">${phaseTests.map((vt) => `<div class="card res-card" data-vt-quiz="${esc(vt.video_id)}">${renderVideoQuizCardInner(vt)}</div>`).join('')}</div>` : empty('No video MCQ tests available for this phase yet.');
  const checkpoints = `<ul style="margin-left:20px;">${ph.checkpoints.map((c, i) => `<li class="small${doneScope(`chk:${ph.phase_id}:${i}`)}" style="margin:4px 0;"><span class="done-title">${esc(c.text)}</span> ${c.type ? badge(codeLabel(c.type)) : ''}${doneBtn(`chk:${ph.phase_id}:${i}`, 'Checkpoint')}</li>`).join('')}</ul>
    ${ph.projects.length ? `<h4 style="margin-top:12px;">Portfolio projects</h4>${ph.projects.map((p) => `<div class="card${doneScope(`proj:${p.title}`)}" style="margin-top:8px;"><div class="done-row"><strong class="done-title">${esc(p.title)}</strong>${doneBtn(`proj:${p.title}`, p.title)}</div><div class="small">${esc(p.why)}</div>${(p.rubric || []).length ? more(`<span class="small muted">${esc(p.rubric.join('; '))}</span>`, 'Rubric') : ''}</div>`).join('')}` : ''}`;
  const problems = t.practice_problems.length ? `<ul style="margin-left:20px;">${t.practice_problems.map((p) => `<li class="small${doneScope(`prob:${p.url || p.title}`)}" style="margin:4px 0;"><span class="done-title">${link(p.url, p.title)}</span> ${badge(p.difficulty)} <span class="muted">${esc(p.topic)}</span>${doneBtn(`prob:${p.url || p.title}`, p.title)}</li>`).join('')}</ul>` : empty('No practice problems listed for this phase.');
  const events = `<p class="small muted" style="margin-bottom:8px;">${esc(t.events.message || '')} (${t.events.locked_count} more unlock with later phases). Dates are expected windows, not confirmed: check the organiser's page.</p>
    <div class="grid-2">${t.events.events.map((e) => `<div class="card"><strong>${esc(e.name)}</strong> <div class="pill-row" style="margin:4px 0;">${badge(e.category)} ${e.is_home_campus ? badge('the Institute', 'success') : ''}</div>
      <div class="small muted">${esc(e.organiser)} · expected ${esc(e.window || 'window not stated')}</div></div>`).join('') || empty('Nothing unlocked yet.')}</div>`;

  const adaptive = t.adaptive_state || null;
  const retMark = Math.round((adaptive && adaptive.thresholds && adaptive.thresholds.return_at_or_above) ?? 60);
  const tierLine = adaptive ? `<div class="pill-row" style="margin-top:6px;">${renderAdaptiveTierBadge(adaptive)}${adaptive.tier !== 'A' ? `<span class="chip">Return streak: ${adaptive.streak_count}/${adaptive.streak_target} at ${retMark}%+</span>` : ''}</div>` : '';
  const adaptiveBanners = `${adaptive && adaptive.pending_offer ? renderAdaptiveOfferCard(adaptive.pending_offer) : ''}${adaptive && adaptive.active_revision ? renderActiveRevisionBanner(adaptive.active_revision) : ''}`;

  return section(`${esc(t.track_name)} track`, `
    <div class="phase-card">
      ${ring(Math.round(100 * (t.phase_status || []).filter((x) => x.status === 'demonstrated').length / Math.max(1, (t.phase_status || []).length)), 'phases done', 84)}
      <div><div class="eyebrow">Current phase ${ph.order}</div><h3 style="margin:4px 0 4px;">${esc(ph.name)}</h3>
        <p class="small">${esc(ph.objective)}</p>
        <div class="pill-row" style="margin-top:8px;"><span class="chip">~${ph.est_hours} h${ph.hours_basis !== 'source' ? ' (design default)' : ''}</span></div>
        ${tierLine}</div>
    </div>
    ${adaptiveBanners}
    <div style="margin-top:16px;">${tabs('track', [
      { id: 'res', label: `Resources (${ph.resources.length + others.length})`, html: thisWeekHtml + (ph.resources.length ? `<div class="grid-2">${resources}</div>` : empty('No resources for this phase.')) + moreRes },
      ...(libCount ? [{ id: 'lib', label: `Whole track (${libCount})`, html: `<p class="small muted" style="margin-bottom:12px;">Every resource in the ${esc(t.track_name)} track, phase by phase.</p>${library}` }] : []),
      ...(phaseTests.length ? [{ id: 'vtests', label: `Video Quizzes (${phaseTests.length})`, html: videoQuizGrid }] : []),
      { id: 'chk', label: 'Checkpoints & projects', html: checkpoints },
      { id: 'prob', label: `Practice problems (${t.practice_problems.length})`, html: problems },
      { id: 'ev', label: `Events (${t.events.events.length})`, html: events }
    ])}</div>`, 'current phase first');
}

const PERSONA_TITLE = { student_startup: 'Startup roadmap', core_to_mba: 'Core to MBA roadmap', btech_upsc: 'UPSC roadmap' };
function personaSection(ps) {
  const title = PERSONA_TITLE[ps.persona_id] || 'Career roadmap';
  return section(title, `
    ${ps.advisories.map((a) => `<div class="alert alert-info">${esc(a)}</div>`).join('')}
    ${tabs('persona', [
      { id: 'ms', label: `Milestones (${ps.milestones.length})`, html: `<table class="table"><tbody>${ps.milestones.map((m) => `<tr class="${doneScope(`ms:${m.title}`)}"><td style="white-space:nowrap;"><span class="chip">Sem ${m.semester_target}</span></td><td><div class="done-row"><strong class="done-title">${esc(m.title)}</strong>${doneBtn(`ms:${m.title}`, m.title)}</div>${more(`<span class="small muted">${esc(m.description)}</span>`, 'Details')}</td></tr>`).join('')}</tbody></table>` },
      { id: 'res', label: `Resources (${ps.resources.length})`, html: `<div class="grid-2">${ps.resources.map((r) => `<div class="card res-card${doneScope(`res:${r.url || r.title}`)}"><div class="done-row"><strong class="done-title">${esc(r.title)}</strong>${doneBtn(`res:${r.url || r.title}`, r.title)}</div> <div>${r.verified ? badge('verified', 'success') : badge(ps.persona_id === 'core_to_mba' ? 'not yet checked' : 'not confirmed yet', 'warning')}${r.free ? ` ${badge('free', 'info')}` : ''}</div>
          <div class="small muted">${esc(r.provider || '')} · ${skill(r.target_skill)}</div><div>${(r.verified || r.show_unverified_link) && r.url ? link(r.url, 'Open') : ''}</div><div class="small">${esc(r.note || '')}</div></div>`).join('')}</div>` },
      ...(ps.incubation_and_club_pointers.length ? [{ id: 'inc', label: 'Institute pointers', html: `<div class="grid-2">${ps.incubation_and_club_pointers.map((r) => `<div class="card"><strong>${esc(r.title)}</strong><div class="small muted">${esc(r.provider)}</div><div>${link(r.url, 'Open official page')}</div><div class="small">${esc(r.note || '')}</div></div>`).join('')}</div>` }] : [])
    ])}`);
}

// Career goal view (workspace tab): a short line on the goal, and where to go when it has no track here
const goalIntro = (d) => section('Your career goal', `<div class="card ws-goal"><div class="eyebrow">Learning for your goal</div><h3 style="margin:4px 0 8px;">${esc(d.goal_name)}</h3>
  <p class="small">${d.track ? `Work through the <strong>${esc(d.track.track_name)}</strong> track below, current step first. Its resources open first.`
    : (d.persona ? 'Your roadmap is below: milestones by semester, and resources for each.' : ((d.goal_skill_resources || []).length ? 'There is no step-by-step track for this goal yet, so below are resources for each skill it needs, weakest first. Your career pathway page has the full roadmap.' : 'There is no learning track for this goal here yet. Your career pathway page has the full roadmap for it.'))}</p>
  <div class="filters" style="margin-top:8px;"><a class="btn btn-outline btn-sm" href="#plan">See it in My plan →</a>${pathwayLink(d.goal_family)}</div></div>`, 'what you are working towards');

export function renderLearn(container, state) {
  if (!state.studentId) return needStudent(container);
  container.innerHTML = `<div class="screen-card"><div id="learn-body" class="loading-state">Loading resources from the knowledge base…</div></div>`;
  load();

  async function load(flash = '') {
    const body = document.getElementById('learn-body');
    try {
      // books are extra: the screen still works if this call fails
      const [d, bk, qz, vtRes] = await Promise.all([
        api.getLearnV2(state.studentId),
        api.books(state.studentId).catch(() => null),
        api.quizIndex().catch(() => null),
        api.listVideoTests(state.studentId, null).catch(() => null),
      ]);
      const quizzes = qz && qz.resources;
      const trackDomain = (d.track && d.track.track_id) || 'sde';
      const videoTests = (vtRes && vtRes.tests) || [];
      const booksByCourse = {};
      if (bk) bk.this_semester.forEach((r) => { booksByCourse[r.course_id] = r; });
      body.className = '';
      body.innerHTML = `
        ${pageHeader({
          eyebrow: 'Learn & practise',
          title: esc(d.goal_name),
          subtitle: 'What to study this semester, and quick checks that prove what you know.',
          actions: '<a class="btn btn-outline" href="#progress">My progress →</a>'
        })}
        ${flash ? `<div class="alert alert-info" style="margin-bottom:12px;">${esc(flash)}</div>` : ''}
        ${wsPart('academic', 'Do this first', d.remediation.length ? `<div>${((rep) => d.remediation.map((r) => `<div class="priority"><span class="ico" aria-hidden="true">!</span>
          <div class="${doneScope(`plan:${r.item_id || r.title}`)}" style="flex:1;"><div class="done-row"><div><div class="eyebrow" style="color:var(--color-error);">Do this first</div><strong class="done-title">${esc(itemTitle(r) + (rep[r.item_id] || ''))}</strong></div>${doneBtn(`plan:${r.item_id || r.title}`, itemTitle(r))}</div>${more(`<span class="small">${esc(plainText(r.reason.why_this))}</span>`, 'Why?')}
          ${r.url ? `<div style="margin-top:8px;">${link(r.url, 'Open the course lectures')}</div>` : ''}</div></div>`).join(''))(repeatLabels(d.remediation))}</div>` : '')}

        ${wsPart('academic', "This semester's courses", section("This semester's courses", d.courses.length ? `<div class="course-grid">${d.courses.map((c) => courseTile(c, bk ? (booksByCourse[c.course_id] || { textbooks: [], references: [] }) : undefined)).join('')}</div>` : empty('No courses this semester.'), plural(d.courses.length, 'course'))
          + `<p class="small muted" style="margin-top:8px;">${esc(d.disclaimer)}</p>`)}
        ${wsPart('academic', 'Books', booksSection(bk))}
        ${wsPart('career', 'Your goal', goalIntro(d))}
        ${d.track ? wsPart('career', `${d.track.track_name} track`, trackSection(d.track, quizzes, videoTests)) : ''}
        ${d.persona ? wsPart('career', PERSONA_TITLE[d.persona.persona_id] || 'Career roadmap', personaSection(d.persona)) : ''}
        ${(d.goal_skill_resources || []).length ? wsPart('career', 'Goal skills', goalSkillSection(d)) : ''}`;

      wireTabs(body);
      wireAdaptiveActions(body, api, state.studentId, (res) => load(res && res.message ? res.message : ''));
      // learn which Learn ticks are the same items as My plan's, then redraw the ticks to match
      api.getPlanV2(state.studentId).then((p) => { registerPlanTwins(p); syncDoneButtons(body); }).catch(() => {});

      let lastRefreshAt = 0;
      const refreshCardStatuses = async () => {
        if (!document.body.contains(body)) {
          window.removeEventListener('focus', refreshCardStatuses);
          document.removeEventListener('visibilitychange', onVisibilityChange);
          return;
        }
        const now = Date.now();
        if (now - lastRefreshAt < 300) return;
        lastRefreshAt = now;
        try {
          const fresh = await api.listVideoTests(state.studentId, trackDomain);
          if (!document.body.contains(body)) return;
          const byId = {};
          (fresh && fresh.tests || []).forEach((vt) => {
            if (vt.video_id) byId[vt.video_id] = vt;
          });
          (fresh && fresh.tests || []).forEach((vt) => {
            if (vt.effective_video_id && !byId[vt.effective_video_id]) byId[vt.effective_video_id] = vt;
            (vt.playlist_video_ids || []).forEach((pid) => { if (!byId[pid]) byId[pid] = vt; });
          });
          body.querySelectorAll('[data-vt-action]').forEach((el) => {
            const key = el.dataset.vtAction;
            const vt = byId[key];
            if (vt) el.outerHTML = renderVideoTestAction(vt, key);
          });
          body.querySelectorAll('[data-vt-quiz]').forEach((el) => {
            const vt = byId[el.dataset.vtQuiz];
            if (vt) el.innerHTML = renderVideoQuizCardInner(vt);
          });
        } catch (e) { /* keep current rendered state if background refresh fails */ }
      };
      const onVisibilityChange = () => { if (!document.hidden) refreshCardStatuses(); };
      window.addEventListener('focus', refreshCardStatuses);
      document.addEventListener('visibilitychange', onVisibilityChange);
      body.querySelectorAll('button[data-res-done]').forEach((b) => b.addEventListener('click', async () => {
        const rid = b.dataset.resDone;
        const nextDone = b.dataset.resState !== '1';
        const card = b.closest('.res-card');
        if (card) card.querySelectorAll('.res-done-err').forEach((el) => el.remove());
        b.disabled = true;
        try {
          const res = await api.setResourceDone(state.studentId, rid, nextDone, trackDomain);
          window.dispatchEvent(new CustomEvent('ebuddy:plan-updated'));
          await load(res && res.revision_completed && res.message ? res.message : '');
        } catch (err) {
          b.disabled = false;
          const errHtml = `<div class="res-done-err" style="margin-top:6px;">${errorBox(err)}</div>`;
          if (card) card.insertAdjacentHTML('beforeend', errHtml);
          else b.insertAdjacentHTML('afterend', errHtml);
        }
      }));
      body.querySelectorAll('button[data-q]').forEach((b) => b.addEventListener('click', async () => {
        const qid = b.dataset.q; const sel = body.querySelector(`input[name="${CSS.escape(qid)}"]:checked`);
        const fb = b.closest('.q-card').querySelector('.fb');
        if (!sel) { fb.innerHTML = '<span class="muted">Choose an option first.</span>'; return; }
        b.disabled = true;
        try {
          const r = await api.submitPractice(state.studentId, qid, sel.value);
          fb.innerHTML = `<div class="alert ${r.is_correct ? 'alert-success' : 'alert-error'}"><strong>${r.is_correct ? 'Correct.' : `Not quite. Answer: ${esc(r.correct_answer)}.`}</strong> ${esc(r.explanation || '')}
            <div style="margin-top:8px;" class="small">Your plan was updated.</div>${r.what_changed_and_why ? `<div class="small" style="margin-top:4px;">${md(r.what_changed_and_why)}</div>` : ''}</div>`;
          if (r.is_correct) api.getProgress(state.studentId).then((pg) => celebrateNewlyProven(state.studentId, pg.proficiency.skills)).catch(() => {});
        } catch (err) { fb.innerHTML = errorBox(err); b.disabled = false; }
      }));
    } catch (err) { body.className = ''; body.innerHTML = errorBox(err); }
  }
}
