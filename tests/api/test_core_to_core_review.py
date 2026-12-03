"""
Core-to-Core research route: written work counts only after a named mentor scores it; self-checks never count.
"""
from fastapi.testclient import TestClient

from app.main import app
from app.kb.core_to_core_repo import core_kb_repo
from app.services.core_progress_service import core_progress_service

client = TestClient(app)
SID = "CONF_STU_EE_POWER_01"


def setup_function(_):
    core_progress_service.clear_all()
    client.post(f"/api/v2/students/{SID}/select", json={})


def test_taster_submission_is_not_auto_graded():
    task = client.get(f"/api/student/{SID}/taster-tasks").json()["tasks"][0]
    long_text = " ".join(["word"] * 40)  # used to be "graded" 85% for being longer than 15 words
    r = client.post(f"/api/student/{SID}/taster-tasks/submit", json={"task_id": task["id"], "submission_text": long_text}).json()
    assert r["status"] == "awaiting_review" and r["score"] is None
    gate = client.get(f"/api/student/{SID}/readiness-gate").json()
    assert gate["taster_tasks_completed"] == 0


def test_review_requires_a_named_reviewer_and_then_counts():
    tasks = client.get(f"/api/student/{SID}/taster-tasks").json()["tasks"][:2]
    subs = [client.post(f"/api/student/{SID}/taster-tasks/submit", json={"task_id": t["id"], "submission_text": "an answer"}).json() for t in tasks]
    url = f"/api/admin/students/{SID}/core-submissions/{subs[0]['submission_id']}"
    assert client.patch(url, json={"score": 80, "reviewer": ""}).status_code == 422
    assert client.patch(url, json={"score": 140, "reviewer": "Dr. Mentor"}).status_code == 422
    for s in subs:
        assert client.patch(f"/api/admin/students/{SID}/core-submissions/{s['submission_id']}",
                            json={"score": 75, "reviewer": "Dr. Mentor"}).status_code == 200
    gate = client.get(f"/api/student/{SID}/readiness-gate").json()
    assert gate["taster_tasks_completed"] == 2 and gate["taster_tasks_met"] is True


def test_paper_self_check_uses_its_own_key_and_never_counts():
    q = client.get(f"/api/student/{SID}/paper/PAPER_EE_001").json()["comprehension_quiz"]
    keys = {x["question_id"]: x["correct_option"] for x in q}
    assert set(keys.values()) != {"A"}  # the key used to be "A" for every question
    all_a = client.post(f"/api/student/{SID}/paper/PAPER_EE_001/quiz", json={"answers": {k: "A" for k in keys}}).json()
    right = client.post(f"/api/student/{SID}/paper/PAPER_EE_001/quiz", json={"answers": keys}).json()
    assert all_a["score"] < 100 and right["score"] == 100 and right["counts_towards_gate"] is False
    assert client.post(f"/api/student/{SID}/paper/PAPER_EE_001/quiz", json={"answers": {"QUIZ_FAKE": "A"}}).status_code == 422
    assert client.get(f"/api/student/{SID}/readiness-gate").json()["paper_summary_met"] is False


def test_default_research_areas_exist_for_both_branches():
    for sid in (SID, "CONF_STU_MME_PROCESS_01"):
        client.post(f"/api/v2/students/{sid}/select", json={})
        areas = client.get(f"/api/student/{sid}/research-areas").json()
        assert areas["default_area_id"] in core_kb_repo.research_areas
        assert client.get(f"/api/student/{sid}/readiness-gate").json()["area_id"] == areas["default_area_id"]
