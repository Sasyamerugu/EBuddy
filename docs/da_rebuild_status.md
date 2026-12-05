# Data Analyst Track Rebuild — Status

- **Branch:** `feature/data-analyst-rebuild`
- **Completed:**
  - Phase 1–4: Excel-driven 20-step / 60-playlist DA curriculum, 18 published step tests (`STEST_DA_01..18`, steps 19–20 unpublished), legacy DA provenance (`legacy project data (origin not recorded)`), track-partitioned adaptive routing (Migration 005), shared `STREAK_LEN = 2`.
  - **Task A:** Fixed `STEST_DA_08` & `STEST_DA_18` `subtopics` in `data/seed/video_tests/video_tests.json` to match their actual pool subtopics (>= 2 questions per subtopic), fixed `test_da_adaptive_routing_api.py`, added missing gate & adaptive priority/unlock assertions in `test_da_track_and_adaptive.py`, and verified SDE/DA adaptive tests + `STREAK_LEN = 2` across UI/README/tests (`5 passed` in `test_da_track_and_adaptive.py`; `14 passed` across `test_da_adaptive_routing_api.py`, `test_adaptive_routing.py`, `test_adaptive_routing_api.py` before the 1-line unit test fix).
- **Remaining:**
  - **Task B:** Fresh DB re-seed, `scripts/check_fk_orphans.py`, `scripts/check_placeholders.py`, full `python -m pytest tests -q` (10-min timeout), CI generated-reports check (`git diff --exit-code`), and legacy-items provenance verification.
  - **Task C:** One short browser pass + `README.md`, `NOTICE.md`, and ingestion/mapping reports update.
- **Exact Next Command:**
  `python scripts/seed_loader.py --reset` (or check `.github/workflows/ci.yml` / `scripts/ci.sh` for the exact re-seed + CI report commands)
