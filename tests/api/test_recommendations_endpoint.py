"""The student-aware course-recommender endpoint fills its request from the profile and stays rule-based offline."""
from fastapi.testclient import TestClient

from app.main import app
from app.recommender.kb import get_courses

client = TestClient(app)


def test_recommendations_use_the_student_profile_and_known_courses():
    sid = "CONF_STU_EE_EDGE_BACKLOG"
    client.post(f"/api/v2/students/{sid}/select", json={})
    r = client.get(f"/api/v2/students/{sid}/recommendations", params={"query": "signal processing"}).json()
    assert r["inputs"]["branch"] == "EE" and r["inputs"]["backlogs"], "backlogs come from the profile"
    assert r["llm_used"] is False and r["answer"]  # offline in tests: fixed template
    known = set(get_courses()["course_id"])
    d = r["data"]
    for c in d["recommendations"] + d["other_eligible"] + d["future_options"]:
        assert c["course_id"] in known
    cb = d["credit_budget"]
    assert cb["core_credits"] + cb["headroom"] == cb["limit"]


def test_unknown_student_is_404():
    assert client.get("/api/v2/students/NOPE_404/recommendations").status_code == 404
