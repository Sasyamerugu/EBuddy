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


def test_mastery_survives_new_service_instance():
    """P5: Service A records answers, A is torn down, fresh Service B reads identical mastery."""
    evidence_repo = InMemoryEvidenceRepository()
    repo = InMemoryDiagnosticRepository(DEFAULT_TEST_EXERCISES, evidence_repo=evidence_repo)

    # 1. Service A lifecycle
    service_a = DiagnosticService(repository=repo, exercise_pool=DEFAULT_TEST_EXERCISES, evidence_repo=evidence_repo)
    mastery_a = MasteryService(evidence_repo=evidence_repo)

    student_id = "STU_PERSIST_INSTANCE_01"
    sess = service_a.start_session(student_id, goal_id="GOAL_EE_CORE_POWER")
    sid = sess["session_id"]

    # Answer 2 questions with Service A
    q1_id = sess["question"]["exercise_id"]
    ans1 = service_a.answer(student_id, sid, q1_id, answer="A")
    assert ans1["status"] == "active"

    q2_id = ans1["next_question"]["exercise_id"]
    ans2 = service_a.answer(student_id, sid, q2_id, answer="A")

    mastery_state_a = mastery_a.check_mastery(student_id)
    assert mastery_state_a["evidence_count"] == 2
    assert len(mastery_state_a["skills"]) > 0

    # 2. Tear down Service A
    del service_a
    del mastery_a

    # 3. Create fresh Service B instance backed by the same persistent repository
    service_b = DiagnosticService(repository=repo, exercise_pool=DEFAULT_TEST_EXERCISES, evidence_repo=evidence_repo)
    mastery_b = MasteryService(evidence_repo=evidence_repo)

    mastery_state_b = mastery_b.check_mastery(student_id)

    # Assert mastery state survived unchanged
    assert mastery_state_b["student_id"] == mastery_state_a["student_id"]
    assert mastery_state_b["evidence_count"] == mastery_state_a["evidence_count"]
    assert mastery_state_b["status"] == mastery_state_a["status"]
    assert mastery_state_b["demonstrated_proficiency"] == mastery_state_a["demonstrated_proficiency"]
    assert mastery_state_b["metrics"] == mastery_state_a["metrics"]

    skills_a = {s["skill_id"]: (s["estimated_level"], s["confidence"], s["evidence_count"]) for s in mastery_state_a["skills"]}
    skills_b = {s["skill_id"]: (s["estimated_level"], s["confidence"], s["evidence_count"]) for s in mastery_state_b["skills"]}
    assert skills_a == skills_b


def test_mastery_is_deterministic():
    """P5: Same sequence of evidence produces bit-identical scores and confidences."""
    evidence_repo1 = InMemoryEvidenceRepository()
    evidence_repo2 = InMemoryEvidenceRepository()

    student_id = "STU_DETERM_01"
    evidence_data = [
        ("SKILL_POWER_SYSTEMS", "EX_01", 100.0, 1.0),
        ("SKILL_POWER_SYSTEMS", "EX_02", 75.0, 1.0),
        ("SKILL_CIRCUITS", "EX_03", 50.0, 1.0),
        ("SKILL_POWER_SYSTEMS", "EX_04", 100.0, 1.0),
        ("SKILL_CIRCUITS", "EX_05", 80.0, 1.0)
    ]

    for skill_id, ex_id, score, weight in evidence_data:
        evidence_repo1.record_evidence(student_id, skill_id, "diagnostic", f"REF_{ex_id}", score, weight)
        evidence_repo2.record_evidence(student_id, skill_id, "diagnostic", f"REF_{ex_id}", score, weight)

    mastery1 = MasteryService(evidence_repo=evidence_repo1).check_mastery(student_id)
    mastery2 = MasteryService(evidence_repo=evidence_repo2).check_mastery(student_id)

    assert mastery1["metrics"]["average_score"] == mastery2["metrics"]["average_score"]
    assert mastery1["status"] == mastery2["status"]
    assert mastery1["demonstrated_proficiency"] == mastery2["demonstrated_proficiency"]

    skills1 = {s["skill_id"]: s for s in mastery1["skills"]}
    skills2 = {s["skill_id"]: s for s in mastery2["skills"]}
    assert set(skills1.keys()) == set(skills2.keys())

    for k in skills1:
        assert skills1[k]["estimated_level"] == skills2[k]["estimated_level"]
        assert skills1[k]["confidence"] == skills2[k]["confidence"]
        assert skills1[k]["evidence_count"] == skills2[k]["evidence_count"]
