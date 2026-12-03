"""AI/ML resource quizzes: one quiz per resource card, answers hidden until graded, graded by option text."""
import csv
import os
import random

from fastapi.testclient import TestClient

from app.main import app
from app.kb.aiml_quiz_repo import AimlQuizRepo

client = TestClient(app)
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA = os.path.join(ROOT, "aiml", "data")


def _rows(name):
    with open(os.path.join(DATA, name), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _answer_key(rid):
    return {q["question_uid"]: q["correct_option_text"] for q in _rows("01_quiz_questions.csv") if q["resource_id"] == rid}


def test_index_lists_every_resource_with_its_question_count():
    idx = client.get("/api/v2/quizzes").json()["resources"]
    expected = {r["resource_id"]: int(r["n_questions"]) for r in _rows("02_topics_resources.csv")}
    assert len(idx) == 55
    assert set(idx) == set(expected)
    for rid, n in expected.items():
        assert idx[rid]["n_questions"] == n, rid
        assert idx[rid]["title"]


def test_quiz_ids_match_the_track_resources_shown_on_learn_cards():
    track = _rows_from(os.path.join(ROOT, "aiml", "output", "curriculum", "02_phase_resources.csv"))
    assert set(client.get("/api/v2/quizzes").json()["resources"]) <= {r["resource_id"] for r in track}


def _rows_from(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def test_quiz_payload_has_all_questions_and_no_answers():
    q = client.get("/api/v2/quizzes/AIML-001").json()
    assert q["title"] == "Kaggle Learn: Python & Pandas Micro-Courses"
    assert q["n_questions"] == len(q["questions"]) == 8
    assert q["level_mix"] == {"Easy": 3, "Medium": 4, "Hard": 1}
    assert q["pass_bands"] == {"proceed_min_pct": 80.0, "revise_min_pct": 60.0}
    for item in q["questions"]:
        assert set(item) == {"question_uid", "q_number", "level", "question", "options"}
        assert len(item["options"]) == 4
    flat = repr(q)
    assert "correct_option_text" not in flat and "correct_letter" not in flat and "explanation" not in flat


def test_grading_is_by_option_text_in_any_order():
    key = _answer_key("AIML-001")
    q = client.get("/api/v2/quizzes/AIML-001").json()
    for item in q["questions"]:          # shuffled order on screen must not matter
        random.shuffle(item["options"])
        assert key[item["question_uid"]] in item["options"]

    full = client.post("/api/v2/quizzes/AIML-001/grade", json={"answers": key}).json()
    assert (full["score"], full["total"], full["percent"], full["band"]) == (8, 8, 100.0, "mastered")
    assert full["message"].startswith("Mastered")
    assert all(r["correct"] and r["explanation"] for r in full["results"])

    wrong = {uid: next(o for o in it["options"] if o != key[uid]) for it in q["questions"] for uid in [it["question_uid"]]}
    none = client.post("/api/v2/quizzes/AIML-001/grade", json={"answers": wrong}).json()
    assert (none["score"], none["band"]) == (0, "retry")

    uids = list(key)
    six = {u: (key[u] if i < 6 else wrong[u]) for i, u in enumerate(uids)}
    mid = client.post("/api/v2/quizzes/AIML-001/grade", json={"answers": six}).json()
    assert (mid["score"], mid["percent"], mid["band"]) == (6, 75.0, "revise")


def test_unanswered_questions_count_as_wrong():
    r = client.post("/api/v2/quizzes/AIML-002/grade", json={"answers": {}}).json()
    assert r["score"] == 0 and r["answered"] == 0 and r["band"] == "retry"


def test_unknown_resource_is_a_plain_404():
    for res in (client.get("/api/v2/quizzes/NOT-A-RESOURCE"), client.post("/api/v2/quizzes/NOT-A-RESOURCE/grade", json={"answers": {}})):
        assert res.status_code == 404
        assert res.json()["detail"] == "There is no quiz for this resource."


def test_missing_files_give_an_empty_bank(tmp_path):
    repo = AimlQuizRepo(data_dir=str(tmp_path))
    assert repo.index() == {} and repo.quiz("AIML-001") is None and repo.grade("AIML-001", {}) is None


def test_quiz_page_and_card_link_are_served():
    page = client.get("/app/quiz.html")
    assert page.status_code == 200 and "./src/quiz.js" in page.text
    learn_js = client.get("/app/src/screens/learn.js").text
    assert "quiz.html?resource=" in learn_js and 'target="_blank"' in learn_js


def test_no_quiz_shows_the_institute_name():
    # some source rows carry it; what is served must say "the Institute" (pattern split so this file stays clean)
    import re
    pat = re.compile("bhu" + "banes?h?war|i" + "it[ _-]?bbs|o" + "disha|\bbb" + "sr\b", re.I)
    for rid in client.get("/api/v2/quizzes").json()["resources"]:
        quiz = client.get(f"/api/v2/quizzes/{rid}").json()
        graded = client.post(f"/api/v2/quizzes/{rid}/grade", json={"answers": {}}).json()
        assert not pat.search(repr(quiz) + repr(graded)), rid
