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
    import uuid
    from app.services.onboarding_service import onboarding_service
    sid = f"STU_FLOW_{uuid.uuid4().hex[:8]}"

    r_onboard = client.post("/api/student/onboard", json={
        "student_id": sid,
        "name": "Diagnostic Flow Student",
        "programme_id": "BTECH_EE",
        "current_semester": 5,
        "cgpa": 8.5,
        "goal_id": "GOAL_EE_CORE_POWER",
    })
    assert r_onboard.status_code == 200

    try:
        _run_diagnostic_endpoints_flow(sid)
    finally:
        onboarding_service.repository.delete_student(sid)


def _run_diagnostic_endpoints_flow(sid: str):
    # 1. Start diagnostic
    r_start = client.post("/api/diagnostic/start", json={"student_id": sid, "goal_id": "GOAL_EE_CORE_POWER"})
    assert r_start.status_code == 200
    data_start = r_start.json()
    assert "session_id" in data_start
    assert "resumed" in data_start
    assert data_start["status"] in ("active", "completed", "abandoned")
    assert "progress" in data_start
    assert "answered" in data_start["progress"]
    assert "max_items" in data_start["progress"]
    session_id = data_start["session_id"]
    assert data_start["question"] is not None
    q = data_start["question"]
    assert "answer_key" not in q
    assert "correct_answer" not in q
    assert "solution" not in q

    # 2. GET /api/diagnostic/next (idempotent read)
    r_next1 = client.get(f"/api/diagnostic/next?session_id={session_id}&student_id={sid}")
    assert r_next1.status_code == 200
    next_data1 = r_next1.json()
    assert next_data1["status"] in ("active", "completed", "abandoned")
    assert "progress" in next_data1
    assert "question" in next_data1
    r_next2 = client.get(f"/api/diagnostic/next?session_id={session_id}&student_id={sid}")
    assert r_next2.status_code == 200
    assert r_next1.json()["question"]["exercise_id"] == r_next2.json()["question"]["exercise_id"]

    curr_ex_id = r_next1.json()["question"]["exercise_id"]

    # 2b. Empty answer -> 422
    r_empty = client.post("/api/diagnostic/answer", json={
        "student_id": sid,
        "session_id": session_id,
        "exercise_id": curr_ex_id,
        "answer": ""
    })
    assert r_empty.status_code == 422
    assert "empty_answer" in str(r_empty.json())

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
    assert "is_correct" in ans_data
    assert "score" in ans_data
    assert "item_status" in ans_data
    assert ans_data["status"] in ("active", "completed", "abandoned")
    assert "next_question" in ans_data
    assert "progress" in ans_data
    assert "answered" in ans_data["progress"]
    assert "max_items" in ans_data["progress"]

    # 7. Standard error: duplicate answer -> 409
    r_dup = client.post("/api/diagnostic/answer", json={
        "student_id": sid,
        "session_id": session_id,
        "exercise_id": curr_ex_id,
        "answer": "B"
    })
    assert r_dup.status_code == 409
    assert "already_answered" in r_dup.json()["detail"] or "not_current_exercise" in r_dup.json()["detail"]

    # 8. Review while active -> 409
    r_rev_active = client.get(f"/api/diagnostic/{session_id}/review?student_id={sid}")
    assert r_rev_active.status_code == 409
    assert "session_not_active" in r_rev_active.json()["detail"]

    # 9. Review ownership mismatch -> 404
    r_rev_mismatch = client.get(f"/api/diagnostic/{session_id}/review?student_id=DIFFERENT_USER")
    assert r_rev_mismatch.status_code == 404


def test_deleted_legacy_diagnostic_routes_return_404():
    """Verify that all deleted legacy diagnostic endpoints return HTTP 404 Not Found."""
    sid = "CONF_STU_EE_POWER_01"
    assert client.get(f"/api/diagnostic/{sid}/next").status_code == 404
    assert client.post(f"/api/diagnostic/{sid}/answer", json={"exercise_id": "EX_01", "student_answer": "A"}).status_code == 404
    assert client.get(f"/api/student/{sid}/diagnostic/next").status_code == 404
    assert client.post(f"/api/student/{sid}/diagnostic/answer", json={"exercise_id": "EX_01", "answer": "A"}).status_code == 404
    assert client.get(f"/api/student/{sid}/diagnostic").status_code == 404
    assert client.post(f"/api/student/{sid}/diagnostic", json={"answers": {}}).status_code == 404

