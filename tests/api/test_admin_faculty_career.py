"""
Admin console step 4: Faculty & papers and Career data (MBA, M.Tech). Verifying always needs a named reviewer.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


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


# ----------------------------------------------------------------------------- faculty
def test_faculty_edit_then_refetch():
    f = _first("/api/admin/faculty", "faculty")
    r = client.patch(f"/api/admin/faculty/{f['id']}", json={"takes_ug_students": "yes", "lab_name": "Test Lab"})
    assert r.status_code == 200
    again = next(x for x in client.get("/api/admin/faculty").json()["faculty"] if x["id"] == f["id"])
    assert again["takes_ug_students"] == "yes" and again["lab_name"] == "Test Lab"


@pytest.mark.parametrize("body", [{"takes_ug_students": "maybe"}, {"profile_url": "javascript:alert(1)"}])
def test_faculty_edit_rejects_bad_values(body):
    f = _first("/api/admin/faculty", "faculty")
    r = client.patch(f"/api/admin/faculty/{f['id']}", json=body)
    assert r.status_code == 400 and isinstance(r.json()["detail"], str)


def test_faculty_department_filter():
    f = _first("/api/admin/faculty", "faculty")
    d = client.get("/api/admin/faculty", params={"department": f["department"]}).json()
    assert d["count"] >= 1 and all(x["department"].upper() == f["department"].upper() for x in d["faculty"])


# ----------------------------------------------------------------------------- papers
def test_papers_paging_and_total():
    d = client.get("/api/admin/papers", params={"limit": 2}).json()
    assert d["limit"] == 2 and d["offset"] == 0 and d["count"] == len(d["papers"]) <= 2 and d["total"] >= d["count"]
    if d["total"] > 2:
        nxt = client.get("/api/admin/papers", params={"limit": 2, "offset": 2}).json()
        assert {p["id"] for p in nxt["papers"]}.isdisjoint({p["id"] for p in d["papers"]})


def test_papers_limit_is_clamped():
    assert client.get("/api/admin/papers", params={"limit": 0}).json()["limit"] == 1
    assert client.get("/api/admin/papers", params={"limit": 999}).json()["limit"] == 100


# ----------------------------------------------------------------------------- MBA programmes
def test_mba_programme_verify_requires_reviewer_name():
    p = _first("/api/admin/mba/programmes", "programmes")
    url = f"/api/admin/mba/programmes/{p['id']}"
    assert client.patch(url, json={"verified": True}).status_code == 400
    assert client.patch(url, json={"verified": True, "verified_by": "  "}).status_code == 400
    assert client.patch(url, json={"verified": True, "verified_by": "x"}).status_code == 400
    assert client.patch(url, json={"verified": True, "verified_by": "y" * 121}).status_code == 400
    r = client.patch(url, json={"verified": True, "verified_by": "  Dr. Rao  "})
    assert r.status_code == 200
    again = next(x for x in client.get("/api/admin/mba/programmes").json()["programmes"] if x["id"] == p["id"])
    assert again["verified"] is True and again["verified_by"] == "Dr. Rao"


def test_mba_programme_reverify_after_unverify_still_needs_a_name():
    p = _first("/api/admin/mba/programmes", "programmes")
    url = f"/api/admin/mba/programmes/{p['id']}"
    assert client.patch(url, json={"verified": True, "verified_by": "Dr. Rao"}).status_code == 200
    assert client.patch(url, json={"verified": False}).status_code == 200
    assert client.patch(url, json={"verified": True}).status_code == 400


def test_mba_programme_field_edit_then_refetch():
    p = _first("/api/admin/mba/programmes", "programmes")
    assert client.patch(f"/api/admin/mba/programmes/{p['id']}", json={"fees": "INR 25 lakh"}).status_code == 200
    again = next(x for x in client.get("/api/admin/mba/programmes").json()["programmes"] if x["id"] == p["id"])
    assert again["fees"] == "INR 25 lakh"


# ----------------------------------------------------------------------------- MBA admission stats
def test_mba_stat_verify_requires_name_and_rejects_negative_cutoff():
    s = _first("/api/admin/mba/admission_stats", "admission_stats")
    url = f"/api/admin/mba/admission_stats/{s['programme_id']}/{s['category']}"
    assert client.patch(url, json={"verified": True}).status_code == 400
    assert client.patch(url, json={"cutoff_value": -1}).status_code == 400
    assert client.patch(url, json={"verified": True, "verified_by": "Ms. Iyer", "cutoff_value": 95.5}).status_code == 200
    again = next(x for x in client.get("/api/admin/mba/admission_stats").json()["admission_stats"]
                 if x["programme_id"] == s["programme_id"] and x["category"] == s["category"])
    assert again["verified"] is True and again["verified_by"] == "Ms. Iyer" and again["cutoff_value"] == 95.5


def test_mba_practice_items_list():
    d = client.get("/api/admin/mba/practice_items").json()
    assert d["count"] == len(d["practice_items"])


# ----------------------------------------------------------------------------- M.Tech
def test_mtech_programme_verify_and_unverify():
    p = _first("/api/admin/mtech/programmes", "programmes")
    url = f"/api/admin/mtech/programmes/{p['id']}"
    assert client.patch(url, json={"verified_by": "x"}).status_code == 400
    r = client.patch(url, json={"verified_by": "Prof. Sen"})
    assert r.status_code == 200 and "reprocessed_students_count" in r.json()
    row = next(x for x in client.get("/api/admin/mtech/programmes").json()["programmes"] if x["id"] == p["id"])
    assert row["verified"] is True and row["verified_by"] == "Prof. Sen"
    assert client.patch(url, json={"verified_by": ""}).status_code == 200
    row = next(x for x in client.get("/api/admin/mtech/programmes").json()["programmes"] if x["id"] == p["id"])
    assert row["verified"] is False


def test_mtech_programme_rejects_negative_fees():
    p = _first("/api/admin/mtech/programmes", "programmes")
    assert client.patch(f"/api/admin/mtech/programmes/{p['id']}", json={"fees": -10}).status_code == 400


def test_exam_cycle_verify_and_field_edit():
    c = _first("/api/admin/mtech/exam-cycles", "cycles")
    url = f"/api/admin/mtech/exam-cycles/{c['id']}"
    assert client.patch(url, json={"fee": -1}).status_code == 400
    assert client.patch(url, json={"verified_by": " "}).status_code == 200  # blank un-verifies
    assert client.patch(url, json={"verified_by": "Prof. Sen", "fee": 1800}).status_code == 200
    row = next(x for x in client.get("/api/admin/mtech/exam-cycles").json()["cycles"] if x["id"] == c["id"])
    assert row["verified"] is True and row["verified_by"] == "Prof. Sen" and row["fee"] == 1800


@pytest.mark.parametrize("path", ["/api/admin/mba/programmes/NOPE", "/api/admin/mtech/programmes/NOPE",
                                  "/api/admin/mtech/exam-cycles/NOPE", "/api/admin/faculty/NOPE",
                                  "/api/admin/mba/admission_stats/NOPE/GEN"])
def test_unknown_rows_are_404(path):
    assert client.patch(path, json={}).status_code == 404
