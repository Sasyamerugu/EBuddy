"""The sign-up flow: earlier courses to tick, a free student id, and a new profile with a plan and remembered learning style."""
from fastapi.testclient import TestClient

from app.main import app
from app.services.roadmap_orchestrator import roadmap_orchestrator
from app.services.chat_memory import StudentMemory

client = TestClient(app)


def test_earlier_courses_lists_compulsory_courses_before_the_current_semester():
    d = client.get("/api/v2/programmes/BTECH_EE/earlier-courses?semester=5").json()
    sems = [s["semester"] for s in d["semesters"]]
    assert sems == [1, 2, 3, 4]
    codes = [c["course_id"] for s in d["semesters"] for c in s["courses"]]
    assert "EE2L001" in codes and len(codes) == len(set(codes))
    assert all(c["title"] for s in d["semesters"] for c in s["courses"])
    assert client.get("/api/v2/programmes/BTECH_EE/earlier-courses?semester=1").json()["semesters"] == []
    assert client.get("/api/v2/programmes/BTECH_XX/earlier-courses?semester=3").status_code == 400


def test_student_id_availability():
    assert client.get("/api/v2/students/CONF_STU_EE_POWER_01/available").json()["available"] is False
    assert client.get("/api/v2/students/STU_NOBODY_ZZ99/available").json()["available"] is True


def test_sign_up_creates_profile_plan_backlog_and_remembered_style():
    earlier = client.get("/api/v2/programmes/BTECH_EE/earlier-courses?semester=5").json()
    all_codes = [c["course_id"] for s in earlier["semesters"] for c in s["courses"]]
    not_passed = "EE2L001"
    r = client.post("/api/v2/students", json={
        "student_id": "STU_SIGNUP_T1", "name": "Riya Test", "programme_id": "BTECH_EE", "current_semester": 5,
        "cgpa": 7.6, "backlogs": 1, "goal_id": "GOAL_TRACK_DA", "weekly_hours_cap": 14, "credit_cap": None,
        "interests": ["data"], "aims": "Interested in data", "learning_style": "video",
        "completed_course_ids": [c for c in all_codes if c != not_passed]})
    assert r.status_code == 200, r.text
    ov = r.json()
    assert ov["student_id"] == "STU_SIGNUP_T1" and ov["goal_id"] == "GOAL_TRACK_DA"

    plan = client.get("/api/v2/students/STU_SIGNUP_T1/plan").json()
    planned = [c["course_id"] for s in plan["semesters"] for c in s["courses"]]
    assert not_passed in planned, "the course not passed yet is planned as a backlog"

    mem = StudentMemory.parse(roadmap_orchestrator._load_memory_summary("STU_SIGNUP_T1"))
    assert mem.preferences["learning_style"]["value"] == "video"
    chat = client.post("/api/student/STU_SIGNUP_T1/chat", json={"message": "what do you remember about me?"}).json()
    assert "prefer video lectures" in chat["response"]

    # the same id cannot be taken twice
    assert client.post("/api/v2/students", json={"student_id": "STU_SIGNUP_T1", "name": "X", "programme_id": "BTECH_EE",
                                                 "current_semester": 1, "goal_id": "GOAL_EE_CORE_POWER"}).status_code == 409


def test_first_semester_sign_up_needs_no_record():
    r = client.post("/api/v2/students", json={"student_id": "STU_SIGNUP_T2", "name": "First Year", "programme_id": "BTECH_MM",
                                              "current_semester": 1, "goal_id": "GOAL_MM_PROCESS_ENGINEER", "weekly_hours_cap": 10})
    assert r.status_code == 200, r.text
    assert client.get("/api/v2/students/STU_SIGNUP_T2/plan").json()["semesters"]
