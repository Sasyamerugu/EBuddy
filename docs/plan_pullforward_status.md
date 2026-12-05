# Plan Pull-Forward — Status

## Phase 1–4 Completed
- Phase 1 discovery completed (`sde`, `da`, `aiml` tracks have weekly caps and resource cards; other goals unchanged).
- Phase 2 committed (`150b540`): Migration `006`, `docker/init.sql`, `resource_done_service`, `/resources/done` API, and `learn.js` toggle.
- Phase 3 committed (`fd70f18`): Central config in `app/config.py`, weekly schedule & pull-forward in `Planner._plan_track` / `PlanService._build_candidate`, `weekly_plan` in `plan` & `/learn`.
- Phase 4: Added early-finish summary banner and `"moved up"` badge on pulled-forward items in `web/src/screens/plan.js`, plus `"moved up"` badge and pulled-forward current-week group in `web/src/screens/learn.js`.
- **Next:** Phase 5 — write parametrised tests across all enabled tracks (`sde`, `da`, `aiml`) + non-track goal (`mba`), test Migration 006 up/down, run affected tests, full `pytest` suite, and CI generated-reports check.
