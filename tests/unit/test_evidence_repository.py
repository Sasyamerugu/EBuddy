"""
Unit Tests for EvidenceRepository Interface & InMemoryEvidenceRepository (Mastery Persistence P2).
"""

import pytest
from datetime import datetime, timezone
from tests.fake_evidence_repo import InMemoryEvidenceRepository
from app.contracts.student import EvidenceItem


def test_in_memory_evidence_record_and_list():
    repo = InMemoryEvidenceRepository()
    ev1 = repo.record_evidence(
        student_id="STU_EVID_01",
        skill_id="SKILL_POWER_SYSTEMS",
        source_type="diagnostic",
        source_ref="SESS_01:EX_01",
        score=85.0,
        weight=1.0
    )
    assert ev1["student_id"] == "STU_EVID_01"
    assert ev1["score"] == 85.0
    assert ev1["source_type"] == "diagnostic"
    assert ev1["source_ref"] == "SESS_01:EX_01"

    ev2 = repo.record_evidence(
        student_id="STU_EVID_01",
        skill_id="SKILL_POWER_SYSTEMS",
        source_type="exercise",
        source_ref="EX_SUB_01",
        score=90.0,
        weight=0.6
    )
    assert ev2["score"] == 90.0

    all_ev = repo.list_evidence("STU_EVID_01")
    assert len(all_ev) == 2
    assert all_ev[0]["evidence_id"] == ev1["evidence_id"]
    assert all_ev[1]["evidence_id"] == ev2["evidence_id"]


def test_in_memory_evidence_idempotent_duplicate_ref():
    repo = InMemoryEvidenceRepository()
    ev1 = repo.record_evidence(
        student_id="STU_EVID_02",
        skill_id="SKILL_CIRCUITS",
        source_type="diagnostic",
        source_ref="SESS_02:EX_CIRC_01",
        score=75.0,
        weight=1.0
    )

    # Re-submitting with identical (source_type, source_ref) must return existing row without duplication
    ev2 = repo.record_evidence(
        student_id="STU_EVID_02",
        skill_id="SKILL_CIRCUITS",
        source_type="diagnostic",
        source_ref="SESS_02:EX_CIRC_01",
        score=100.0, # even with different score, idempotency keeps original
        weight=1.0
    )
    assert ev2["evidence_id"] == ev1["evidence_id"]
    assert ev2["score"] == 75.0

    all_ev = repo.list_evidence("STU_EVID_02")
    assert len(all_ev) == 1


def test_in_memory_evidence_filter_by_skill():
    repo = InMemoryEvidenceRepository()
    repo.record_evidence("STU_EVID_03", "SKILL_A", "quiz", "Q1", 80.0)
    repo.record_evidence("STU_EVID_03", "SKILL_B", "quiz", "Q2", 90.0)
    repo.record_evidence("STU_EVID_03", "SKILL_A", "exercise", "E1", 70.0)

    skill_a_ev = repo.list_evidence("STU_EVID_03", skill_id="SKILL_A")
    assert len(skill_a_ev) == 2
    assert all(e["skill_id"] == "SKILL_A" for e in skill_a_ev)

    skill_b_ev = repo.list_evidence("STU_EVID_03", skill_id="SKILL_B")
    assert len(skill_b_ev) == 1
    assert skill_b_ev[0]["skill_id"] == "SKILL_B"


def test_in_memory_evidence_clear_for_student():
    repo = InMemoryEvidenceRepository()
    repo.record_evidence("STU_EVID_04", "SKILL_A", "quiz", "Q1", 80.0)
    repo.record_evidence("STU_EVID_OTHER", "SKILL_A", "quiz", "Q2", 90.0)

    repo.clear_for_student("STU_EVID_04")
    assert len(repo.list_evidence("STU_EVID_04")) == 0
    assert len(repo.list_evidence("STU_EVID_OTHER")) == 1


def test_in_memory_evidence_list_items_typed():
    repo = InMemoryEvidenceRepository()
    repo.record_evidence("STU_EVID_05", "SKILL_A", "diagnostic", "D1", 85.0)
    items = repo.list_evidence_items("STU_EVID_05")
    assert len(items) == 1
    assert isinstance(items[0], EvidenceItem)
    assert items[0].score == 85.0
    assert items[0].skill_id == "SKILL_A"
