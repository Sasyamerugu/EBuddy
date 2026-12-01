"""
Accuracy rules carried over from updating-model into the full-upgrade engine (mix-of-features branch).
"""
import pytest
from fastapi.testclient import TestClient

from app.contracts.kb import Exercise
from app.engine.diagnostic import AdaptiveDiagnostic
from app.engine.grader import Grader, EmptyAnswerError
from app.engine.mastery import MasteryEvaluator
from app.engine.mba_diagnostic import MBADiagnosticEngine
from app.kb.mba_items import practice_items_as_exercises


def _mcq(eid, skill, diff):
    return Exercise(exercise_id=eid, skill_id=skill, title=eid, question_text="Q " * 10, exercise_type="mcq",
                    options=["A: a", "B: b", "C: c", "D: d"], correct_answer="A: a", difficulty_0_100=diff)


def test_selection_covers_every_candidate_skill_before_repeating():
    bank = [_mcq(f"S1_{i}", "SKILL_ONE", 50) for i in range(5)] + [_mcq("S2_0", "SKILL_TWO", 90)]
    d = AdaptiveDiagnostic(item_bank=bank)
    first = d.select_next_item(["SKILL_ONE", "SKILL_TWO"], [])
    answers = [{"exercise_id": first.exercise_id, "skill_id": first.skill_id, "is_correct": True, "difficulty": 50}]
    second = d.select_next_item(["SKILL_ONE", "SKILL_TWO"], answers)
    assert {first.skill_id, second.skill_id} == {"SKILL_ONE", "SKILL_TWO"}


def test_selection_is_deterministic():
    bank = [_mcq(f"S1_{i}", "SKILL_ONE", 50) for i in range(6)]
    picks = {AdaptiveDiagnostic(item_bank=bank).select_next_item(["SKILL_ONE"], []).exercise_id for _ in range(5)}
    assert len(picks) == 1


def test_early_stop_requires_skill_coverage():
    d = AdaptiveDiagnostic(item_bank=[])
    answers = [{"exercise_id": f"E{i}", "skill_id": "SKILL_ONE", "is_correct": True, "difficulty": 50} for i in range(6)]
    assert d.is_complete(answers, required_skills=["SKILL_ONE", "SKILL_TWO"]) is False
    assert d.is_complete(answers + [dict(answers[0], skill_id="SKILL_TWO")] * 2, required_skills=["SKILL_ONE", "SKILL_TWO"]) is True


def test_tita_items_are_exact_and_blank_answers_rejected():
    num = next(e for e in AdaptiveDiagnostic().item_bank if e.exercise_id.startswith("MBA_") and e.exercise_type == "numeric")
    assert num.tolerance == 0
    g = Grader()
    assert g.grade_answer(num, num.correct_answer)["is_correct"] is True
    assert g.grade_answer(num, str(float(num.correct_answer) + 0.1))["is_correct"] is False
    with pytest.raises(EmptyAnswerError):
        g.grade_answer(num, "   ")


def test_completed_means_threshold_met_not_evidence_count():
    from datetime import datetime, timezone
    from app.contracts.goal import Goal, MasteryCriteria
    from app.contracts.student import EvidenceItem
    now = datetime.now(timezone.utc)
    ev = [EvidenceItem(evidence_id=f"E{i}", student_id="S", skill_id="SKILL_X", source_type="self_declaration",
                       score=95.0, recorded_at=now) for i in range(5)]
    goal = Goal(goal_id="G", name="G", category="career", description="", source_id="T")
    crit = MasteryCriteria(criteria_id="C", goal_id="G", criteria={"min_skill_level": 75.0}, source_id="T")
    res = MasteryEvaluator().evaluate_mastery("S", goal, crit, ev)
    assert res["is_completed"] is False and res["status"] == "in_progress"


def test_mba_items_balanced_and_unreviewed():
    ex = practice_items_as_exercises()
    letters = [e["answer_key"]["correct_option"] for e in ex if e["kind"] == "mcq"]
    assert max(letters.count(l) for l in "ABCD") / len(letters) <= 0.40
    assert all(e["status"] == "draft_for_review" for e in ex)


def test_mba_diagnostic_grades_strictly_reveals_nothing_and_claims_no_percentile():
    eng = MBADiagnosticEngine()
    s = eng.start_diagnostic("CONF_STU_EE_POWER_01")
    sid, q = s["session_id"], s["next_question"]
    assert s["item_status"] == "draft_for_review"
    with pytest.raises(EmptyAnswerError):
        eng.submit_answer(sid, q["id"], " ")
    other = next(i for i in eng.repo.practice_items if i != q["id"])
    with pytest.raises(ValueError):
        eng.submit_answer(sid, other, "1")             # a real item, but not the served one
    res = eng.submit_answer(sid, q["id"], "A")
    while not res.get("total_questions_taken"):
        assert "explanation" not in str(res.get("last_result", {}))
        nq = res["next_question"]
        res = eng.submit_answer(sid, nq["id"], "A" if nq["option_a"] else "0")
    assert res["estimated_percentile_band"] is None and "mocks" in res["percentile_note"]


def test_blank_diagnostic_answer_is_422_and_item_stays_answerable():
    from app.main import app
    client = TestClient(app)
    sid = "CONF_STU_EE_POWER_01"
    nxt = client.get(f"/api/student/{sid}/diagnostic/next").json()
    if nxt.get("complete"):
        pytest.skip("diagnostic already complete for this profile")
    eid = nxt["exercise"]["exercise_id"]
    r = client.post(f"/api/student/{sid}/diagnostic/answer", json={"exercise_id": eid, "student_answer": "  "})
    assert r.status_code == 422
    r2 = client.post(f"/api/student/{sid}/diagnostic/answer", json={"exercise_id": eid, "student_answer": "A"})
    assert r2.status_code == 200


def test_mba_diagnostic_final_report_is_flagged_completed():
    eng = MBADiagnosticEngine()
    s = eng.start_diagnostic("CONF_STU_EE_POWER_01")
    sid, q, res = s["session_id"], s["next_question"], None
    for _ in range(20):
        res = eng.submit_answer(sid, q["id"], "A" if q["option_a"] else "0")
        if res.get("completed"):
            break
        q = res["next_question"]
    assert res["completed"] is True and "section_breakdown" in res


def test_mba_indicative_range_is_ordered_for_weak_results():
    eng = MBADiagnosticEngine()
    s = eng.start_diagnostic("CONF_STU_EE_POWER_01")
    sid, q, res = s["session_id"], s["next_question"], None
    for _ in range(20):
        res = eng.submit_answer(sid, q["id"], "Z" if q["option_a"] else "999999")  # always wrong
        if res.get("completed"):
            break
        q = res["next_question"]
    lo, hi = [float(x) for x in res["indicative_level_range"].split(" (")[0].split(" - ")]
    assert 0.0 <= lo <= hi <= 100.0
