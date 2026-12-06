# UPSC Track Build — Status

## Phase 1–3 Completed
- **Phase 1–2 (`69195fa`):** 20-step Tier-A UPSC roadmap CSVs + `TrackRepo` / `Planner` / `buddy.py` registration.
- **Phase 3:** Created `scripts/build_upsc_quizzes.py` (`20` concepts, `200` `unknown`-type MCQs, `20` published tests `STEST_UPSC_01..20`, 0 pools below 10); added `migrations/007_upsc_track_support_{up,down}.sql` and updated `docker/init.sql`; made `_norm_track` fail loudly on unknown tracks; wired `"upsc"` into `video_test_repo.py`, `adaptive_routing_service.py`, `video_test_service.py`, `video_tests.py`, and `plan_service.py`.
- **Next:** Phase 4 — RELEARN-only adaptation config (`ENABLED_OFFER_KINDS_BY_TRACK`) and UI screens (no tier labels or type scores on UPSC).
