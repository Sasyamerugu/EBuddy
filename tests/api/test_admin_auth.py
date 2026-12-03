"""
Admin token: with ADMIN_TOKEN set, every admin route (reads and writes, new console and older admin page)
needs the X-Admin-Token header; the token-required flag is always reachable and never leaks the token.
With ADMIN_TOKEN empty (the default) everything stays open exactly as before.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
SEED_ID = "SYN_EE_S5_057"
TOKEN = "s3cret-token"
GOOD = {"X-Admin-Token": TOKEN}

# Admin reads used by the console's structure, Overview and Students tabs, plus the older admin page.
ADMIN_READS = [
    "/api/admin/overview",
    "/api/admin/stats",
    "/api/admin/students",
    f"/api/admin/students/{SEED_ID}",
    "/api/admin/rules",
    "/api/admin/reprocess-log",
    "/api/admin/status",
    "/api/admin/tables",
    "/api/admin/tables/kb.course",
]
# Writes: (method, path, body)
ADMIN_WRITES = [
    ("patch", f"/api/admin/students/{SEED_ID}", {"cgpa": 7.5}),
    ("patch", f"/api/admin/students/{SEED_ID}/evidence", {"skill_id": "NO_SUCH_SKILL", "score": 50}),
    ("post", f"/api/admin/students/{SEED_ID}/reprocess", {"reason": "auth test"}),
    ("post", "/api/admin/reset", {}),
    ("post", "/api/admin/reload-seed", {}),
]


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "")
    client.post("/api/admin/reset")
    yield
    monkeypatch.setenv("ADMIN_TOKEN", "")
    client.post("/api/admin/reset")


def _call(method, path, body, headers=None):
    return getattr(client, method)(path, json=body, headers=headers or {})


# ----------------------------------------------------------------------------- token configured
@pytest.mark.parametrize("path", ADMIN_READS)
def test_admin_reads_need_token_when_configured(monkeypatch, path):
    monkeypatch.setenv("ADMIN_TOKEN", TOKEN)
    assert client.get(path).status_code == 401
    assert client.get(path, headers={"X-Admin-Token": "wrong"}).status_code == 401
    r = client.get(path, headers=GOOD)
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("method,path,body", ADMIN_WRITES)
def test_admin_writes_need_token_when_configured(monkeypatch, method, path, body):
    monkeypatch.setenv("ADMIN_TOKEN", TOKEN)
    assert _call(method, path, body).status_code == 401
    assert _call(method, path, body, {"X-Admin-Token": "wrong"}).status_code == 401
    # past the token check: whatever the endpoint answers, it is not an auth failure
    if path.endswith("/reprocess"):
        client.get(f"/api/admin/students/{SEED_ID}", headers=GOOD)  # loads the profile, as the console does
    r = _call(method, path, body, GOOD)
    assert r.status_code != 401, r.text
    assert r.status_code < 500, r.text


def test_401_says_what_to_send(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", TOKEN)
    r = client.get("/api/admin/students")
    assert r.status_code == 401 and "X-Admin-Token" in r.json()["detail"]


def test_student_endpoints_do_not_need_the_admin_token(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", TOKEN)
    assert client.get(f"/api/v2/students/{SEED_ID}/overview").status_code == 200
    assert client.get("/api/v2/goals").status_code == 200


# ----------------------------------------------------------------------------- token-required flag
def test_token_flag_reachable_without_token_and_never_leaks_it(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", TOKEN)
    r = client.get("/api/auth/admin-status")
    assert r.status_code == 200
    assert r.json() == {"token_required": True}
    assert TOKEN not in r.text


def test_token_flag_false_when_no_token():
    r = client.get("/api/auth/admin-status")
    assert r.status_code == 200 and r.json() == {"token_required": False}


def test_token_flag_ignores_whitespace_only_token(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "   ")
    assert client.get("/api/auth/admin-status").json() == {"token_required": False}
    assert client.get("/api/admin/students").status_code == 200


# ----------------------------------------------------------------------------- no token: behaviour unchanged
@pytest.mark.parametrize("path", ADMIN_READS)
def test_admin_reads_open_when_no_token(path):
    assert client.get(path).status_code == 200


def test_admin_writes_open_when_no_token():
    r = client.patch(f"/api/admin/students/{SEED_ID}", json={"cgpa": 7.5})
    assert r.status_code == 200
    rep = r.json()["reprocess"]
    assert rep["new_version"] > rep["old_version"]
    assert client.post("/api/admin/reload-seed").status_code == 200


# ----------------------------------------------------------------------------- Students tab data
def test_student_list_carries_the_columns_the_console_shows():
    d = client.get("/api/admin/students").json()
    assert d["count"] == len(d["students"]) > 0
    row = next(r for r in d["students"] if r["student_id"] == SEED_ID)
    for k in ("name", "programme_id", "current_semester", "cgpa", "backlogs", "goal_id", "plan_version", "loaded"):
        assert k in row


def test_edit_then_refetch_shows_new_plan_version():
    before = client.get(f"/api/admin/students/{SEED_ID}").json()["plan_version"]
    r = client.patch(f"/api/admin/students/{SEED_ID}", json={"cgpa": 6.9})
    assert r.status_code == 200
    after = client.get(f"/api/admin/students/{SEED_ID}").json()
    assert after["student"]["cgpa"] == 6.9
    assert after["plan_version"] == r.json()["reprocess"]["new_version"] > (before or 0)
    row = next(x for x in client.get("/api/admin/students").json()["students"] if x["student_id"] == SEED_ID)
    assert row["cgpa"] == 6.9 and row["plan_version"] == after["plan_version"]


def test_manual_rerun_stores_the_reason_as_a_new_version():
    client.get(f"/api/admin/students/{SEED_ID}")
    before = client.get(f"/api/admin/students/{SEED_ID}").json()["plan_version"]
    r = client.post(f"/api/admin/students/{SEED_ID}/reprocess", json={"reason": "checked by staff"})
    assert r.status_code == 200
    upd = r.json()["plan_update"]
    assert upd["new_version"] > (before or 0)
    assert client.get(f"/api/admin/students/{SEED_ID}").json()["plan_version"] == upd["new_version"]
