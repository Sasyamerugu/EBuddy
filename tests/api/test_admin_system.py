"""
Admin console step 3: the re-processing log (limit, fields the System tab and CSV use) and the reset result.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
SEED_ID = "SYN_EE_S5_057"


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "")
    client.post("/api/admin/reset")
    yield
    monkeypatch.setenv("ADMIN_TOKEN", "")
    client.post("/api/admin/reset")


def test_log_default_limit_is_20():
    d = client.get("/api/admin/reprocess-log").json()
    assert d["limit"] == 20 and len(d["recent"]) <= 20
    for k in ("worker_running", "poll_seconds", "db_available", "db_queue"):
        assert k in d


@pytest.mark.parametrize("asked,expected", [(0, 1), (-5, 1), (5, 5), (60, 60), (500, 60)])
def test_log_limit_is_clamped(asked, expected):
    d = client.get("/api/admin/reprocess-log", params={"limit": asked}).json()
    assert d["limit"] == expected and len(d["recent"]) <= expected


def test_log_records_a_student_edit_newest_first():
    r = client.patch(f"/api/admin/students/{SEED_ID}", json={"cgpa": 7.1})
    assert r.status_code == 200
    e = client.get("/api/admin/reprocess-log", params={"limit": 1}).json()["recent"][0]
    assert e["kind"] == "student" and e["target"] == SEED_ID
    for k in ("at", "source", "detail", "old_version", "new_version"):
        assert k in e
    assert e["new_version"] == r.json()["reprocess"]["new_version"]


def test_log_limit_returns_the_newest_entries():
    for cgpa in (7.0, 7.2, 7.4):
        client.patch(f"/api/admin/students/{SEED_ID}", json={"cgpa": cgpa})
    full = client.get("/api/admin/reprocess-log", params={"limit": 60}).json()["recent"]
    two = client.get("/api/admin/reprocess-log", params={"limit": 2}).json()["recent"]
    assert two == full[:2]


def test_reset_returns_what_the_system_tab_shows_and_restores_the_seed():
    seed_cgpa = client.get(f"/api/admin/students/{SEED_ID}").json()["student"]["cgpa"]
    client.patch(f"/api/admin/students/{SEED_ID}", json={"cgpa": 6.1 if seed_cgpa != 6.1 else 6.2})
    r = client.post("/api/admin/reset")
    assert r.status_code == 200
    d = r.json()
    assert d["students_in_seed"] > 0 and "detail" in d["database"] and "attempted" in d["database"]
    assert client.get("/api/admin/reprocess-log", params={"limit": 1}).json()["recent"][0]["kind"] == "system"
    assert client.get(f"/api/admin/students/{SEED_ID}").json()["student"]["cgpa"] == seed_cgpa
