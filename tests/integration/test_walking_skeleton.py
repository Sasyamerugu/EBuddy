import pytest
from app.api.student import (
    onboard, generate_plan, get_plan, get_mastery, chat,
    OnboardRequest, ChatRequest
)
from app.api.simulator import simulate_quiz_score, QuizSimulationRequest
from app.api.admin import list_personas, get_stats

def test_walking_skeleton_end_to_end():
    from app.services.onboarding_service import onboarding_service
    student_id = "STU_WALK_SKELETON_01"
    onboarding_service.repository.delete_student(student_id)

    # Step 1: Onboard student
    onboard_payload = OnboardRequest(
        student_id=student_id,
        name="Rohan Sen",
        programme_id="BTECH_EE",
        current_semester=3,
        cgpa=8.5,
        backlogs=0,
        goal_id="GOAL_EE_CORE_POWER",
        completed_course_ids=["MA1L001", "PH1L001", "EE1L001", "CS1L001"],
        constraints=[{"type": "MAX_CREDITS", "value": 25}],
        preferences=[{"type": "LEARNING_STYLE", "value": "visual"}]
    )
    res_onboard = onboard(onboard_payload)
    assert res_onboard["status"] == "success"
    assert res_onboard["student"]["student_id"] == student_id

    # Step 2: Diagnostic question retrieval via canonical service
    from app.services.diagnostic_service import diagnostic_service
    diag_start = diagnostic_service.start(student_id, goal_id="GOAL_EE_CORE_POWER")
    assert diag_start["session_id"]
    sid = diag_start["session_id"]
    assert diag_start["status"] in ("active", "completed")

    # Step 3: Diagnostic submission via canonical service
    if diag_start["status"] == "active" and diag_start.get("question"):
        ex = diag_start["question"]
        res_diag_ans = diagnostic_service.answer(student_id, sid, ex["exercise_id"], "A")
        assert "score" in res_diag_ans
        assert "feedback" in res_diag_ans

    # Step 4: Plan generation
    plan_gen = generate_plan(student_id)
    assert "plan" in plan_gen
    assert "validation" in plan_gen
    assert plan_gen["validation"]["passed"] is True
    assert len(plan_gen["plan"]["items"]) > 0

    # Step 5: Plan retrieval
    plan_retrieved = get_plan(student_id)
    assert plan_retrieved["student_id"] == student_id
    assert len(plan_retrieved["items"]) > 0

    # Step 6: Mastery evaluation
    mastery = get_mastery(student_id)
    assert "status" in mastery
    assert "demonstrated_proficiency" in mastery

    # Step 7: Adapt Simulator (inject quiz performance shock)
    sim_req = QuizSimulationRequest(
        skill_id="SKILL_CIRCUIT_ANALYSIS",
        score=95.0
    )
    sim_res = simulate_quiz_score(student_id, sim_req)
    assert "diff" in sim_res
    assert "new_plan" in sim_res
    diff = sim_res["diff"]
    assert "previous_plan_id" in diff
    assert "new_plan_id" in diff

    # Step 8: Buddy Chat (intent routing & grounded answer)
    chat_req = ChatRequest(message="Can you explain why my plan includes Power Electronics?")
    chat_res = chat(student_id, chat_req)
    assert "response" in chat_res
    assert "inferred_intent" in chat_res
    assert len(chat_res["response"]) > 0

    # Step 9: Admin endpoints
    personas = list_personas()
    assert personas["count"] >= 1

    stats = get_stats()
    assert stats["total_courses"] > 0
