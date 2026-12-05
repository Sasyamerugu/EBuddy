# Plan Pull-Forward — Status

## Phase 1 Discovery Findings
- **Plan storage & scheduling:** `Planner._plan_track` (`app/engine/planner.py`) via `PlanService.create_or_update_plan` stores `plan.horizon["track"]` and emits current-semester `PlanItem`s; `Planner._fit_weekly_budget` scales `prep_hours_weekly` to `weekly_cap` (`DEFAULT_WEEKLY_HOURS = 20.0`), checked by `Validator.validate_plan` (`student_weekly_hours`, `resource_existence`, etc.).
- **Tracks on branch:** `TrackRepo` has 3 career tracks — `sde` (8 phases, 105 resources, tiered A/B/C), `da` (5 phases, 60 resources, tiered A/B/C), and `aiml` (6 phases, 55 resources, non-tiered). All 3 have `weekly_goal_hours_by_semester` / `weekly_cap`, phase `est_hours`, and resource cards in `learn.js`. Other goals (core, MBA, M.Tech, UPSC, startup) have no `TrackRepo` weekly schedule and are left unchanged.
- **Mark-done mechanism:** `doneBtn`/`doneScope` in `web/src/ui.js` was client-side `localStorage` only; no backend per-student, per-resource `done` table or API existed.

## Phase 2 Completed
- Added `migrations/006_student_resource_done_{up,down}.sql` and mirrored `student.student_resource_done` in `docker/init.sql`.
- Added `app/db/persistence.py` helpers (`list_resource_done_rows`, `mark_resource_done`, `unmark_resource_done`) and `app/services/resource_done_service.py` (strictly isolated from `skill_evidence` and `adaptive_routing_service`).
- Added `GET /api/v2/students/{student_id}/resources/done`, `POST /api/v2/students/{student_id}/resources/{resource_id}/done`, `done_resource_ids` in `/learn`, and the `"Mark as done"` / `"Done ✓"` toggle on track resource cards in `web/src/screens/learn.js`.
- **Next:** Phase 3 — implement the weekly schedule + early-finish pull-forward rule in `app/config.py`, `app/engine/planner.py`, and `app/services/plan_service.py`.
