// Standalone quiz page (/app/quiz.html?resource=<id>), opened in a new tab from a resource card in Learn & practise.
// Shows every question of the resource's quiz at once, options shuffled each time; grading happens on the server
// (by option text), which also returns the answers and explanations. Nothing is saved.
import { api } from './api/client.js';
import { esc, plural } from './ui.js';
import { celebrate } from './buddy.js';

const root = document.getElementById('quiz-root');
const rid = new URLSearchParams(window.location.search).get('resource') || '';
const BAND = {
  mastered: { label: 'Mastered', cls: 'alert-success' },
  revise: { label: 'Revise, then retake', cls: 'alert-warning' },
  retry: { label: 'Go back over it', cls: 'alert-error' }
};
let quiz = null;

// theme toggle, same as the main app
document.getElementById('theme-btn').addEventListener('click', () => {
  const r = document.documentElement;
  const cur = r.dataset.theme || (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  r.dataset.theme = cur === 'dark' ? 'light' : 'dark';
  try { localStorage.setItem('ebuddy_theme', r.dataset.theme); } catch (e) { /* storage blocked */ }
});

const shuffle = (list) => { const a = list.slice(); for (let i = a.length - 1; i > 0; i -= 1) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };

function problem(title, text) {
  root.innerHTML = `<div class="screen-card"><div class="alert alert-warning"><strong>${esc(title)}</strong><br/>${esc(text)}</div>
    <a class="btn btn-outline" href="./#learn">← Back to Learn &amp; practise</a></div>`;
}

function draw() {
  const mix = Object.entries(quiz.level_mix || {}).map(([k, v]) => `${v} ${k.toLowerCase()}`).join(' · ');
  root.innerHTML = `<div class="screen-card">
    <header class="page-head"><div class="page-head-text"><div class="eyebrow">Quiz${quiz.platform ? ` · ${esc(quiz.platform)}` : ''}</div>
      <h2>${esc(quiz.title)}</h2>
      <p class="subtitle">${plural(quiz.n_questions, 'question')}${mix ? ` (${esc(mix)})` : ''}. Answer them all, then check your score.
        You need ${Math.round(quiz.pass_bands.proceed_min_pct)}% to move on.</p></div>
      ${quiz.url ? `<div class="page-head-actions"><a class="btn btn-outline" href="${esc(quiz.url)}" target="_blank" rel="noopener">Open the resource ↗<span class="sr-only"> (opens in a new tab)</span></a></div>` : ''}
    </header>
    <form id="quiz-form" novalidate>
      ${quiz.questions.map((q, i) => `<fieldset class="q-card quiz-q" data-uid="${esc(q.question_uid)}">
        <legend class="quiz-legend"><span class="quiz-num">Question ${i + 1} of ${quiz.questions.length}</span>${q.level ? ` <span class="chip">${esc(q.level)}</span>` : ''}</legend>
        <p class="stem">${esc(q.question)}</p>
        ${shuffle(q.options).map((o, j) => `<label class="option"><input type="radio" name="q${i}" value="${esc(o)}" id="q${i}o${j}"> <span>${esc(o)}</span></label>`).join('')}
        <div class="quiz-fb small" aria-live="polite"></div>
      </fieldset>`).join('')}
      <div class="quiz-bar">
        <span class="small muted" id="quiz-count">0 of ${quiz.questions.length} answered</span>
        <button type="submit" class="btn btn-primary" id="quiz-submit" disabled>Check my answers</button>
      </div>
    </form>
    <div id="quiz-result"></div>
  </div>`;

  const form = document.getElementById('quiz-form');
  const count = () => form.querySelectorAll('input[type=radio]:checked').length;
  form.addEventListener('change', () => {
    const n = count();
    document.getElementById('quiz-count').textContent = `${n} of ${quiz.questions.length} answered`;
    document.getElementById('quiz-submit').disabled = n < quiz.questions.length;
  });
  form.addEventListener('submit', submit);
}

async function submit(e) {
  e.preventDefault();
  const form = document.getElementById('quiz-form');
  const btn = document.getElementById('quiz-submit');
  const answers = {};
  quiz.questions.forEach((q, i) => { const c = form.querySelector(`input[name="q${i}"]:checked`); if (c) answers[q.question_uid] = c.value; });
  btn.disabled = true; btn.textContent = 'Checking…';
  try {
    const r = await api.gradeQuiz(rid, answers);
    const byUid = Object.fromEntries(r.results.map((x) => [x.question_uid, x]));
    form.querySelectorAll('.quiz-q').forEach((fs) => {
      const res = byUid[fs.dataset.uid]; if (!res) return;
      fs.classList.add(res.correct ? 'is-right' : 'is-wrong');
      fs.querySelectorAll('input').forEach((inp) => {
        inp.disabled = true;
        const lab = inp.closest('.option');
        if (inp.value === res.correct_option_text) lab.classList.add('opt-right');
        else if (inp.checked) lab.classList.add('opt-wrong');
      });
      fs.querySelector('.quiz-fb').innerHTML = `<strong>${res.correct ? '✓ Correct.' : `✕ Not quite. Answer: ${esc(res.correct_option_text)}.`}</strong>${res.explanation ? ` ${esc(res.explanation)}` : ''}`;
    });
    const b = BAND[r.band] || BAND.retry;
    document.querySelector('.quiz-bar').style.display = 'none';   // (its CSS display would beat the hidden attribute)
    const box = document.getElementById('quiz-result');
    box.innerHTML = `<div class="alert ${b.cls} quiz-score" tabindex="-1">
      <div class="quiz-score-num"><strong>${r.score}/${r.total}</strong><span>${Math.round(r.percent)}%</span></div>
      <div><strong>${esc(b.label)}</strong><div class="small">${esc(r.message)}</div></div></div>
      <div class="filters"><button type="button" class="btn btn-primary" id="quiz-retake">Retake the quiz</button>
        ${quiz.url ? `<a class="btn btn-outline" href="${esc(quiz.url)}" target="_blank" rel="noopener">Open the resource ↗</a>` : ''}
        <a class="btn btn-outline" href="./#learn">Back to Learn &amp; practise</a></div>`;
    // the score sits under the questions: put it in view and move focus there for screen readers
    const score = box.querySelector('.quiz-score');
    score.scrollIntoView({ behavior: 'smooth', block: 'center' }); score.focus({ preventScroll: true });
    document.getElementById('quiz-retake').addEventListener('click', () => { draw(); window.scrollTo({ top: 0, behavior: 'smooth' }); });
    if (r.band === 'mastered') celebrate({ title: 'Quiz mastered!', text: `${r.score} of ${r.total} on ${quiz.title}.` });
  } catch (err) {
    btn.disabled = false; btn.textContent = 'Check my answers';
    document.getElementById('quiz-result').innerHTML = `<div class="alert alert-error">Could not check your answers just now. Please try again. <span class="small muted">(${esc(err.message)})</span></div>`;
  }
}

async function start() {
  if (!rid) { problem('No quiz chosen', 'Open a quiz from a resource card in Learn & practise.'); return; }
  try {
    quiz = await api.quiz(rid);
    document.title = `Quiz: ${quiz.title} · Ebuddy`;
    draw();
  } catch (err) {
    problem('This quiz could not be opened', /no quiz/i.test(err.message) ? 'There is no quiz for this resource yet.' : 'The server did not answer. Please try again in a moment.');
  }
}
start();
