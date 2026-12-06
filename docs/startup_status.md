# Startup Track Build — Status

## Phases 1–3 Completed
- **Phase 1–2 (`9ef4eb8`):** 18-step Startup roadmap CSVs (`scripts/build_startup_csvs.py`), archived legacy milestones (`startup/archive/legacy_persona/`), registered `"startup"` (`GOAL_STARTUP_FOUNDER`) in `TrackRepo` and `buddy.py` (no migration needed).
- **Phase 3:** Updated `app/api/video_tests.py` (`_resolve_track_domain`, `adaptive-state`, `offers`) and `app/services/plan_service.py` so Startup skips `adaptive_routing_service` cleanly and returns empty/no-test without hitting `_norm_track` or reading SDE state. `PULL_FORWARD_ENABLED = True` covers `"startup"` with no relearn-revision block.
- **Next:** Phase 4 — parametrise `tests/api/test_plan_pull_forward.py` with `"startup"`, add Startup no-quiz/no-offer/no-tier/no-streak test, update `test_inter_iit_upgrade.py` (where `CONF_STU_STARTUP_01` now uses `track`), run affected tests + full `pytest tests -q` + CI report diff check, and add short README section.
