"""Regression tests for admin propagation to buddy/recommender, dynamic credit caps, evidence sync, and extended edits."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.diagnostic_service import diagnostic_service
from app.services.onboarding_service import onboarding_service
from app.services.plan_service import plan_service

client = TestClient(app)
EE5_ID = "SYN_EE_S5_057"


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    from app.llm.client import llm_client
    monkeypatch.setenv("ADMIN_TOKEN", "")
    client.post("/api/admin/reset")
    yield
    monkeypatch.setenv("ADMIN_TOKEN", "")
    llm_client.last_error = None
    client.post("/api/admin/reset")


def test_edited_and_added_courses_appear_in_recommendations_and_unmapped_excluded():
    # 1. Edited elective appears immediately in /recommendations
    client.post(f"/api/v2/students/{EE5_ID}/select", json={})
    r_edit = client.patch("/api/admin/courses/EE3L005", json={"title": "Renamed Control Tech", "credits": 4.0})
    assert r_edit.status_code == 200
    rec = client.get(f"/api/v2/students/{EE5_ID}/recommendations").json()["data"]
    all_items = rec["recommendations"] + rec["other_eligible"]
    match = next(x for x in all_items if x["course_id"] == "EE3L005")
    assert match["title"] == "Renamed Control Tech" and match["credits"] == 4.0

    # 2. Newly added mapped course in Sem 7 elective slot appears for Sem 7 EE student
    s7_ee = next(
        s["student_id"] for s in client.get("/api/admin/students").json()["students"]
        if s["programme_id"] == "BTECH_EE" and s["current_semester"] == 7
    )
    client.post(f"/api/v2/students/{s7_ee}/select", json={})
    ev_course = {
        "course_id": "EE4L091",
        "title": "Electric Vehicle Powertrains",
        "credits": 3.0,
        "syllabus": "Battery packs, traction motors, power electronic converters for drives.",
        "prerequisites": ["EE2L003"],
        "elective_slot": "SLOT_SEM7_ELECTIVE_1",
    }
    r_add = client.post("/api/admin/courses", json=ev_course)
    assert r_add.status_code == 200 and r_add.json()["status"] == "admin_added"

    # 3. Unmapped course in the same slot is rejected / never recommended
    unm_course = {
        "course_id": "HS3L091",
        "title": "Medieval Basket Weaving",
        "credits": 2.0,
        "syllabus": "Willow reed harvesting, medieval guild basketry patterns.",
        "elective_slot": "SLOT_SEM7_ELECTIVE_1",
    }
    r_unm = client.post("/api/admin/courses", json=unm_course)
    assert r_unm.status_code == 200 and r_unm.json()["status"] == "unmapped"

    rec7 = client.get(f"/api/v2/students/{s7_ee}/recommendations").json()["data"]
    rec7_ids = {x["course_id"] for x in rec7["recommendations"] + rec7["other_eligible"]}
    assert "EE4L091" in rec7_ids
    assert "HS3L091" not in rec7_ids


def test_buddy_chat_lookup_for_newly_added_course():
    client.post(f"/api/v2/students/{EE5_ID}/select", json={})
    r_add = client.post("/api/admin/courses", json={
        "course_id": "EE4L092",
        "title": "Grid Storage Systems",
        "credits": 3.0,
        "syllabus": "Power systems grid storage and battery converters.",
        "prerequisites": ["EE2L003"],
    })
    assert r_add.status_code == 200
    chat = client.post("/api/chat", json={"student_id": EE5_ID, "message": "tell me about EE4L092"}).json()
    assert "Grid Storage Systems" in chat["response"]
    assert "EE4L092" in chat["response"]


def test_dynamic_credit_cap_rule_reflected_in_planner_and_chat():
    client.post(f"/api/v2/students/{EE5_ID}/select", json={})
    r_rule = client.patch("/api/admin/rules/RULE_SEM_CREDIT_CAP_REGULAR", json={"parameters": {"max_credits": 21.0}})
    assert r_rule.status_code == 200 and r_rule.json()["students_reprocessed"] >= 1
    assert plan_service.planner.rule_engine.regular_credit_cap() == 21.0

    chat_cap = client.post("/api/chat", json={"student_id": EE5_ID, "message": "how many credits is the credit limit?"}).json()
    assert "21" in chat_cap["response"]

    chat_overload = client.post("/api/chat", json={"student_id": EE5_ID, "message": "can I take 24 credits?"}).json()
    assert chat_overload["proposal"] is not None
    assert chat_overload["proposal"]["proposed_modifications"]["baseline_limit"] == 21.0


def test_add_and_reedit_score_without_duplication_on_bundle_reload():
    client.post(f"/api/v2/students/{EE5_ID}/select", json={})
    before_len = len(diagnostic_service.evidence_ledger.get(EE5_ID, []))
    r1 = client.patch(f"/api/admin/students/{EE5_ID}/evidence", json={
        "skill_id": "SKILL_POWER_ELECTRONICS", "source_type": "timed_quiz", "score": 62.0,
    })
    assert r1.status_code == 200
    ev_id = r1.json()["evidence_id"]
    assert len(diagnostic_service.evidence_ledger[EE5_ID]) == before_len + 1

    # Re-edit the newly added evidence row
    r2 = client.patch(f"/api/admin/students/{EE5_ID}/evidence", json={"evidence_id": ev_id, "score": 88.0})
    assert r2.status_code == 200
    assert len(diagnostic_service.evidence_ledger[EE5_ID]) == before_len + 1
    row = next(e for e in diagnostic_service.evidence_ledger[EE5_ID] if e.evidence_id == ev_id)
    assert row.score == 88.0

    # Simulate DB reload bundle where that row comes back as EV_DB_*: must not duplicate
    bundle = onboarding_service.get_bundle(EE5_ID, prefer_db=False)
    bundle["evidence"].append({
        "evidence_id": "EV_DB_99999",
        "skill_id": "SKILL_POWER_ELECTRONICS",
        "source_type": "timed_quiz",
        "score": 88.0,
        "recorded_at": "2026-12-04T10:00:00+00:00",
        "reliability_tier": "strong",
        "notes": "Added by admin",
    })
    onboarding_service.load_from_bundle(bundle)
    # Only the seeded/DB rows plus our single non-DB runtime row (in DB-off test mode) should exist, never two copies of EV_DB_99999
    db_ids = [e.evidence_id for e in diagnostic_service.evidence_ledger[EE5_ID] if e.evidence_id == "EV_DB_99999"]
    assert len(db_ids) == 1


def test_edit_course_details_and_student_interests_transcript():
    client.post(f"/api/v2/students/{EE5_ID}/select", json={})

    # Edit student name, aims, interests, and completed_courses
    r_st = client.patch(f"/api/admin/students/{EE5_ID}", json={
        "name": "Aarav Updated",
        "aims": "Build EV powertrains",
        "interests": ["Electric Vehicles", "Power Electronics"],
        "completed_courses": [{"course_id": "EE2L001", "grade": "A", "semester": 3, "is_backlog": False}],
    })
    assert r_st.status_code == 200
    st_det = client.get(f"/api/admin/students/{EE5_ID}").json()
    assert st_det["student"]["name"] == "Aarav Updated"
    assert st_det["aims"] == "Build EV powertrains"
    assert [i["topic"] for i in st_det["interests"]] == ["Electric Vehicles", "Power Electronics"]
    assert [c["course_id"] for c in st_det["transcript"]] == ["EE2L001"]

    # Edit course details: prerequisites, skill_ids, syllabus, elective_slots, offerings
    r_co = client.patch("/api/admin/courses/EE3L005", json={
        "prerequisites": ["EE2L001"],
        "skill_ids": ["SKILL_POWER_ELECTRONICS"],
        "syllabus_text": "Power electronics control and drives.",
        "elective_slots": ["SLOT_SEM5_LATERAL_2", "SLOT_SEM7_ELECTIVE_1"],
        "offerings": [{"semester_number": 5, "parity": "odd"}],
    })
    assert r_co.status_code == 200, r_co.text
    assert set(r_co.json()["changes"]) >= {"prerequisites", "skill_ids", "syllabus_text", "elective_slots", "offerings"}
    co_det = client.get("/api/admin/courses/EE3L005").json()
    assert co_det["prerequisites"] == ["EE2L001"]
    assert co_det["skill_ids"] == ["SKILL_POWER_ELECTRONICS"]
    assert "SLOT_SEM7_ELECTIVE_1" in co_det["elective_slots"]
    assert co_det["offerings"] == [{"semester_number": 5, "parity": "odd", "track": "ALL"}]
