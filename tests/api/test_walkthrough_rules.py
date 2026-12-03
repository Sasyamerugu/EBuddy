"""
Planning and scoring rules tightened after the end-to-end walkthrough:

1. An optional minor course never pushes the current semester over the credit cap or the weekly-hours budget;
   it is offered instead, and the student can add it anyway.
2. Under a tight weekly-hours cap, a catch-up block shown as "do this first" keeps some study time.
3. One correct quiz or diagnostic answer cannot prove a skill; single answers count together (average of >= 3).
"""
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.main import app
from app.contracts.student import EvidenceItem
from app.engine.mastery import timed_results, MIN_SINGLE_ANSWERS

client = TestClient(app)
SID = "CONF_STU_EE_POWER_01"  # Sem 5, CGPA 8.2 (minor-eligible), 12 h/week, a circuit-analysis catch-up block


def current_semester(sid=SID):
    plan = client.get(f"/api/v2/students/{sid}/plan").json()
    return plan, next(s for s in plan["semesters"] if s["is_current"])


def test_optional_minor_is_offered_not_planned_when_it_breaks_a_limit():
    client.post(f"/api/v2/students/{SID}/replan")
    plan, cur = current_semester()
    assert cur["credits"] <= 26.0
    assert "CS6L001" not in [c["course_id"] for c in cur["courses"]]
    offer = [p for p in plan["proposals"] if p["proposal_id"] == "PROP_OPTIONAL_MINOR_CS6L001"]
    assert offer and "kept out of the plan" in offer[0]["reason"]


def test_student_can_add_the_optional_minor_anyway():
    client.post(f"/api/v2/students/{SID}/replan")
    r = client.post(f"/api/v2/students/{SID}/options/CS6L001/accept")
    assert r.status_code == 200, r.text
    _, cur = current_semester()
    assert "CS6L001" in [c["course_id"] for c in cur["courses"]]
    # only courses that are actually on offer can be accepted
    assert client.post(f"/api/v2/students/{SID}/options/EE3L004/accept").status_code == 400
    # undo for the other tests
    from app.services.onboarding_service import onboarding_service
    onboarding_service.set_constraint(SID, "include_courses", None)
    client.post(f"/api/v2/students/{SID}/replan")


def test_catch_up_keeps_hours_under_a_tight_cap():
    client.post(f"/api/v2/students/{SID}/replan")
    plan, cur = current_semester()
    assert cur["remediation"], "this student has a catch-up block"
    assert all((it["prep_hours_weekly"] or 0) > 0 for it in cur["remediation"])
    total = sum((it["prep_hours_weekly"] or 0) for k in ("courses", "remediation", "practice", "goal_items") for it in cur[k])
    assert total <= 12.0 + 1e-6, "the student's weekly cap still holds"


def ev(score, notes=None, source="diagnostic"):
    return EvidenceItem(evidence_id=f"E{score}{notes}", student_id="S", skill_id="SK", source_type=source, score=score,
                        recorded_at=datetime.now(timezone.utc), notes=notes)


def test_single_answers_count_only_together():
    assert timed_results([ev(100, "Diagnostic item Q1")]) == []
    assert timed_results([ev(100, "Track question T1", "quiz"), ev(100, "Diagnostic item Q2")]) == []
    three = [ev(100, "Diagnostic item Q1"), ev(0, "Diagnostic item Q2"), ev(100, "Diagnostic item Q3")]
    assert len(three) == MIN_SINGLE_ANSWERS and timed_results(three) == [66.7]
    # whole tests (seeded session results, timed quizzes) count as before
    assert timed_results([ev(66.2, "Adaptive diagnostic (onboarding)"), ev(81, None, "timed_quiz")]) == [66.2, 81]


def test_one_correct_diagnostic_answer_does_not_prove_a_skill():
    from app.services.diagnostic_service import diagnostic_service
    from app.services.mastery_service import mastery_service
    sid = "CONF_STU_EE_POWER_02"
    client.post(f"/api/v2/students/{sid}/select")
    skills = lambda: {s["skill_id"]: s for s in mastery_service.check_mastery(sid)["proficiency"]["skills"]}  # noqa: E731
    before = skills()
    target = next(k for k, v in before.items() if v["status"] != "demonstrated")
    best_before = before[target]["evidence"]["timed_assessment_best"]

    diagnostic_service.record_answer(sid, "Q_TEST", target, True)
    one = skills()[target]
    assert one["evidence"]["timed_assessment_best"] == best_before  # a single answer is not a test
    assert one["status"] != "demonstrated"

    for _ in range(3):
        diagnostic_service.record_answer(sid, "Q_TEST", target, True)
    # four answers together count as one test (average 100%)
    assert skills()[target]["evidence"]["timed_assessment_best"] == 100.0
    diagnostic_service.set_ledger(sid, [e for e in diagnostic_service.evidence_ledger[sid] if (e.notes or "") != "Diagnostic item Q_TEST"])
