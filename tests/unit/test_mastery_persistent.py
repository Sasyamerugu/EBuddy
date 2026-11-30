"""
Unit Tests for Mastery Persistence, Atomic Response-Evidence Transactions, and Idempotency (P3 & P5).
"""

import pytest
from app.services.diagnostic_service import DiagnosticService
from app.services.mastery_service import MasteryService
from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository, DEFAULT_TEST_EXERCISES
from tests.fake_evidence_repo import InMemoryEvidenceRepository


def test_answer_and_evidence_written_atomically():
    """P3: Verifies that diagnostic response and evidence are written atomically."""
    evidence_repo = InMemoryEvidenceRepository()
    repo = InMemoryDiagnosticRepository(DEFAULT_TEST_EXERCISES, evidence_repo=evidence_repo)
    svc = DiagnosticService(repository=repo, exercise_pool=DEFAULT_TEST_EXERCISES, evidence_repo=evidence_repo)

    sess = svc.start_session("STU_ATOMIC_01", goal_id="GOAL_EE_CORE_POWER")
    sid = sess["session_id"]
    ex_id = sess["question"]["exercise_id"]

    # 1. Force failure on evidence insertion -> transaction must roll back diagnostic response
    repo._fail_evidence_insert = True
    with pytest.raises(RuntimeError) as exc_info:
        svc.answer("STU_ATOMIC_01", sid, ex_id, answer="A")
    assert "Forced evidence insertion failure" in str(exc_info.value)

    # Neither response nor evidence row should exist
    assert len(repo.list_responses(sid)) == 0
    assert len(evidence_repo.list_evidence("STU_ATOMIC_01")) == 0

    # 2. Allow normal insertion -> both response and evidence are committed atomically
    repo._fail_evidence_insert = False
    ans_res = svc.answer("STU_ATOMIC_01", sid, ex_id, answer="A")
    assert ans_res["status"] == "active"

    responses = repo.list_responses(sid)
    evidences = evidence_repo.list_evidence("STU_ATOMIC_01")
    assert len(responses) == 1
    assert len(evidences) == 1
    assert responses[0]["exercise_id"] == ex_id
    assert evidences[0]["source_ref"] == f"{sid}:{ex_id}"


def test_duplicate_evidence_not_double_counted():
    """P3: Re-sending identical (source_type, source_ref) is idempotent and does not double-count."""
    evidence_repo = InMemoryEvidenceRepository()
    student_id = "STU_DEDUP_01"
    skill_id = "SKILL_POWER_SYSTEMS"
    source_ref = "SESS_TEST_01:EX_EE_POW_001"

    # Record first time
    ev1 = evidence_repo.record_evidence(
        student_id=student_id,
        skill_id=skill_id,
        source_type="diagnostic",
        source_ref=source_ref,
        score=80.0,
        weight=1.0
    )
    assert ev1["score"] == 80.0
    assert len(evidence_repo.list_evidence(student_id)) == 1

    # Record duplicate (same source_type + source_ref) with different score
    ev2 = evidence_repo.record_evidence(
        student_id=student_id,
        skill_id=skill_id,
        source_type="diagnostic",
        source_ref=source_ref,
        score=100.0,
        weight=1.0
    )
    assert ev2["evidence_id"] == ev1["evidence_id"]
    assert ev2["score"] == 80.0 # Original preserved, not overwritten

    # Total evidence count for student remains strictly 1
    ev_list = evidence_repo.list_evidence(student_id)
    assert len(ev_list) == 1

    # Mastery service evaluates with evidence_count == 1
    mastery_svc = MasteryService(evidence_repo=evidence_repo)
    m = mastery_svc.check_mastery(student_id)
    assert m["evidence_count"] == 1
    skill_entry = next((s for s in m["skills"] if s["skill_id"] == skill_id), None)
    assert skill_entry is not None
    assert skill_entry["evidence_count"] == 1
