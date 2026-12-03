# Merge notes: `mix-of-features`

`mix-of-features` = **all features of `ebuddy-full-upgrade`** + **the data and quiz accuracy work of `updating-model`**.
It was built by branching from `ebuddy-full-upgrade` and merging `updating-model` into it. Where both branches
changed the same thing, the more accurate or more complete version was kept. Each choice is listed below.

## 1. Architecture: kept from `ebuddy-full-upgrade`

| Area | Kept | Why |
|---|---|---|
| Services (`app/services/*`) | full-upgrade: in-memory engine from seed files + best-effort PostgreSQL mirror | Offline mode, the admin/simulator/re-processing features, and the 75-profile verification are built on it |
| Repository layer of updating-model (`student_/plan_/evidence_/diagnostic_repository.py`, fakes, their tests) | **removed** | No service uses it in this branch; keeping it would leave dead, misleading code |
| `MbaPlanBuilder` (DB-only MBA plan) | **removed** | full-upgrade's MBA module (`mba_planner.py`) covers the MBA plan and works offline |
| `core_to_mba_repo.py` | full-upgrade (CSV-backed) | updating-model's version connected to PostgreSQL at import time, which breaks offline mode |
| Evidence table | `student.skill_evidence` (full-upgrade) | Holds the 1,081 evidence rows of the 75 profiles; `student.evidence` was only used by the removed repositories |
| Web UI | `web/` (served at `/app/`) and the older pages at `/` from full-upgrade | updating-model's edits to the old pages targeted its session API |

## 2. Accuracy: carried over from `updating-model`

**Quiz / diagnostic**
- Deterministic grader (`app/engine/grader.py`): MCQ answers are accepted only as the option key or the exact option text; numeric answers use a per-item tolerance (CAT TITA items: tolerance 0); a blank answer is a 422 `empty_answer`, not a wrong answer. The API rejects blank answers *before* the served item is consumed. Free-text answers still go to the LLM grader, which never marks an answer correct without a model.
- No serve-time option shuffling and no randomness in item selection. Answer-letter balance is fixed in the data (`scripts/rebalance_option_order.py`, `app/kb/mba_items.py`).
- Coverage-first selection: the least-asked candidate skill is chosen first, then the item closest to the target difficulty (tie-break: sha256 of the item id).
- Stop rule: an early stop needs every candidate skill that has items to have been asked at least once.
- Numeric answer keys (`{"value", "tolerance"}`) are now read correctly by the item bank (they used to load as an empty key).
- The 42 team-written CAT items are in the main item bank and in `kb.exercise` through one shared mapping (`app/kb/mba_items.py`), mapped to the `GOAL_MBA_CAT` skills.

**MBA aptitude check (`app/engine/mba_diagnostic.py`)**: the feature is kept, with these fixes:
- It serves the team-written items labelled "draft, not yet reviewed". It used to require a "reviewed" flag that carried an unconfirmed reviewer name.
- Strict grading via the shared grader (previously exact string compare, so `-4.0` was wrong for key `-4`).
- Fixed the ability update (`0.5 * (1.0 if correct else 0.0 - p)` added a flat 0.5 for every correct answer).
- No answer or explanation is shown while the check is running; only the served question can be answered.
- No percentile band from 9 to 15 unreviewed questions: the report gives an indicative 0 to 100 level and says a percentile needs at least 2 full mocks.

**Mastery**
- "Completed" means the threshold is met (score, projects, assessments), not "3 or more evidence rows".
- `topic_test`, `full_mock` and `official_gate` count as assessments; self-declarations never enter the average.
- Skill states are derived from evidence on read, with `last_updated` = newest observation (no wall-clock time). The stored `student.skill_state` table was dropped because nothing read it and it could go stale.

**Plans**
- Plan ids are deterministic: `PLAN_<student>_<sha(student:goal:vN)>`, including proposal commits. `created_at` is set when the version is committed.
- `plan.plan` / `plan.plan_diff` triggers are restricted to the vocabulary the code actually uses; at most one active plan per (student, goal).

**Data**
- MBA and core-to-MBA rows: unconfirmed reviewer attributions removed, all rows `verified/reviewed = FALSE` (`ISSUE_MBA_REVIEWER_ATTRIBUTION`). Career paths are still shown, labelled "Team-written guidance, not yet reviewed" (the screen used to fall back to "Reviewed by: Faculty Committee"). Unverified deadlines are not listed as verified deadlines.
- Academic calendar regenerated from the official 2026-27 schedule: mid-semester weeks are 9 to 10, not 8 (the simulator's midsem preset now uses week 9).
- M.Tech exam-cycle dates are stored as published text (some sources conflict).
- Research areas: one `kb/research_area.csv` with department, description, parent and provenance.
- Data issues 38 to 45, course alias canonicalisation, module/resource fixes, persona completed courses.
- Key dates (`kb.key_date`, `GET /api/key-dates`), institute calendar events, and the Asia/Kolkata clock.

**Schema / seeding / tests**
- Seeding runs in one transaction and ends with `ops.seed_state = completed`; the container treats a database as seeded only when that marker exists.
- New checks: evidence `source_type` vocabulary and score 0 to 100, one active goal per student, unique (student, course) and (student, goal), `kb.goal.track`.
- Tests run only against `ebuddy_test`, which is dropped, recreated and seeded for every run; the dev database is never touched.
- `scripts/check_fk_orphans.py` added to CI.

## 3. Kept IDs

The MBA pathway uses full-upgrade's `GOAL_MBA_CAT` with `SKILL_QUANT_APTITUDE`, `SKILL_DILR` and `SKILL_VERBAL_ABILITY`
(updating-model's parallel `GOAL_CORE_TO_MBA` / `SKILL_MBA_*` were folded in, so students don't see two MBA goals).

## 4. Not carried over (and why)

- updating-model's session-based diagnostic API (`/api/diagnostic/start|next|answer|review` with DB sessions and resume): full-upgrade's routes and anti-replay (`served_keys`) back the current UI. Resuming a diagnostic after a server restart is therefore not supported.
- `PUT /api/students/{id}/active-goal`, DB-backed `GET /api/skills`, and the `409 no_active_goal` behaviour: full-upgrade switches goals through its own endpoints, and every seeded profile has a goal.
- "Regenerate with identical inputs creates no new version" (short-circuit): not ported; full-upgrade records every re-plan with its trigger.

## 5. Verification on this branch

- `python -m pytest tests -q`: 356 passed (765 subtests), PostgreSQL tests included.
- `scripts/verify_all_75_profiles.py`: 75/75 profiles, all 16 checks pass.
- `scripts/run_conformance.py`, `scripts/check_data.py`, `scripts/check_fk_orphans.py`: pass.
  `check_data.py` lists 3 acknowledged high-severity issues (the ML4L001 to ML4L003 code clash, the EE3L002 orphan module, the removed MBA reviewer attributions).
- `scripts/ci.sh`: passes end to end (2026-12-02).
- Docker: the image builds (761 MB); on an existing pre-merge volume the app detects the missing `ops.seed_state` marker, reseeds in one transaction (8,261 rows) and becomes healthy; a restart does not reseed. The full suite passes inside the image (`docker exec ebuddy_app python -m pytest tests -q`: 356 passed), using `ebuddy_test` on the compose database.
