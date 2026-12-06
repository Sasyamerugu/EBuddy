# Startup Track Build — Status

## Phase 1–2 Completed
- **Phase 1:** Verified `startup_roadmap_playlists.xlsx` (18 steps, 18 single playlists, no A/B/C tiers) and `student_resource_done` (no `track_id` CHECK/whitelist — no migration needed).
- **Phase 2:** Archived `student_startup/milestones.yaml` to `startup/archive/legacy_persona/`; created `scripts/build_startup_csvs.py` generating `startup/output/curriculum/*.csv` (18 steps across 5 phases, `tier="A"`, `source="user-provided"`); added `TRACK_STARTUP_KB` to `data/seed/kb/source.csv` & `data/sources.csv`, and `startup` rows to `track_phase_skill.csv`; registered `"startup"` (`GOAL_STARTUP_FOUNDER`) in `app/kb/track_repo.py` and `app/api/buddy.py`.
- **Next:** Phase 3 — ensure no-quiz / no-adaptation behavior in `plan_service.py` and `video_tests.py` (skip `adaptive_routing_service` for `"startup"`), and verify `PULL_FORWARD` covers `"startup"`.
