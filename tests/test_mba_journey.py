"""The rebuilt Core to MBA flow: timing from the semester, official-source data, and the minimum-percentile comparison."""
from datetime import date

from fastapi.testclient import TestClient

from app.engine.mba_journey import mba_journey_engine as engine
from app.kb.core_to_mba_repo import core_to_mba_repo as repo
from app.main import app

TODAY = date(2026, 12, 3)
client = TestClient(app)


def test_semester_decides_which_cat_is_yours():
    assert [engine.graduation_year(s, TODAY) for s in (1, 3, 5, 7, 8)] == [2030, 2029, 2028, 2027, 2027]
    assert engine.graduation_year(6, date(2027, 3, 1)) == 2028  # even semester, before July
    assert [engine.journey(s, TODAY)["stage"] for s in (7, 5, 3)] == ["this_cycle", "prepare", "early"]


def test_final_year_student_is_told_what_closes_now():
    j = engine.journey(7, TODAY)
    assert any("XAT 2027: registration closes" in s and "3 days left" in s for s in j["steps"])
    assert not any("Indian School of Business" in s for s in j["steps"])  # needs work experience
    assert all(e["date"] >= TODAY.isoformat() for e in j["upcoming"])


def test_past_dates_drop_out():
    j = engine.journey(7, date(2027, 2, 1))
    assert not any("XAT 2027: registration closes" == e["label"] for e in j["upcoming"])


def test_every_fact_row_has_a_source_and_none_claims_to_be_checked():
    rows = [*repo.exams.values(), *repo.exam_cycles, *repo.exam_sections, *repo.institutions.values(),
            *repo.programmes.values(), *repo.admission_stats]
    assert rows
    for r in rows:
        assert r.source_url.startswith("https://"), r
        assert r.verified is False and not r.verified_by, r


def test_cat_sections_add_up():
    assert sum(int(s.questions) for s in repo.exam_sections if s.exam_id == "MBA-EX-CAT") == 68


def test_comparison_against_published_minimums():
    def status(**scores):
        data = client.post("/api/mba/colleges", json={"category": "GEN", **scores}).json()
        return {p["id"]: p["status"] for p in data["programmes"]}
    got = status(overall=92, varc=82, dilr=84, qa=90)
    assert got["MBA-PG-IIMA"] == "below" and got["MBA-PG-IIMC"] == "meets" and got["MBA-PG-IIMI"] == "meets"
    assert got["MBA-PG-FMS"] == "no_minimum"
    assert status()["MBA-PG-IIMA"] == "incomplete"
    assert client.post("/api/mba/colleges", json={"overall": 101}).status_code == 422


def test_routes_answer():
    assert client.get("/api/mba/journey?semester=7&as_of=2026-12-03").json()["stage"] == "this_cycle"
    assert client.get("/api/mba/journey?semester=9").status_code == 422
    exams = {e["id"]: e for e in client.get("/api/mba/exams").json()["exams"]}
    assert exams["MBA-EX-XAT"]["cycle"]["reg_close"] == "2026-12-06"
    assert exams["MBA-EX-GMAT"]["cycle"] is None  # nothing could be read from the official site
    res = client.get("/api/mba/resources").json()
    assert res["count"] >= 20
    assert {"QA", "VARC", "WAT & PI", "Official exams"}.issubset(set(res["categories"]))
    assert len(res["learning_methods"]) == 8
