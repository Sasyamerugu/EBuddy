# UPSC Track Build — Status

## Phases 1–4 Completed
- **Phases 1–3 (`69195fa`, `f4e2342`, `aca9ead`):** 20-step Tier-A UPSC roadmap CSVs, `TrackRepo` / `Planner` / `buddy.py` registration, 200-question `unknown`-type quiz seed (`STEST_UPSC_01..20` with `content_hash`), Migration `007`, and fail-loudly `_norm_track`.
- **Phase 4:** Added `ENABLED_OFFER_KINDS_BY_TRACK` in `app/config.py` (`upsc: {"relearn"}`, `sde`/`da`: all); gated `SWITCH`/`RETURN`/`RELEARN` in `adaptive_routing_service.py` and exposed `is_tiered` / `enabled_offer_kinds`; hid tier badges when `is_tiered === false` (`web/src/ui.js`, `learn.js`) and hid `Conceptual`/`Applied` KPIs on UPSC results (`video_test.js`).
- **Next:** Phase 5 — parametrise existing adaptive/pull-forward tests with `"upsc"`, add Migration 007 up/down + small-pool/untested-step/ownership tests, run affected tests then full `pytest tests -q` + CI report diff check, and add short UPSC README section.
