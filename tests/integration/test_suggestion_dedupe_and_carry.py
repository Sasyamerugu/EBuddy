"""Two gaps found while making the UX document:
1. every wrong answer used to add another copy of the same "extra practice" suggestion;
2. extra practice the student approved disappeared the next time the plan was rebuilt.
"""
from datetime import datetime, timezone

from app.api.student import onboard, generate_plan, OnboardRequest
from app.contracts.kb import Exercise
from app.contracts.student import SkillState
from app.services.roadmap_orchestrator import roadmap_orchestrator
from app.services.plan_service import plan_service, is_approved_practice, APPROVED_PRACTICE_DONE_LEVEL
from app.services.onboarding_service import onboarding_service
from app.services.diagnostic_service import diagnostic_service


def _student(sid: str) -> str:
    onboard(OnboardRequest(
        student_id=sid, name="Test Student", programme_id="BTECH_EE", current_semester=3, cgpa=8.0, backlogs=0,
        goal_id="GOAL_EE_CORE_POWER", completed_course_ids=["MA1L001", "PH1L001", "EE1L001", "CS1L001"],
        constraints=[{"type": "MAX_CREDITS", "value": 26}], preferences=[]))
    generate_plan(sid)
    return sid


def _skill(sid: str) -> str:
    plan = plan_service.get_plan(sid)
    goal = onboarding_service.goals[sid]
    return plan_service.requirements_for(goal.goal_id)[0].skill_id


def _wrong(sid: str, skill: str, n: int):
    ex = Exercise(exercise_id=f"EX_T_{n}", skill_id=skill, title="t", question_text="q", exercise_type="mcq",
                  options=["A: one", "B: two"], correct_answer="A: one")
    return roadmap_orchestrator.submit_assessment(sid, ex, "B: two")


def _pending_for(sid: str, skill: str):
    return [p for p in roadmap_orchestrator.list_pending_proposals(sid)
            if roadmap_orchestrator._remediation_skill(p) == skill]


def test_repeated_wrong_answers_keep_one_suggestion_per_skill():
    sid = _student("STU_DEDUPE_01")
    skill = _skill(sid)
    first = _wrong(sid, skill, 1)["proposal"]
    second = _wrong(sid, skill, 2)["proposal"]
    third = _wrong(sid, skill, 3)["proposal"]
    assert first["proposal_id"] == second["proposal_id"] == third["proposal_id"]
    pending = _pending_for(sid, skill)
    assert len(pending) == 1
    assert pending[0].proposed_modifications["weak_answers"] == 3
    assert pending[0].proposed_modifications["add_exercises"][0]["skill_id"] == skill


def test_a_decided_suggestion_is_not_reused():
    sid = _student("STU_DEDUPE_02")
    skill = _skill(sid)
    first = _wrong(sid, skill, 1)["proposal"]
    roadmap_orchestrator.decide_proposal(sid, first["proposal_id"], approve=False)
    again = _wrong(sid, skill, 2)["proposal"]
    assert again["proposal_id"] != first["proposal_id"]
    assert len(_pending_for(sid, skill)) == 1


def test_approved_practice_survives_a_rebuild():
    sid = _student("STU_CARRY_01")
    skill = _skill(sid)
    prop = _wrong(sid, skill, 1)["proposal"]
    roadmap_orchestrator.decide_proposal(sid, prop["proposal_id"], approve=True)
    approved = [it for it in plan_service.get_plan(sid).items if is_approved_practice(it)]
    assert approved and approved[0].reason.target_skills == [skill]

    plan_service.create_or_update_plan(sid, trigger="manual_regen")
    rebuilt = plan_service.get_plan(sid)
    kept = any(it.item_id == approved[0].item_id for it in rebuilt.items)
    covered = any(it.item_type == "remediation" and skill in (it.reason.target_skills or []) for it in rebuilt.items)
    assert kept or covered, "approved extra practice was lost on re-plan"
    assert rebuilt.validation_report.passed


def test_approved_practice_is_let_go_once_the_skill_is_proven():
    sid = _student("STU_CARRY_02")
    skill = _skill(sid)
    prop = _wrong(sid, skill, 1)["proposal"]
    roadmap_orchestrator.decide_proposal(sid, prop["proposal_id"], approve=True)
    old_plan = plan_service.get_plan(sid)
    st = onboarding_service.students[sid]
    proven = [SkillState(student_id=sid, skill_id=skill, estimated_level=APPROVED_PRACTICE_DONE_LEVEL + 5,
                         confidence=0.9, last_updated=datetime.now(timezone.utc))]
    bare = old_plan.model_copy(update={"items": [it for it in old_plan.items if not is_approved_practice(it)]})
    out = plan_service._carry_approved_practice(old_plan, bare, st, proven, [], [])
    assert not any(is_approved_practice(it) for it in out.items)
    weak = [s.model_copy(update={"estimated_level": 50.0}) for s in proven]
    out = plan_service._carry_approved_practice(old_plan, bare, st, weak, [], [])
    assert any(is_approved_practice(it) for it in out.items)
