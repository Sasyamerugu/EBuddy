"""
Unit Tests for Mastery Persistence, Atomic Response-Evidence Transactions, and Idempotency (P3 & P5).
"""

import pytest
from app.services.diagnostic_service import DiagnosticService
from app.services.mastery_service import MasteryService
from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository, DEFAULT_TEST_EXERCISES
from tests.fake_evidence_repo import InMemoryEvidenceRepository
from tests.fake_student_repo import InMemoryStudentRepository


def _student_repo_with_goal(student_id: str, goal_id: str = "GOAL_EE_CORE_POWER") -> InMemoryStudentRepository:
    srepo = InMemoryStudentRepository()
    srepo.create_student(
        student_id=student_id,
        display_name=f"Student {student_id}",
        programme_id="BTECH_EE",
        current_semester=5,
        cgpa=8.5,
        active_goal_id=goal_id,
    )
    return srepo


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
    mastery_svc = MasteryService(evidence_repo=evidence_repo, student_repo=_student_repo_with_goal(student_id))
    m = mastery_svc.check_mastery(student_id)
    assert m["evidence_count"] == 1
    skill_entry = next((s for s in m["skills"] if s["skill_id"] == skill_id), None)
    assert skill_entry is not None
    assert skill_entry["evidence_count"] == 1


def test_mastery_survives_new_service_instance():
    """P5: Service A records answers, A is torn down, fresh Service B reads identical mastery."""
    evidence_repo = InMemoryEvidenceRepository()
    repo = InMemoryDiagnosticRepository(DEFAULT_TEST_EXERCISES, evidence_repo=evidence_repo)

    student_id = "STU_PERSIST_INSTANCE_01"
    srepo = _student_repo_with_goal(student_id)
    # 1. Service A lifecycle
    service_a = DiagnosticService(repository=repo, exercise_pool=DEFAULT_TEST_EXERCISES, evidence_repo=evidence_repo)
    mastery_a = MasteryService(evidence_repo=evidence_repo, student_repo=srepo)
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
    mastery_b = MasteryService(evidence_repo=evidence_repo, student_repo=srepo)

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

    mastery1 = MasteryService(evidence_repo=evidence_repo1, student_repo=_student_repo_with_goal(student_id)).check_mastery(student_id)
    mastery2 = MasteryService(evidence_repo=evidence_repo2, student_repo=_student_repo_with_goal(student_id)).check_mastery(student_id)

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


def test_planner_sees_mastery_after_restart():
    """X1: Record evidence, build new service instances on same repo, generate plan -> reflects evidence."""
    import uuid
    from app.services.onboarding_service import onboarding_service
    from app.services.plan_service import PlanService

    # Student 1: Low mastery (20.0) in SKILL_CIRCUIT_ANALYSIS -> plan remediates it
    repo_low = InMemoryEvidenceRepository()
    sid_low = f"STU_PLAN_LOW_{uuid.uuid4().hex[:6]}"
    onboarding_service.onboard_student(
        student_id=sid_low,
        name="Low Mastery Student",
        programme_id="BTECH_EE",
        current_semester=5,
        cgpa=8.5,
        goal_id="GOAL_EE_CORE_POWER"
    )
    repo_low.record_evidence(sid_low, "SKILL_CIRCUIT_ANALYSIS", "diagnostic", f"{sid_low}:EX_1", 20.0, 1.0)
    plan_svc_low = PlanService(mastery_svc=MasteryService(evidence_repo=repo_low))
    res_low = plan_svc_low.create_or_update_plan(sid_low)
    rem_items_low = [it for it in res_low["plan"]["items"] if it["item_type"] == "remediation"]
    assert len(rem_items_low) >= 1
    assert any("SKILL_CIRCUIT_ANALYSIS" in it["reason"]["target_skills"] for it in rem_items_low)

    # Student 2: Record high mastery (100.0) in SKILL_CIRCUIT_ANALYSIS, tear down, build fresh instances -> no remediation
    repo_high = InMemoryEvidenceRepository()
    sid_high = f"STU_PLAN_HIGH_{uuid.uuid4().hex[:6]}"
    onboarding_service.onboard_student(
        student_id=sid_high,
        name="High Mastery Student",
        programme_id="BTECH_EE",
        current_semester=5,
        cgpa=8.5,
        goal_id="GOAL_EE_CORE_POWER"
    )
    repo_high.record_evidence(sid_high, "SKILL_CIRCUIT_ANALYSIS", "diagnostic", f"{sid_high}:EX_1", 100.0, 1.0)
    repo_high.record_evidence(sid_high, "SKILL_POWER_SYSTEMS", "diagnostic", f"{sid_high}:EX_2", 100.0, 1.0)

    # Simulate restart by creating fresh MasteryService + PlanService on the same EvidenceRepository
    fresh_mastery = MasteryService(evidence_repo=repo_high)
    fresh_plan_svc = PlanService(mastery_svc=fresh_mastery)
    res_high = fresh_plan_svc.create_or_update_plan(sid_high)

    rem_items_high = [it for it in res_high["plan"]["items"] if it["item_type"] == "remediation"]
    assert not any("SKILL_CIRCUIT_ANALYSIS" in it["reason"]["target_skills"] for it in rem_items_high)
    assert res_high["mismatch_warning"] is None


def test_two_reads_byte_identical_json():
    """X4: last_updated = latest observed_at of skill evidence; two reads -> byte-identical JSON."""
    import json
    import time
    from datetime import datetime, timezone

    evidence_repo = InMemoryEvidenceRepository()
    student_id = "STU_BYTE_IDENTICAL"
    t1 = datetime(2026, 11, 15, 10, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 11, 20, 14, 30, 0, tzinfo=timezone.utc)

    evidence_repo.record_evidence(student_id, "SKILL_POWER_SYSTEMS", "diagnostic", "REF_1", 80.0, observed_at=t1)
    evidence_repo.record_evidence(student_id, "SKILL_POWER_SYSTEMS", "diagnostic", "REF_2", 90.0, observed_at=t2)

    svc = MasteryService(evidence_repo=evidence_repo, student_repo=_student_repo_with_goal(student_id))
    raw1 = json.dumps(svc.check_mastery(student_id), sort_keys=True)
    time.sleep(0.05)
    raw2 = json.dumps(svc.check_mastery(student_id), sort_keys=True)

    assert raw1 == raw2
    parsed = json.loads(raw1)
    assert len(parsed["skills"]) == 1
    assert parsed["skills"][0]["last_updated"] == t2.isoformat()


def test_evidence_source_types_match_source_weights():
    """X2: student.evidence CHECK list and EvidenceItem Literal match SOURCE_WEIGHTS keys."""
    import re
    from pathlib import Path
    from typing import get_args
    from app.engine.skill_state import SOURCE_WEIGHTS
    from app.contracts.student import EvidenceItem

    sql = Path("docker/init.sql").read_text(encoding="utf-8")
    m = re.search(
        r"CREATE TABLE IF NOT EXISTS student\.evidence\s*\(.*?source_type\s+VARCHAR\(50\)\s+NOT NULL\s+CHECK\s*\(\s*source_type\s+IN\s*\((.*?)\)\s*\)",
        sql,
        re.DOTALL,
    )
    assert m is not None, "Could not locate student.evidence source_type CHECK constraint in docker/init.sql"
    check_values = set(re.findall(r"'([^']+)'", m.group(1)))
    assert check_values == set(SOURCE_WEIGHTS.keys())

    # Also verify EvidenceItem contract Literal aligns with SOURCE_WEIGHTS
    literal_values = set(get_args(EvidenceItem.model_fields["source_type"].annotation))
    assert literal_values == set(SOURCE_WEIGHTS.keys())


def test_self_declaration_only_caps_at_40():
    """X2: Hard rule - self_declaration alone via EvidenceRepository caps estimated_level at 40 and confidence at 0.20."""
    evidence_repo = InMemoryEvidenceRepository()
    student_id = "STU_SELF_DECL_01"
    evidence_repo.record_evidence(
        student_id=student_id,
        skill_id="SKILL_POWER_SYSTEMS",
        source_type="self_declaration",
        source_ref="SELF_01",
        score=95.0,
        weight=1.0,
    )

    svc = MasteryService(evidence_repo=evidence_repo, student_repo=_student_repo_with_goal(student_id))
    states = svc.get_skill_states(student_id)
    assert len(states) == 1
    assert states[0].estimated_level <= 40.0
    assert states[0].estimated_level == 40.0
    assert states[0].confidence == 0.20

    mastery = svc.check_mastery(student_id)
    assert mastery["skills"][0]["estimated_level"] == 40.0
    assert mastery["skills"][0]["confidence"] == 0.20
    assert mastery["is_completed"] is False
    assert mastery["status"] == "in_progress"


def test_mastery_not_completed_after_wrong_answers():
    """X3: After 3 wrong diagnostic answers, status must NOT be 'completed' and is_completed must be False."""
    evidence_repo = InMemoryEvidenceRepository()
    repo = InMemoryDiagnosticRepository(DEFAULT_TEST_EXERCISES, evidence_repo=evidence_repo)
    diag_svc = DiagnosticService(repository=repo, exercise_pool=DEFAULT_TEST_EXERCISES, evidence_repo=evidence_repo)
    student_id = "STU_WRONG_3"
    mastery_svc = MasteryService(evidence_repo=evidence_repo, student_repo=_student_repo_with_goal(student_id))
    sess = diag_svc.start_session(student_id, goal_id="GOAL_EE_CORE_POWER")
    sid = sess["session_id"]
    curr_q = sess["question"]

    # Submit 3 wrong answers (correct answer in DEFAULT_TEST_EXERCISES is "A", so submit "B")
    for _ in range(3):
        res = diag_svc.answer(student_id, sid, curr_q["exercise_id"], answer="B")
        assert res["is_correct"] is False
        curr_q = res.get("next_question")

    # Session is still active
    assert repo.get_session(sid)["status"] == "active"

    mastery = mastery_svc.check_mastery(student_id)
    assert mastery["is_completed"] is False
    assert mastery["status"] != "completed"
    assert mastery["status"] == "in_progress"
    assert mastery["demonstrated_proficiency"] is False
    assert mastery["metrics"]["average_score"] == 0.0
    assert mastery["metrics"]["completed_assessments"] == 3


def test_mastery_completed_when_thresholds_met():
    """X3: completed = threshold met (avg >= threshold_score AND required assessments & projects done)."""
    evidence_repo = InMemoryEvidenceRepository()
    student_id = "STU_PASS_ALL"
    evidence_repo.record_evidence(student_id, "SKILL_POWER_SYSTEMS", "diagnostic", "D1", 90.0)
    evidence_repo.record_evidence(student_id, "SKILL_POWER_SYSTEMS", "quiz", "Q1", 85.0)
    evidence_repo.record_evidence(student_id, "SKILL_POWER_SYSTEMS", "exercise", "E1", 80.0)

    mastery = MasteryService(evidence_repo=evidence_repo, student_repo=_student_repo_with_goal(student_id)).check_mastery(student_id)
    assert mastery["is_completed"] is True
    assert mastery["status"] == "completed"
    assert mastery["demonstrated_proficiency"] is True
    assert mastery["metrics"]["completed_assessments"] == 2
    assert mastery["metrics"]["completed_projects"] == 1
    assert mastery["metrics"]["average_score"] == 85.0


def test_mastery_without_active_goal_returns_skills_and_none_status():
    """B5: Without an active goal, mastery still returns per-skill states with goal-level status=None."""
    evidence_repo = InMemoryEvidenceRepository()
    student_repo = InMemoryStudentRepository()
    student_id = "STU_NO_GOAL_MASTERY"
    student_repo.create_student(
        student_id=student_id,
        display_name="No Goal Student",
        programme_id="BTECH_EE",
        current_semester=3,
        cgpa=8.0,
        active_goal_id=None,
    )
    evidence_repo.record_evidence(student_id, "SKILL_POWER_SYSTEMS", "diagnostic", "NG_D1", 80.0, 1.0)

    mastery = MasteryService(evidence_repo=evidence_repo, student_repo=student_repo).check_mastery(student_id)
    assert mastery["goal_id"] is None
    assert mastery["status"] is None
    assert mastery["is_completed"] is None
    assert mastery["demonstrated_proficiency"] is None
    assert mastery["metrics"] is None
    assert len(mastery["skills"]) == 1
    assert mastery["skills"][0]["skill_id"] == "SKILL_POWER_SYSTEMS"
    assert mastery["skills"][0]["estimated_level"] == 80.0
