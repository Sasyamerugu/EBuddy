"""
Admin console step 5: Core reviews. Cross-student review queue (GET /api/admin/core-submissions) and the
mentor review (PATCH /api/admin/students/{id}/core-submissions/{submission_id}) with a named reviewer.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
SID_A = "SYN_EE_S5_057"
SID_B = "CONF_STU_EE_POWER_01"
TOKEN = "s3cret-token"


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "")
    client.post("/api/admin/reset")
    yield
    monkeypatch.setenv("ADMIN_TOKEN", "")
    client.post("/api/admin/reset")


def _submit_taster(sid, text="I measured the transformer losses and compared them with the model."):
    tasks = client.get(f"/api/student/{sid}/taster-tasks").json().get("tasks") or []
    if not tasks:
        pytest.skip(f"no taster task for {sid}")
    r = client.post(f"/api/student/{sid}/taster-tasks/submit", json={"task_id": tasks[0]["id"], "submission_text": text})
    assert r.status_code == 200, r.text
    body = r.json()
    return body.get("submission_id") or body["submission"]["submission_id"]


def _submit_summary(sid):
    papers = client.get("/api/admin/papers", params={"limit": 1}).json()["papers"]
    if not papers:
        pytest.skip("no papers in the seed")
    r = client.post(f"/api/student/{sid}/paper/{papers[0]['id']}/summary",
                    json={"summary_text": "The paper proposes a control method and validates it on a test feeder."})
    assert r.status_code == 200, r.text
    return r.json()["submission_id"]


def _queue(status="awaiting_review", **params):
    r = client.get("/api/admin/core-submissions", params={"status": status, **params})
    assert r.status_code == 200, r.text
    return r.json()


# ----------------------------------------------------------------------------- queue
def test_queue_empty_after_reset():
    d = _queue()
    assert d["count"] == 0 and d["pending"] == 0 and d["submissions"] == []


def test_queue_lists_submissions_from_several_students():
    a = _submit_taster(SID_A)
    b = _submit_summary(SID_B)
    d = _queue()
    ids = {s["submission_id"] for s in d["submissions"]}
    assert {a, b} <= ids and d["pending"] == d["count"] == 2
    row = next(s for s in d["submissions"] if s["submission_id"] == a)
    for k in ("student_id", "student_name", "kind", "title", "text", "word_count", "status", "submitted_at"):
        assert k in row
    assert row["student_id"] == SID_A and row["status"] == "awaiting_review"


def test_queue_student_filter():
    _submit_taster(SID_A)
    _submit_summary(SID_B)
    d = _queue(student_id=SID_B)
    assert d["count"] == 1 and all(s["student_id"] == SID_B for s in d["submissions"]) and d["pending"] == 1


def test_queue_rejects_unknown_status():
    assert client.get("/api/admin/core-submissions", params={"status": "maybe"}).status_code == 400


def test_queue_needs_token_when_configured(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", TOKEN)
    assert client.get("/api/admin/core-submissions").status_code == 401
    assert client.get("/api/admin/core-submissions", headers={"X-Admin-Token": TOKEN}).status_code == 200


# ----------------------------------------------------------------------------- review
def test_review_moves_submission_from_pending_to_reviewed():
    sub = _submit_taster(SID_A)
    r = client.patch(f"/api/admin/students/{SID_A}/core-submissions/{sub}",
                     json={"score": 82, "reviewer": "  Dr. Rao  ", "note": "  Clear method.  "})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "reviewed" and body["score"] == 82 and body["reviewer"] == "Dr. Rao" and body["review_note"] == "Clear method."
    assert _queue()["pending"] == 0
    rev = _queue("reviewed")["submissions"]
    assert rev[0]["submission_id"] == sub and rev[0]["reviewed_at"]
    # the student's own view (list_for) sees the same review
    prog = client.get(f"/api/student/{SID_A}/core-progress").json()
    assert "Dr. Rao" in str(prog)


@pytest.mark.parametrize("body", [
    {"score": 50, "reviewer": "x"},
    {"score": 50, "reviewer": "   x   "},
    {"score": 50, "reviewer": "y" * 121},
    {"score": 50},
    {"score": -1, "reviewer": "Dr. Rao"},
    {"score": 101, "reviewer": "Dr. Rao"},
    {"score": 50, "reviewer": "Dr. Rao", "note": "n" * 1001},
])
def test_review_rejects_bad_input(body):
    sub = _submit_taster(SID_A)
    r = client.patch(f"/api/admin/students/{SID_A}/core-submissions/{sub}", json=body)
    assert r.status_code in (400, 422)
    assert _queue()["pending"] == 1


def test_review_unknown_submission_is_404():
    assert client.patch(f"/api/admin/students/{SID_A}/core-submissions/SUB_NOPE",
                        json={"score": 50, "reviewer": "Dr. Rao"}).status_code == 404


def test_rereview_replaces_score_and_reviewer():
    sub = _submit_taster(SID_A)
    url = f"/api/admin/students/{SID_A}/core-submissions/{sub}"
    assert client.patch(url, json={"score": 40, "reviewer": "Dr. Rao"}).status_code == 200
    assert client.patch(url, json={"score": 90, "reviewer": "Ms. Iyer"}).status_code == 200
    row = next(s for s in _queue("all")["submissions"] if s["submission_id"] == sub)
    assert row["score"] == 90 and row["reviewer"] == "Ms. Iyer"


def test_reset_clears_the_queue():
    _submit_taster(SID_A)
    assert _queue()["pending"] == 1
    client.post("/api/admin/reset")
    assert _queue("all")["count"] == 0
