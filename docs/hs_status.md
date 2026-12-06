# Higher Studies Tracks (EE & MME) — Status

## Phases 1–3 (EE) Completed
- **Phase 1:** Discovered EE (14 steps, 42 A/B/C playlists, 14x8=112 Qs) & MME (13 steps, 39 A/B/C playlists, 13x8=104 Qs). Track IDs: `"hs_ee"` (`GOAL_EE_RES_HIGHER_STUDIES`), `"hs_mme"` (`GOAL_MM_RES_HIGHER_STUDIES`).
- **Phase 2 (EE) (`cfa4076`):** `scripts/build_hs_csvs.py`, `hs_ee/output/curriculum/*.csv`, `hs_ee/archive/legacy_persona/milestones.yaml`, registered `"hs_ee"` in `track_repo.py`, `source.csv`, `track_phase_skill.csv`, `buddy.py`, `planner.py`.
- **Phase 3 (EE):** Added `scripts/build_hs_quizzes.py`, generated `hs_ee` quiz seed (14 concepts, 112 Qs with Conceptual/Applied tags, 14 tests), Migration `008` (`migrations/008_hs_tracks_support_{up,down}.sql`) + `docker/init.sql` (allows both `'hs_ee'` and `'hs_mme'`), and track-aware config/services (`video_test_repo.py`, `adaptive_routing_service.py`, `config.py`, `video_test_service.py`, `plan_service.py`, `video_tests.py`).
- **Next:** Phase 4 (EE) — update `web/src/screens/video_test.js` title/subtitle for `hs_ee`, parametrise existing adaptive/pull-forward/migration/API tests with `"hs_ee"`, run affected tests, and commit.
