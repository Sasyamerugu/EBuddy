# Higher Studies Tracks (EE & MME) — Status

## EE Completed (Phases 1–4)
- **Phase 1:** Discovered EE & MME Excels; track IDs `"hs_ee"` & `"hs_mme"`.
- **Phase 2 (EE) (`cfa4076`):** `scripts/build_hs_csvs.py`, `hs_ee/output/curriculum/*.csv`, `hs_ee/archive/legacy_persona/milestones.yaml`, registered `"hs_ee"`.
- **Phase 3 (EE) (`18dfdb1`):** `scripts/build_hs_quizzes.py`, `hs_ee` quiz seed (14 concepts, 112 Qs, 14 tests), Migration `008` + `docker/init.sql`, track-aware config/services.
- **Phase 4 (EE):** Updated `web/src/screens/video_test.js`, parametrised `test_plan_pull_forward.py` + `test_hs_tracks_api.py` (all pass).
- **Next:** Phase 5 (MME) — run `build_hs_csvs.py --track hs_mme`, archive legacy milestones, register `"hs_mme"`, then build MME quizzes, then parametrise MME tests + README + full pytest/CI verify.
