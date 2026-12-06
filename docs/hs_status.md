# Higher Studies Tracks (EE & MME) — Status

## Phase 1–2 (EE) Completed
- **Phase 1:** Discovered EE (14 steps, 42 A/B/C playlists, 14x8=112 Qs) & MME (13 steps, 39 A/B/C playlists, 13x8=104 Qs). Track IDs: `"hs_ee"` (`GOAL_EE_RES_HIGHER_STUDIES`), `"hs_mme"` (`GOAL_MM_RES_HIGHER_STUDIES`). Next migration: `008`.
- **Phase 2 (EE):** Added `scripts/build_hs_csvs.py` (parametrised), generated `hs_ee/output/curriculum/*.csv`, archived `hs_ee/archive/legacy_persona/milestones.yaml`, registered `"hs_ee"` in `track_repo.py` (`_load_tiered_excel_track`), `source.csv`, `track_phase_skill.csv`, `buddy.py`, and `planner.py`.
- **Next:** Phase 3 (EE) — write `scripts/build_hs_quizzes.py`, build EE quiz seed, add Migration `008` (both `hs_ee` and `hs_mme`) + `docker/init.sql`, update `video_test_repo.py`, `video_test_service.py`, `adaptive_routing_service.py`, `plan_service.py`, `video_tests.py`.
