"""MBA quizzes: bank integrity, no answer leaks while open, and solutions for every question after submit."""
import csv
import json
import os

from fastapi.testclient import TestClient

from app.engine.mba_quiz import is_correct
from app.kb.mba_quiz_repo import mba_quiz_repo as repo
from app.main import app
from app.services.diagnostic_service import diagnostic_service

client = TestClient(app)
SID, OTHER = "SYN_EE_S4_046", "SYN_EE_S1_012"
QUIZ = "mba-qz-dilr"
SEED = os.path.join("data", "seed", "mba")


def _keys(quiz_id):
    return {q["id"]: q["answer"] for q in repo.questions[quiz_id]}


def _start(student=SID, quiz=QUIZ):
    r = client.post(f"/api/mba/quiz/{student}/{quiz}/start")
    assert r.status_code == 200, r.text
    return r.json()


def _submit(attempt, answers, student=SID):
    return client.post(f"/api/mba/quiz/{student}/attempts/{attempt['attempt_id']}/submit", json={"answers": answers})


def test_bank_is_complete_and_well_formed():
    assert len(repo.quizzes) == 6 and all(len(qs) == 10 for qs in repo.questions.values())
    rows = [q for qs in repo.questions.values() for q in qs]
    assert len({q["id"] for q in rows}) == 60
    assert len({q["stem"] + q["context"] for q in rows}) == 60  # no duplicated question
    for q in rows:
        assert q["solution"].strip() and q["stem"].strip(), q["id"]
        assert q["source_type"] == "ai_drafted" and q["reviewed"] == "FALSE" and not q["reviewed_by"], q["id"]
        if q["type"] == "mcq":
            opts = [q[f"option_{c}"] for c in "abcd"]
            assert all(opts) and len(set(opts)) == 4 and q["answer"] in "ABCD", q["id"]
        else:
            assert not any(q[f"option_{c}"] for c in "abcd") and is_correct(q, q["answer"]), q["id"]
    letters = [q["answer"] for q in rows if q["type"] == "mcq"]
    assert max(letters.count(c) for c in "ABCD") / len(letters) <= 0.35  # no letter dominates


def test_no_answer_or_solution_while_the_quiz_is_open():
    attempt = _start()
    raw = json.dumps(attempt).lower()
    assert '"solution"' not in raw and '"answer"' not in raw and '"correct' not in raw
    assert len(attempt["questions"]) == 10
    again = client.get(f"/api/mba/quiz/{SID}/attempts/{attempt['attempt_id']}").json()
    assert again["status"] == "in_progress" and '"solution"' not in json.dumps(again)


def test_perfect_score_and_every_solution_is_shown():
    attempt = _start()
    result = _submit(attempt, _keys(QUIZ)).json()
    assert (result["score"], result["total"], result["percent"]) == (10, 10, 100.0)
    assert [q["status"] for q in result["review"]] == ["correct"] * 10
    assert all(q["solution"] and q["correct_answer"] for q in result["review"])


def test_solutions_are_shown_for_wrong_and_unanswered_questions_too():
    attempt = _start()
    qs = repo.questions[QUIZ]
    answers = {qs[0]["id"]: "99999", qs[1]["id"]: "Z"}  # wrong, wrong; the other eight are left blank
    result = _submit(attempt, answers).json()
    assert (result["correct"], result["wrong"], result["skipped"]) == (0, 2, 8)
    assert len(result["review"]) == 10 and all(q["solution"] and q["correct_answer"] for q in result["review"])
    assert {q["status"] for q in result["review"]} == {"wrong", "skipped"}


def test_resubmitting_does_not_grade_twice_and_evidence_is_recorded_once():
    before = len([e for e in diagnostic_service.evidence_ledger.get(SID, []) if "MBA quiz" in (e.notes or "")])
    attempt = _start()
    first = _submit(attempt, _keys(QUIZ)).json()
    second = _submit(attempt, {}).json()  # a late, empty resubmission must not change the result
    assert second["score"] == first["score"] == 10
    ledger = [e for e in diagnostic_service.evidence_ledger.get(SID, []) if "MBA quiz" in (e.notes or "")]
    assert len(ledger) == before + 1  # one skill (DILR) in this quiz, recorded once despite the resubmission
    new = ledger[-1]
    assert new.source_type == "topic_test" and new.reliability_tier == "medium" and new.score == 100.0
    assert not (new.notes or "").startswith("Diagnostic item")


def test_access_rules():
    attempt = _start()
    assert client.get(f"/api/mba/quiz/{OTHER}/attempts/{attempt['attempt_id']}").status_code == 403
    assert _submit(attempt, {}, student=OTHER).status_code == 403
    assert _submit(attempt, {"NOT-A-QUESTION": "A"}).status_code == 400
    assert client.post(f"/api/mba/quiz/{SID}/nope/start").status_code == 404
    assert client.get("/api/mba/quiz/NO_SUCH_STUDENT").status_code == 404
    too_many = {f"x{i}": "A" for i in range(61)}
    assert _submit(attempt, too_many).status_code == 422


def test_answer_forms_and_history():
    q = {"type": "numeric", "answer": "72"}
    assert all(is_correct(q, g) for g in ("72", " 72.0 ", "Rs 72", "72%"))
    assert not any(is_correct(q, g) for g in ("", "seventy", "71.9", "nan"))
    mcq = {"type": "mcq", "answer": "C"}
    assert is_correct(mcq, "c") and not is_correct(mcq, "AC") and not is_correct(mcq, "")
    hist = client.get(f"/api/mba/quiz/{SID}/history").json()["attempts"]
    assert hist and {"score", "total", "percent", "quiz_id", "submitted_at"} <= set(hist[0])
    listing = {x["id"]: x for x in client.get(f"/api/mba/quiz/{SID}").json()["quizzes"]}
    assert listing[QUIZ]["attempts"] >= 1 and listing[QUIZ]["best_percent"] == 100.0
