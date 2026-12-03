"""The plan page's "what if I had more time?" slider: the preview stores nothing; saving makes a new plan version."""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
SID = "SYN_EE_S7_033"


def _version():
    return client.get(f"/api/v2/students/{SID}/plan").json()["version"]


def test_preview_changes_nothing_and_more_hours_never_fit_fewer_steps():
    client.post(f"/api/v2/students/{SID}/select")
    v = _version()
    low = client.post(f"/api/v2/students/{SID}/preview/weekly-hours", json={"weekly_hours": 6}).json()
    high = client.post(f"/api/v2/students/{SID}/preview/weekly-hours", json={"weekly_hours": 60}).json()
    assert _version() == v, "a preview must not create a plan version"
    assert low["weekly_hours"] == 6 and high["weekly_hours"] == 60
    assert high["steps_fit"] >= low["steps_fit"]
    assert all({"phase_id", "name", "status", "done"} <= set(x) for x in high["schedule"])


def test_hours_out_of_range_are_refused():
    for bad in (0, 81, -5):
        assert client.post(f"/api/v2/students/{SID}/preview/weekly-hours", json={"weekly_hours": bad}).status_code == 400
        assert client.post(f"/api/v2/students/{SID}/weekly-hours", json={"weekly_hours": bad}).status_code == 400


def test_saving_hours_makes_a_new_version_with_a_plain_reason():
    client.post(f"/api/v2/students/{SID}/select")
    v = _version()
    r = client.post(f"/api/v2/students/{SID}/weekly-hours", json={"weekly_hours": 20}).json()
    assert r["version"] == v + 1
    assert "You set your weekly study time to 20 h." in r["what_changed_and_why"]
