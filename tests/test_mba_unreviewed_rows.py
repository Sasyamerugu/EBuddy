"""Core to MBA: team-written rows that nobody has reviewed are shown and labelled, not silently dropped."""
from fastapi.testclient import TestClient

from app.engine.mba_planner import mba_planner_engine
from app.engine.mba_profile_audit import mba_profile_audit_engine
from app.main import app

client = TestClient(app)


def test_interview_topics_and_questions_are_listed_for_both_branches():
    for branch in ("EE", "MM"):
        data = client.get(f"/api/mba/interview/topics?branch={branch}").json()
        for key in ("topics", "branch_questions"):
            assert len(data[key]) == 4, (branch, key)
            assert all(row["reviewed"] or not row["reviewed_by"] for row in data[key])


def test_weekly_plan_and_audit_offer_profile_actions_with_review_status():
    plan = mba_planner_engine.generate_plan(student_id="X", branch="EE", current_cgpa=8.0, backlogs=0)
    actions = [w["profile_action"] for w in plan["weekly_schedule"] if w["profile_action"]]
    assert actions and all("reviewed" in a for a in actions)
    audit = mba_profile_audit_engine.evaluate_profile(student_id="X", branch="EE", cgpa=8.0, backlogs=0)
    assert audit["recommended_actions"]


def test_percentiles_outside_0_to_100_are_rejected():
    mock = {"student_id": "X", "mock_name": "m", "raw_score": 1, "percentile": 500}
    assert client.post("/api/mba/mocks/record", json=mock).status_code == 422
    assert client.post("/api/mba/replan/result", json={"student_id": "X", "actual_percentile": -1}).status_code == 422
