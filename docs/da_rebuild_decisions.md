# Data Analyst Track Rebuild — Discovery & Decisions

## Phase 1 Discovery Summary

### 1. Old DA Roadmap vs SDE Equivalent Structure
- **Old DA roadmap location:**
  - Raw Excel inputs: `da/data/Data_Analyst_Roadmap.xlsx`, `da/data/Data_Analyst_Questions.xlsx`, `da/data/Data_Analytics_Hackathons.xlsx`.
  - Pipeline script: `da/scripts/build_da_csvs.py` (+ `build_da_events_csvs.py`, `build_da_quiz_csvs.py`).
  - Output CSVs (`18` files): `da/output/curriculum/` (`01_da_roadmap_overview.csv` .. `09_learning_methods.csv` — `5` phases `DA-PH1..DA-PH5`, `44` modules `DA-M01..DA-M44`, `20` skills `DA-S01..DA-S20`, `3` projects `DA-P01..DA-P03`), `da/output/events/` (`35` events), `da/output/quiz/` (`47` questions).
  - Runtime/DB wiring: `app/kb/track_repo.py::_load_da()` reads `da/output/`; `scripts/seed_loader.py::load_career_tracks()` seeds `kb.track`, `kb.track_phase`, `kb.track_resource`, `kb.track_event`, `kb.track_question`; `data/seed/kb/track_phase_skill.csv` maps `da` phases `DA-PH1..DA-PH5` to KB skills (`SKILL_DATA_ANALYTICS`, `SKILL_DATABASES_SQL`, `SKILL_PROBABILITY_STATS`, `SKILL_PROGRAMMING_DS`).
- **SDE equivalent structure:**
  - Source Excel: `data/source/SDE_Prep_Roadmap_with_Playlists.xlsx` (`35` steps × `3` tiers `A`/`B`/`C` = `105` playlist rows), processed by `sde/scripts/build_sde_csvs.py` into `sde/output/curriculum/` (`01_sde_roadmap_overview.csv`, `02_phase_learning_content.csv`, `03_topic_checkpoints.csv`, `04_project_repos.csv`, `05_portfolio_projects.csv`), loaded by `TrackRepo._load_sde()`.
  - Step MCQ pools: `data/seed/video_tests/{concepts,questions,video_concept_map,video_tests}.json` (`CONCEPT_SDE_*`, `STEST_SDE_01..35`, playlist IDs `SDE-R01A..SDE-R35C`), scripts `scripts/sde_concepts.py`, `scripts/map_videos_to_concepts.py`, `scripts/seed_video_tests.py`.

### 2. Places Where SDE Was Hardcoded & Needs Track Parameterization
- Branch baseline: `feature/data-analyst-rebuild` includes `f3705cd` (PR #14 `feature/SDE-adaptive-routing` + `fix/video-test-ux`), so shared UX, `STREAK_LEN=2`, Migration 004, `audit_items.py`, and `AdaptiveRoutingService` are already present.
- Track-specific assumptions to generalize (`track_id` / `domain` supporting `"sde"` and `"da"`):
  - `app/kb/video_test_repo.py`: load both `sde/output/curriculum/02_phase_learning_content.csv` (`SDE-RXXT`) and `da/output/curriculum/02_phase_learning_content.csv` (`DA-RXXT`), key step lookup by `(domain, step_number)` as well as `tests_by_step` for backward compatibility.
  - `app/services/video_test_service.py`: scope `_allowed_languages_for_video` strictly to `SDE-R01*`/Step 28 (`domain == "sde"`), generalize `effective_video_id` step prefix (`f"{domain.upper()}-R{step:02d}{tier}"`), and pass `domain`/`track_id` into `adaptive_routing_service`.
  - `app/services/adaptive_routing_service.py` & `app/db/video_test_persistence.py` & Migration 005 (`005_track_adaptive_routing_{up,down}.sql`): add `track_id` column and partition `student_tier`, `student_offer`, and `student_revision` state by `(student_id, track_id)` with `EXCLUDED_STEPS_BY_TRACK = {"sde": {27, 35}, "da": {19, 20}}`.
  - `app/api/buddy.py`, `app/api/video_tests.py`, `app/engine/planner.py`, `app/services/plan_service.py`: support `"da"` alongside `"sde"` in `_sde_adaptive_context` -> `_track_adaptive_context`, `_select_phase_resources_per_step` regex `((?:SDE|DA)-R(\d+))[A-Z]`, and `_plan_track`.
  - `web/src/screens/learn.js`, `web/src/screens/video_test.js`, `web/src/api/client.js`: pass active student track (`sde` or `da`) instead of hardcoding `'sde'`.

### 3. Existing Interface & Student Seed Data Audit
- UI screens reading DA roadmap: `#onboard`/`#start` (`GOAL_TRACK_DA`), `#plan` (`horizon.track` from `Planner._plan_track`), `#learn` (`buddy.py::learn` + `listVideoTests`), `#progress` (`buddy.py::progress` + `adaptive_state`), `#diagnostic` (`app/personas/da_career/diagnostic.yaml` + `app/engine/diagnostic.py`), `#chat` (`conversation.py`, `agent_4_query.py`).
- Live PostgreSQL + `data/seed/student/` audit:
  - `student.video_test_attempt` has **0** `DA-%` rows.
  - `data/seed/student/student_goal.csv` has **8** synthetic students assigned `GOAL_TRACK_DA` (`SYN_EE_S2_022`, etc.).
  - `data/seed/student/skill_evidence.csv` references only canonical KB skills (`SKILL_DATA_ANALYTICS`, `SKILL_DATABASES_SQL`, `SKILL_PROBABILITY_STATS`, `SKILL_PROGRAMMING_DS`) and institute course grades — **0** references to old `DA-PH*`, `DA-S*`, `DA-M*`, `DA-R*`, or `DA-Q*` IDs.

---

## Decisions Log
- **Baseline branch:** Built directly on `f3705cd` (`feature/data-analyst-rebuild` updated with `upstream/main`), reusing `AdaptiveRoutingService`, `audit_items.py`, `STREAK_LEN=2`, and Migration `004` without code duplication.
- **Excel location & handling:** Copied uploaded workbook to `data/source/Data_Analyst_Roadmap_with_Playlists.xlsx` and extracted link cells cleanly via `openpyxl` (`hyperlink.target` or cell value).
- **Phase structure & archiving:** Preserved the 5 existing `DA-PH1..DA-PH5` phase IDs so existing DA events (`min_phase_required`), projects (`DA-P01..DA-P03`), milestones, and `da_career` persona links remain valid, mapping the 20 new Excel steps strictly in order: `DA-PH1` (Steps 1–4), `DA-PH2` (Steps 5–7), `DA-PH3` (Steps 8–12), `DA-PH4` (Steps 13–17), `DA-PH5` (Steps 18–20).
- **Archive old DA assets (no deletion):** Archived legacy pre-playlist DA spreadsheet/CSV snapshots to `da/archive/legacy_roadmap/` rather than deleting them, keeping live `da/output/` powered by the new 20-step / 60-playlist Excel pipeline.
- **Playlist IDs & test IDs:** Followed SDE conventions: `DA-R01A`..`DA-R20C`, `CONCEPT_DA_*`, `STEST_DA_01`..`STEST_DA_20` (with Steps 19 and 20 unpublished by design: `is_published=false`, `"No test for this step"`).
- **Optional full courses in Excel Sheet "Notes":** Ignored for tiered A/B/C step pools as instructed; documented in `README.md`.
- **Tests asserting legacy DA CSV shape:** `tests/test_inter_iit_upgrade.py` asserted legacy `stats["da"]["phases"] == 5 and stats["da"]["questions"] == 47` and `18` CSVs in `da/output/`; keep `18` cleanly populated/aligned CSVs (or update test expectations cleanly to match the new 20-step Excel counts) so CI passes without weakening assertions.
- **Migration numbering:** Add reversible Migration `005` (`migrations/005_track_adaptive_routing_{up,down}.sql`) to add `track_id` scoping to `student_tier`, `student_offer`, and `student_revision`.

## Step 0 Verification Summary (Resume Session)
- **Git & Phases 1–3:** Confirmed branch `feature/data-analyst-rebuild` with `789035f` (Phase 1), `56649d5` (Phase 2), and `db0af2b` (Phase 3) committed, plus uncommitted Phase 4 edits + Migration `005` in the working tree.
- **Seeds & Integrity:** `check_fk_orphans.py` (`0` orphans), `check_placeholders.py` (`0` placeholders), and targeted Phase 2–4 tests (`56 passed` against `ebuddy_test`) all passed; `55` concepts, `758` MCQs (`517` SDE, `241` DA), `156` playlist mappings, and `55` tests (`18` published DA tests `STEST_DA_01..18`, `2` unpublished `19..20`).
- **Legacy DA Provenance Finding:** The `47` legacy DA items in `Data_Analyst_Questions.xlsx` / `da/archive/legacy_roadmap/output/quiz/01_question_bank.csv` (of which `28` MCQ items were blind-verified and imported as `MCQ_DA_L_*`) have no recorded origin or licence in `Data_Analyst_Questions.xlsx`, `da/README.md`, or `data/sources.csv`; relabelling them `CC BY 4.0` is unsupported and must be updated to `legacy project data (origin not recorded)` / `origin not recorded`.
- **Phase 4 Gaps Found:** Uncommitted Phase 4 backend/frontend wiring is mostly complete, but `web/src/ui.js` (`|| 2`), `web/src/screens/video_test.js` (`Fewer than 3 Qs`), and `learn.js`/`plan.js`/`progress.js` (`60%+`) still hardcode threshold numerals instead of reading `thresholds`, `test_migration_004_down_and_up_idempotent` leaves `005` unapplied after `004_up`, and DA-specific quiz/adaptive/Migration-005 tests are still needed.
- **Next Actions:** Fix legacy DA provenance & Phase 3 reports (commit), finish & commit Phase 4 UI/migration fixes, add DA & Migration 005 tests, re-seed & run full `pytest` + CI report diff check, run browser verification pass, and update `README.md` / `NOTICE.md`.

## Resume State Summary (Current Session)
- **Git & Commits:** On `feature/data-analyst-rebuild` at `e6dfbc0` (clean working tree); `56649d5` (Phase 2), `db0af2b` (Phase 3), `074e06c` (legacy provenance), `3733e01` (Migration 005), and `e6dfbc0` (DA unit/API tests + README WIP) are committed.
- **Postgres & Targeted Tests:** Postgres is reachable; running `test_da_track_and_adaptive.py` + `test_da_adaptive_routing_api.py` yielded **6 passed, 1 failed**.
- **Failure Identified:** `test_da_api_switch_return_relearn_and_cross_track_independence` failed with `KeyError: 5` on `res_rev[rev_step]["revision_active"]` after accepting RELEARN on step 5.
- **Immediate Focus:** Fix the `KeyError: 5` in `learn`/adaptive routing, complete any missing Task A tests (SDE `STREAK_LEN` check, migration, etc.), then run Task B (fresh re-seed, integrity checks, full pytest, CI report check) and Task C (browser pass + docs).
