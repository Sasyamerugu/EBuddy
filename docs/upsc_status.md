# UPSC Track Build — Status

## All Phases Completed
- **Phase 1–2 (`69195fa`):** 20-step Tier-A UPSC roadmap CSVs (`scripts/build_upsc_csvs.py`), archived legacy persona (`upsc/archive/legacy_persona/`), registered `"upsc"` (`GOAL_UPSC_CSE`) in `TrackRepo`, `Planner`, and `buddy.py`.
- **Phase 3 (`f4e2342`, `aca9ead`):** Built 200-question `unknown`-type quiz seed (`scripts/build_upsc_quizzes.py`, `STEST_UPSC_01..20`, 0 pools below 10), Migration `007` (`migrations/007_upsc_track_support_{up,down}.sql`), fail-loudly `_norm_track`, and track-aware video-test services.
- **Phase 4 (`0af007b`):** `ENABLED_OFFER_KINDS_BY_TRACK` in `app/config.py` (`upsc: {"relearn"}`), RELEARN-only evaluation in `adaptive_routing_service.py`, and tier-free / overall-score-only UI in `web/src/ui.js`, `learn.js`, `video_test.js`.
- **Phase 5:** Parametrised `tests/api/test_plan_pull_forward.py` with `"upsc"`, added `tests/api/test_upsc_track_api.py`, updated `README.md`, `data/sources.csv`, and affected test expectations; ran full `python -m pytest tests -q` (**711 passed, 765 subtests passed in 146.02s**) and CI `git diff --exit-code` check.
