import { api } from '../api/client.js';
import { badge, empty, errorBox, esc, needStudent, pageHeader, plural, ring, section, stat, renderAdaptiveOfferCard, renderAdaptiveTierBadge, wireAdaptiveActions } from '../ui.js';

const LETTERS = ['A', 'B', 'C', 'D'];

function formatRichText(text) {
  const s = String(text || '');
  const blocks = s.split(/(```[\s\S]*?```)/g);
  return blocks.map((part, idx) => {
    if (part.startsWith('```') && part.endsWith('```') && part.length >= 6) {
      const body = part.slice(3, -3).replace(/^(?:[a-zA-Z0-9_+-]+\r?\n|\r?\n)/, '').trimEnd();
      return `<pre class="vt-code-block" data-raw="1"><code>${esc(body)}</code></pre>`;
    }
    let prose = part;
    if (idx > 0 && blocks[idx - 1].startsWith('```')) prose = prose.replace(/^\r?\n/, '');
    if (idx + 1 < blocks.length && blocks[idx + 1].startsWith('```')) prose = prose.replace(/\r?\n$/, '');
    const inlines = prose.split(/(`[^`\n]+`)/g);
    return inlines.map((seg) => {
      if (seg.startsWith('`') && seg.endsWith('`') && seg.length >= 2) {
        return `<code class="vt-inline-code" data-raw="1">${esc(seg.slice(1, -1))}</code>`;
      }
      return esc(seg)
        .replace(/\\Theta\b/g, 'Θ')
        .replace(/\\Omega\b/g, 'Ω')
        .replace(/\\log\b/g, 'log')
        .replace(/\\le\b/g, '≤')
        .replace(/\\ge\b/g, '≥')
        .replace(/\\neq\b/g, '≠')
        .replace(/\\times\b/g, '×')
        .replace(/\\infty\b/g, '∞')
        .replace(/\$([^$\n]{1,64})\$/g, '$1')
        .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1 ↗</a>');
    }).join('');
  }).join('');
}

function formatDuration(sec) {
  const s = Math.max(0, Math.floor(Number(sec) || 0));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(m).padStart(2, '0')}:${String(rem).padStart(2, '0')}`;
}

function diffBadge(d) {
  const map = { easy: 'success', medium: 'info', hard: 'warning' };
  const label = String(d || 'medium');
  return badge(label.charAt(0).toUpperCase() + label.slice(1), map[label] || 'neutral');
}

export function renderVideoTest(container, state, navigate) {
  if (!state.studentId) return needStudent(container);

  const params = state.routeParams || new URLSearchParams();
  const videoId = params.get('video') || '';
  const reviewAttemptId = params.get('review') || '';
  const autoStart = params.get('start') === '1';

  container.innerHTML = `<div class="screen-card"><div id="vt-root" class="loading-state">Loading video quiz…</div></div>`;
  const root = document.getElementById('vt-root');

  let timerHandle = null;
  let keyHandler = null;

  function teardown() {
    if (timerHandle) {
      clearInterval(timerHandle);
      timerHandle = null;
    }
    if (keyHandler) {
      document.removeEventListener('keydown', keyHandler);
      keyHandler = null;
    }
  }

  function isMounted() {
    return document.body.contains(root);
  }

  if (!videoId && !reviewAttemptId) {
    loadCatalog();
    return;
  }
  if (reviewAttemptId) {
    loadReview(reviewAttemptId);
    return;
  }
  if (autoStart) {
    startOrResume(false);
    return;
  }
  loadOverview();

  async function loadCatalog() {
    teardown();
    try {
      const reqDomain = params.get('domain') || null;
      const res = await api.listVideoTests(state.studentId, reqDomain);
      const tests = res.tests || [];
      const activeDomain = res.domain || reqDomain || 'sde';
      const domainMeta = {
        da: ['Data Analyst Topic Quizzes', 'Every Data Analyst step has a reviewable concept-aligned MCQ quiz.'],
        upsc: ['UPSC Topic Quizzes', 'Every UPSC step has a reviewable topic-aligned MCQ quiz.'],
        hs_ee: ['Higher Studies (EE) Topic Quizzes', 'Every EE Higher Studies step has a reviewable concept-aligned MCQ quiz.'],
        hs_mme: ['Higher Studies (MME) Topic Quizzes', 'Every MME Higher Studies step has a reviewable concept-aligned MCQ quiz.'],
      };
      const [vtTitle, vtSub] = domainMeta[activeDomain] || ['SDE Topic Quizzes', 'Every SDE video playlist has a reviewable concept-aligned MCQ quiz.'];
      root.className = '';
      root.innerHTML = `
        ${pageHeader({
          eyebrow: 'Video-wise MCQ Tests',
          title: vtTitle,
          subtitle: vtSub,
          actions: '<a class="btn btn-outline" href="#learn">← Back to Learn</a>',
        })}
        ${tests.length ? `<div class="grid-2">${tests.slice(0, 105).map((t) => `
          <div class="card vt-catalog-card">
            <div class="vt-cat-top">
              <strong>${t.step_number ? `Step ${t.step_number} · ` : ''}${esc(t.topic_skill || t.video_id)}</strong>
              ${!t.is_published ? badge('No test for this step', 'neutral') : (t.best_score != null ? badge(`Best ${Math.round(t.best_score)}%`, t.best_score >= t.pass_percentage ? 'success' : 'warning') : badge(`${t.question_count} Qs`, 'info'))}
            </div>
            <div class="small muted">${esc(t.resource_title)} · ${esc(t.video_id)}${t.pool_size && t.pool_size > t.question_count ? ` · Pool ${t.pool_size}` : ''}</div>
            <div class="pill-row" style="margin-top:8px;">
              ${(t.subtopics || []).slice(0, 3).map((st) => `<span class="chip">${esc(st)}</span>`).join('') || (t.concepts || []).slice(0, 2).map((c) => `<span class="chip">${esc(c.name)}</span>`).join('')}
            </div>
            <div class="vt-cat-actions">
              ${t.is_published ? `<a class="btn btn-primary btn-sm" href="#video-test?video=${encodeURIComponent(t.video_id)}">${t.in_progress_attempt_id ? 'Resume Test' : (t.attempt_count > 0 ? 'Take / Review Test' : 'Take Test')}</a>` : `<span class="small muted">${esc(t.unpublished_reason || 'No test for this step')}</span>`}
              ${t.video_url ? `<a class="btn btn-outline btn-sm" href="${esc(t.video_url)}" target="_blank" rel="noopener noreferrer">Watch Video ↗</a>` : ''}
            </div>
          </div>
        `).join('')}</div>` : empty('No video tests available yet.')}
      `;
    } catch (err) {
      root.className = '';
      root.innerHTML = errorBox(err);
    }
  }

  async function loadOverview() {
    teardown();
    root.className = 'loading-state';
    root.textContent = 'Loading test details…';
    try {
      const data = await api.getVideoTest(state.studentId, videoId);
      if (!isMounted()) return;
      root.className = '';

      const hist = data.history || {};
      const v = data.video || {};
      const db = data.difficulty_breakdown || {};
      const attempts = hist.attempts || [];
      const hasInProg = Boolean(hist.in_progress_attempt_id);

      if (!data.is_published) {
        root.innerHTML = `
          ${pageHeader({
            eyebrow: `${data.step_number ? `Step ${data.step_number} · ` : ''}Video Quiz · ${esc(videoId)}`,
            title: esc(v.resource_title || data.title),
            subtitle: esc(data.description || v.what_to_learn || ''),
            actions: `<div class="vt-head-actions">
              ${v.url ? `<a class="btn btn-outline" href="${esc(v.url)}" target="_blank" rel="noopener noreferrer">Revise Video ↗</a>` : ''}
              <a class="btn btn-outline" href="#learn">← Back to Learn</a>
            </div>`,
          })}
          <div class="card">
            <div class="pill-row">${badge('No test for this step', 'neutral')}</div>
            <p class="small muted" style="margin-top:8px;">${esc(data.unpublished_reason || 'This step does not have an MCQ test configured.')}</p>
          </div>
        `;
        return;
      }

      const poolNote = data.pool_size && data.pool_size > data.question_count
        ? `Drawn from ${data.pool_size}-question pool`
        : `E ${db.easy || 0} · M ${db.medium || 0} · H ${db.hard || 0}`;

      root.innerHTML = `
        ${pageHeader({
          eyebrow: `${data.step_number ? `Step ${data.step_number} · ` : ''}Video Quiz · ${esc(videoId)}`,
          title: esc(v.resource_title || data.title),
          subtitle: esc(data.description || v.what_to_learn || ''),
          actions: `<div class="vt-head-actions">
            ${v.url ? `<a class="btn btn-outline" href="${esc(v.url)}" target="_blank" rel="noopener noreferrer">Revise Video ↗</a>` : ''}
            <a class="btn btn-outline" href="#learn">← Back to Learn</a>
          </div>`,
        })}

        <div class="vt-overview-grid">
          <div class="card vt-summary-card">
            <div class="vt-kpi-row">
              ${stat('Questions', esc(data.question_count), poolNote)}
              ${stat('Pass Mark', `${Math.round(data.pass_percentage || 70)}%`, `Suggested ${Math.round((data.time_limit_seconds || 600) / 60)} min`)}
              ${stat('Best Score', hist.best_score != null ? `${Math.round(hist.best_score)}%` : '—', hist.attempt_count ? plural(hist.attempt_count, 'attempt') : 'Not attempted yet')}
              ${stat('Latest Score', hist.latest_score != null ? `${Math.round(hist.latest_score)}%` : '—', hasInProg ? '1 attempt in progress' : 'Ready to start')}
            </div>

            ${(data.subtopics && data.subtopics.length) ? `
              <div class="vt-concept-tags">
                <span class="small muted" style="font-weight:600;">Sub-topics tested:</span>
                ${data.subtopics.map((st) => `<span class="chip">${esc(st)}</span>`).join('')}
              </div>
            ` : ''}

            <div class="vt-concept-tags">
              <span class="small muted" style="font-weight:600;">Concepts covered:</span>
              ${(data.concepts || []).map((c) => `<span class="chip">${esc(c.name)}</span>`).join('') || `<span class="small muted">${data.domain === 'da' ? 'General Data Analyst' : 'General SDE'}</span>`}
            </div>

            <div class="vt-start-bar">
              ${hasInProg
                ? `<button id="vt-resume-btn" class="btn btn-primary">Resume In-Progress Test →</button>
                   <button id="vt-new-btn" class="btn btn-outline">Start Fresh Attempt</button>`
                : `<button id="vt-start-btn" class="btn btn-primary">${hist.attempt_count ? 'Retake Video Test →' : 'Take Test →'}</button>`}
            </div>
            <p class="small muted" style="margin-top:12px;">
              Single-choice MCQs · Shuffled questions &amp; options per attempt · Auto-saved after every click · Full step-by-step review after submission.
            </p>
          </div>
        </div>

        ${section('Past Attempts', attempts.length ? `
          <div class="table-wrap">
            <table class="table">
              <thead><tr><th>Attempt</th><th>Status</th><th>Score</th><th>Correct</th><th>Time</th><th>Action</th></tr></thead>
              <tbody>
                ${attempts.map((a, idx) => `
                  <tr>
                    <td><strong>#${attempts.length - idx}</strong> <span class="small muted">${esc(a.started_at ? a.started_at.slice(0, 16).replace('T', ' ') : '')}</span></td>
                    <td>${a.status === 'submitted' ? badge('Submitted', 'success') : badge('In progress', 'warning')}</td>
                    <td><strong>${a.score_percentage != null ? `${Math.round(a.score_percentage)}%` : '—'}</strong></td>
                    <td>${a.status === 'submitted' ? `${a.correct_count}/${a.total_questions}` : '—'}</td>
                    <td>${a.time_taken_seconds != null ? formatDuration(a.time_taken_seconds) : '—'}</td>
                    <td>
                      ${a.status === 'submitted'
                        ? `<button class="btn btn-outline btn-sm" data-review="${esc(a.attempt_id)}">Review Answers</button>`
                        : `<button class="btn btn-primary btn-sm" data-resume-att="${esc(a.attempt_id)}">Resume</button>`}
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        ` : empty('No attempts yet for this video. Take the test above to establish mastery evidence!'))}
      `;

      const startBtn = document.getElementById('vt-start-btn');
      if (startBtn) startBtn.addEventListener('click', () => startOrResume(Boolean(hist.attempt_count)));
      const resumeBtn = document.getElementById('vt-resume-btn');
      if (resumeBtn) resumeBtn.addEventListener('click', () => startOrResume(false));
      const newBtn = document.getElementById('vt-new-btn');
      if (newBtn) newBtn.addEventListener('click', () => startOrResume(true));

      root.querySelectorAll('[data-review]').forEach((b) => {
        b.addEventListener('click', () => loadReview(b.dataset.review));
      });
      root.querySelectorAll('[data-resume-att]').forEach((b) => {
        b.addEventListener('click', () => startOrResume(false));
      });
    } catch (err) {
      root.className = '';
      root.innerHTML = `${errorBox(err)}<div style="margin-top:12px;"><a class="btn btn-outline" href="#learn">← Back to Learn</a></div>`;
    }
  }

  async function startOrResume(forceNew, explicitVideoId = null) {
    teardown();
    const targetVideoId = explicitVideoId || videoId;
    if (!targetVideoId) {
      root.className = '';
      root.innerHTML = `${errorBox('Missing video id for retake.')}<div style="margin-top:12px;"><a class="btn btn-outline" href="#learn">← Back to Learn</a></div>`;
      return;
    }
    root.className = 'loading-state';
    root.textContent = forceNew ? 'Preparing a freshly shuffled test…' : 'Loading test attempt…';
    try {
      const attempt = await api.startVideoAttempt(state.studentId, targetVideoId, forceNew);
      if (!isMounted()) return;
      renderRunner(attempt);
    } catch (err) {
      root.className = '';
      root.innerHTML = `${errorBox(err)}<div style="margin-top:12px;"><a class="btn btn-outline" href="#learn">← Back to Learn</a></div>`;
    }
  }

  function renderRunner(attempt) {
    teardown();
    root.className = '';
    const questions = attempt.questions || [];
    if (!questions.length) {
      root.innerHTML = `${empty('No questions configured for this test yet.')}<div style="margin-top:12px;"><a class="btn btn-outline" href="#learn">← Back to Learn</a></div>`;
      return;
    }

    let currentIdx = 0;
    let elapsedSec = 0;
    let showTimer = true;
    const answers = {};
    const visited = new Set([questions[0].question_id]);

    for (const q of questions) {
      answers[q.question_id] = {
        selected_option_id: q.selected_option_id || null,
        marked_for_review: Boolean(q.marked_for_review),
      };
    }

    const total = questions.length;
    const timeLimit = Number(attempt.time_limit_seconds || 600);

    function counts() {
      let answered = 0;
      let marked = 0;
      for (const q of questions) {
        const a = answers[q.question_id];
        if (a && a.selected_option_id) answered += 1;
        if (a && a.marked_for_review) marked += 1;
      }
      return { answered, marked, unanswered: total - answered };
    }

    function paletteStatusClass(q, idx) {
      const a = answers[q.question_id] || {};
      const sel = Boolean(a.selected_option_id);
      const mrk = Boolean(a.marked_for_review);
      const cur = idx === currentIdx ? ' is-current' : '';
      if (sel && mrk) return `vt-pal-btn is-answered is-marked${cur}`;
      if (sel) return `vt-pal-btn is-answered${cur}`;
      if (mrk) return `vt-pal-btn is-marked${cur}`;
      if (visited.has(q.question_id)) return `vt-pal-btn is-visited${cur}`;
      return `vt-pal-btn${cur}`;
    }

    function renderFrame() {
      if (!isMounted()) { teardown(); return; }
      const q = questions[currentIdx];
      visited.add(q.question_id);
      const st = answers[q.question_id] || { selected_option_id: null, marked_for_review: false };
      const c = counts();
      const pct = Math.round((c.answered / Math.max(1, total)) * 100);
      const remaining = Math.max(0, timeLimit - elapsedSec);

      root.innerHTML = `
        <div class="vt-runner">
          <div class="vt-topbar">
            <div class="vt-topbar-left">
              <div class="eyebrow">${esc(attempt.video_id)} · Practice Test</div>
              <h2 class="vt-quiz-title">${esc(attempt.title)}</h2>
            </div>
            <div class="vt-topbar-right">
              <div class="vt-progress-wrap" aria-label="Completion progress">
                <div class="vt-progress-meta">
                  <span><strong>${c.answered}</strong> / ${total} answered</span>
                  <span>${pct}%</span>
                </div>
                <div class="vt-progress-bar"><div class="vt-progress-fill" style="width:${pct}%"></div></div>
              </div>
              <button type="button" id="vt-timer-toggle" class="vt-timer-pill" title="Toggle timer visibility">
                ${showTimer ? `<span aria-live="off">⏱ ${formatDuration(remaining)}</span>` : '⏱ Timer hidden'}
              </button>
              <button type="button" id="vt-open-submit" class="btn btn-primary btn-sm">Submit Test</button>
            </div>
          </div>

          <div class="vt-layout">
            <div class="vt-main">
              <div class="card vt-question-card">
                <div class="vt-q-header">
                  <div class="vt-q-meta">
                    <span class="vt-q-num">Question ${currentIdx + 1} of ${total}</span>
                    ${diffBadge(q.difficulty)}
                    ${q.sub_topic ? `<span class="chip">${esc(q.sub_topic)}</span>` : ''}
                    ${(q.concepts || []).map((cn) => `<span class="chip">${esc(cn.name)}</span>`).join('')}
                  </div>
                  <div id="vt-save-status" class="small muted">Auto-saved</div>
                </div>

                <div class="vt-stem" id="vt-stem-box">${formatRichText(q.stem)}</div>

                <div class="vt-options" role="radiogroup" aria-label="Question ${currentIdx + 1} options">
                  ${(q.options || []).map((opt, oi) => {
                    const selected = st.selected_option_id === opt.option_id;
                    return `
                      <label class="vt-opt${selected ? ' is-selected' : ''}" data-opt-card="${esc(opt.option_id)}">
                        <input type="radio" name="vt_q_${esc(q.question_id)}" value="${esc(opt.option_id)}" ${selected ? 'checked' : ''}>
                        <span class="vt-opt-letter">${LETTERS[oi] || (oi + 1)}</span>
                        <span class="vt-opt-text">${formatRichText(opt.text)}</span>
                      </label>
                    `;
                  }).join('')}
                </div>

                <div class="vt-actions-bar">
                  <div class="vt-actions-left">
                    <button type="button" id="vt-prev" class="btn btn-outline btn-sm" ${currentIdx === 0 ? 'disabled' : ''}>← Previous</button>
                    <button type="button" id="vt-mark" class="btn btn-outline btn-sm${st.marked_for_review ? ' vt-btn-marked' : ''}" aria-pressed="${st.marked_for_review}">
                      ${st.marked_for_review ? '★ Marked for Review' : '☆ Mark for Review'}
                    </button>
                    <button type="button" id="vt-clear" class="btn btn-outline btn-sm" ${st.selected_option_id ? '' : 'disabled'}>Clear</button>
                  </div>
                  <div class="vt-actions-right">
                    ${currentIdx < total - 1
                      ? '<button type="button" id="vt-next" class="btn btn-primary btn-sm">Save &amp; Next →</button>'
                      : '<button type="button" id="vt-finish-last" class="btn btn-primary btn-sm">Review &amp; Submit →</button>'}
                  </div>
                </div>
                <div class="small muted vt-kbd-hint">Keyboard shortcuts: ← / → navigate · 1–4 select option</div>
              </div>
            </div>

            <aside class="vt-sidebar" aria-label="Question navigator">
              <div class="card vt-palette-card">
                <div class="vt-pal-head">
                  <strong>Question Palette</strong>
                  <span class="small muted">${c.answered}/${total}</span>
                </div>
                <div class="vt-pal-grid">
                  ${questions.map((pq, idx) => `
                    <button type="button" class="${paletteStatusClass(pq, idx)}" data-jump="${idx}" aria-label="Go to question ${idx + 1}">
                      ${idx + 1}
                    </button>
                  `).join('')}
                </div>
                <div class="vt-pal-legend">
                  <span><i class="vt-dot is-answered"></i> Answered (${c.answered})</span>
                  <span><i class="vt-dot is-unanswered"></i> Unanswered (${c.unanswered})</span>
                  <span><i class="vt-dot is-marked"></i> Marked (${c.marked})</span>
                </div>
                <button type="button" id="vt-side-submit" class="btn btn-primary" style="width:100%;margin-top:12px;">Finish &amp; Submit</button>
                ${attempt.video && attempt.video.url ? `<a class="btn btn-outline btn-sm" style="width:100%;margin-top:8px;" href="${esc(attempt.video.url)}" target="_blank" rel="noopener noreferrer">Open Video Lesson ↗</a>` : ''}
              </div>
            </aside>
          </div>
        </div>
        <div id="vt-modal-mount"></div>
      `;

      wireFrameEvents(q);
    }

    async function persistAnswer(questionId) {
      const st = answers[questionId];
      const statusEl = document.getElementById('vt-save-status');
      if (statusEl) statusEl.textContent = 'Saving…';
      try {
        await api.saveVideoAnswer(state.studentId, attempt.attempt_id, {
          question_id: questionId,
          selected_option_id: st.selected_option_id,
          marked_for_review: st.marked_for_review,
        });
        if (statusEl && isMounted()) statusEl.textContent = 'Saved';
      } catch (err) {
        if (statusEl && isMounted()) statusEl.textContent = 'Save retry pending';
      }
    }

    function wireFrameEvents(q) {
      const qid = q.question_id;

      root.querySelectorAll(`input[name="vt_q_${CSS.escape(qid)}"]`).forEach((inp) => {
        inp.addEventListener('change', () => {
          answers[qid].selected_option_id = inp.value;
          persistAnswer(qid);
          renderFrame();
        });
      });

      const prevBtn = document.getElementById('vt-prev');
      if (prevBtn) prevBtn.addEventListener('click', () => {
        if (currentIdx > 0) { currentIdx -= 1; renderFrame(); }
      });

      const nextBtn = document.getElementById('vt-next');
      if (nextBtn) nextBtn.addEventListener('click', () => {
        if (currentIdx < total - 1) { currentIdx += 1; renderFrame(); }
      });

      const markBtn = document.getElementById('vt-mark');
      if (markBtn) markBtn.addEventListener('click', () => {
        answers[qid].marked_for_review = !answers[qid].marked_for_review;
        persistAnswer(qid);
        renderFrame();
      });

      const clearBtn = document.getElementById('vt-clear');
      if (clearBtn) clearBtn.addEventListener('click', () => {
        answers[qid].selected_option_id = null;
        persistAnswer(qid);
        renderFrame();
      });

      const timerToggle = document.getElementById('vt-timer-toggle');
      if (timerToggle) timerToggle.addEventListener('click', () => {
        showTimer = !showTimer;
        renderFrame();
      });

      root.querySelectorAll('[data-jump]').forEach((b) => {
        b.addEventListener('click', () => {
          currentIdx = Number(b.dataset.jump);
          renderFrame();
        });
      });

      ['vt-open-submit', 'vt-finish-last', 'vt-side-submit'].forEach((id) => {
        const el = document.getElementById(id);
        if (el) el.addEventListener('click', openConfirmModal);
      });
    }

    function openConfirmModal() {
      const mount = document.getElementById('vt-modal-mount');
      if (!mount) return;
      const c = counts();
      mount.innerHTML = `
        <div class="vt-modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="vt-confirm-title">
          <div class="card vt-modal-card">
            <h3 id="vt-confirm-title">Submit your video test?</h3>
            <p class="small muted" style="margin-top:4px;">Once submitted, your answers will be graded and saved to your progress ledger.</p>
            <div class="vt-modal-stats">
              <div><strong class="vt-st-ans">${c.answered}</strong><span>Answered</span></div>
              <div><strong class="vt-st-unans">${c.unanswered}</strong><span>Unanswered</span></div>
              <div><strong class="vt-st-mrk">${c.marked}</strong><span>Marked</span></div>
            </div>
            ${c.unanswered > 0 ? `<div class="alert alert-warning small" style="margin-top:12px;">You still have <strong>${plural(c.unanswered, 'unanswered question')}</strong>.</div>` : ''}
            <div id="vt-submit-err" style="margin-top:8px;"></div>
            <div class="vt-modal-actions">
              <button type="button" id="vt-cancel-submit" class="btn btn-outline">Continue Test</button>
              <button type="button" id="vt-confirm-submit" class="btn btn-primary">Confirm &amp; Submit</button>
            </div>
          </div>
        </div>
      `;

      const cancelBtn = document.getElementById('vt-cancel-submit');
      const confirmBtn = document.getElementById('vt-confirm-submit');
      if (cancelBtn) {
        cancelBtn.focus();
        cancelBtn.addEventListener('click', () => { mount.innerHTML = ''; });
      }
      if (confirmBtn) {
        confirmBtn.addEventListener('click', async () => {
          confirmBtn.disabled = true;
          confirmBtn.textContent = 'Grading…';
          const snapshot = {};
          for (const q of questions) {
            snapshot[q.question_id] = answers[q.question_id]?.selected_option_id || null;
          }
          try {
            const review = await api.submitVideoAttempt(state.studentId, attempt.attempt_id, {
              time_taken_seconds: elapsedSec,
              answers_snapshot: snapshot,
            });
            teardown();
            renderReview(review);
          } catch (err) {
            confirmBtn.disabled = false;
            confirmBtn.textContent = 'Confirm & Submit';
            const errBox = document.getElementById('vt-submit-err');
            if (errBox) errBox.innerHTML = errorBox(err);
          }
        });
      }
    }

    timerHandle = setInterval(() => {
      if (!isMounted()) { teardown(); return; }
      elapsedSec += 1;
      const tEl = document.getElementById('vt-timer-toggle');
      if (tEl && showTimer) {
        const rem = Math.max(0, timeLimit - elapsedSec);
        tEl.innerHTML = `<span aria-live="off">⏱ ${formatDuration(rem)}</span>`;
      }
    }, 1000);

    keyHandler = (e) => {
      if (!isMounted()) { teardown(); return; }
      const tag = (e.target && e.target.tagName) || '';
      if (tag === 'INPUT' && e.target.type !== 'radio') return;
      if (document.querySelector('.vt-modal-backdrop')) {
        if (e.key === 'Escape') {
          const mount = document.getElementById('vt-modal-mount');
          if (mount) mount.innerHTML = '';
        }
        return;
      }
      if (e.key === 'ArrowLeft' && currentIdx > 0) {
        currentIdx -= 1;
        renderFrame();
      } else if (e.key === 'ArrowRight' && currentIdx < total - 1) {
        currentIdx += 1;
        renderFrame();
      } else if (['1', '2', '3', '4'].includes(e.key)) {
        const idx = Number(e.key) - 1;
        const q = questions[currentIdx];
        if (q && q.options && q.options[idx]) {
          answers[q.question_id].selected_option_id = q.options[idx].option_id;
          persistAnswer(q.question_id);
          renderFrame();
        }
      }
    };
    document.addEventListener('keydown', keyHandler);
    renderFrame();
  }

  async function loadReview(attemptId) {
    teardown();
    root.className = 'loading-state';
    root.textContent = 'Loading solution review…';
    try {
      const review = await api.getVideoAttemptReview(state.studentId, attemptId);
      if (!isMounted()) return;
      renderReview(review);
    } catch (err) {
      root.className = '';
      root.innerHTML = `${errorBox(err)}<div style="margin-top:12px;"><a class="btn btn-outline" href="#learn">← Back to Learn</a></div>`;
    }
  }

  function renderReview(review) {
    teardown();
    root.className = '';
    const v = review.video || {};
    const questions = review.questions || [];
    const breakdown = review.concept_breakdown || [];
    let filter = 'all';
    let offerState = review.offer && review.offer.status === 'pending'
      ? review.offer
      : (review.adaptive_state && review.adaptive_state.pending_offer && review.adaptive_state.pending_offer.status === 'pending'
        ? review.adaptive_state.pending_offer
        : null);
    let offerConfirmMsg = '';

    function draw() {
      const filtered = questions.filter((q) => filter === 'all' || q.status === filter);
      const adaptiveState = review.adaptive_state || null;
      const minTypeQs = (adaptiveState && adaptiveState.thresholds && adaptiveState.thresholds.min_type_questions) || 3;
      const conceptLabel = review.conceptual_pct != null ? `${Math.round(review.conceptual_pct)}%` : 'n/a';
      const conceptSub = review.conceptual_pct != null ? `${review.conceptual_n || 0} conceptual Qs` : `Fewer than ${minTypeQs} Qs (${review.conceptual_n || 0})`;
      const appliedLabel = review.applied_pct != null ? `${Math.round(review.applied_pct)}%` : 'n/a';
      const appliedSub = review.applied_pct != null ? `${review.applied_n || 0} applied Qs` : `Fewer than ${minTypeQs} Qs (${review.applied_n || 0})`;
      root.innerHTML = `
        ${pageHeader({
          eyebrow: `Test Review · ${esc(review.video_id)}`,
          title: esc(review.title),
          subtitle: 'Review your answers, see step-by-step explanations, and inspect concept strengths.',
          actions: `<div class="vt-head-actions">
            <button type="button" id="vt-retake-btn" class="btn btn-primary btn-sm">Retake Test</button>
            ${v.url ? `<a class="btn btn-outline btn-sm" href="${esc(v.url)}" target="_blank" rel="noopener noreferrer">Revise This Video ↗</a>` : ''}
            <a class="btn btn-outline btn-sm" href="#learn">Back to Learn</a>
          </div>`,
        })}

        <div class="card vt-result-hero">
          <div class="vt-result-left">
            ${ring(review.score_percentage, review.passed ? 'Passed' : 'Keep practising', 112)}
            <div>
              <div class="pill-row" style="margin-bottom:8px;">
                ${badge(review.passed ? `Passed (>= ${Math.round(review.pass_percentage)}%)` : `Below ${Math.round(review.pass_percentage)}% target`, review.passed ? 'success' : 'warning')}
                ${badge('Synced to Progress & Plan', 'info')}
                ${renderAdaptiveTierBadge(adaptiveState)}
              </div>
              <h3 style="margin:4px 0;">You scored ${Math.round(review.score_percentage)}% (${review.correct_count} out of ${review.total_questions})</h3>
              <p class="small muted">Time taken: ${formatDuration(review.time_taken_seconds || 0)} · <a href="#progress">See skill mastery →</a></p>
            </div>
          </div>
          <div class="vt-result-kpis">
            ${stat('Overall', `${Math.round(review.score_percentage)}%`, `${review.correct_count}/${review.total_questions} correct`)}
            ${(adaptiveState && adaptiveState.is_tiered === false) || review.domain === 'upsc' ? '' : `${stat('Conceptual', esc(conceptLabel), esc(conceptSub))}${stat('Applied', esc(appliedLabel), esc(appliedSub))}`}
          </div>
        </div>

        ${offerState ? renderAdaptiveOfferCard(offerState) : (offerConfirmMsg ? `<div class="alert alert-info" style="margin-top:12px;">${esc(offerConfirmMsg)}</div>` : '')}

        ${breakdown.length ? section('Concept Performance Breakdown', `
          <div class="vt-concept-grid">
            ${breakdown.map((c) => `
              <div class="card vt-concept-card vt-c-${esc(c.status)}">
                <div class="vt-c-top">
                  <strong>${esc(c.name)}</strong>
                  ${c.status === 'strong' ? badge('Strong', 'success') : (c.status === 'weak' ? badge('Weak — Revise', 'warning') : badge('Unattempted', 'neutral'))}
                </div>
                <div class="small muted" style="margin-top:4px;">
                  ${c.correct}/${c.total} correct (${Math.round(c.accuracy_percentage)}%)
                </div>
              </div>
            `).join('')}
          </div>
        `) : ''}

        ${section('Question-by-Question Review', `
          <div class="vt-filter-bar" role="tablist" aria-label="Filter reviewed questions">
            <button type="button" class="btn btn-sm ${filter === 'all' ? 'btn-primary' : 'btn-outline'}" data-filter="all">All (${questions.length})</button>
            <button type="button" class="btn btn-sm ${filter === 'correct' ? 'btn-primary' : 'btn-outline'}" data-filter="correct">Correct (${review.correct_count})</button>
            <button type="button" class="btn btn-sm ${filter === 'incorrect' ? 'btn-primary' : 'btn-outline'}" data-filter="incorrect">Incorrect (${review.incorrect_count})</button>
            <button type="button" class="btn btn-sm ${filter === 'unattempted' ? 'btn-primary' : 'btn-outline'}" data-filter="unattempted">Unattempted (${review.unattempted_count})</button>
          </div>
          <div class="vt-review-list">
            ${filtered.length ? filtered.map((q) => `
              <article class="card vt-rev-card vt-rev-${esc(q.status)}">
                <div class="vt-q-header">
                  <div class="vt-q-meta">
                    <strong>Q${q.position}</strong>
                    ${q.status === 'correct' ? badge('Correct', 'success') : (q.status === 'incorrect' ? badge('Incorrect', 'error') : badge('Unattempted', 'neutral'))}
                    ${diffBadge(q.difficulty)}
                    ${q.sub_topic ? `<span class="chip">${esc(q.sub_topic)}</span>` : ''}
                    ${(q.concepts || []).map((c) => `<span class="chip">${esc(c.name)}</span>`).join('')}
                  </div>
                </div>
                <div class="vt-stem">${formatRichText(q.stem)}</div>
                <div class="vt-rev-opts">
                  ${(q.options || []).map((opt, oi) => {
                    const isCorr = Boolean(opt.is_correct);
                    const isUser = q.selected_option_id === opt.option_id;
                    let cls = 'vt-rev-opt';
                    let tag = '';
                    if (isCorr) { cls += ' is-correct'; tag = '<span class="vt-rev-tag is-corr">✓ Correct answer</span>'; }
                    else if (isUser) { cls += ' is-wrong'; tag = '<span class="vt-rev-tag is-wrong">✕ Your answer</span>'; }
                    return `
                      <div class="${cls}">
                        <span class="vt-opt-letter">${LETTERS[oi] || (oi + 1)}</span>
                        <span class="vt-opt-text">${formatRichText(opt.text)}</span>
                        ${tag}
                      </div>
                    `;
                  }).join('')}
                </div>
                <div class="vt-explanation">
                  <div class="vt-exp-title">
                    <strong>Explanation</strong>
                    ${q.explanation_generated ? '<span class="chip">Generated rationale</span>' : ''}
                  </div>
                  <div class="small">${formatRichText(q.explanation || 'No explanation provided.')}</div>
                </div>
              </article>
            `).join('') : empty(`No ${filter} questions in this attempt.`)}
          </div>
        `)}
      `;

      const retakeBtn = document.getElementById('vt-retake-btn');
      if (retakeBtn) retakeBtn.addEventListener('click', () => startOrResume(true, review.video_id));
      root.querySelectorAll('[data-filter]').forEach((b) => {
        b.addEventListener('click', () => { filter = b.dataset.filter; draw(); });
      });
      wireAdaptiveActions(root, api, state.studentId, (res) => {
        offerState = null;
        if (review.adaptive_state && res && res.tier) {
          review.adaptive_state.tier = res.tier;
          review.adaptive_state.tier_label = res.tier_label;
          review.adaptive_state.pending_offer = null;
        }
        offerConfirmMsg = (res && res.message) || 'Updated.';
        draw();
      });
    }

    draw();
  }
}
