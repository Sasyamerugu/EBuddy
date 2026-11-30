"""
Test API Endpoints for Diagnostic Flow (Item 1b-3).

Tests:
- POST /api/diagnostic/start
- GET /api/diagnostic/next?session_id=...&student_id=...
- POST /api/diagnostic/answer
- Standard errors (404 session_not_found, 404 exercise_not_found, 409 not_current_exercise, 409 already_answered)
- QuestionPayload has no answer key leaks
"""

import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_api_diagnostic_endpoints_flow():
    sid = "CONF_STU_EE_POWER_01"

    # 1. Start diagnostic
    r_start = client.post("/api/diagnostic/start", json={"student_id": sid, "goal_id": "GOAL_EE_CORE_POWER"})
    assert r_start.status_code == 200
    data_start = r_start.json()
    assert "session_id" in data_start
    session_id = data_start["session_id"]
    assert data_start["current_question"] is not None
    q = data_start["current_question"]
    assert "answer_key" not in q
    assert "correct_answer" not in q
    assert "solution" not in q

    # 2. GET /api/diagnostic/next (idempotent read)
    r_next1 = client.get(f"/api/diagnostic/next?session_id={session_id}&student_id={sid}")
    assert r_next1.status_code == 200
    r_next2 = client.get(f"/api/diagnostic/next?session_id={session_id}&student_id={sid}")
    assert r_next2.status_code == 200
    assert r_next1.json()["current_question"]["exercise_id"] == r_next2.json()["current_question"]["exercise_id"]

    curr_ex_id = r_next1.json()["current_question"]["exercise_id"]

    # 3. Standard error: non-current exercise -> 409
    other_ex_id = "EX_EE_CIRC_002" if curr_ex_id != "EX_EE_CIRC_002" else "EX_EE_CIRC_001"
    r_wrong_ex = client.post("/api/diagnostic/answer", json={
        "student_id": sid,
        "session_id": session_id,
        "exercise_id": other_ex_id,
        "answer": "A"
    })
    assert r_wrong_ex.status_code == 409
    assert "not_current_exercise" in r_wrong_ex.json()["detail"]

    # 4. Standard error: unknown exercise -> 404
    r_unknown = client.post("/api/diagnostic/answer", json={
        "student_id": sid,
        "session_id": session_id,
        "exercise_id": "NONEXISTENT_999",
        "answer": "A"
    })
    assert r_unknown.status_code == 404
    assert "exercise_not_found" in r_unknown.json()["detail"]

    # 5. Standard error: mismatched ownership -> 404
    r_mismatch = client.get(f"/api/diagnostic/next?session_id={session_id}&student_id=DIFFERENT_STU_99")
    assert r_mismatch.status_code == 404

    # 6. Submit correct answer
    r_ans = client.post("/api/diagnostic/answer", json={
        "student_id": sid,
        "session_id": session_id,
        "exercise_id": curr_ex_id,
        "answer": "A"
    })
    assert r_ans.status_code == 200
    ans_data = r_ans.json()
    assert "correct" in ans_data
    assert "score" in ans_data
    assert "next_question" in ans_data
    assert "mastery_update" in ans_data

    # 7. Standard error: duplicate answer -> 409
    r_dup = client.post("/api/diagnostic/answer", json={
        "student_id": sid,
        "session_id": session_id,
        "exercise_id": curr_ex_id,
        "answer": "B"
    })
    assert r_dup.status_code == 409
    assert "already_answered" in r_dup.json()["detail"] or "not_current_exercise" in r_dup.json()["detail"]
