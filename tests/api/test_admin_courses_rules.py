"""
Admin console step 2: Courses tab (search with paging, source and status, edit validation), Rules tab
(parameter validation, re-process result) and the quiz preview used on the Students tab.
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


def _first_course():
    return client.get("/api/admin/courses", params={"limit": 1}).json()["courses"][0]


def _first_numeric_rule():
    for r in client.get("/api/admin/rules").json()["rules"]:
        for k, v in (r.get("parameters") or {}).items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return r, k, v
    pytest.skip("no numeric rule parameter in the seed")


# ----------------------------------------------------------------------------- courses: list
def test_course_list_has_source_status_and_paging():
    d = client.get("/api/admin/courses", params={"limit": 5}).json()
    assert d["count"] > 5 and len(d["courses"]) == 5 and d["offset"] == 0 and d["limit"] == 5
    c = d["courses"][0]
    for k in ("course_id", "title", "credits", "status", "department_id", "display_code", "source_id", "added_by_admin"):
        assert k in c
    assert c["source_id"] and c["added_by_admin"] is False


def test_course_list_offset_pages_do_not_overlap():
    p1 = [c["course_id"] for c in client.get("/api/admin/courses", params={"limit": 5, "offset": 0}).json()["courses"]]
    p2 = [c["course_id"] for c in client.get("/api/admin/courses", params={"limit": 5, "offset": 5}).json()["courses"]]
    assert p1 and p2 and not set(p1) & set(p2)


def test_course_list_limit_is_clamped():
    assert client.get("/api/admin/courses", params={"limit": 0}).json()["limit"] == 1
    assert client.get("/api/admin/courses", params={"limit": 10000}).json()["limit"] == 200
    assert client.get("/api/admin/courses", params={"offset": -3}).json()["offset"] == 0


def test_course_search_filters_by_code():
    c = _first_course()
    d = client.get("/api/admin/courses", params={"q": c["course_id"]}).json()
    assert any(x["course_id"] == c["course_id"] for x in d["courses"])


# ----------------------------------------------------------------------------- courses: edit
def test_course_edit_then_refetch_shows_new_values():
    c = _first_course()
    new_credits = 5.0 if c["credits"] != 5.0 else 4.0
    r = client.patch(f"/api/admin/courses/{c['course_id']}", json={"credits": new_credits, "title": "Renamed For Test"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body["changes"]) == {"credits", "title"} and isinstance(body["affected"], list)
    again = client.get("/api/admin/courses", params={"q": c["course_id"]}).json()["courses"]
    row = next(x for x in again if x["course_id"] == c["course_id"])
    assert row["credits"] == new_credits and row["title"] == "Renamed For Test"


@pytest.mark.parametrize("body", [{}, {"title": "   "}, {"title": "x"}, {"title": "y" * 201}, {"credits": 0}, {"credits": 13}])
def test_course_edit_rejects_bad_input(body):
    c = _first_course()
    r = client.patch(f"/api/admin/courses/{c['course_id']}", json=body)
    assert r.status_code == 400 and isinstance(r.json()["detail"], str)


def test_course_edit_unknown_course_is_404():
    assert client.patch("/api/admin/courses/NO_SUCH_COURSE", json={"credits": 3}).status_code == 404


def test_added_course_is_flagged_in_list():
    body = {"course_id": "EE4L991", "title": "Electric Vehicle Powertrains", "credits": 3,
            "syllabus": "electric machines, power electronics converters, battery management, motor drives"}
    assert client.post("/api/admin/courses", json=body).status_code == 200
    d = client.get("/api/admin/courses", params={"q": "EE4L991"}).json()
    row = next(x for x in d["courses"] if x["course_id"] == "EE4L991")
    assert row["added_by_admin"] is True and row["source_id"] is None


# ----------------------------------------------------------------------------- rules
def test_rule_edit_reprocesses_and_refetch_shows_new_value():
    client.get(f"/api/admin/students/{SEED_ID}")
    client.patch(f"/api/admin/students/{SEED_ID}", json={})  # builds a plan so at least one is re-processed
    rule, key, old = _first_numeric_rule()
    new = old + 1
    r = client.patch(f"/api/admin/rules/{rule['rule_id']}", json={"parameters": {key: new}})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["old_parameters"][key] == old and body["new_parameters"][key] == new
    assert body["students_reprocessed"] >= 1
    a = body["affected"][0]
    assert a["new_version"] > a["old_version"]
    again = next(x for x in client.get("/api/admin/rules").json()["rules"] if x["rule_id"] == rule["rule_id"])
    assert again["parameters"][key] == new


def test_rule_edit_rejects_unknown_parameter():
    rule, _, _ = _first_numeric_rule()
    r = client.patch(f"/api/admin/rules/{rule['rule_id']}", json={"parameters": {"no_such_param": 1}})
    assert r.status_code == 400 and "no_such_param" in r.json()["detail"]


@pytest.mark.parametrize("value", ["ten", -1, True, None])
def test_rule_edit_rejects_bad_numeric_value(value):
    rule, key, _ = _first_numeric_rule()
    r = client.patch(f"/api/admin/rules/{rule['rule_id']}", json={"parameters": {key: value}})
    assert r.status_code == 400


def test_rule_edit_rejects_empty_parameters():
    rule, _, _ = _first_numeric_rule()
    assert client.patch(f"/api/admin/rules/{rule['rule_id']}", json={"parameters": {}}).status_code == 400


def test_rule_edit_unknown_rule_is_404():
    assert client.patch("/api/admin/rules/NO_SUCH_RULE", json={"parameters": {"x": 1}}).status_code == 404


def test_rules_carry_status_and_source():
    for r in client.get("/api/admin/rules").json()["rules"]:
        assert "status" in r and "source_id" in r and "human_text" in r


# ----------------------------------------------------------------------------- quiz preview (Students tab)
def test_quiz_preview_stores_nothing():
    before = client.get(f"/api/admin/students/{SEED_ID}").json()
    r = client.post(f"/api/sim/{SEED_ID}/compare/quiz", json={"strong_score": 92, "weak_score": 28})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["stored"] is False
    for k in ("items", "credits", "practice_items", "extra_study_hours"):
        assert k in d["current_this_semester"] and k in d["strong"]["this_semester"] and k in d["weak"]["this_semester"]
    after = client.get(f"/api/admin/students/{SEED_ID}").json()
    assert len(after["evidence"]) == len(before["evidence"])
    assert after["plan_version"] == d["current_version"]


def test_quiz_preview_rejects_out_of_range_scores():
    assert client.post(f"/api/sim/{SEED_ID}/compare/quiz", json={"strong_score": 70, "weak_score": 28}).status_code == 400
    assert client.post(f"/api/sim/{SEED_ID}/compare/quiz", json={"strong_score": 92, "weak_score": 55}).status_code == 400


def test_applying_a_quiz_result_creates_a_new_version():
    d = client.post(f"/api/sim/{SEED_ID}/compare/quiz", json={}).json()
    r = client.post(f"/api/sim/{SEED_ID}/preset/weak_quiz", json={"skill_id": d["skill_id"], "score": d["weak"]["score"]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["new_version"] > body["old_version"]
    assert client.get(f"/api/admin/students/{SEED_ID}").json()["plan_version"] == body["new_version"]
