"""Rough edges found by walking the app as a judge (new MME student, Data Analyst goal, level check, plan)."""
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import app
from app.api.student import onboard, generate_plan, OnboardRequest
from app.contracts.kb import Exercise
from app.contracts.student import EvidenceItem
from app.engine.mastery import timed_results
from app.engine.planner import Planner
from app.services.roadmap_orchestrator import roadmap_orchestrator
from app.services.plan_service import plan_service

client = TestClient(app)


def _ev(score, notes, source="diagnostic"):
    return EvidenceItem(evidence_id=f"E{score}{notes}", student_id="S", skill_id="SK", source_type=source, score=score,
                        recorded_at=datetime.now(timezone.utc), notes=notes)


def test_level_check_answers_are_single_answers_not_tests():
    # the orchestrator saves level-check and Learn answers as "Adaptive item ..."
    assert timed_results([_ev(100, "Adaptive item EX_1")]) == []
    assert timed_results([_ev(100, "Adaptive item EX_1"), _ev(100, "Adaptive item EX_2")]) == []
    three = [_ev(100, "Adaptive item EX_1"), _ev(0, "Adaptive item EX_2"), _ev(100, "Adaptive item EX_3")]
    assert timed_results(three) == [66.7]
    # a whole seeded session result is still a test
    assert timed_results([_ev(66.2, "Adaptive diagnostic (onboarding)")]) == [66.2]


def test_mme_sign_up_lists_the_common_first_year_marked_as_such():
    r = client.get("/api/v2/programmes/BTECH_MM/earlier-courses?semester=5").json()
    by_sem = {s["semester"]: s for s in r["semesters"]}
    assert {1, 2, 3, 4} <= set(by_sem)
    assert by_sem[1]["common_first_year_assumed"] and by_sem[2]["common_first_year_assumed"]
    assert any(c["course_id"] == "CS1L001" for c in by_sem[2]["courses"])
    assert not by_sem[3]["common_first_year_assumed"]
    ee = client.get("/api/v2/programmes/BTECH_EE/earlier-courses?semester=3").json()
    assert not any(s["common_first_year_assumed"] for s in ee["semesters"])


def test_minor_note_names_the_real_cause():
    backlog_only = Planner._minor_ineligible_reason(SimpleNamespace(cgpa=8.1, backlogs=1), "8.10")
    assert "1 active backlog" in backlog_only and "below" not in backlog_only and "clear the backlog" in backlog_only
    low = Planner._minor_ineligible_reason(SimpleNamespace(cgpa=7.5, backlogs=0), "7.50")
    assert "below the 8.00 cutoff" in low and "0.50 points short" in low and "backlog" not in low
    both = Planner._minor_ineligible_reason(SimpleNamespace(cgpa=7.0, backlogs=2), "7.00")
    assert "2 active backlogs" in both and "below" in both


def test_one_wrong_question_is_not_reported_as_a_0_percent_score():
    sid = "STU_JUDGE_WORDING"
    onboard(OnboardRequest(
        student_id=sid, name="Test Student", programme_id="BTECH_EE", current_semester=3, cgpa=8.0, backlogs=0,
        goal_id="GOAL_EE_CORE_POWER", completed_course_ids=["MA1L001", "PH1L001", "EE1L001", "CS1L001"],
        constraints=[{"type": "MAX_CREDITS", "value": 26}], preferences=[]))
    generate_plan(sid)
    skill = plan_service.requirements_for("GOAL_EE_CORE_POWER")[0].skill_id

    def wrong(n):
        ex = Exercise(exercise_id=f"EX_W_{n}", skill_id=skill, title="t", question_text="q", exercise_type="mcq",
                      options=["A: one", "B: two"], correct_answer="A: one")
        return roadmap_orchestrator.submit_assessment(sid, ex, "B: two")["proposal"]

    first = wrong(1)
    assert first["reasoning"].startswith("You got a question on ") and "0%" not in first["reasoning"]
    second = wrong(2)
    assert second["reasoning"].startswith("You got 2 questions on ")
    assert first["proposal_id"] == second["proposal_id"]


def test_skill_names_endpoint():
    names = client.get("/api/v2/skills").json()["skills"]
    assert names and all(isinstance(v, str) and v for v in names.values())


def test_change_summary_is_in_plain_words():
    sid = "STU_JUDGE_SUMMARY"
    onboard(OnboardRequest(
        student_id=sid, name="Test Student", programme_id="BTECH_EE", current_semester=3, cgpa=8.0, backlogs=0,
        goal_id="GOAL_EE_CORE_POWER", completed_course_ids=["MA1L001", "PH1L001", "EE1L001", "CS1L001"],
        constraints=[{"type": "MAX_CREDITS", "value": 26}], preferences=[]))
    generate_plan(sid)
    out = plan_service.create_or_update_plan(sid, trigger="manual_regen")
    text = out["what_changed_and_why"]
    assert "Plan updated (version" in text and "**What changed:**" in text
    for jargon in ("Removed/Satisfied", "Plan Version Adaptation", "-> v", "evidence ledger"):
        assert jargon not in text


def test_a_replacement_with_no_goal_relevance_says_so():
    # AI/ML student in Semester 7: once Artificial Intelligence is turned down, nothing left in that slot fits the goal
    sid = "SYN_EE_S7_033"
    client.post(f"/api/v2/students/{sid}/select")
    r = client.post(f"/api/sim/{sid}/preset/course_rejection", json={"course_id": "CS4L003"}).json()
    why = " ".join(r["why"])
    assert "None of the remaining options in this slot is related to your goal" in why
    assert "next-best option by goal relevance" not in why
