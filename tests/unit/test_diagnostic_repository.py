"""
Unit Tests for DiagnosticRepository Interface & InMemory Diagnostic Repository (Item 1a-3).
"""

import pytest
from app.services.diagnostic_repository import DuplicateResponseError
from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository


def test_in_memory_repo_create_and_get_session():
    repo = InMemoryDiagnosticRepository()
    session = repo.create_session("STU_001", goal_id="GOAL_EE_CORE_POWER", persona_id="ee_power_core")
    assert session["student_id"] == "STU_001"
    assert session["status"] == "active"
    
    fetched = repo.get_session(session["session_id"])
    assert fetched is not None
    assert fetched["session_id"] == session["session_id"]
    assert fetched["status"] == "active"


def test_in_memory_repo_single_active_session_constraint():
    repo = InMemoryDiagnosticRepository()
    repo.create_session("STU_001", goal_id="GOAL_EE_CORE_POWER")
    with pytest.raises(ValueError) as exc:
        repo.create_session("STU_001", goal_id="GOAL_EE_POWER_ELEC")
    assert "already has an active session" in str(exc.value)


def test_in_memory_repo_record_response_and_duplicate_rejection():
    repo = InMemoryDiagnosticRepository()
    session = repo.create_session("STU_001")
    sid = session["session_id"]
    
    resp = repo.record_response(sid, "EX_01", "SKILL_01", "A", True, 1.0)
    assert resp["is_correct"] is True
    assert resp["score"] == 1.0
    
    # Duplicate for same session + exercise raises DuplicateResponseError
    with pytest.raises(DuplicateResponseError):
        repo.record_response(sid, "EX_01", "SKILL_01", "B", False, 0.0)


def test_in_memory_repo_complete_and_abandon():
    repo = InMemoryDiagnosticRepository()
    s1 = repo.create_session("STU_001")
    repo.complete_session(s1["session_id"], reason="converged")
    assert repo.get_session(s1["session_id"])["status"] == "completed"
    
    # Can now create new active session since previous is completed
    s2 = repo.create_session("STU_001")
    assert s2["status"] == "active"
    repo.abandon_session(s2["session_id"])
    assert repo.get_session(s2["session_id"])["status"] == "abandoned"
