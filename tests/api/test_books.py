"""Learn & practise books: syllabus textbooks per course and the Institute books matched to the goal; no holdings claims."""
from fastapi.testclient import TestClient

from app.main import app
from app.kb.textbooks_repo import syllabus_books, _split_books

client = TestClient(app)


def test_split_handles_numbered_lists_dashes_and_cross_references():
    assert _split_books("1. A. Author, “Book One,” Pub, 2006. 2. B. Author, “Book Two,” 4th Ed., Pub") == [
        "A. Author, “Book One,” Pub, 2006", "B. Author, “Book Two,” 4th Ed., Pub"]
    assert _split_books("—") == [] and _split_books("(See Text Books - source gives one combined list)") == []


def test_ee_student_gets_syllabus_books_for_courses():
    sid = "CONF_STU_EE_POWER_01"
    client.post(f"/api/v2/students/{sid}/select", json={})
    d = client.get(f"/api/v2/students/{sid}/books").json()
    assert any(r["textbooks"] for r in d["this_semester"])
    for r in d["this_semester"] + d["for_your_goal"]:
        src = syllabus_books().get(r["course_code"].upper())
        assert r["textbooks"] == (src["textbooks"] if src else [])   # straight from the syllabus source, nothing invented
    assert all(r["goal_skills"] for r in d["for_your_goal"])
    assert "no record" in d["library_note"].lower()


def test_institute_books_are_only_books_or_chapters_with_matched_words():
    sid = "CONF_STU_EE_POWER_01"
    d = client.get(f"/api/v2/students/{sid}/books").json()
    assert all(b["document_type"] in ("Book", "Book Chapter") and b["matched_words"] for b in d["written_at_institute"])


def test_mme_student_sees_the_coverage_note():
    sid = "CONF_STU_MME_PROCESS_01"
    client.post(f"/api/v2/students/{sid}/select", json={})
    assert client.get(f"/api/v2/students/{sid}/books").json()["coverage_note"]
