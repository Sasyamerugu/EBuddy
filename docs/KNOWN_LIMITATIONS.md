# Known Limitations

## Remaining In-Memory MBA Engines
While MBA knowledge-base lookups (`app/kb/core_to_mba_repo.py`), MBA skill mastery (`student.evidence` via `MasteryService`), MBA adaptive diagnostics (`student.diagnostic_session` via `DiagnosticService`), and MBA study plans (`plan.plan` via `MbaPlanBuilder` with `engine='mba_planner'`) are persisted in PostgreSQL, the following auxiliary MBA engines still hold per-student session/state in process memory and reset on server restart:

1. **`app/engine/mba_mocks_shortlist.py` (`MBAMocksShortlistEngine.mock_store`):**
   - Stores recorded mock test scores per `student_id` in an in-memory dictionary rather than `student.mba_mock_result`.
2. **`app/engine/mba_interview.py` (`MBAInterviewEngine.sessions`):**
   - Stores mock Personal Interview (PI) session state in memory rather than `student.mba_interview_session`.
3. **`app/engine/mba_conflict_tracker.py` (`MBAConflictTrackerEngine.student_checklist_state`):**
   - Stores application document checklist toggles in memory rather than PostgreSQL.
