# Admin console handoff (branch `admin-page`)

**Status: all code below is UNTESTED.** Only `node --check` (JS) and `py_compile` (Python) were run. Nothing is committed.

## Built (`#admin`; footer link only, not in the sidebar)
- **Structure and auth:** tabs load on first open, each with its own states. There is a token dialog and a no-token banner. Auth lives only in `app/api/security.py` and `web/src/api/client.js`; with `ADMIN_TOKEN` set, every `/api/admin/*` read and write needs it. `GET /api/auth/admin-status`.
- **Overview:** status numbers, "needs attention" and recent activity.
- **Students:** search, CSV export, edits, a re-run, plan versions, and a quiz preview with "apply".
- **Courses:** paging, edits, source and verified flags, add a course with tag preview, unmapped courses, slots.
- **Core reviews:** a queue of taster tasks and paper summaries across students. A named mentor (2 to 120 characters after trimming) scores each 0 to 100, with an optional note.
- **Rules:** typed parameter edits with a confirm.
- **Faculty & papers:** faculty edits (lab, profile link, takes UG), papers with search and paging (view only).
- **Career data:** MBA programmes, cut-offs and practice items (view only), M.Tech programmes and exam cycles. Marking verified asks for a reviewer name (2 to 120 characters), and the server sets `verified_at`.
- **System:** log with CSV export, and a reset that lists what will be lost and needs RESET typed. Reset also reloads faculty, MBA and M.Tech data from the seed.

## Backend (no engine changes, no new DB columns)
- New: `GET /api/auth/admin-status` and `GET /api/admin/core-submissions` (read-only; `status`, `student_id`).
- Changed: paging and limits on courses, papers and the log; input checks on course, rule, faculty, MBA and M.Tech `PATCH`; token-gated admin GETs; `verified_at` (ISO UTC, server-set, cleared on un-verify) on 4 in-memory models, not DB columns.

**Open point:** MBA practice items stay view only (a review endpoint was skipped by decision).

## Verify
New tests: `tests/api/test_admin_{auth,courses_rules,system,faculty_career,verified_at_and_reset,core_reviews}.py`.

    docker compose up -d --build && docker exec ebuddy_app python -m pytest tests -q
