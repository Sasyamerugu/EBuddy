# Plan Pull-Forward — Status

## All Phases Completed
- **Phase 1:** Discovery completed (`sde`, `da`, `aiml` tracks have weekly caps and resource cards; other goals unchanged).
- **Phase 2 (`150b540`):** Migration `006`, `docker/init.sql`, `resource_done_service`, `/resources/done` API, and `learn.js` toggle.
- **Phase 3 (`fd70f18`):** Central config (`app/config.py`), deterministic weekly schedule & pull-forward in `Planner._plan_track` / `PlanService._build_candidate`, `weekly_plan` in `plan` & `/learn`.
- **Phase 4 (`949ea8c`):** `"moved up"` badges and early-finish note on `web/src/screens/plan.js` and `web/src/screens/learn.js`.
- **Phase 5:** Added `tests/api/test_plan_pull_forward.py` (parametrised across `sde`, `da`, `aiml`, non-track `GOAL_MBA_CAT`, and Migration `006` up/down), fixed `track_repo.resource(...)` in `app/api/buddy.py`, and ran full `python -m pytest tests -q` (**705 passed, 765 subtests passed in 133.45s**) + `scripts/check_data.py` + CI `git diff --exit-code` check.
