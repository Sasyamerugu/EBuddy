"""
verified_at on MBA programmes, MBA admission stats, M.Tech programmes and exam cycles (server-set only),
and reset undoing faculty, MBA and M.Tech edits.
"""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
FAKE = "1999-01-01T00:00:00+00:00"


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "")
    client.post("/api/admin/reset")
    yield
    monkeypatch.setenv("ADMIN_TOKEN", "")
    client.post("/api/admin/reset")


def _first(path, key):
    rows = client.get(path).json()[key]
    if not rows:
        pytest.skip(f"no rows at {path}")
    return rows[0]


def _recent(ts):
    t = datetime.fromisoformat(ts)
    return abs((datetime.now(timezone.utc) - t).total_seconds()) < 300


# Each set: how to list, find a row, and verify / un-verify it through the existing PATCH endpoints.
def _mba_prog():
    p = _first("/api/admin/mba/programmes", "programmes")
    url = f"/api/admin/mba/programmes/{p['id']}"
    get = lambda: next(x for x in client.get("/api/admin/mba/programmes").json()["programmes"] if x["id"] == p["id"])
    return url, get, {"verified": True}, {"verified": False}, {"fees": "INR 1 lakh"}


def _mba_stat():
    s = _first("/api/admin/mba/admission_stats", "admission_stats")
    url = f"/api/admin/mba/admission_stats/{s['programme_id']}/{s['category']}"
    get = lambda: next(x for x in client.get("/api/admin/mba/admission_stats").json()["admission_stats"]
                       if x["programme_id"] == s["programme_id"] and x["category"] == s["category"])
    return url, get, {"verified": True}, {"verified": False}, {"cutoff_value": 12.5}


def _mtech_prog():
    p = _first("/api/admin/mtech/programmes", "programmes")
    url = f"/api/admin/mtech/programmes/{p['id']}"
    get = lambda: next(x for x in client.get("/api/admin/mtech/programmes").json()["programmes"] if x["id"] == p["id"])
    return url, get, {}, {"verified_by": ""}, {"fees": 12345.0}


def _cycle():
    c = _first("/api/admin/mtech/exam-cycles", "cycles")
    url = f"/api/admin/mtech/exam-cycles/{c['id']}"
    get = lambda: next(x for x in client.get("/api/admin/mtech/exam-cycles").json()["cycles"] if x["id"] == c["id"])
    return url, get, {}, {"verified_by": ""}, {"fee": 4321.0}


SETS = pytest.mark.parametrize("make", [_mba_prog, _mba_stat, _mtech_prog, _cycle],
                               ids=["mba_programme", "mba_admission_stat", "mtech_programme", "exam_cycle"])


# ----------------------------------------------------------------------------- verified_at
@SETS
def test_verified_at_set_on_verify_and_client_value_ignored(make):
    url, get, verify, unverify, _ = make()
    assert client.patch(url, json=unverify).status_code == 200
    r = client.patch(url, json={**verify, "verified_by": "Dr. Rao", "verified_at": FAKE})
    assert r.status_code == 200, r.text
    row = get()
    assert row["verified"] is True and row["verified_by"] == "Dr. Rao"
    assert row["verified_at"] and row["verified_at"] != FAKE and _recent(row["verified_at"])


@SETS
def test_verified_at_cleared_on_unverify(make):
    url, get, verify, unverify, _ = make()
    assert client.patch(url, json={**verify, "verified_by": "Dr. Rao"}).status_code == 200
    assert get()["verified_at"]
    assert client.patch(url, json=unverify).status_code == 200
    row = get()
    assert row["verified"] is False and row["verified_at"] is None


@SETS
def test_verified_at_unchanged_by_other_edits(make):
    url, get, verify, _, other = make()
    assert client.patch(url, json={**verify, "verified_by": "Dr. Rao"}).status_code == 200
    stamped = get()["verified_at"]
    assert client.patch(url, json={**other, "verified_at": FAKE}).status_code == 200
    assert get()["verified_at"] == stamped


@SETS
def test_verified_at_restamped_for_a_new_reviewer(make, monkeypatch):
    url, get, verify, unverify, _ = make()
    assert client.patch(url, json=unverify).status_code == 200
    assert client.patch(url, json={**verify, "verified_by": "Dr. Rao"}).status_code == 200
    import app.api.admin as admin_mod
    later = datetime(2030, 1, 1, tzinfo=timezone.utc)

    class _Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return later
    monkeypatch.setattr(admin_mod, "datetime", _Clock)
    assert client.patch(url, json={**verify, "verified_by": "Ms. Iyer"}).status_code == 200
    assert get()["verified_at"].startswith("2030-01-01")


# ----------------------------------------------------------------------------- reset undoes these edits
def test_reset_restores_faculty_mba_and_mtech_rows():
    f = _first("/api/admin/faculty", "faculty")
    fac_get = lambda: next(x for x in client.get("/api/admin/faculty").json()["faculty"] if x["id"] == f["id"])
    sets = [make() for make in (_mba_prog, _mba_stat, _mtech_prog, _cycle)]
    originals = [get() for _, get, _, _, _ in sets]
    fac_orig = fac_get()

    assert client.patch(f"/api/admin/faculty/{f['id']}", json={"lab_name": "Edited Lab For Reset Test"}).status_code == 200
    for url, get, verify, _, other in sets:
        assert client.patch(url, json=other).status_code == 200
        assert client.patch(url, json={**verify, "verified_by": "Reset Tester"}).status_code == 200
        assert get()["verified_by"] == "Reset Tester"
    assert fac_get()["lab_name"] == "Edited Lab For Reset Test"

    assert client.post("/api/admin/reset").status_code == 200

    assert fac_get() == fac_orig
    for (_, get, _, _, _), orig in zip(sets, originals):
        assert get() == orig


def test_reset_keeps_row_counts():
    before = {k: client.get(p).json()["count"] for k, p in [
        ("faculty", "/api/admin/faculty"), ("mba", "/api/admin/mba/programmes"),
        ("stats", "/api/admin/mba/admission_stats"), ("mtech", "/api/admin/mtech/programmes"),
        ("cycles", "/api/admin/mtech/exam-cycles")]}
    client.post("/api/admin/reset")
    client.post("/api/admin/reset")
    after = {k: client.get(p).json()["count"] for k, p in [
        ("faculty", "/api/admin/faculty"), ("mba", "/api/admin/mba/programmes"),
        ("stats", "/api/admin/mba/admission_stats"), ("mtech", "/api/admin/mtech/programmes"),
        ("cycles", "/api/admin/mtech/exam-cycles")]}
    assert after == before
