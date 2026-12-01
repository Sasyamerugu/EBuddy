"""
Core-to-M.Tech student API: values come from the student's profile and logged mocks; missing evidence is never
reported as met, and excluded programmes say why.
"""
from fastapi.testclient import TestClient

from app.main import app
from app.services.mtech_progress_service import mtech_progress_service

client = TestClient(app)
SID = "CONF_STU_EE_POWER_01"


def setup_function(_):
    mtech_progress_service.clear_all()
    client.post(f"/api/v2/students/{SID}/select", json={})


def test_no_mocks_no_band_and_readiness_not_claimed():
    d = client.get(f"/api/student/{SID}/mtech").json()
    assert d["score_band"] is None and d["shortlist"] is None and "at least 2" in d["score_band_note"]
    statuses = {c["criterion"]: c["status"] for c in d["readiness"]["checklist"]}
    assert statuses["No core syllabus topic below mastery 0.60"] == "NOT_ASSESSED"
    assert statuses["Conceptual mistake rate strictly below 30%"] == "NOT_ASSESSED"
    assert d["readiness"]["is_ready"] is False
    assert "SAMPLE" in d["data_note"]


def test_weeks_to_exam_come_from_the_published_date():
    d = client.get(f"/api/student/{SID}/mtech").json()
    assert "first exam day" in d["weeks_basis"] and d["weeks_remaining"] >= 1


def test_two_mocks_give_a_band_and_a_shortlist():
    for score in (610, 655):
        r = client.post(f"/api/student/{SID}/mtech/mocks", json={"score": score, "concept_mistakes": 1, "other_mistakes": 4})
    d = r.json()
    assert d["score_band"]["min_score"] < d["score_band"]["max_score"] and d["shortlist"] is not None
    assert client.post(f"/api/student/{SID}/mtech/mocks", json={"score": 1500}).status_code == 422


def test_backlog_exclusions_are_explained():
    sid = "CONF_STU_EE_EDGE_BACKLOG"
    client.post(f"/api/v2/students/{sid}/select", json={})
    ex = client.get(f"/api/student/{sid}/mtech").json()["excluded_programmes"]
    assert ex and all("backlog" in e["reason"].lower() for e in ex)


def test_first_year_student_is_eligible_later():
    sid = "SYN_EE_S1_053"
    client.post(f"/api/v2/students/{sid}/select", json={})
    assert client.get(f"/api/student/{sid}/mtech").json()["eligibility"]["status"] == "eligible_later"
