# UPSC Track Build — Status

## Phase 1–2 Completed
- **Phase 1:** Verified `upsc_roadmap_playlists.xlsx` (20 steps, 20 Tier A playlists) and `upsc_quizzes.xlsx` (20 topic sheets × 10 MCQs = 200 valid MCQs, 1-to-1 match with Steps 1–20).
- **Phase 2:** Archived `btech_upsc/milestones.yaml` to `upsc/archive/legacy_persona/`; created `scripts/build_upsc_csvs.py` generating `upsc/output/curriculum/*.csv` (Tier A only, `source="user-provided"`, 20 steps across 5 phases); added `TRACK_UPSC_KB` to `data/seed/kb/source.csv` and `upsc` rows to `track_phase_skill.csv`; registered `"upsc"` (`GOAL_UPSC_CSE`) in `app/kb/track_repo.py`, `app/engine/planner.py`, and `app/api/buddy.py`.
- **Next:** Phase 3 — build UPSC quiz seed data (`scripts/build_upsc_quizzes.py`), Migration `007`, `docker/init.sql`, `_norm_track` fail-loudly, and track-aware `video_test_repo` / `video_test_service` / `video_tests.py` / `plan_service.py`.
