"""Admin 'new course': processed on its own, tagged or UNMAPPED (never silent), affected plans rebuilt, reset restores."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.plan_service import plan_service

client = TestClient(app)
EV = {"course_id": "EE4L091", "title": "Electric Vehicle Powertrains", "credits": 3,
      "syllabus": "Battery packs and battery management, traction motors, power electronic converters for drives, "
                  "charging infrastructure and grid integration.",
      "prerequisites": ["EE2L003"], "elective_slot": "SLOT_SEM7_ELECTIVE_1"}
MUSIC = {"course_id": "HS3L091", "title": "Indian Classical Music Appreciation", "credits": 2,
         "syllabus": "Ragas, talas, Hindustani and Carnatic traditions, listening practice."}


@pytest.fixture(autouse=True)
def _clean():
    client.post("/api/admin/reset")
    yield
    client.post("/api/admin/reset")


def test_mapped_course_is_tagged_linked_and_replans_only_affected_students():
    client.post("/api/v2/students/CONF_STU_EE_POWER_01/select", json={})
    r = client.post("/api/admin/courses", json=EV)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "admin_added"
    skills = {s["skill_id"] for s in d["skills"]}
    assert "SKILL_POWER_ELECTRONICS" in skills and all(s["matched_words"] for s in d["skills"])
    planner = plan_service.planner
    assert "EE4L091" in planner.slot_options["SLOT_SEM7_ELECTIVE_1"]
    assert planner.rule_engine.prereqs["EE4L091"] == {"EE2L003"}
    assert d["embedding"]["dimensions"] == 768 and d["embedding"]["updated"] == ["EE4L091"]
    assert d["students_reprocessed"] >= 1 and all(a["validation_passed"] for a in d["affected"])


def test_course_that_fits_no_skill_is_unmapped_and_never_recommended():
    d = client.post("/api/admin/courses", json=MUSIC).json()
    assert d["status"] == "unmapped" and d["skills"] == [] and "UNMAPPED" in d["message"]
    assert "HS3L091" not in plan_service.planner.course_skills
    assert [u["course_id"] for u in client.get("/api/admin/courses/added").json()["unmapped"]] == ["HS3L091"]


def test_admin_can_extend_the_taxonomy_instead():
    d = client.post("/api/admin/courses", json={**MUSIC, "new_skill": {"name": "Music Appreciation", "domain": "Humanities"}}).json()
    assert d["status"] == "admin_added"
    assert [s["skill_id"] for s in d["skills"]] == ["SKILL_MUSIC_APPRECIATION"]
    assert plan_service.planner.skill_names["SKILL_MUSIC_APPRECIATION"] == "Music Appreciation"


@pytest.mark.parametrize("bad, words", [
    ({**EV, "course_id": "EE2L003"}, "already"),
    ({**EV, "prerequisites": ["ZZ1L000"]}, "Unknown prerequisite"),
    ({**EV, "elective_slot": "NO_SUCH_SLOT"}, "Unknown elective slot"),
    ({**EV, "course_id": "bad id"}, "course_id must"),
    ({**EV, "credits": 0}, "credits"),
])
def test_invalid_requests_are_refused_with_a_reason(bad, words):
    r = client.post("/api/admin/courses", json=bad)
    assert r.status_code == 400 and words in r.json()["detail"]


def test_reset_removes_added_courses_and_skills():
    client.post("/api/admin/courses", json=EV)
    client.post("/api/admin/courses", json={**MUSIC, "new_skill": {"name": "Music Appreciation"}})
    client.post("/api/admin/reset")
    planner = plan_service.planner
    assert "EE4L091" not in planner.course_info and "EE4L091" not in planner.slot_options["SLOT_SEM7_ELECTIVE_1"]
    assert "SKILL_MUSIC_APPRECIATION" not in planner.skill_names
    assert "EE4L091" not in planner.rule_engine.prereqs
    assert client.get("/api/admin/courses/added").json()["added"] == []


def test_preview_does_not_add_anything():
    d = client.post("/api/admin/courses/tag-preview", json=EV).json()
    assert d["skills"] and "EE4L091" not in plan_service.planner.course_info
