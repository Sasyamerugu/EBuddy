# Admin console handoff (branch `admin-page`)

**Status: all code below is UNTESTED.** Only `node --check` (JS) and `py_compile` (Python) were run. Nothing is committed.

## Built (`#admin`; footer link only, not in the sidebar)
- **Structure:** tabs load on first open, each with its own loading, empty and error state. There is an in-page token dialog, and a banner shows when no `ADMIN_TOKEN` is set.
- **Auth:** `app/api/security.py` (backend) and `web/src/api/client.js` (frontend). With `ADMIN_TOKEN` set, every `/api/admin/*` read and write needs `X-Admin-Token`, the older page's routes included. `GET /api/auth/admin-status` returns only `token_required`.
- **Overview:** system and knowledge-base numbers from `/overview` and `/stats`, plus "needs attention" and recent activity.
- **Students:** search, filter, CSV export, profile and score edits, a manual re-run, plan versions, and a quiz preview with "apply".
- **Courses:** search with paging, title and credit edits, source and verified flags, add a course with tag preview, unmapped courses, slots.
- **Rules:** typed parameter edits with a confirm, then the re-process result.
- **System:** the re-processing log (up to 60 entries) with CSV export, and a reset that lists what will be lost and needs RESET typed.

## Backend (no engine changes, no new DB columns)
- New: `GET /api/auth/admin-status`.
- Changed: `GET /api/admin/courses` (`offset`, more fields), course and rule `PATCH` input checks, `GET /api/admin/reprocess-log` (`limit`), and token-gated admin GETs.

## Not built yet
Core reviews, Faculty & papers, and Career data (MBA and M.Tech, plus `verified_at`).

## Verify
New tests: `tests/api/test_admin_auth.py`, `test_admin_courses_rules.py`, `test_admin_system.py`.

    docker compose up -d --build && docker exec ebuddy_app python -m pytest tests -q

Then open `localhost:8000/app/#admin` and the older `/admin` page, once with `ADMIN_TOKEN` empty and once with it set.
