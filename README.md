# Adobe Personalised Learning Buddy (the Institute)

An adaptive academic buddy for the Institute undergraduates in **B.Tech Electrical Engineering (EE)** and **B.Tech Metallurgical and Materials Engineering (MME)**. It covers the loop **Assess → Personalise → Learn → Practise → Adapt → Demonstrate Mastery** for core, SDE, Data Analyst, AI/ML, higher studies, MBA, UPSC and startup goals.

A deterministic engine (Python) decides every course, credit load, schedule and mastery verdict. The LLM, reached only through LiteLLM, explains and converses; it never chooses courses. With no API key the app runs fully in an offline deterministic mode.

Submission overview: [`docs/INTER_IIT_MASTER_SUBMISSION.md`](docs/INTER_IIT_MASTER_SUBMISSION.md). Change history of the latest upgrade: [`docs/CHANGELOG_RUN.md`](docs/CHANGELOG_RUN.md). How this branch combines `ebuddy-full-upgrade` and `updating-model`: [`docs/MERGE_NOTES.md`](docs/MERGE_NOTES.md).

---

## What is in this version (`main`, merged from `mix-of-features`)

All features of `ebuddy-full-upgrade` with the data and quiz accuracy work of `updating-model`, the course recommender from `main`, plus a redesigned web app and the end-term submission material. Every merge decision is in [`docs/MERGE_NOTES.md`](docs/MERGE_NOTES.md).

| Area | What changed |
|---|---|
| Quiz and diagnostic | Strict deterministic grading (MCQ by option letter or exact text, CAT numeric answers exact, blank answers rejected with 422 without using up the question); no option shuffling; every candidate skill is asked before an early stop; the 42 team-written CAT items are in the item bank |
| MBA | Unconfirmed reviewer names removed and all MBA rows marked unverified; the aptitude check labels its items as drafts, reveals nothing mid-test and claims no percentile (that needs 2 full mocks) |
| Core to Core | New screen. Taster tasks and paper summaries count towards the readiness gate only after a named mentor scores them; the paper self-check is graded against its own key and never counts; placeholder paper-to-skill links are no longer treated as reviewed |
| Mastery and plans | "Completed" means the threshold is met; deterministic plan ids; plan triggers and evidence types checked by the schema |
| Dates | Official 2026-27 academic calendar (mid-semester exams in weeks 9-10), Asia/Kolkata clock, `GET /api/key-dates` |
| Database | Seeding runs in one transaction and writes `ops.seed_state`; tests run only on an isolated `ebuddy_test` database |
| Core to M.Tech | Rebuilt on a student API (`GET /api/student/{id}/mtech`, mocks, post-result): eligibility, weeks to GATE from the published dates, weekly guidance, mock score band, honest readiness (missing data is "not assessed"), shortlist with excluded programmes explained |
| Core to MBA | Aptitude check no longer hangs at the end and no longer shows an inverted range; unverified-data notice on every tab |
| Web app | Student-first and plain-language: short sidebar, Home with one next step, technical detail behind "Show details", Career pathways hub, light and dark themes, works on phones; files are served with `Cache-Control: no-cache` so updates show without a hard refresh |
| Landing page and sign-up | The site opens on a landing page (`#welcome`) with a 3D eBuddy mascot that turns, says hi and changes colour per career path; the background glow follows the mascot's colour and the pointer. New students fill in their own profile (`#start`) before entering the app; the Ebuddy logo at the top left of the app goes back to the landing page |
| One look across the app | `web/src/design/theme.css` gives every app screen the landing page's look (bold type, pill buttons, glass cards, dotted backdrop). The glow follows the student's career path in the mascot's colours. Removing that one stylesheet brings back the earlier look |
| eBuddy inside the app | A small SVG eBuddy (`web/src/buddy.js`) in the career colours with idle, wave, think and cheer moods: waves on Home (tap it to cheer), thinks while the chat and the level check work, and sits next to empty sections |
| Celebrations | Confetti in the career colour plus an eBuddy message when a skill is newly proven, a catch-up is cleared, the level check ends, or an item is marked done. Each fires once; no confetti under reduced motion or when no skill went up |
| Mark as done | Every to-do in the app has a "Mark as done" button: plan items and track steps, Learn catch-ups, courses, resources, checkpoints, projects and practice problems, milestones, weekly focus items (Core, M.Tech), GATE phases and milestones, MBA weeks and goals, viva topics and essay prompts. Done items are struck through, stay in step across screens, and Home counts them. The list is the student's own checklist, kept in their browser: it never changes the plan or proves a skill |
| Shorter screens | Long explanations sit behind small dropdowns ("Why?", "What counts?", "More"): plan notes and "what changed", curriculum notes, catch-up reasons, rubrics, the books note, the faculty-data warning, the electives explanation, and the MBA 16-week plan (one week open at a time) |
| Plan: hours slider | "What if I had more time?" on My plan: drag from 2 to 60 hours a week and see how many career-track steps fit before graduation (`POST /api/v2/students/{id}/preview/weekly-hours`, nothing stored); "Use N h a week" saves it as a new plan version (`POST /api/v2/students/{id}/weekly-hours`, 1 to 80 h) |
| Level check | Ends with before/after bars for every skill whose level moved. Single answers (level check, Learn questions) count as a test only as an average of 3 or more, so one lucky answer cannot prove a skill |
| Progress | "Open" goal criteria (projects, timed tests, mock interviews) are buttons that open the Add-a-result form with the right type and skill; each unproven skill says what it still needs ("To prove it: level 75, now 71") |
| Chat | Remembers the student across sessions, handles follow-ups and side questions and comes back to the plan, asks when a goal is vague; plain skill names in answers |
| Plain wording | Plan reasons, change summaries ("Plan updated (version 6 to 7)"), suggestion labels and what-if reasons in everyday words; honest notes when a replacement elective has nothing to do with the goal, and the real reason a minor is out of reach (CGPA or backlog) |
| Admin and search | Add a new course processed on its own (skill tagging or UNMAPPED); precomputed KB embeddings with a model guard (`scripts/build_embeddings.py`) |
| Submission material | End-term report, UX design document, survey summary, data package and the encrypted submission archive script (see section 9) |

Verified on this version: 491 tests pass locally (765 subtests, including the course recommender's) and all 75 profiles pass the 16 planner checks. Earlier checks: `scripts/ci.sh` passed, and the suite passed inside the Docker image (356 tests at the time of that check).

---

## 1. Quick start

```bash
docker compose up
```

| What | Where |
|---|---|
| Landing page | http://localhost:8000/app/#welcome |
| Web app (the site root http://localhost:8000/ opens it too) | http://localhost:8000/app/ |
| API docs | http://localhost:8000/docs |
| Health | http://localhost:8000/health |
| Adminer | http://localhost:8080, reachable from this machine only (system PostgreSQL, server `db`, user `ebuddy_user`, password `ebuddy_password`, database `ebuddy`) |
| Older server-rendered pages | http://localhost:8000/legacy-home |

The first start builds the app image (`linux/amd64`, CPU only, about 761 MB), waits for PostgreSQL and seeds it. A database counts as seeded only when `ops.seed_state` says `completed`, so a volume created by an older branch is reseeded once on first start (this replaces its data; back it up first with `docker exec ebuddy_db pg_dump -U ebuddy_user -d ebuddy -Fc > ebuddy.dump` if it holds anything you need). Later restarts do not reseed. No `.env` file is required. To use a live model, copy `.env.example` to `.env` and set `LLM_MODEL` and `LLM_API_KEY` (and `LLM_API_BASE` for a custom endpoint).

Reset to the original seed state, either way:

```bash
make reset
```

or the **Reset everything to the original seed** button on the Admin screen (`POST /api/admin/reset`).

### Without Docker

```bash
pip install -r requirements.txt -c constraints.txt
```

`constraints.txt` pins every package to the versions the Docker image was tested with (Python 3.12).
```bash
python scripts/seed_loader.py --reset
```
```bash
python -m uvicorn app.main:app --port 8000
```

A local PostgreSQL 16 with the user and database from `.env.example` is needed for the second command. Without a database the app still runs from the seed files; plans are then held in memory only.

---

## 2. Web app screens (`web/`, served at `/app/`)

| Screen | What it does |
|---|---|
| Landing page (`#welcome`) | 3D eBuddy mascot (drag to spin, tap to say hi, double-tap or the colour button for a new colour), eight career paths, and the way into the app. The background follows the mascot's colour and the pointer |
| Get started (`#start`) | Sign-up: a new student fills in branch, semester, CGPA, backlogs, earlier courses (the common first year is marked as assumed) and goal before entering the app |
| Home | For the selected student: a waving eBuddy greeting, how many things are marked done, one clear next step and three cards (this semester, study time per week, skills proven). Without a student it offers one-click sample students |
| Switch student | Pick one of 75 sample students (filters for branch, year, goal, edge case), switch goal, or add a new student. Also in the top bar (Ctrl+K) |
| Check my level | Adaptive test, one question at a time; the start comes from past results, self-ratings carry no weight. Ends with before/after bars for the skills that moved and a celebration |
| My plan | Every remaining semester (current one open): courses with the reason for each, catch-up blocks, career-track steps, each with "Mark as done"; the "What if I had more time?" hours slider; notes and "what changed" in dropdowns; rule checks, evidence and past versions under "Show details" |
| Choose electives | Course recommender: electives this student can take this semester, ranked against their goal or what they type, with credit room, other eligible options, upcoming electives and courses they cannot take yet; an explanation written by the configured LLM or a fixed template |
| Learn & practise | Resource cards for this semester's courses and the current track phase, checkpoints, projects, graded quick checks, unlocked hackathons; milestones and institute pointers for UPSC and startup; SDE video cards also link to per-video **Take Test** quizzes (`Video Quizzes` tab); a "Textbooks" dropdown on each course (syllabus text and reference books) and a Books section with "For your goal" (books for upcoming plan courses that build goal skills) and "Written at the Institute" (books and book chapters by Institute authors from the Central Library publications list, keyword-matched to the goal). The app has no library holdings data, so it says to check the Central Library catalogue |
| Video MCQ Test (`#video-test`) | Per-video reviewable MCQ quiz: test overview with past scores/attempts, single-question runner with progress bar, optional countdown timer, question palette (answered/marked/unanswered), keyboard shortcuts, autosave across refresh, confirmation dialog, and post-submission review with concept breakdown, solution explanations, source links, and filters (`All` / `Correct` / `Incorrect` / `Unattempted`). Submitting updates skill evidence (`topic_test`) and re-plans |
| What if…? | **Strong vs weak mid-semester quiz, side by side** (`POST /api/sim/{id}/compare/quiz`): the same student and skill with a 92% and a 28% quiz, each branch showing the new skill level, practice and catch-up hours this semester and every added or removed item with its reason. It is a preview (no evidence, plan version or database row is stored); "Apply this result for real" runs the matching preset. Also one click: "I aced a quiz", "I struggled in a quiz", "I don't want this course", "I want a different goal". Shows what was added, removed or moved, and why |
| My progress | Courses passed and skills proven in a test, shown separately; open goal criteria are buttons that open "Add a result" with the right type; each unproven skill says what it still needs; all results |
| Ask the buddy | Answers grounded in the plan ("why is EE3L004 in my plan"), suggested changes you approve or decline, refusal of off-topic requests and attempts to trick it; suggested questions in a side panel |
| Career pathways | All six pathways (Core to Core, Core to Non-core, Higher Studies / M.Tech, MBA, UPSC, Startup): who each is for, what the buddy does, its goals, and a one-click goal switch that keeps all evidence |
| Core to Core | Research route: readiness gate per research area, deterministic faculty ranking, taster tasks and paper summaries scored by a named mentor (only reviewed scores count), guided paper reader with a self-check. Each professor card has a **Projects** dropdown listing their research projects (title, role, funder, grant, years) from the institute project lists, each labelled "institute list" or "compiled, not verified". Industry route: GATE phases, design tools, core internships and PSUs. This week: budget and focus from the official calendar, CGPA protection in exam weeks |
| Core to M.Tech | Computed from the student's profile: GATE eligibility and five post-degree routes, weeks to the exam from the published dates, phased plan and topic priorities, this week's guidance with CGPA protection, mock logging with a score band (2+ mocks) and an honest readiness checklist, a tiered shortlist with excluded programmes explained, milestones, branch-specific interview practice and the after-result re-plan. All M.Tech seed data is SAMPLE and labelled |
| Core to MBA | Five steps: where you stand (from your semester and today's date), exams, colleges (your CAT percentiles against published minimums), prepare (aptitude check, **6 practice quizzes with 60 AI-drafted questions whose answers and solutions appear after submit**, weekly guidance, mocks), interview. Exam and college facts were collected from official sites on 2026-12-03; none is checked by a person yet |
| Admin | Tabbed console (see **Admin console** below). Edit profiles, scores, course data and rules with immediate re-processing; **add a new course** (`POST /api/admin/courses`): only that course is processed: tagged against the skill list from its title and syllabus (keyword overlap; an LLM, if configured, may only suggest skills that code then checks), linked to prerequisites, an elective slot and goal relevance, embedded, and only affected students are re-planned. A course that fits no skill is stored as **unmapped**, listed, and never recommended; the admin can extend the skill list instead; reset; re-processing log; link to Adminer; mentor reviews of Core-to-Core work |

Every to-do has **Mark as done** (a celebration with confetti; tap again to undo), long text sits behind small dropdowns, and the Ebuddy logo goes back to the landing page.

### Admin console (`#admin`)

Open http://localhost:8000/app/#admin (Admin link in the sidebar footer). Each tab loads when first opened.

| Tab | What it does |
|---|---|
| Overview | Database, language model and search status, knowledge-base counts, "needs attention", recent activity |
| Students | Search, CSV export, edit profile and scores (re-processed at once, new plan version shown), re-run a plan, plan versions, strong vs weak quiz preview with "apply" |
| Core reviews | Queue of Core-to-Core taster tasks and paper summaries; a named mentor (2 to 120 characters) scores each 0 to 100 |
| Courses | Search and edit title and credits (affected plans re-processed), source and verified flags, add a course with tag preview, unmapped courses, elective slots |
| Rules | Edit the academic rule baselines; every loaded plan is re-processed |
| Faculty & papers | Edit faculty lab, profile link and UG mentoring; browse papers |
| Career data | MBA programmes and cut-offs, M.Tech programmes and exam cycles; marking a row verified asks for the reviewer's name and the server records `verified_at`. MBA practice items are view only |
| System | Re-processing log with CSV export; reset to the seed (type RESET to confirm) |

- **ADMIN_TOKEN:** empty (default) leaves admin open, and the console shows a banner saying so. When set, every `/api/admin/*` request, reads included, needs it in `X-Admin-Token`; the console asks once and keeps it in the browser. `GET /api/auth/admin-status` reports only whether a token is required.
- **Re-processing:** student, score, course and rule edits re-plan at once and return the new version. M.Tech programme edits re-check loaded students. Faculty, MBA and exam-cycle edits are used from the next request and do not create a plan version.
- **Reset undoes:** database and in-memory profiles, scores and plans; added courses; course and rule edits; faculty, MBA and M.Tech edits (including verifications); Core-to-Core submissions and reviews; M.Tech mock results and pending proposals. The re-processing log is kept until restart, with a reset entry added.
- Faculty, MBA and M.Tech rows live only in memory (loaded from `data/seed/core_to_core`, `mba`, `core_to_mba`, `core_to_mtech`); their edits are not written to PostgreSQL.

Navigation is a short sidebar in learning order (Home, Check my level, My plan, Learn & practise, My progress, What if…?, Ask the buddy, Career pathways) with New profile, Switch student and Admin in its footer. Screens use plain language and keep technical detail (rule checks, evidence weights, past versions) behind "Show details". There is a student quick-switcher in the top bar (Ctrl+K), light and dark themes (follows the system, toggle in the top bar) and a mobile navigation drawer. The UI uses no CDN, web font or external script.

---

## 3. Architecture

```mermaid
flowchart LR
    UI["Web app (web/)"] --> API["FastAPI (app/api)"]
    API --> SVC["Services: plan, adapt, mastery, reprocess, chat"]
    SVC --> A1["Agent 1: Roadmap Planner (only writer of plan versions)"]
    SVC --> A2["Agent 2: Learning resources"]
    SVC --> A3["Agent 3: Assessment"]
    SVC --> A4["Agent 4: Query / chat"]
    A1 --> ENG["Deterministic engine: planner, validator, skill state, gaps, mastery, diagnostic"]
    ENG --> KB["Knowledge base: data/seed + sde/ da/ aiml/ outputs"]
    A4 --> GR["Guardrails (deterministic)"] --> LLM["LiteLLM gateway (app/llm/client.py)"]
    SVC <--> DB[("PostgreSQL: kb, student, plan, ops")]
    ADM["Adminer"] --> DB
    DB -- "triggers -> ops.reprocess_queue" --> SVC
```

- Agents 2, 3 and 4 can only raise change proposals; Agent 1 commits a proposal only after the validator passes. A re-plan triggered by an input change (edit, evidence, goal switch) is always stored, because the previous version is stale; if it fails validation, its explanation starts with a "did not pass validation" notice listing the failed checks.
- `app/engine` and `app/kb` never import `app/llm` or `app/api`; `litellm` is imported only in `app/llm/client.py` (enforced by `tests/unit/test_import_boundaries.py`).
- Student-stated limits (credit cap, weekly hours, rejected courses) are hard. Institute credit rules in the seed are unsourced baselines and produce labelled warnings.

---

## 4. Configuration

All settings come from environment variables; see [`.env.example`](.env.example) for the full list with comments.

| Variable | Default | Purpose |
|---|---|---|
| `LLM_MODEL` | `openai/gpt-5.4-mini` | Model string for LiteLLM (default in `.env.example` and `docker-compose.yml`); `fake` means offline deterministic mode. With no `LLM_API_KEY` the app runs offline |
| `LLM_API_KEY` | empty | Provider key |
| `LLM_API_BASE` | empty | Optional custom endpoint |
| `LLM_REASONING_EFFORT` | `none` | Reasoning effort for GPT-5 / reasoning models (`none`, `low`, `medium`, `high`); omit when empty |
| `EMBEDDING_MODEL`, `EMBEDDING_DIMENSIONS` | `openai/text-embedding-3-small`, 768 | Embedding model for LiteLLM and its vector size |
| `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES` | 30, 2 | Per-call timeout and retries before the deterministic fallback |
| `LLM_BREAKER_THRESHOLD`, `LLM_BREAKER_COOLDOWN_SECONDS` | 3, 60 | Circuit breaker |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST_PORT` | see file | Database container |
| `DATABASE_URL`, `LOCAL_DATABASE_URL` | see file | Connection strings outside Compose |
| `EBUDDY_DB_SYNC` | `auto` | `off` keeps everything in memory (tests) |
| `REPROCESS_POLL_SECONDS` | 2 | Poll interval for direct database edits |
| `APP_PORT`, `ADMINER_PORT` | 8000, 8080 | Host ports (Adminer is bound to 127.0.0.1 only) |
| `ADMIN_TOKEN` | empty | When set, every `/api/admin/*` request (reads and edits) needs it in the `X-Admin-Token` header; the Admin screen asks for it once. `GET /api/auth/admin-status` says whether one is required. Empty leaves admin open for the local demo |
| `MAX_REQUEST_BYTES` | 1048576 | Largest accepted request body; bigger requests get 413 |

There is no user login: anyone who can reach port 8000 can read every synthetic profile and use the student endpoints. Set `ADMIN_TOKEN` and keep the stack on a trusted network before sharing it.

Behaviour API clients should know:

- An unknown `student_id` returns 404 on every route; profiles are never invented. Create one with `POST /api/v2/students` or `POST /api/student/onboard` (both return 409 for an existing id).
- Diagnostic answers are graded only for items the server served to that student, once each (409 otherwise). The answer key always comes from the server's item bank and is never sent to the browser; fields such as `correct_answer` or `skill_id` in an answer request are ignored.
- Free-text micro-tasks are recorded as weak, ungraded evidence; free-text answers are not marked correct unless a configured LLM grades them.
- The app container runs as an unprivileged user (uid 10001).

---

## 5. Data

| Location | Content |
|---|---|
| `data/raw/` | Source material: EE and MME curricula, playlists, research projects, library publications, higher-studies, UPSC and startup tables |
| `data/seed/kb/` | Knowledge base seeds: 136 courses, 65 prerequisite edges, 319 resources, 60 exercises (plus 42 CAT items mapped from `data/seed/mba/` at seed time), 66 skills, 17 goals, 2,312 relevance tags, 46 logged data issues |
| `data/seed/embeddings/kb_embeddings.jsonl` | Precomputed embeddings for every course, skill and learning resource (521/521 items embedded via `openai/text-embedding-3-small`, 768 dims), built by `scripts/build_embeddings.py` through LiteLLM (`EMBEDDING_MODEL`). **Shipped:** semantic search and course tagging use these precomputed 768-d vectors (Admin shows status) |
| `data/seed/student/` | 75 synthetic profiles: transcript with grades, goals, declared interests, evidence with reliability tier, constraints |
| `data/seed/personas/<id>/students.csv` | Per-persona rosters used by the conformance tests |
| `data/seed/core_to_core`, `mba`, `core_to_mba`, `core_to_mtech` | Feature-module seeds from earlier work |
| `data/seed/video_tests/` | Canonical concepts (55: 35 SDE + 20 DA), verified 4-option MCQs (758: MIT + `CC BY 4.0 (Generated)` + 28 legacy DA items with `origin not recorded`, `NOTICE.md`), `video_concept_map.json` (156 Excel-step links across 165 playlists), and `video_tests.json` (55 step pools; 34/35 SDE published, 18/20 DA published) |
| `sde/`, `da/`, `aiml/` | Career tracks: `data/` (source workbooks), `scripts/` (pipelines), `output/{curriculum,events,quiz}/` (generated CSVs read by the app) |

Career tracks as loaded by `app/kb/track_repo.py`:

| Track | Phases | Resources | Events | Assessment material |
|---|---|---|---|---|
| SDE | 8 | 105 | 41 | 1,193 unique practice problems (links) + 34 published step MCQ pools |
| Data Analyst | 5 | 60 (20 steps × A/B/C) | 35 | 47-question bank + 18 published step MCQ pools |
| AI/ML | 6 | 55 | 62 | none yet |

Regenerate the track CSVs from their workbooks, or the profiles:

```bash
make tracks
```
```bash
make profiles
```

Known data limits are listed in `docs/DATA_GAPS.md` and in section 10 of `docs/CHANGELOG_RUN.md`.

### Embeddings

- Build once, with the model used in evaluation (nothing is rebuilt at startup):

```bash
LLM_API_KEY=<openai key> EMBEDDING_MODEL=openai/text-embedding-3-small EMBEDDING_DIMENSIONS=768 python scripts/build_embeddings.py
```

- `--only-changed` re-embeds only items whose text changed. The script refuses to write placeholder vectors.
- Each vector stores a hash of the text it was made from; an item whose text has since changed is marked stale and not used.
- Vectors are used only when the file's model and dimensions match `EMBEDDING_MODEL` / `EMBEDDING_DIMENSIONS` and a live model can embed the query; vectors from different models are never compared.
- If no matching file is shipped but a live embedding model is configured (as in evaluation), the 521 items are embedded in memory on first use; nothing is written to disk, and a failure falls back to keyword search.
- Used by `GET /api/v2/search?q=...` (courses, skills, resources) and by new-course tagging (similarity to skill vectors as an extra signal). A course added through Admin is embedded on its own and added to the index; reset removes it.

---

## 6. Personas and profiles

Nine persona packages in `app/personas/`: `ee_power_core`, `mme_materials_core`, `sde_career`, `da_career`, `aiml_career`, `core_higher_studies`, `core_to_mba`, `btech_upsc`, `student_startup`. Each holds `persona.yaml`, `requirements.yaml`, `mastery.yaml`, `milestones.yaml`, `diagnostic.yaml` and `policy.py`.

The 75 profiles (41 EE, 34 MME, years 1 to 4) are written by `scripts/generate_75_student_profiles.py` and include tagged edge cases: active backlog (8), CGPA on the minor cutoff (7), CGPA on the 8.50 overload cutoff (4), interest versus evidence clash (8), mid-degree goal switch (9), tight weekly hours (8), tight credit cap (6). All profiles are synthetic.

---

## 7. Re-processing and reset

- An edit through the Admin screen or API re-runs skill state, gaps, planner and validator at once and returns the new version with its diff and reason.
- An edit made directly in the database (Adminer) fires a trigger into `ops.reprocess_queue`; a background worker picks it up within about 2 seconds and re-plans the affected students that are loaded.
- `make reset`, or Admin → System → Reset (type RESET), restores the seed; see **Admin console** for what it undoes.
- Diagnostic sessions in progress, MBA sessions and Core-to-Core mentor reviews are held in memory and reset when the server restarts (see `docs/KNOWN_LIMITATIONS.md`).

### Weekly plan flow (pull-forward & carry-over)

- **Weeks & time left:** Weeks are counted in 7-day blocks (`WEEKLY_FLOW_DAYS_PER_WEEK` in `app/config.py`) from `plan_start_date` stored in `plan.horizon.track.weekly_plan`. Days left in the current week is `6 - (days_elapsed % 7)` (`6..0`), and `time_left_hours = weekly_cap * days_left / 7`.
- **Pull-forward:** When every item in the current week is marked done in `student_resource_done` (matched at step level across tiers) and `time_left_hours > 0`, next week's items are pulled forward in order up to `time_left_hours` (always at least the first next item). Unmarking a current-week item returns unmarked pulled items; done items never move back. With 0 days left, normal week roll-over applies.
- **Carry-over & revision freeze:** On plan recompute (plan/learn load, mark/unmark, test submit), unfinished items from past weeks move to the current week ahead of its other items and shift later items within `weekly_cap` (items larger than the cap take their own week). If shifting pushes `plan_end_date` past the target/exam date, `"At this pace the plan ends after your target date"` is shown. Active `relearn` revisions freeze moves until released.
- **Config & override:** All weekly-flow settings live in `app/config.py` (`PULL_FORWARD_*`, `WEEKLY_FLOW_*`). Set `EBUDDY_TODAY=YYYY-MM-DD` (via `app/core/clock.py`) to test week boundaries; unset it to use the real clock.

---

## 8. Tests and verification

```bash
python -m pytest tests -q
```
The suite never touches the development database: `tests/conftest.py` drops, recreates and seeds `ebuddy_test` (and refuses any other database name). Without a running PostgreSQL the hermetic tests still run and only `tests/test_db_dependent.py` fails.
```bash
python scripts/verify_all_75_profiles.py
```
```bash
python scripts/run_conformance.py
```
```bash
python scripts/check_data.py
```
```bash
python scripts/check_placeholders.py
```
```bash
python scripts/evaluate_scorecard.py
```

Run everything the CI runs (boundary tests, the suite, conformance, data and foreign-key checks, secret, network and CDN scans):

```bash
bash scripts/ci.sh
```

Run the suite inside the Docker image (it uses `ebuddy_test` on the compose database):

```bash
docker exec ebuddy_app python -m pytest tests -q
```

Admin-console and embedding tests (`tests/api/test_admin_*.py`, `tests/unit/test_embeddings.py`) pass inside the Docker image. Last results (6 Dec 2026): 732 passed, 1 skipped (765 subtests) inside Docker (`ebuddy_app`) and 12 passed on host, with live end-to-end verification completed on `openai/gpt-5.4-mini` (`LLM_REASONING_EFFORT=none`) and `openai/text-embedding-3-small` (768 dims); `scripts/ci.sh` passed at an earlier commit; 75/75 profiles passed all 16 checks (`docs/evaluation/verify_75_profiles_report.md`); `scripts/check_data.py` reports 56 logged issues, 3 of them acknowledged high-severity (the ML4L001-ML4L003 code clash, the EE3L002 orphan module, the removed MBA reviewer attributions).

---

## 9. End-term submission (team 0000)

| File | What it is | Built by |
|---|---|---|
| `report/0000_endterm_report.pdf` | End-term report | |
| `product/0000_ux_design.pdf` | UX design document (source in `product/ux_design_source/`) | |
| `data/survey_summary.pdf` | Summary of the student survey responses | `scripts/build_survey_summary.py` |
| `data/student_profiles.csv`, `data/sources.csv`, `data/schema.md`, `data/data_quality_report.md` | Data package: the 75 profiles, 468 sources with access dates, all database tables, a computed data-quality report | `scripts/build_data_package.py` (kept in step by `tests/test_data_package.py`) |
| `demo/0000_demo.mp4` | Demo video (not in git: too large) | recorded separately |

Build the password-protected archive `0000_endterm_submission.zip` (AES-256) one folder above the repository:

```bash
python scripts/package_submission.py --dry-run
```
```bash
python scripts/package_submission.py --require-demo
```

It packs every file tracked by git plus the demo video under `0000_endterm_submission/`, and refuses to write anything if `.env`, `backups/`, `.claude/` or `.git/` would be packed, if a file names the institute, if a file holds something that looks like a real API key, or if a required PDF is missing. The password comes from `EBUDDY_ZIP_PASSWORD` or is asked for twice; it is never printed or stored. Encryption uses pyzipper (`requirements-dev.txt`) or 7-Zip, and the script never writes an unencrypted archive. Share the password separately from the file.

---

## 10. Feature modules documented before the latest upgrade

The three sections below were written for earlier work on the Core to Core, Core to MBA and Core to M.Tech modules, and the figures in them were **not re-verified**. On this branch, Core to Core has its own screen and review-based scoring (section 2), and all MBA rows are unverified because the earlier reviewer names could not be confirmed. Other rows described as "verified" in these seeds have no confirmable verifier (see the changelog and `docs/MERGE_NOTES.md`).

### A. Core to Core engineering and research track

The **Core to Core** feature serves students who want to grow inside their own core engineering branch (**Electrical Engineering** or **Metallurgical and Materials Engineering**). It follows the Adobe PS learning loop: **Assess → Personalise → Learn → Practise → Adapt → Demonstrate Mastery**.

Students can pursue one of two specialized pathways:
1. **Core Research Route:** Preparation for undergraduate research mentorship under the Institute faculty, literature review, taster tasks, paper insights, and international/national research internships (SURGE, DAAD, Mitacs).
2. **Core Industry / PSU Route:** Structured preparation for GATE qualification, core industrial simulation and design tool mastery (MATLAB/Simulink, PSCAD, ANSYS, Thermo-Calc), project clubs (SAE BAJA, Formula Student), and PSU recruitment benchmarks.

```mermaid
flowchart TD
    Assess["1. Diagnostic Assessment<br/>(Objective Technical Exercises)"] --> Baseline["2. BKT Skill State Baseline<br/>(Tested Mastery Levels)"]
    Baseline --> PhasePlan["3. Phase-wise Plan<br/>(Foundation → Core Depth → Applied Mastery)"]
    PhasePlan --> Weekly["4. Weekly Guidance & Free-Hours Budget<br/>(CGPA Protection Active, Never Timetable)"]
    Weekly --> Checkin["5. Topic Check-ins & Reflections<br/>(Remediation or Acceleration)"]
    Checkin --> Gate{"6. Readiness Gate<br/>(Tested >= 75%, 2 Tasters >= 60%, 1 Paper >= 60%)"}
    Gate -- "Goal: Core Research" --> Faculty["7. Faculty Matching & Grounded Assist<br/>(44 Verified the Institute Faculty)"]
    Faculty --> Paper["8. Paper Insights & Guided Reader<br/>(120 Verified Papers, Open-Access Compliant)"]
    Paper --> Kickoff["9. Project Kickoff & Research Logs<br/>(4 Milestone Phases)"]
    Gate -- "Goal: Core Industry" --> Industry["7-9. Core Industry Milestones<br/>(GATE Phases, Simulation Tools, PSUs)"]
```

#### A. Non-Negotiable Rules & Hard Constraints
- **Zero Rigid Timetables:** The buddy **NEVER** generates day-by-day or hour-by-hour timetables. It outputs weekly focus goals, an hours budget, suggested activities, and study approaches. The student decides when to execute.
- **Never Contact on Student's Behalf:** Draft emails, CV bullets, and interview questions are generated for the student to review, personalize, and send themselves. The buddy never communicates with faculty.
- **Air-Gapped LiteLLM Gateway:** All LLM completions and embeddings route through LiteLLM reading `LLM_MODEL`, `LLM_API_KEY`, `LLM_API_BASE`, and `EMBEDDING_MODEL` from environment variables. Local cost map is locked (`True`) and telemetry is disabled (`False`). Default model: `openai/gpt-5.4-mini` (GPT 5.x, as the evaluation uses) with `openai/text-embedding-3-small` at 768 dimensions.
- **Zero Hallucination Grounding:** Every claim about a professor or paper is strictly grounded in rows stored in `data/seed/core_to_core/`. Unknown fields are rendered as `"not available"`.
- **Data Ethics & Open Access Compliance:** Full text chunks are provided only for open-access publications (`open_access = True`). Non-open-access publications strictly display public metadata, abstracts, and DOI links.
- **Data Quality & No SAMPLE- Mix:** The 44 faculty and 120 publications were taken from the Institute institutional pages in earlier work. Their `verified` flags were set then and have not been re-checked (see the note at the top of this section), so treat them as sourced but unconfirmed. Mixing `SAMPLE-` rows with these rows is not allowed.
- **CGPA Protection Guarantee:** Core-course academic support always takes precedence over extra research or skill work during midsem/endsem exam weeks (calendar factor 0.4 / 0.2) or whenever course proficiency falls below 75%.

#### B. LLM vs. Deterministic Split

| Component | Deterministic Core (Python / SQL) | LiteLLM Model (`gpt-5.4-mini` @ Temp 0.0) |
|---|---|---|
| **Free-Hours Budget** | Computes contact hours $\sum(L+T+P)$ and calendar factor adjustments. | Writes weekly study advice grounded in retrieved courses. |
| **Prerequisites & Rules** | Validates course eligibility, credit caps, and DAG sequencing. | Explains reason for prerequisite gating in human language. |
| **Skill Mastery (BKT)** | Updates estimated level and confidence from objective scores. | Grades free-form open answers against verified rubrics. |
| **Readiness Gate** | Evaluates 75% tested mastery, 2 tasters >= 60%, 1 paper >= 60%. | Formulates interview discussion questions for faculty group. |
| **Faculty Matching** | Computes deterministic formula: $0.4 w_1 + 0.3 w_2 + 0.15 w_3 + 0.15 w_4$. | Summarizes research synergies and drafts personalized inquiry email. |
| **Paper Reader** | Retrieves chunk IDs, page citations, and open-access flags. | Explains difficult technical terms and provides section glossaries. |
| **Pacing & Adaptation** | Enforces 10-day follow-up logic and midsem budget reduction. | Synthesizes weekly reflection into encouraging feedback. |

#### C. Core to Core Data Storage Map (`data/seed/core_to_core/`)

| Table Name | Seed File Path | Rows (flagged verified in earlier work, not re-checked) | Description & Key Schema Fields |
|---|---|---|---|
| `kb.academic_calendar` | `data/seed/core_to_core/academic_calendar.csv` | 16 | 16 semester weeks, week_type (teaching/midsem/endsem), calendar_factor (1.0, 0.4, 0.2). |
| `kb.research_area` | `data/seed/core_to_core/research_areas.csv` | 16 | Core research sub-domains across Electrical and Metallurgy/Materials engineering. |
| `kb.area_skill` | `data/seed/core_to_core/area_skills.csv` | 23 | Mapping between research areas and required prerequisite skill levels. |
| `kb.faculty` | `data/seed/core_to_core/faculty.csv` | 44 | 44 verified the Institute faculty (27 EE, 17 MM) with designation, lab, profile URL, UG mentorship. |
| `kb.faculty_area` | `data/seed/core_to_core/faculty_areas.csv` | 88 | Area affiliations and domain weights for all verified faculty. |
| `kb.paper` | `data/seed/core_to_core/papers.csv` | 120 | 120 verified library papers (41 Open Access, 79 abstract-only per copyright ethics). |
| `kb.paper_author` | `data/seed/core_to_core/paper_authors.csv` | 120 | Author and faculty affiliations for library papers. |
| `kb.paper_chunk` | `data/seed/core_to_core/paper_chunks.csv` | 120 | Text chunks indexed by page number and chunk index for verified guided reading. |
| `kb.paper_skill` | `data/seed/core_to_core/paper_skills.csv` | 120 | Competency skills exercised by each research publication. |
| `kb.taster_task` | `data/seed/core_to_core/taster_tasks.csv` | 8 | Research exploratory tasks (abstract synthesis, problem solving, short write-ups) with rubrics. |
| `kb.industry_milestone` | `data/seed/core_to_core/industry_milestones.csv` | 12 | Core industry pathway: GATE syllabus phases, simulation tools (MATLAB, ANSYS), clubs, PSUs. |

#### D. Simulation Endpoints (`/api/sim`)
The system provides documented simulation hooks to test adaptive behaviors in real-time:
- **Scenario A (`POST /api/sim/{student_id}/scenario/midsem-stress`):** Simulates low quiz performance during midsem exam week. The buddy dynamically triggers CGPA protection, shrinks weekly hours by calendar factor 0.4, and shifts 70-80% of study budget to core-course recovery.
- **Scenario B (`POST /api/sim/{student_id}/scenario/professor-no-reply`):** Simulates approaching a faculty member with 11 days elapsed without reply. The buddy automatically recommends a polite follow-up template and offers the next top-ranked faculty match.
- **Scenario C (`POST /api/sim/{student_id}/scenario/goal-pivot`):** Simulates switching between Core Research and Core Industry routes, instantly updating roadmaps without losing verified skill mastery states.

---

### B. Core to MBA pathway

> **Rebuilt on `mba-update`.** The screen is now `web/src/screens/mba.js` over `app/engine/mba_journey.py` (`/api/mba/journey`, `/exams`, `/colleges`), and the fact tables are written by `scripts/generate_mba_seeds.py` from official sources (unverified). Study material (practice and interview questions, career paths) is still team-written and not reviewed. The text below describes the earlier module.

The **Core to MBA** feature guides core engineering students (**B.Tech EE & B.Tech MM**) who are considering management careers. It builds around their engineering foundations and follows the Adobe PS learning loop: **Assess → Personalise → Learn → Practise → Adapt → Demonstrate Mastery**.

#### A. Key Architectural Modules
1. **Decision View (`app/engine/mba_decision.py`):** Neutral side-by-side comparative timelines and requirements for 5 routes: Stay Core Research, Stay Core Industry, Core Higher Studies (GATE), MBA Now (CAT Fresher), and MBA After 2-3 Years Core Work Experience.
2. **Career Map (`app/engine/mba_career_map.py`):** Verified management pathways leveraging engineering skills (EE: power and energy management, semiconductor product management; MM: metals supply chain, materials sourcing, green steel consulting). Zero unverified salary or placement claims.
3. **Adaptive Diagnostic & Profile Audit (`app/engine/mba_diagnostic.py`, `app/engine/mba_profile_audit.py`):** Short adaptive test across QA, DILR, VARC (max 15 items) and 6-criterion profile audit against 4-level descriptive benchmarks.
4. **Weekly Guidance & CGPA Protection (`app/engine/mba_planner.py`):** Weekly focus goals and hours budgets (never rigid timetables). Automatically throttles MBA prep to <= 2h during mid-sems (weeks 7-8) and end-sems (weeks 14-16) to protect academic GPA.
5. **Verbal-Gap Remediation:** Allocates 45% of MBA hours to daily reading (MBA-L1) and RC practice for students weak in VARC, treating quant as a confidence builder.
6. **Story Builder (`app/engine/mba_story.py`):** Rigorous coaching on "Why MBA", "Why not core", and project STAR narratives. Strictly NO ghostwriting; provides 5-criterion rubric scoring and probing questions.
7. **Mock Calibration & Shortlist Tiering (`app/engine/mba_mocks_shortlist.py`):** Requires >= 2 full mocks for calibrated score bands. Tiers into Reach, Target, and Safe against verified institutional cutoffs with a strict Zero-Leak Guarantee.
8. **Interview Prep (`app/engine/mba_interview.py`):** Technical viva on branch fundamentals (circuits, power, metallurgy, heat treatment), general PI, and WAT essays evaluated on official rubrics.
9. **Re-Plan & Core Pivot (`app/engine/mba_replan.py`):** Post-result alternatives when below target, and seamless lateral switch-back to Core Engineering (Industry or Research) preserving 100% of diagnostic evidence with version diffs.

#### B. Seed Data Locations
- General MBA Tables (17 CSVs): `/data/seed/mba/mba_*.csv`
- Core to MBA Specialized Tables (7 CSVs): `/data/seed/core_to_mba/*.csv`

#### C. Deterministic Split & Tested Models
- **Deterministic Split:** All hours budgets, IRT skill estimations, rubric benchmarks, percentile bands, shortlist tiers, clashes, and version diffs are computed by 100% deterministic Python/SQL engines.
- **Models:** default `openai/gpt-5.4-mini` (`LLM_REASONING_EFFORT=none`) and `openai/text-embedding-3-small` (768 dims), set in `.env.example`; any LiteLLM model (`azure/...`, `gemini/...`, local `ollama/...`) works through `LLM_MODEL`. Live end-to-end verification completed on `openai/gpt-5.4-mini` (`LLM_REASONING_EFFORT=none`) and `openai/text-embedding-3-small` (768 dims) (earlier development runs used `gemini/gemini-3.5-flash-lite`).

#### D. Verification & Scorecard
- **Comprehensive Test Suite:** `tests/test_core_to_mba.py` (15/15 tests passing).
- **Evaluation Scorecard:** `scripts/evaluate_mba_scorecard.py` evaluated across 32 synthetic student profiles (16 EE, 16 MM) with 100% pass rates across all verification gates. Report available at `docs/core_to_mba_scorecard.md`.

---

---

### C. Core to M.Tech higher studies pathway

The **Core to M.Tech** feature serves core-branch undergraduate students (**Electrical Engineering** and **Metallurgical & Materials Engineering**) at the Institute who intend to pursue advanced academic degrees or PSU technical careers in India. It implements the complete Adobe PS learning loop: **Assess → Personalise → Learn → Practise → Adapt → Demonstrate Mastery**.

Supported routes:
1. **Route 1 (GATE → M.Tech/ME):** Primary track targeting premier master's programmes at IISc Bangalore, IIT Bombay, IIT Madras, IIT Kharagpur, and the Institute via the Common Offer Acceptance Portal (COAP), and NITs via CCMT.
2. **Route 2 (MS by Research & Direct PhD):** Research-oriented track targeting MS(R) and direct PhD opportunities for CFTI graduates with specialized interview and technical test preparation.
3. **Route 3 (PSU Technical Recruitment via GATE):** Targeted preparation for Maharatna and Navratna PSU notifications (IOCL, NTPC, PGCIL, BHEL, SAIL, NALCO) aligned with branch-specific vacancy cycles.
4. **Route 4 (Core Industry Fallback):** Safe lateral pivot to design/simulation tool mastery and core industrial internships if higher-studies timelines shift, preserving 100% of accumulated technical skill evidence.

```mermaid
flowchart TD
    Onboard["1. Onboarding & Eligibility<br/>(Year, CGPA, Backlogs, Primary/Secondary Paper)"] --> Rules["2. Deterministic Rule Engine<br/>(Year Gating, Allowed 2-Paper Matrix, Programme Eligibility)"]
    Rules --> Diag["3. Adaptive GATE Diagnostic<br/>(IRT Selection, Course Grade Skipping, 15-Item Cap)"]
    Diag --> Pacing["4. Dynamic Pacing & Free-Hours Budget<br/>(Weeks-to-Exam Scaling, Never Timetable, CGPA Protection)"]
    Pacing --> Mocks["5. Mocks & Calibrated Score Band<br/>(Requires >= 2 Mocks, Past Difficulty Normalization)"]
    Mocks --> Tiering["6. Realistic Shortlist<br/>(Reach / Target / Safe Tiers, Non-Guarantee Disclosure)"]
    Tiering --> Tracker["7. Application & Conflict Tracker<br/>(COAP / CCMT / PSU Milestones, Placement & Exam Clash Alerts)"]
    Tracker --> Interview["8. Technical Interview & SOP Rubrics<br/>(Mock Written/Oral Viva, Non-Ghostwriting Review)"]
    Interview --> Replan["9. Post-Result Re-Planning<br/>(Actual Score Re-Tiering, Realistic Alternatives, Pivot Diff)"]
```

#### A. Non-Negotiable Hard Constraints & PS Compliance
- **Zero Rigid Timetables:** The buddy **NEVER** outputs hourly schedules or calendar slot bookings. It computes weekly focus goals, recommended activities, and an hours budget scaled by academic calendar phases. The student retains autonomous execution control.
- **Strictly Grounded Deterministic Core:** All decisions regarding GATE exam year eligibility, paper combinations, syllabus topic priority ($Priority = Weightage \times (1 - Mastery) \times PrerequisiteFactor$), template phase durations, score band estimation, Reach/Target/Safe tiering, and application deadlines are executed in deterministic Python and SQL. LiteLLM is utilized solely for conversational delivery, side-question synthesis, and non-ghostwriting feedback.
- **Air-Gapped Operation & Zero Outbound Calls:** Zero runtime scraping, zero Google Scholar / GATE portal HTTP calls, and zero external web fonts/scripts. All syllabus topics, exam dates, cut-offs, and PYQ items are loaded from local CSV seed files.
- **Air-Gapped LiteLLM Gateway:** Configured via `LLM_MODEL`, `LLM_API_KEY`, `LLM_API_BASE` (optional), and `EMBEDDING_MODEL`. Default model `openai/gpt-5.4-mini` (embeddings `openai/text-embedding-3-small`, 768 dimensions) with `LITELLM_LOCAL_MODEL_COST_MAP=True` and `LITELLM_TELEMETRY=False`.
- **Data Integrity & Traceability Protocol:** Every fact row stored in `data/seed/core_to_mtech/` carries `source_url, source_type, retrieved_on, cycle, verified, verified_by`. Any row marked `verified=TRUE` without a human verifier name and official source is rejected at startup. Currently, all generated seed rows are explicitly flagged with `verified=FALSE` and prefixed `SAMPLE-`.
- **CGPA Protection Priority:** When academic stress rises (midsem/endsem exam weeks with calendar factors 0.4 / 0.2, or active backlogs > 0), the buddy curtails pure GATE preparation and reallocates study hours to semester courses, emphasizing "double-benefit" subjects that serve both semester grades and GATE syllabus coverage.

#### B. LLM vs. Deterministic Split

| Component | Deterministic Core (Python / SQL) | LiteLLM Model (`gpt-5.4-mini` @ Temp 0.0) |
|---|---|---|
| **GATE Eligibility & Cycle** | Resolves target cycle (2027 for 3rd year, 2026 for 4th year, `eligible_later` for 2nd year) and validates allowed 2-paper combinations (EE+IN, MT+XE). | Conversational explanation of eligibility rules with source citations. |
| **Adaptive Diagnostic** | IRT item selection, topic mastery updating ($P(\text{known} \mid \text{score})$), and mapped course grade skipping ($\ge 8.5 \implies$ skip). | Delivers problem statements and structured explanations. |
| **Pacing & Phase Scaling** | Enforces $\sum \text{phase\_shares} = 1.0$; switches to 3-Month Fast-Track if weeks remaining are insufficient. | Generates weekly focus summaries and study technique advice. |
| **Score Band & Tiering** | Computes confidence intervals ($[\mu - z\sigma, \mu + z\sigma]$) from $\ge 2$ full mocks; classifies programmes into Reach / Target / Safe. | Explains trade-offs between specialisations and institute tiers. |
| **Conflict Detection** | Flags placement season (Weeks 6–10) and exam periods (Weeks 8 & 14–16); computes 3 balanced options with explicit trade-offs. | Formulates supportive balancing strategies. |
| **Interview & SOP Prep** | Evaluates technical mock responses against 4-point rubrics; checks SOPs for evidence-grounded formatting. | Conducts simulated viva voce and provides non-ghostwriting structural critique. |
| **Post-Result Re-Planning** | Identifies below-target results; computes viable alternatives (MS(R), retake, core industry); generates plan diffs. | Provides realistic counseling and empathetic guidance. |

#### C. Seed Data Storage Map (`data/seed/core_to_mtech/`)

The feature introduces 17 relational seed tables fully restored by `scripts/seed_loader.py --reset`:

| Table Name | Seed File Path | Initial Rows | Key Schema Attributes & Purpose |
|---|---|---|---|
| `kb.route` | `data/seed/core_to_mtech/route.csv` | 4 | Higher studies routes: `ROUTE_MTECH_INDIA`, `ROUTE_MSR_PHD_INDIA`, `ROUTE_PSU_GATE`, `ROUTE_CORE_INDUSTRY`. |
| `kb.exam` | `data/seed/core_to_mtech/exam.csv` | 1 | Master examination record for Graduate Aptitude Test in Engineering (`EXAM_GATE`). |
| `kb.exam_cycle` | `data/seed/core_to_mtech/exam_cycle.csv` | 2 | Official exam cycles (GATE 2026, GATE 2027) with registration, exam, and result date windows. |
| `kb.exam_paper` | `data/seed/core_to_mtech/exam_paper.csv` | 4 | Primary papers (EE, MT) and secondary papers (IN, XE) with allowed two-paper matrix. |
| `kb.syllabus_topic` | `data/seed/core_to_mtech/syllabus_topic.csv` | 33 | Granular topic syllabus covering EE, MT, Engineering Mathematics, and General Aptitude. |
| `kb.topic_weightage` | `data/seed/core_to_mtech/topic_weightage.csv` | 33 | Historical mark weightages (min, max, average marks) across 5 recent GATE cycles. |
| `kb.course_topic_map` | `data/seed/core_to_mtech/course_topic_map.csv` | 25 | Institute curriculum mapping (`EE2L001`, `ML2L002`, etc.) linking courses to GATE topics with coverage tags. |
| `kb.pyq_item` | `data/seed/core_to_mtech/pyq_item.csv` | 5 | Official previous-year questions with year, marks, negative marking, and verified keys. |
| — | `data/seed/core_to_mtech/practice_questions.csv` | 40 | Practice question bank for adaptive diagnostic and topic check-ins. |
| `kb.institution` | `data/seed/core_to_mtech/institution.csv` | 8 | Target institutions: IISc Bangalore, IIT Bombay, IIT Madras, IIT Kharagpur, the Institute, NITs. |
| `kb.higher_programme` | `data/seed/core_to_mtech/higher_programme.csv` | 24 | M.Tech, MS(R), and Direct PhD programmes across EE and MT with qualifying criteria and portals. |
| `kb.admission_stat` | `data/seed/core_to_mtech/admission_stat.csv` | 48 | Historical category-wise closing GATE score cut-offs (GEN, OBC, SC, ST) across 2024 and 2023. |
| `kb.psu` | `data/seed/core_to_mtech/psu.csv` | 6 | Maharatna/Navratna PSUs recruiting via GATE: IOCL, NTPC, PGCIL, BHEL, SAIL, NALCO. |
| `kb.psu_cycle` | `data/seed/core_to_mtech/psu_cycle.csv` | 6 | Annual PSU notification cycles with application deadlines, cutoff ranges, and CTC details. |
| `kb.counselling_cycle` | `data/seed/core_to_mtech/counselling_cycle.csv` | 4 | Centralized counselling schedules for COAP (IITs) and CCMT (NITs) with round dates. |
| `kb.prep_template` | `data/seed/core_to_mtech/prep_template.csv` | 4 | Preparation templates: 12-Month Comprehensive, 6-Month Accelerated, 3-Month Fast-Track, Retake Revision. |
| `kb.template_phase` | `data/seed/core_to_mtech/template_phase.csv` | 15 | Phased breakdown per template with exact week shares strictly summing to 1.0. |

Student State Tables (`docker/init.sql`):
- `student.mock_result`: Log of full and sectional mock tests with scores, AIR estimates, and percentiles.
- `student.error_log`: Diagnostic error tracking classified by mistake type (conceptual, calculation, misread, time).
- `student.application`: Student application milestones across COAP, CCMT, direct institutes, and PSUs.
- `student.interview_session`: Simulated viva records with rubric evaluations across conceptual and problem-solving metrics.
- `student.gate_result`: Official scorecard recording triggering post-result re-planning and plan diff generation.

#### D. Data Traceability & Mandatory Human Verification List
Before final submission to the Adobe evaluation panel, the team must replace sample records with verified data in compliance with §3 and §17:
1. **GATE 2027 Official Notification & Syllabus:** Verify IIT Madras organising institute URLs, application deadlines, and topic descriptions for EE and MT papers.
2. **Institute Admission Cut-Offs:** Update `kb.admission_stat` with official COAP/CCMT closing rounds from institutional websites.
3. **PSU Recruitment Rows:** Confirm upcoming notification dates and eligible paper codes for IOCL, NTPC, PGCIL, SAIL, and NALCO.
4. **Human Verifier Sign-off:** For each confirmed row, set `verified = TRUE`, record the student researcher's name in `verified_by`, and ensure `source_type = 'official'`.
5. **Data Quality Report:** Ingestion integrity and missing field audits are tracked in [docs/core_to_mtech_data_quality_report.md](docs/core_to_mtech_data_quality_report.md).

#### E. Simulation & Verification Endpoints (`/api/sim`)
Four dedicated endpoints allow instant end-to-end testing of dynamic adaptation behaviors:
- **`POST /api/sim/{student_id}/scenario/strong-vs-weak-mock`:** Evaluates score band estimation and tiering adjustments under rising vs. falling mock score trends.
- **`POST /api/sim/{student_id}/scenario/placement-clash`:** Simulates campus placement drive collision with peak mock season, surfacing options with explicit trade-offs.
- **`POST /api/sim/{student_id}/scenario/result-below-target`:** Simulates an actual GATE score below all target programmes, triggering alternative re-planning (MS(R), retake, core industry).
- **`POST /api/sim/{student_id}/scenario/route-switch-psu`:** Simulates switching target route from M.Tech to PSU recruitment, preserving 100% of technical evidence and generating a plan version diff.

---

---

---

## 11. Course recommender (`app/recommender/`, merged from `main`)

Recommends electives for the current semester. Everything that decides is rule-based: the credit limit (`academic_rule.json`), core credits and open slots, prerequisites, odd/even offering, completed courses minus active backlogs, the avoid list, and the ranking (70% skill match + 30% title/keyword match; below 0.20 a course is listed as "other eligible", not recommended). The LLM only writes the explanation from the validated shortlist; a guard checks every course code it cites and falls back to a fixed template if one is not in the shortlist. With no model configured the template is always used.

- `GET /api/v2/students/{id}/recommendations?query=...` fills the request from the selected student's profile (branch, semester, CGPA, goal, transcript, backlogs, avoided courses). This is what the **Choose electives** screen uses.
- `POST /recommend` takes the same fields directly (see `app/recommender/api.py`).
- Data notes: MME slot IDs carry no semester, so `MME_SLOT_SEMESTER_MAP` in `app/recommender/kb.py` assigns one (to verify against the MME curriculum PDF); 10 wrong course-to-skill links were corrected and 33 missing ones added (`data/seed/kb/data_issue.csv`, `docs/course_skill_corrections.md`). Status and sanity rankings: `docs/RECOMMENDER_STATUS.md`.
- The explanations were first tuned with `gemini/gemini-3.5-flash-lite`; the project default is now `openai/gpt-5.4-mini` (set through `LLM_MODEL` / `LLM_API_KEY` in `.env`). With no key the app runs offline with deterministic explanations.
- Tests: `tests/test_recommender.py` (24) and `tests/api/test_recommendations_endpoint.py`.

---

## 12. Repository layout

```
app/
  api/         FastAPI routers (buddy.py = web app API, video_tests.py, simulator.py, admin.py, student.py, ui_routes.py, mba.py)
  agents/      the four agents
  contracts/   Pydantic contracts (version 1.4.0)
  core/        Asia/Kolkata clock and current institute week
  db/          session, best-effort persistence (persistence.py, video_test_persistence.py)
  engine/      deterministic core: planner, validator, skill_state, gaps, mastery, diagnostic, grader, rules, relevance,
               key_dates, calendar_gen
  kb/          read-only repositories, including track_repo.py, video_test_repo.py, and mba_items.py (CAT items as exercises)
  llm/         LiteLLM gateway, guardrails, prompts, tasks
  personas/    nine persona packages
  recommender/ course recommender: credits, eligibility, retrieval and scoring, explanation with hallucination guard
  services/    plan, adapt, mastery, reprocess, onboarding, diagnostic, chat, orchestrator, core_progress, video_test_service
  templates/, static/   older server-rendered pages
web/           web app (vanilla JS modules, no build step): src/screens/*.js (including video_test.js), src/buddy.js (in-app eBuddy, celebrations),
               src/landing/ (3D mascot), src/design/{tokens,style,theme,landing}.css
migrations/    reversible SQL migrations (001..005: video_mcq_tests, verification_metadata, step_pool_tests, adaptive_routing, track_adaptive_routing)
report/ product/ end-term report and UX design document
demo/          demo video (not tracked)
data/raw/      source material
data/seed/     seeds loaded by scripts/seed_loader.py
sde/ da/ aiml/ career-track workbooks, pipelines and generated CSVs
docker/        Dockerfile, entrypoint.sh, wait_for_db.py, init.sql
scripts/       seed loader, generators, verifiers, ingestion, submission builders (package_submission.py, build_data_package.py)
tests/         unit, integration, conformance, API and upgrade tests
docs/          submission document, changelogs, evaluation reports, decisions
```

---

## 13. Course Recommendation Engine

The Course Recommendation Engine is an academic advisory module tailored for the Institute B.Tech students in Electrical Engineering (EE) and Metallurgical and Materials Engineering (MME).

### A. Recommendation Flow & Architectural Boundary

```mermaid
flowchart TD
    Req["Student Request<br/>(branch, semester, cgpa, query, goal, completed, backlogs, avoid)"] --> Intent["1. Intent Determination<br/>(Query topics; if none, fall back to profile goal)"]
    Intent --> Credits["2. Deterministic Credit Math<br/>(Core credits, limit from academic rules, remaining headroom)"]
    Credits --> Eligibility["3. Deterministic Eligibility Filters<br/>(Prerequisites, semester parity, completed union, avoid list, headroom check)"]
    Eligibility --> Retrieval["4. Scoring & Partitioning<br/>(70% skill + 30% title/unstemmed text overlap; score >= 0.20 -> recommendations, rest -> other_eligible)"]
    Retrieval --> Shortlist["5. Validated Shortlist Payload<br/>(recommendations, other_eligible, future_options, credit_budget)"]
    Shortlist --> LLM["6. LLM Explanation Gateway<br/>(Explains why courses fit; hallucination guard verifies cited codes)"]
    LLM --> Response["Response<br/>(answer, llm_used, llm_error, structured data)"]
```

#### Deterministic Code vs. LLM Split
- **Deterministic Python Core (100% code)**: Intent topic extraction, credit limit calculation (regular 26, overload 30, probation 18), core course deduction, slot headroom calculation, prerequisite verification DAG, semester parity offering checks, completed course inference minus backlogs, avoid filtering, relevance scoring, and partition between `recommendations` and `other_eligible`. The LLM has zero authority over course eligibility or credit limits.
- **LLM Explanation Gateway**: The LLM receives **only** the validated shortlist. It writes the natural-language explanation and explains why each recommended course fits the student's goal. It must never invent courses, credits, or prerequisites.
- **Hallucination Guard**: A regex parser verifies all course codes cited in the LLM response against the allowed identifiers (`recommendations`, `other_eligible`, `future_options`, `rejected`). If any uncited or hallucinated code appears, the system immediately discards the reply and falls back to a clean deterministic template.

### B. Module Files (`app/recommender/`)

| File | Description |
|---|---|
| `app/recommender/__init__.py` | Module package initialization for the course recommendation system. |
| `app/recommender/api.py` | FastAPI router exposing `POST /recommend` with Pydantic request/response validation. |
| `app/recommender/credits.py` | Deterministic credit limits, core course parsing, and open slot headroom budgeting. |
| `app/recommender/engine.py` | Core recommendation orchestrator for intent fallback, candidate filtering, scoring, partitioning, and future options. |
| `app/recommender/explain.py` | Explanation generation via LiteLLM with deterministic template fallback and strict hallucination guard. |
| `app/recommender/kb.py` | Cached loaders and accessors for courses, prerequisites, offerings, skills, and slot mappings. |
| `app/recommender/retrieval.py` | Rule-based tokenizer, stoplist filter, goal expansion, unstemmer, and hybrid course scoring. |

### C. API Contract: `POST /recommend`

#### Request Payload (`RecommendRequest`)
```json
{
  "branch": "EE",
  "semester": 7,
  "cgpa": 8.0,
  "goal": "Software engineering role",
  "query": "what course should I take this semester",
  "completed": ["EE1L001"],
  "avoid": [],
  "backlogs": [],
  "overload_approved": false
}
```

- `branch` *(str, required)*: Academic branch (`"EE"` or `"MME"`).
- `semester` *(int, required)*: Current semester number (`1` to `8`).
- `cgpa` *(float, required)*: Cumulative Grade Point Average (`0.0` to `10.0`).
- `goal` *(str, optional)*: Long-term career or academic goal from student profile.
- `query` *(str, optional)*: User prompt query; if omitted or generic, falls back to `goal`.
- `completed` *(list[str], optional)*: Explicit list of completed courses.
- `avoid` *(list[str], optional)*: Courses the student prefers to avoid.
- `backlogs` *(list[str], optional)*: Uncleared core courses excluded from inferred completion.
- `overload_approved` *(bool, optional)*: Whether Faculty Advisor overload approval is granted.

#### Response Payload (`RecommendResponse`)
- `answer` *(str)*: Natural language explanation formatted with course codes, titles, credits, reasons, and resources.
- `llm_used` *(bool)*: `true` if generated by an LLM; `false` if generated by the deterministic template.
- `llm_error` *(str, optional)*: Short description if template fallback was used (e.g. `"LLM_MODEL not configured"`).
- `data` *(dict)*: Full structured payload containing `intent`, `credit_budget`, `recommendations`, `other_eligible`, `future_options`, and `rejected`.

### D. Data Repositories & Locations

| Entity | File Path | Records / Notes |
|---|---|---|
| Course Catalog | `data/seed/kb/course.csv` | 136 courses across EE, MME, Basic Sciences, and HSS. |
| Course Offerings | `data/seed/kb/course_offering.csv` | Semester numbers and odd/even semester offering parity. |
| Prerequisites | `data/seed/kb/course_prerequisite.csv` | Required and prerequisite relations between courses. |
| Course-Skill Mappings | `data/seed/kb/course_skill.csv` | Course-to-skill mappings with proficiency weights. |
| Skill Taxonomy | `data/seed/kb/skill.csv` | Canonical skill definitions, domains, and descriptions. |
| Slot Options | `data/seed/kb/slot_option.csv` | Curriculum elective slot option mappings. |
| Learning Resources | `data/seed/kb/resource.csv` | Curated NPTEL and video lecture resources. |
| Course-Resource Links | `data/seed/kb/resource_course.csv` | Primary resource associations per course. |
| Academic Rules | `data/seed/kb/academic_rule.json` | Baseline credit limits, probation, overload, and minor caps. |
| Data Discrepancy Log | `data/seed/kb/data_issue.csv` | Audit tracking of verified and resolved data issues. |
| Raw EE Curriculum | `data/raw/ee/curriculum_semester_table.csv` | Official B.Tech Electrical Engineering semester table. |
| Raw MME Curriculum | `data/raw/mme/curriculum_semester_table.csv` | Official B.Tech Metallurgical & Materials Engg semester table. |

### E. Academic Rules & Baseline Status

All academic rules in `data/seed/kb/academic_rule.json` are designated with `status: "unsourced_baseline"` (`source_id: "UNSOURCED_BASELINE"`).

- **Regular Credit Cap (`RULE_SEM_CREDIT_CAP_REGULAR`)**: Standard maximum of 26.0 credits (minimum 16.0 credits). Students with CGPA >= 8.50 may register for up to 30.0 credits with Faculty Advisor approval (`overload_approved=true`).
- **Probation Credit Cap (`RULE_SEM_CREDIT_CAP_PROBATION`)**: Students on academic probation or with CGPA < 6.00 are restricted to a reduced cap of 18.0 credits.
- **Minor Eligibility (`RULE_MINOR_ELIGIBILITY`)**: CGPA >= 8.00 at end of Sem IV enables 18-credit Minor enrollment across Sem V–VIII.
- **Online Transfer Cap (`RULE_ONLINE_CREDIT_NPTEL`)**: Maximum 12.0 credits transferred from approved 8/12-week NPTEL/SWAYAM courses.

### F. Assumptions & Known Data Quirks

1. **MME Slot-to-Semester Mapping**: MME slot IDs in `slot_option.csv` (`MM_LATERAL_1`..`3`, `MM_ELECTIVE_1`..`5`) do not encode semester numbers. The engine establishes an explicit mapping in `app/recommender/kb.py` (`MME_SLOT_SEMESTER_MAP`):
   - `MM_LATERAL_1` -> Semester 4
   - `MM_LATERAL_2` -> Semester 5
   - `MM_LATERAL_3` -> Semester 6
   - `MM_ELECTIVE_1`, `MM_ELECTIVE_2` -> Semester 7
   - `MM_ELECTIVE_3`, `MM_ELECTIVE_4`, `MM_ELECTIVE_5` -> Semester 8
2. **Duplicate Course Codes in MME**: `ML4L001`, `ML4L002`, and `ML4L003` appear twice in seed data (as both core courses in Semester VII and slot options). Handled by resolving IDs with `_CORE` and `_ELEC` suffixes while presenting clean base codes to students.
3. **Skill-Mapping Coverage & Corrections**: Seed data initially omitted skill rows for 34 slot-candidate courses and contained 10 mapping anomalies (e.g. *Soft Computing* mapped to *Power Electronics*). Approved mappings were added and anomalies were corrected and logged in `data_issue.csv` (see [docs/course_skill_corrections.md](docs/course_skill_corrections.md)).
4. **Title-Based Matching (No Syllabus Text)**: In the seed dataset, `syllabus_text` and `learning_objectives` are empty for slot electives; retrieval relies on course titles, unstemmed tokens, and curated skill mappings.

### G. How We Checked Data Quality

Data quality and algorithmic correctness were verified through automated test suites and strict audit gates:
1. **45 Pytest Suites**: Full regression test suite passing 100% green (`tests/test_recommender.py`, `tests/unit/test_import_boundaries.py`, `tests/test_db_free.py`, `tests/conformance/test_persona_conformance.py`, `tests/integration/test_walking_skeleton.py`).
2. **Deterministic Verification**: Tested identical input runs producing strictly identical JSON responses and rankings.
3. **Credit Arithmetic Bounds**: Verified `core_credits + headroom == limit` across Semesters 3 through 8 for both EE and MME.
4. **Prerequisite DAG Integrity**: Tested that missing core prerequisites or active backlogs strictly reject candidate electives.
5. **Skill Mapping Consistency**: Verified that all added skill IDs strictly exist in `skill.csv`, with before/after corrections tracked in `data/seed/kb/data_issue.csv`.
6. **Air-Gap Egress Verification**: Confirmed zero outbound HTTP/network requests during test execution via `LITELLM_LOCAL_MODEL_COST_MAP=True` and test fixtures.

### H. PowerShell Setup & Execution Guide

#### 1. Setup Virtual Environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

#### 2. Configure Environment Variables (`.env`)
```ini
# LLM Model Configuration
# Default model (GPT 5.x family, as used in evaluation)
LLM_MODEL=openai/gpt-5.4-mini
LLM_API_KEY=your_api_key_here
LLM_API_BASE=
LLM_REASONING_EFFORT=none
EMBEDDING_MODEL=openai/text-embedding-3-small
EMBEDDING_DIMENSIONS=768

# Air-gap safety flags
LITELLM_LOCAL_MODEL_COST_MAP=True
LITELLM_TELEMETRY=False
```

> **Note**: These are the defaults in `.env.example`. Models are configured only through `LLM_MODEL`, `LLM_API_KEY`, `LLM_API_BASE` and `EMBEDDING_MODEL` (no hard-coded models, keys or endpoints).

#### 3. Run Test Suite
```powershell
python -m pytest tests/test_recommender.py tests/unit/test_import_boundaries.py -v
```

#### 4. Start Local Backend
```powershell
uvicorn app.main:app --reload --port 8000
```

#### 5. Sample PowerShell API Request
```powershell
$body = @{
    branch = "EE"
    semester = 7
    cgpa = 8.0
    goal = "Software engineering role"
    query = "what course should I take this semester"
    completed = @("EE1L001")
    avoid = @()
    backlogs = @()
    overload_approved = $false
} | ConvertTo-Json

$response = Invoke-RestMethod -Uri "http://127.0.0.1:8000/recommend" -Method Post -ContentType "application/json" -Body $body
$response | ConvertTo-Json -Depth 5
```

---

## 14. Video-Wise MCQ Tests (`SDE` & `Data Analyst`, roadmap-step driven)

Each step in [`data/source/SDE_Prep_Roadmap_with_Playlists.xlsx`](data/source/SDE_Prep_Roadmap_with_Playlists.xlsx) (`35` steps, `105` A/B/C playlists) and [`data/source/Data_Analyst_Roadmap_with_Playlists.xlsx`](data/source/Data_Analyst_Roadmap_with_Playlists.xlsx) (`20` steps, `60` A/B/C playlists; optional full courses listed in the workbook's `Notes` sheet are not part of the tiered A/B/C pools) maps deterministically (`Step -> Concept -> Verified Step Pool`) to one shared step checkpoint quiz (`kb.video_test`: `STEST_SDE_01`..`STEST_SDE_35` and `STEST_DA_01`..`STEST_DA_20`). Playlists `A`, `B`, and `C` of the same step share one pool (`15–20` MCQs) and attempt history, drawing a balanced `10`-question subset across all Excel sub-topics (~40% easy / ~40% medium / ~20% hard, with SDE Step 1/Step 28 language filtering) on each attempt. Submitting updates `topic_test` skill evidence and re-plans.

### Schema, Migrations & Seeding
- Reversible SQL migrations `001`–`005` in `migrations/` (also mirrored in `docker/init.sql`) define `kb.concept`, `kb.mcq_question` (with `sub_topic`, `language_tag`, `question_type`, and provenance/verification columns), `kb.mcq_option` (single-correct partial unique index `uq_mcq_one_correct_option`), `kb.mcq_question_concept`, `kb.video_concept_map`, `kb.video_test` (`step_number`, `subtopics`, `draw_count`, `test_mode`), `kb.video_test_question`, `student.video_test_attempt`, `student.video_test_attempt_answer`, and track-partitioned (`track_id IN ('sde', 'da')`) `student.student_tier`, `student.student_offer`, and `student.student_revision`.
- Apply migrations or validate seed files:

```bash
python scripts/migrate_video_tests.py --status
python scripts/migrate_video_tests.py --up
python scripts/seed_video_tests.py --validate-only
```

### Question Sourcing, DA Quiz Bank Build, Strict LLM Guard, Cache & Publish Gate
- **Sources & licences (`758` active MCQs across SDE + DA, see [`data/seed/video_tests/NOTICE.md`](data/seed/video_tests/NOTICE.md); zero `CC BY-NC` / `CC BY-SA` items):**
  - Open-repo SDE/shared items (`322` items, `MIT` / `MIT` metadata): `OpenDSA (Virginia Tech)` (`99`), `tuandunghcmut/coding-mcq-reasoning` (`218`, upstream CodeMMLU provenance noted in `NOTICE.md`), `anu1436/Python_MCQ_Quiz` (`5`).
  - Verified generated concept/sub-topic gap items (`EBuddy Concept Assessment Bank`, `408` `CC BY 4.0 (Generated)`: `195` SDE + `213` DA).
  - Imported legacy DA items (`28` `MCQ_DA_L_*` items from `da/archive/legacy_roadmap/data/Data_Analyst_Questions.xlsx`, blind-verified via `dual_llm_consensus`): stored with `source_name="legacy project data (origin not recorded)"` and `licence="origin not recorded"` because the archived workbook does not record an author or licence.
- **Verification methods recorded per question:** SQL items are verified via SQLite execution + blind consensus (`sql_sqlite_exec+dual_llm_consensus`), Python/NumPy/Pandas code-trace items via isolated Python execution + blind consensus (`python_exec+dual_llm_consensus`), and conceptual / BI-tool items (Excel, Power Query, Power BI, DAX, Tableau, statistics, storytelling, metrics, career overview) via second-pass independent blind-solver consensus (`dual_llm_consensus`).
- **Strict script LLM guard:** All uncached LLM calls made by curation scripts (`scripts/mcq_llm_pipeline.py`, `scripts/fill_step_pools.py`, `scripts/build_da_step_pools.py`, `scripts/scrape_sde_mcqs.py`) use the same `LLM_MODEL` / `LLM_API_KEY` / `LLM_API_BASE` configuration as the app and fail loudly with `RuntimeError` if `LLM_MODEL` is `fake`/empty or credentials are missing (never falling back silently to `FakeLLM`).
- **LLM cache behaviour (`.cache/mcq_llm/`):** Cache writes use model-agnostic SHA-256 keys (`namespace:payload`). Cache reads check the model-agnostic hash first and fall back read-only to legacy cache hashes so previously verified entries remain reusable without triggering mass re-verification across model changes.
- **Updating SDE or DA from the Excel workbooks:**
  - For **DA**, edit `data/source/Data_Analyst_Roadmap_with_Playlists.xlsx`, then regenerate the DA curriculum CSVs (`python da/scripts/build_da_csvs.py`; legacy pre-rebuild assets remain archived in `da/archive/legacy_roadmap/`) and rebuild the DA step pools (`python scripts/build_da_step_pools.py --target-per-step 16 --min-per-subtopic 2` — reuses verified matching SDE SQL/Python/Git items, blind-verifies legacy DA MCQs, fills remaining sub-topic gaps, syncs `da/output/quiz/01_question_bank.csv`, and regenerates reports).
  - For **SDE**, edit `data/source/SDE_Prep_Roadmap_with_Playlists.xlsx` (or `data/seed/video_tests/video_concept_overrides.json`), then run:

```bash
python scripts/curate_open_sources.py
python scripts/fill_step_pools.py --target-per-step 16 --min-per-subtopic 2
python scripts/map_videos_to_concepts.py --min-pool 12 --target-pool 20 --draw-count 10
```

- **Publish gate (`pool >= 12` and `min_per_subtopic >= 2`):** A technical step publishes (`is_published=true`) only when its verified pool has `>= 12` questions AND every sub-topic in `what_to_cover` has `>= 2` verified questions. All `34` technical SDE steps (`STEST_SDE_01`..`STEST_SDE_34`; Step `35` intentionally unpublished) and all `18` technical DA steps (`STEST_DA_01`..`STEST_DA_18`; Steps `19` Portfolio projects and `20` Interview preparation intentionally unpublished with `"No test for this step"`) are published. Reports are written to `docs/video_mcq_ingestion_report.md` and `docs/video_concept_mapping_report.md`.

### Backend API & Verification
- Endpoints under `app/api/video_tests.py` (ownership checked, no pre-submission answer/explanation leakage, seed-reproducible sub-topic balanced draws, idempotent re-submission, 30 submits/min sliding-window rate limit):
  - `GET /api/v2/students/{student_id}/videos/tests`
  - `GET /api/v2/students/{student_id}/videos/{video_id}/test`
  - `POST /api/v2/students/{student_id}/videos/{video_id}/attempts`
  - `GET /api/v2/students/{student_id}/videos/{video_id}/attempts`
  - `PUT /api/v2/students/{student_id}/video-test-attempts/{attempt_id}/answer`
  - `POST /api/v2/students/{student_id}/video-test-attempts/{attempt_id}/submit`
  - `GET /api/v2/students/{student_id}/video-test-attempts/{attempt_id}/review`
  - `GET /api/v2/students/{student_id}/adaptive-state` (accepts optional `?track_id=sde|da`)
  - `GET /api/v2/students/{student_id}/offers` (accepts optional `?track_id=sde|da`)
  - `POST /api/v2/students/{student_id}/offers/{offer_id}/accept`
  - `POST /api/v2/students/{student_id}/offers/{offer_id}/decline`
  - `POST /api/v2/students/{student_id}/revision/complete` (accepts `track_id`)

### Adaptive Routing Flow (`SDE` & `Data Analyst`, partitioned per track)
- Each MCQ in `data/seed/video_tests/questions.json` is rule-tagged via `scripts/audit_items.py` (`conceptual`, `applied`, or `unknown`), stored in `kb.mcq_question.question_type` (Migration `004`). `_draw_balanced_from_pool` draws up to `4` conceptual and `4` applied items per test alongside sub-topic and difficulty balance, falling back cleanly on pools with fewer items of a type.
- Submitted attempts store `conceptual_pct`, `applied_pct` (`NULL` when `< MIN_TYPE_QUESTIONS`), `conceptual_n`, and `applied_n`. Student tier (`A` | `B` | `C`, default `A`), pending/resolved offers (`student.student_offer`), and active step revisions (`student.student_revision`) are partitioned by `(student_id, track_id)` via Migration `005`, so SDE and DA adaptive states are completely independent for the same student.
- Post-submit offer rules (strictly excluding SDE Step `27` mixed / Step `35` no-test, and DA Steps `19` / `20` no-test) evaluate per track in priority order **`SWITCH -> RETURN -> RELEARN`** (at most one active pending offer per track, no duplicate `(student, track, kind)`, higher priority expires older lower-priority pending offers on that track; resolving any offer resets that track's streak):
  - **SWITCH:** `STREAK_LEN` (`2`) consecutive qualifying step tests below `SWITCH_BELOW` (`50%`) — weighted `conceptual_pct < SWITCH_BELOW` -> Tier `B` *Conceptual / alternative explanation* (also when both are weak, unless already on `B`), weighted `applied_pct < SWITCH_BELOW` -> Tier `C` *Practice-oriented*, or overall `< SWITCH_BELOW` fallback (Tier `B`) when type data is absent (`< MIN_TYPE_QUESTIONS`); never offers the active tier.
  - **RETURN:** On Tier `B` or `C` with `STREAK_LEN` (`2`) consecutive qualifying step tests `>= RETURN_AT_OR_ABOVE` (`60%`) since the last offer resolution -> Tier `A`.
  - **RELEARN:** Overall score strictly below `RELEARN_BELOW` (`30%`) -> marks that step for `Revision` with weak sub-topics and places later steps `On hold` until re-attempt or `Done revising, continue` / `Move ahead`.
- Central thresholds configured in `app/config.py`: `RELEARN_BELOW=30`, `SWITCH_BELOW=50`, `STREAK_LEN=2`, `RETURN_AT_OR_ABOVE=60`, `MIN_TYPE_QUESTIONS=3`.

### UPSC Track (`GOAL_UPSC_CSE`, Tier A & RELEARN-Only)
- **Source files & rebuild (A playlist only):** Built deterministically from `data/source/upsc/upsc_roadmap_playlists.xlsx` (20 steps, using only `Tier == 'A'`) and `data/source/upsc/upsc_quizzes.xlsx` (20 topic sheets × 10 MCQs = 200 `unknown`-type items, `source="user-provided"`). Rebuild with:
  - `python scripts/build_upsc_csvs.py` (writes `upsc/output/curriculum/*.csv`)
  - `python scripts/build_upsc_quizzes.py` (merges `STEST_UPSC_01..20` into `data/seed/video_tests/`)
- **RELEARN-only adaptation & config:** Per-track offer kinds live in `app/config.py` (`ENABLED_OFFER_KINDS_BY_TRACK["upsc"] = frozenset({"relearn"})`, using `RELEARN_BELOW = 30`). `SWITCH` and `RETURN` are disabled for UPSC (single standard A playlist, no tier labels or type-score KPIs shown). Migration `007` (`migrations/007_upsc_track_support_{up,down}.sql`) extends `track_id` constraints to include `'upsc'`.

### Startup Track (`GOAL_STARTUP_FOUNDER`, No Quizzes / No Adaptation)
- **Source & rebuild:** Built deterministically from `data/source/startup/startup_roadmap_playlists.xlsx` (18 steps, 1 playlist per step, `source="user-provided"`) via `python scripts/build_startup_csvs.py` (`startup/output/curriculum/*.csv`).
- **Behaviour by design:** Startup has **no** quizzes/tests, **no** tiers, and **no** adaptive offers/streaks. `"Mark as done"` (`student.student_resource_done`) and weekly pull-forward (`PULL_FORWARD_ENABLED = True` in `app/config.py`) work identically to other tracks based strictly on done marks.

### Higher Studies (EE) Track (`GOAL_EE_RES_HIGHER_STUDIES`, A/B/C Tiered & Adaptive)
- **Source files & rebuild:** Built deterministically from `data/source/higher_studies_ee/roadmap_playlists.xlsx` (14 steps × A/B/C = 42 playlists, `source="user-provided"`) and `data/source/higher_studies_ee/quizzes.xlsx` (14 topic sheets × 8 MCQs = 112 `conceptual`/`applied`-tagged items). Rebuild with `python scripts/build_hs_csvs.py --track hs_ee` and `python scripts/build_hs_quizzes.py --track hs_ee`.
- **Adaptive & pull-forward config:** Uses central thresholds in `app/config.py` (`RELEARN_BELOW=30`, `SWITCH_BELOW=50`, `STREAK_LEN=2`, `RETURN_AT_OR_ABOVE=60`, `MIN_TYPE_QUESTIONS=3`, `PULL_FORWARD_ENABLED=True`), all offer kinds (`relearn`, `switch`, `return`), and Migration `008` (`migrations/008_hs_tracks_support_{up,down}.sql`).

### Higher Studies (MME) Track (`GOAL_MM_RES_HIGHER_STUDIES`, A/B/C Tiered & Adaptive)
- **Source files & rebuild:** Built deterministically from `data/source/higher_studies_mme/roadmap_playlists.xlsx` (13 steps × A/B/C = 39 playlists, `source="user-provided"`) and `data/source/higher_studies_mme/quizzes.xlsx` (13 topic sheets × 8 MCQs = 104 `conceptual`/`applied`-tagged items). Rebuild with `python scripts/build_hs_csvs.py --track hs_mme` and `python scripts/build_hs_quizzes.py --track hs_mme`.
- **Adaptive & pull-forward config:** Shares central thresholds in `app/config.py` (`RELEARN_BELOW=30`, `SWITCH_BELOW=50`, `STREAK_LEN=2`, `RETURN_AT_OR_ABOVE=60`, `MIN_TYPE_QUESTIONS=3`, `PULL_FORWARD_ENABLED=True`), all offer kinds (`relearn`, `switch`, `return`), and Migration `008`.

- Run the feature unit & API test suite:

```bash
python -m pytest tests/unit/test_video_mcq_scraper_and_mapping.py tests/unit/test_video_test_scoring.py tests/unit/test_adaptive_routing.py tests/unit/test_da_track_and_adaptive.py tests/api/test_video_tests_api.py tests/api/test_adaptive_routing_api.py tests/api/test_da_adaptive_routing_api.py -v
```


