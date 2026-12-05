# Plan Pull-Forward — Status

## Phase 1–2 Completed
- Phase 1 discovery completed (`sde`, `da`, `aiml` tracks have weekly caps and resource cards; other goals unchanged).
- Phase 2 committed (`150b540`): Migration `006`, `docker/init.sql`, `resource_done_service`, `/resources/done` API, and `learn.js` toggle.

## Phase 3 Completed
- Added central config in `app/config.py`: `PULL_FORWARD_ENABLED = True`, `PULL_FORWARD_TRACK_OVERRIDES = {}`, `PULL_FORWARD_DEFAULT_ITEM_HOURS = 2.0`, `is_pull_forward_enabled(track_id)`.
- Implemented deterministic weekly schedule & early-finish pull-forward in `Planner._plan_track` (`app/engine/planner.py`) and `PlanService._build_candidate` (`app/services/plan_service.py`), exposed `weekly_plan` in `plan.horizon["track"]` and `/learn`, and recorded pull-forward reasons in `PlanVersion.reasons`.
- **Next:** Phase 4 — minimal UI updates in `web/src/screens/plan.js` and `web/src/screens/learn.js`.
