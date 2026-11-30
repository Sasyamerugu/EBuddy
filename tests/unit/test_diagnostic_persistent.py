"""
Unit Tests for Persistent Diagnostic Service (Item 1).

Tests the DiagnosticService against the persistent DiagnosticRepository contract
using an in-memory test repository.
All new tests are marked with @pytest.mark.xfail(strict=True, reason="item1 pending")
until implemented.
"""

import pytest
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone


# --- Test Stubs / Pending Imports ---
# When implemented in 1a-3 / Piece 1b, these will import from app.services.diagnostic_service
# and tests.fake_diagnostic_repo.

def test_answer_advances_to_new_question():
    """Submitting an answer to the current question advances the session to a new question."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository
    
    repo = InMemoryDiagnosticRepository()
    svc = DiagnosticService(repository=repo)
    session = svc.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_CORE_POWER")
    q1 = svc.get_next_question(session["session_id"], student_id="CONF_STU_EE_POWER_01")
    assert q1 is not None
    
    res = svc.submit_answer(session["session_id"], "CONF_STU_EE_POWER_01", q1["exercise_id"], student_answer="A")
    assert res["is_correct"] is not None
    
    q2 = svc.get_next_question(session["session_id"], student_id="CONF_STU_EE_POWER_01")
    if q2 is not None:
        assert q2["exercise_id"] != q1["exercise_id"]


def test_unknown_exercise_returns_404_and_is_not_graded():
    """Attempting to answer an unknown exercise returns 404 and does not grade."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository
    
    repo = InMemoryDiagnosticRepository()
    svc = DiagnosticService(repository=repo)
    session = svc.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_CORE_POWER")
    
    with pytest.raises(Exception) as exc_info:
        svc.submit_answer(session["session_id"], "CONF_STU_EE_POWER_01", "NONEXISTENT_EX_999", student_answer="A")
    assert "404" in str(exc_info.value) or "Not Found" in str(exc_info.value) or getattr(exc_info.value, "status_code", None) == 404
    assert len(repo.list_responses(session["session_id"])) == 0


def test_wrong_exercise_for_session_returns_409():
    """Attempting to answer an exercise that is not the current active question for session returns 409."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository
    
    repo = InMemoryDiagnosticRepository()
    svc = DiagnosticService(repository=repo)
    session = svc.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_CORE_POWER")
    q1 = svc.get_next_question(session["session_id"], student_id="CONF_STU_EE_POWER_01")
    
    with pytest.raises(Exception) as exc_info:
        svc.submit_answer(session["session_id"], "CONF_STU_EE_POWER_01", "EX_DIFFERENT_01", student_answer="A")
    assert "409" in str(exc_info.value) or "Conflict" in str(exc_info.value) or getattr(exc_info.value, "status_code", None) == 409


def test_duplicate_answer_rejected_409():
    """Submitting duplicate answer for an already answered question returns 409."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository
    
    repo = InMemoryDiagnosticRepository()
    svc = DiagnosticService(repository=repo)
    session = svc.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_CORE_POWER")
    q1 = svc.get_next_question(session["session_id"], student_id="CONF_STU_EE_POWER_01")
    svc.submit_answer(session["session_id"], "CONF_STU_EE_POWER_01", q1["exercise_id"], student_answer="A")
    
    with pytest.raises(Exception) as exc_info:
        svc.submit_answer(session["session_id"], "CONF_STU_EE_POWER_01", q1["exercise_id"], student_answer="B")
    assert "409" in str(exc_info.value) or "Duplicate" in str(exc_info.value) or getattr(exc_info.value, "status_code", None) == 409


def test_wrong_answer_graded_incorrect():
    """Wrong answer is graded as incorrect with score 0.0."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository
    
    repo = InMemoryDiagnosticRepository()
    svc = DiagnosticService(repository=repo)
    session = svc.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_CORE_POWER")
    q1 = svc.get_next_question(session["session_id"], student_id="CONF_STU_EE_POWER_01")
    
    # Deliberately supply definitely wrong option
    res = svc.submit_answer(session["session_id"], "CONF_STU_EE_POWER_01", q1["exercise_id"], student_answer="WRONG_OPTION_XYZ")
    assert res["is_correct"] is False
    assert res["score"] == 0.0


def test_no_placeholder_questions_when_pool_empty():
    """When the question pool is exhausted, service does not manufacture placeholder questions."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository
    
    repo = InMemoryDiagnosticRepository()
    svc = DiagnosticService(repository=repo, exercise_pool=[])  # empty pool
    session = svc.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_CORE_POWER")
    q = svc.get_next_question(session["session_id"], student_id="CONF_STU_EE_POWER_01")
    assert q is None


def test_session_persists_across_service_instances():
    """Two service instances sharing the same repository observe identical session state."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository
    
    repo = InMemoryDiagnosticRepository()
    svc1 = DiagnosticService(repository=repo)
    session = svc1.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_CORE_POWER")
    q1 = svc1.get_next_question(session["session_id"], student_id="CONF_STU_EE_POWER_01")
    svc1.submit_answer(session["session_id"], "CONF_STU_EE_POWER_01", q1["exercise_id"], student_answer="A")
    
    svc2 = DiagnosticService(repository=repo)
    sess2 = svc2.get_session(session["session_id"], student_id="CONF_STU_EE_POWER_01")
    assert sess2["status"] == "active"
    assert len(sess2["responses"]) == 1
    assert sess2["responses"][0]["exercise_id"] == q1["exercise_id"]


def test_selection_is_deterministic_for_same_session():
    """Calling get_next_question repeatedly on the same session without answering yields identical question."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository
    
    repo = InMemoryDiagnosticRepository()
    svc = DiagnosticService(repository=repo)
    session = svc.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_CORE_POWER")
    q_a = svc.get_next_question(session["session_id"], student_id="CONF_STU_EE_POWER_01")
    q_b = svc.get_next_question(session["session_id"], student_id="CONF_STU_EE_POWER_01")
    assert q_a["exercise_id"] == q_b["exercise_id"]


def test_diagnostic_does_not_write_roadmap():
    """Running diagnostic assessment does not generate or persist a study plan or roadmap."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository
    
    repo = InMemoryDiagnosticRepository()
    svc = DiagnosticService(repository=repo)
    session = svc.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_CORE_POWER")
    q = svc.get_next_question(session["session_id"], student_id="CONF_STU_EE_POWER_01")
    svc.submit_answer(session["session_id"], "CONF_STU_EE_POWER_01", q["exercise_id"], student_answer="A")
    assert not hasattr(repo, "roadmap_written") or not repo.roadmap_written


def test_next_is_idempotent():
    """Calling get_next_question repeatedly has no side effects on responses or question index."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository
    
    repo = InMemoryDiagnosticRepository()
    svc = DiagnosticService(repository=repo)
    session = svc.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_CORE_POWER")
    for _ in range(5):
        q = svc.get_next_question(session["session_id"], student_id="CONF_STU_EE_POWER_01")
    assert len(repo.list_responses(session["session_id"])) == 0


def test_question_payload_has_no_answer_key():
    """The question payload exposed to the student must not contain answer_key or solution details."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository
    
    repo = InMemoryDiagnosticRepository()
    svc = DiagnosticService(repository=repo)
    session = svc.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_CORE_POWER")
    q = svc.get_next_question(session["session_id"], student_id="CONF_STU_EE_POWER_01")
    assert "answer_key" not in q
    assert "correct_option" not in q
    assert "solution" not in q


def test_start_resumes_active_session():
    """Starting diagnostic when an active session exists for same goal resumes it."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository
    
    repo = InMemoryDiagnosticRepository()
    svc = DiagnosticService(repository=repo)
    s1 = svc.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_CORE_POWER")
    s2 = svc.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_CORE_POWER")
    assert s1["session_id"] == s2["session_id"]


def test_start_with_different_goal_abandons_old():
    """Starting diagnostic with a different goal abandons existing active session."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository
    
    repo = InMemoryDiagnosticRepository()
    svc = DiagnosticService(repository=repo)
    s1 = svc.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_CORE_POWER")
    s2 = svc.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_POWER_ELEC")
    assert s1["session_id"] != s2["session_id"]
    old = repo.get_session(s1["session_id"])
    assert old["status"] == "abandoned"


def test_ownership_mismatch_returns_404():
    """Attempting to access or submit for another student's session raises 404 / NotFound."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository
    
    repo = InMemoryDiagnosticRepository()
    svc = DiagnosticService(repository=repo)
    session = svc.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_CORE_POWER")
    
    with pytest.raises(Exception) as exc_info:
        svc.get_next_question(session["session_id"], student_id="DIFFERENT_STUDENT_02")
    assert "404" in str(exc_info.value) or "Not Found" in str(exc_info.value) or getattr(exc_info.value, "status_code", None) == 404


def test_duplicate_race_maps_to_409():
    """When repository raises DuplicateResponseError (e.g. concurrent race on unique constraint), service maps to 409 already_answered."""
    from unittest.mock import patch
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository
    from app.services.diagnostic_repository import DuplicateResponseError

    repo = InMemoryDiagnosticRepository()
    svc = DiagnosticService(repository=repo)
    session = svc.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_CORE_POWER")
    q1 = svc.get_next_question(session["session_id"], student_id="CONF_STU_EE_POWER_01")

    with patch.object(repo, "record_response", side_effect=DuplicateResponseError("unique constraint violation")):
        with pytest.raises(Exception) as exc_info:
            svc.submit_answer(session["session_id"], "CONF_STU_EE_POWER_01", q1["exercise_id"], student_answer="A")
        assert "409" in str(exc_info.value) or getattr(exc_info.value, "status_code", None) == 409
        assert "already_answered" in str(exc_info.value) or getattr(exc_info.value, "detail", "") == "already_answered"


def test_answer_response_reveals_nothing_while_active():
    """While diagnostic session is active, answer response does not reveal correct option, solution, or explanation."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository

    repo = InMemoryDiagnosticRepository()
    svc = DiagnosticService(repository=repo)
    session = svc.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_CORE_POWER")
    q = svc.get_next_question(session["session_id"], student_id="CONF_STU_EE_POWER_01")

    # Submit wrong answer
    res_wrong = svc.submit_answer(session["session_id"], "CONF_STU_EE_POWER_01", q["exercise_id"], student_answer="WRONG_ANS")
    assert res_wrong["is_correct"] is False
    assert res_wrong["feedback"] in ("Incorrect", "Recorded.")
    assert "correct_option" not in res_wrong
    assert "correct_answer" not in res_wrong
    assert "solution" not in res_wrong
    assert "The correct option is" not in res_wrong.get("feedback", "")


def test_review_only_after_completion():
    """Review is 409 while active, 404 on ownership mismatch, and returns full review when completed."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository

    repo = InMemoryDiagnosticRepository()
    svc = DiagnosticService(repository=repo)
    session = svc.start_session("CONF_STU_EE_POWER_01", goal_id="GOAL_EE_CORE_POWER")
    sid = session["session_id"]

    # 1. Active session -> 409 session_not_active
    with pytest.raises(Exception) as exc_info:
        svc.get_review("CONF_STU_EE_POWER_01", sid)
    assert getattr(exc_info.value, "status_code", None) == 409 or "session_not_active" in str(exc_info.value)

    # 2. Ownership mismatch -> 404
    with pytest.raises(Exception) as exc_info:
        svc.get_review("DIFFERENT_STUDENT", sid)
    assert getattr(exc_info.value, "status_code", None) == 404 or "session_not_found" in str(exc_info.value)

    # 3. Answer questions until completion
    while True:
        sess = repo.get_session(sid)
        curr_ex = sess.get("current_exercise_id")
        if not curr_ex:
            break
        res = svc.submit_answer(sid, "CONF_STU_EE_POWER_01", curr_ex, student_answer="A")
        if res.get("status") == "completed":
            break

    # 4. Completed session -> Review returns items with correct_option and skill_summary
    review = svc.get_review("CONF_STU_EE_POWER_01", sid)
    assert review["status"] == "completed"
    assert len(review["items"]) > 0
    item = review["items"][0]
    assert "exercise_id" in item
    assert "skill_id" in item
    assert "question_text" in item
    assert "options" in item
    assert "student_answer" in item
    assert "is_correct" in item
    assert "correct_option" in item
    assert "item_status" in item
    assert len(review["skill_summary"]) > 0
    for skill_data in review["skill_summary"].values():
        assert "answered" in skill_data
        assert "correct" in skill_data


def test_selection_sequence_is_deterministic():
    """Two independent service instances with the same pool and session_id yield identical exercise sequence over >= 5 steps."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository, DEFAULT_TEST_EXERCISES

    pool = list(DEFAULT_TEST_EXERCISES)
    repo1 = InMemoryDiagnosticRepository(exercise_pool=pool)
    repo2 = InMemoryDiagnosticRepository(exercise_pool=pool)

    svc1 = DiagnosticService(repository=repo1, exercise_pool=pool)
    svc2 = DiagnosticService(repository=repo2, exercise_pool=pool)

    sid = "DIAG_DETERM_SESSION"
    svc1.repository.create_session("STU_1", goal_id="GOAL_EE_CORE_POWER", session_id=sid)
    svc2.repository.create_session("STU_1", goal_id="GOAL_EE_CORE_POWER", session_id=sid)

    seq1 = []
    seq2 = []

    answers_script = ["A", "B", "A", "C", "A", "B"]

    q1 = svc1.start("STU_1", goal_id="GOAL_EE_CORE_POWER")
    q2 = svc2.start("STU_1", goal_id="GOAL_EE_CORE_POWER")

    curr_q1 = q1["question"]
    curr_q2 = q2["question"]

    assert curr_q1 is not None
    assert curr_q2 is not None
    seq1.append(curr_q1["exercise_id"])
    seq2.append(curr_q2["exercise_id"])

    for ans in answers_script[:5]:
        res1 = svc1.answer("STU_1", sid, curr_q1["exercise_id"], answer=ans)
        res2 = svc2.answer("STU_1", sid, curr_q2["exercise_id"], answer=ans)
        curr_q1 = res1.get("next_question")
        curr_q2 = res2.get("next_question")
        if curr_q1:
            seq1.append(curr_q1["exercise_id"])
        if curr_q2:
            seq2.append(curr_q2["exercise_id"])

    assert len(seq1) >= 5
    assert len(seq2) >= 5
    assert seq1 == seq2


def test_empty_pool_for_goal_returns_skills_without_items():
    """If goal's required skills have no items, start returns status=completed and skills_without_items list."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository

    pool = [
        {
            "exercise_id": "EX_OTHER_01",
            "skill_id": "SKILL_UNRELATED_XYZ",
            "title": "Other",
            "question_text": "Sample",
            "exercise_type": "mcq",
            "options": ["A: 1", "B: 2"],
            "correct_answer": "A: 1",
            "difficulty_0_100": 50.0,
            "status": "approved"
        }
    ]
    repo = InMemoryDiagnosticRepository(exercise_pool=pool)
    svc = DiagnosticService(repository=repo, exercise_pool=pool)

    # GOAL_EE_CORE_POWER requires skills like SKILL_POWER_SYSTEMS, none in pool
    res = svc.start("STU_EMPTY_TEST", goal_id="GOAL_EE_CORE_POWER")
    assert res["status"] == "completed"
    assert res["question"] is None
    assert res["completion_reason"] == "item_pool_exhausted"
    assert "skills_without_items" in res
    assert len(res["skills_without_items"]) > 0
    assert "SKILL_POWER_SYSTEMS" in res["skills_without_items"]


def test_confidence_stop_requires_skill_coverage():
    """confidence_reached may fire only when every candidate skill that has items has at least 1 answered item."""
    from app.services.diagnostic_service import DiagnosticService
    from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository

    # Two skills in candidate pool: SKILL_A and SKILL_B
    pool = [
        {
            "exercise_id": f"EX_A_{i}",
            "skill_id": "SKILL_A",
            "title": f"Item A {i}",
            "question_text": "Q text",
            "exercise_type": "mcq",
            "options": ["A: 1", "B: 2"],
            "correct_answer": "A: 1",
            "difficulty_0_100": 50.0,
            "status": "approved"
        }
        for i in range(1, 10)
    ] + [
        {
            "exercise_id": "EX_B_1",
            "skill_id": "SKILL_B",
            "title": "Item B 1",
            "question_text": "Q text",
            "exercise_type": "mcq",
            "options": ["A: 1", "B: 2"],
            "correct_answer": "A: 1",
            "difficulty_0_100": 50.0,
            "status": "approved"
        }
    ]

    repo = InMemoryDiagnosticRepository(exercise_pool=pool)
    svc = DiagnosticService(repository=repo, exercise_pool=pool)
    sid = "SESSION_COVERAGE_TEST"
    repo.create_session("STU_COV", goal_id=None, session_id=sid)

    # Manually inject 5 answers for SKILL_A to achieve high confidence
    for i in range(1, 6):
        repo.record_response(sid, f"EX_A_{i}", "SKILL_A", "A", is_correct=True, score=100.0)

    # Next question must NOT be stopped with confidence_reached, because SKILL_B has 0 answered items
    next_item, reason, _ = svc._select_next_question(sid, goal_id=None)
    assert reason is None, f"Expected reason to be None, got {reason}"
    assert next_item is not None
    assert next_item["skill_id"] == "SKILL_B"

    # Now answer SKILL_B
    repo.record_response(sid, "EX_B_1", "SKILL_B", "A", is_correct=True, score=100.0)

    # Now all skills with items (SKILL_A, SKILL_B) are covered (>= 1 answered)
    next_item_2, reason_2, _ = svc._select_next_question(sid, goal_id=None)
    assert reason_2 == "confidence_reached"
    assert next_item_2 is None



