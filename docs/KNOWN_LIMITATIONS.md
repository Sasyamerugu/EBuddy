# Known Limitations

## In-memory MBA state
The MBA knowledge base is loaded from the seed CSVs (`app/kb/core_to_mba_repo.py`), and student evidence and plan versions are
mirrored to PostgreSQL on a best-effort basis (`app/db/persistence.py`). The following MBA engines keep per-student session
state in process memory only, so it resets when the server restarts:

1. **`app/engine/mba_diagnostic.py` (`MBADiagnosticEngine.sessions`):** an MBA aptitude check in progress.
2. **`app/engine/mba_mocks_shortlist.py` (`MBAMocksShortlistEngine.mock_store`):** recorded mock test scores.
3. **`app/engine/mba_interview.py` (`MBAInterviewEngine.sessions`):** mock Personal Interview (PI) sessions.
4. **`app/engine/mba_conflict_tracker.py` (`MBAConflictTrackerEngine.student_checklist_state`):** application checklist toggles.
5. **`app/services/mtech_progress_service.py`:** logged GATE mocks (Core to M.Tech).
6. **`app/services/core_progress_service.py`:** Core-to-Core submissions and mentor reviews.

## Diagnostic sessions
An adaptive diagnostic in progress (`app/services/diagnostic_service.py`) is held in memory and cannot be resumed after a
restart; answered items are already stored as evidence. See `docs/MERGE_NOTES.md`, section 4.

## MBA data
All MBA practice items, programmes, cut-offs and career paths are team-written or aggregated and **unverified**: no reviewer
could be confirmed (`ISSUE_MBA_REVIEWER_ATTRIBUTION`). The screens label them as such.
