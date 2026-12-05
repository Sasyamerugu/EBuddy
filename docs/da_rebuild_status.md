# Data Analyst Track Rebuild — Status

- **Branch:** `feature/data-analyst-rebuild`
- **Completed:**
  - Phase 1–4: Excel-driven 20-step / 60-playlist DA curriculum, 18 published step tests (`STEST_DA_01..18`, steps 19–20 unpublished), legacy DA provenance (`legacy project data (origin not recorded)`), track-partitioned adaptive routing (Migration 005), shared `STREAK_LEN = 2`.
  - **Task A:** Fixed `STEST_DA_08` & `STEST_DA_18` `subtopics`, fixed `test_da_adaptive_routing_api.py`, added missing gate & adaptive priority/unlock assertions in `test_da_track_and_adaptive.py`, verified SDE/DA adaptive tests + `STREAK_LEN = 2`.
  - **Task B:** Fresh DB re-seed (`seed_loader.py --reset`, 14,072 rows), `check_fk_orphans.py` (0 orphans), `check_placeholders.py` (0 placeholders), full `python -m pytest tests -q` (`676 passed, 765 subtests passed in 102.10s`), `check_data.py`, and CI `git diff --exit-code -- . ':(exclude)docs/evaluation/conformance_report.md' ':(exclude)docs/data_quality_report.md'` passed cleanly. Confirmed all 28 `MCQ_DA_L_*` items carry `source_name = 'legacy project data (origin not recorded)'` and `licence = 'origin not recorded'`.
- **Remaining:**
  - **Task C:** One short browser pass + `README.md`, `NOTICE.md`, and ingestion/mapping reports update.
- **Exact Next Command:**
  Start server & run one short browser pass (DA 20 steps, SQL basics step 4 test/review, relearn < 30% -> Revision/On hold -> Done revising, 2 low tests -> switch offer, SDE student unchanged), then update `README.md`, `NOTICE.md`, and ingestion/mapping reports.
