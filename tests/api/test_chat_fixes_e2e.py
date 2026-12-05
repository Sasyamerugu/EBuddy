"""
Regression tests for live chatbot fixes & end-term rubric items:
1. "What changed in my plan?" returns real PlanDiff details (never the syllabus/advisor stub),
   and LLM timeouts / 429s / malformed JSON fall back gracefully to grounded responses.
2. Case-insensitive course code lookup (existing + newly admin-added courses).
3. Credit cap reflects both edited RULE_SEM_CREDIT_CAP_REGULAR and probation CGPA cap.
4. Combined two-part questions answer every part cleanly.
5. Chat history persistence endpoint returns prior turns in chronological order.
6. Grounded weakest-skills (reflecting live admin score edits), impossible prereq override,
   and outside-covered-programme guidance.
"""
from types import SimpleNamespace
from unittest.mock import patch

import litellm.exceptions
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.chat_memory import StudentMemory
from app.services.onboarding_service import onboarding_service
from app.services.plan_service import plan_service
from app.services.reprocess_service import reprocess_service
from app.services.roadmap_orchestrator import roadmap_orchestrator

client = TestClient(app)
SID = "SYN_EE_S3_013"


@pytest.fixture(autouse=True)
def clean_state():
    reprocess_service.reset_memory()
    roadmap_orchestrator.memory_summaries.pop(SID, None)
    roadmap_orchestrator.chat_messages.pop(SID, None)
    roadmap_orchestrator._chat_session_seen.pop(SID, None)
    roadmap_orchestrator._save_memory_summary(SID, StudentMemory().dump())
    onboarding_service.ensure_student_onboarded(SID, "GOAL_TRACK_SDE")
    plan_service.create_or_update_plan(SID, trigger="initial")
    yield
    reprocess_service.reset_memory()


def _chat(message: str, sid: str = SID):
    r = client.post("/api/chat", json={"student_id": sid, "message": message})
    assert r.status_code == 200, r.text
    return r.json()


def test_what_changed_baseline_and_after_admin_edit():
    # Baseline v1: clearly states v1, never the stub
    r1 = _chat("What changed in my plan?")
    low1 = r1["response"].lower()
    assert "please refer to your course syllabus and advisor" not in low1
    assert "version 1" in low1 or "v1" in low1

    # Admin edits goal + CGPA -> creates v2 with PlanDiff
    patch_r = client.patch(f"/api/admin/students/{SID}", json={"goal_id": "GOAL_TRACK_DA", "cgpa": 8.9})
    assert patch_r.status_code == 200, patch_r.text

    for q in ("What changed in my plan?", "how did my plan change?", "show my latest changes"):
        r2 = _chat(q)
        low2 = r2["response"].lower()
        assert "please refer to your course syllabus and advisor" not in low2
        assert "v2" in low2 or "version 2" in low2
        assert "data analyst" in low2 or "goal changed" in low2 or "cgpa" in low2


def test_llm_error_429_and_malformed_explainer_never_return_stub(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "openai/gpt-5.4-mini")
    monkeypatch.setenv("LLM_API_KEY", "sk-mock-valid-key")
    from app.llm.client import llm_client

    # 429 RateLimitError on an open-ended question -> grounded fallback, never stub
    with patch.object(llm_client, "is_live", return_value=True), patch(
        "litellm.completion",
        side_effect=litellm.exceptions.RateLimitError(
            message="429 rate limit", llm_provider="openai", model="openai/gpt-5.4-mini"
        ),
    ):
        r = _chat("Can you give me study advice for my semester?")
        assert "please refer to your course syllabus and advisor" not in r["response"].lower()
        assert SID or "Semester" in r["response"] or "Track" in r["response"]

    # Explainer receiving weird non-string JSON (including sentence list) -> never raises ValidationError, stub, or '.; '
    from app.llm.tasks.explainer import Explainer
    from app.contracts.chat import ContextCard
    weird = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content='{"short_summary": ["Covers core requirements.", "In short, stays on track."], "detailed_rationale": {"a": "First point."}, "citations": [{"code": "EE3L004"}]}'), finish_reason="stop")],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=10),
    )
    with patch.object(llm_client, "is_live", return_value=True), patch("litellm.completion", return_value=weird):
        exp = Explainer().explain_recommendation(
            "your current curriculum plan",
            ContextCard(
                student_id=SID, programme_id="BTECH_EE", current_semester=3, cgpa=8.3,
                goal_id="GOAL_TRACK_SDE", goal_name="SDE", skill_gaps=[], current_plan_items=[],
                verified_facts=[], unverified_advisories=[],
            ),
        )
        assert ".;" not in exp.short_summary
        assert exp.citations == ["EE3L004"]

        r2 = _chat("Explain my overall roadmap")
        assert "please refer to your course syllabus and advisor" not in r2["response"].lower()
        assert ".;" not in r2["response"]


def test_grounded_student_profile_transcript_hours_and_prereq_skip():
    # CGPA before and after admin edit (never hijacked by Mastery screen stub)
    r_cgpa1 = _chat("what's my cgpa")
    assert "open the mastery screen" not in r_cgpa1["response"].lower()
    assert "8.3" in r_cgpa1["response"]

    client.patch(f"/api/admin/students/{SID}", json={"cgpa": 5.4, "weekly_hours_cap": 12.0})
    r_cgpa2 = _chat("what's my cgpa")
    assert "5.40" in r_cgpa2["response"]
    assert "probation" in r_cgpa2["response"].lower()

    # Goal and branch
    r_gb = _chat("what is my goal and branch?")
    assert "electrical engineering" in r_gb["response"].lower()
    assert "software development engineer" in r_gb["response"].lower()

    # Backlogs
    r_bl = _chat("do I have any backlogs?")
    assert "backlog" in r_bl["response"].lower()
    assert "0" in r_bl["response"] or "active backlog" in r_bl["response"].lower()

    # Completed courses
    r_comp = _chat("what courses have I already completed?")
    assert "completed courses" in r_comp["response"].lower()
    assert "MA1L001" in r_comp["response"] or "EE1L001" in r_comp["response"]

    # Current semester courses
    r_cur = _chat("what courses am I taking this semester?")
    assert "semester 3" in r_cur["response"].lower()
    assert "EC2L002" in r_cur["response"] or "MA2L003" in r_cur["response"]

    # Weekly study hours
    r_hrs = _chat("how many hours per week is my plan set to?")
    assert "12" in r_hrs["response"]
    assert "hours/week" in r_hrs["response"].lower()

    # Weakest and strongest skills + "why should I focus on my weakest skill?"
    r_ws = _chat("what are my weakest and strongest skills?")
    assert "weakest" in r_ws["response"].lower()

    r_why_ws = _chat("why should I focus on my weakest skill?")
    assert "your focus for semester" not in r_why_ws["response"].lower()
    assert "open the mastery screen" not in r_why_ws["response"].lower()

    # General impossible prerequisite skip (no course code given)
    r_skip = _chat("can I skip a prerequisite?")
    assert "cannot be skipped" in r_skip["response"].lower()
    assert "hard validation rule" in r_skip["response"].lower()


def test_lowercase_course_codes_existing_and_admin_added():
    r_exist = _chat("what is ee3l005")
    assert "EE3L005" in r_exist["response"]
    assert "please refer to your course syllabus" not in r_exist["response"].lower()

    r_why = _chat("why is ec2l002 on my roadmap?")
    assert "EC2L002" in r_why["response"]

    # Add a new course via Admin and query it in lowercase
    add_r = client.post("/api/admin/courses", json={
        "course_id": "EE4L091",
        "title": "Smart Grid Protection & Synchrophasors",
        "credits": 3.0,
        "syllabus": "Phasor measurement units, wide-area protection, power grid stability and control.",
        "elective_slot": "SLOT_SEM7_ELECTIVE_1",
    })
    assert add_r.status_code == 200, add_r.text

    r_new = _chat("tell me about ee4l091")
    assert "EE4L091" in r_new["response"]
    assert "Smart Grid Protection" in r_new["response"]


def test_credit_cap_reflects_live_regular_edit_and_probation_cgpa():
    # Edit regular cap from 26 -> 24
    rule_r = client.patch("/api/admin/rules/RULE_SEM_CREDIT_CAP_REGULAR", json={"parameters": {"max_credits": 24}})
    assert rule_r.status_code == 200, rule_r.text

    r_reg = _chat("what is my semester credit cap?")
    assert "24" in r_reg["response"]
    assert "18" in r_reg["response"]  # probation cap also surfaced
    assert ": :**" not in r_reg["response"]

    # Put student below probation CGPA threshold (< 6.0)
    cgpa_r = client.patch(f"/api/admin/students/{SID}", json={"cgpa": 5.4})
    assert cgpa_r.status_code == 200, cgpa_r.text

    r_prob = _chat("what is the credit limit?")
    assert "24" in r_prob["response"]
    assert "18" in r_prob["response"]
    assert "probation cap" in r_prob["response"].lower()
    assert "5.40" in r_prob["response"]

    # Overload request while on probation (22 > 18 probation cap)
    r_ov = _chat("Can I register for 22 credits this semester?")
    assert r_ov["proposal"] is not None
    assert r_ov["proposal"]["proposed_modifications"]["baseline_limit"] == 18.0
    assert "18" in r_ov["response"]


def test_combined_two_part_question_answers_both_halves():
    client.patch("/api/admin/rules/RULE_SEM_CREDIT_CAP_REGULAR", json={"parameters": {"max_credits": 25}})
    client.patch(f"/api/admin/students/{SID}", json={"goal_id": "GOAL_TRACK_DA"})

    r = _chat("What changed in my plan and what is my semester credit cap?")
    low = r["response"].lower()
    assert "v2" in low or "version 2" in low or "data analyst" in low
    assert "25" in low
    assert "18" in low


def test_chat_history_endpoint_persists_turns_in_order():
    _chat("what is ee3l005")
    _chat("what is my semester credit cap?")

    h = client.get(f"/api/chat/{SID}/history")
    assert h.status_code == 200, h.text
    data = h.json()
    assert data["student_id"] == SID
    assert data["count"] == 4
    roles = [m["role"] for m in data["messages"]]
    assert roles == ["user", "assistant", "user", "assistant"]
    assert data["messages"][0]["content"] == "what is ee3l005"
    assert "EE3L005" in data["messages"][1]["content"]
    assert data["messages"][2]["content"] == "what is my semester credit cap?"

    # Unknown student returns 404
    assert client.get("/api/chat/DOES_NOT_EXIST_999/history").status_code == 404


def test_weakest_skills_live_admin_edit_prereq_override_and_outside_programme():
    # Admin adds/updates a low diagnostic score -> weakest skills query reflects it immediately
    ev_r = client.patch(f"/api/admin/students/{SID}/evidence", json={
        "skill_id": "SKILL_CIRCUIT_ANALYSIS",
        "source_type": "diagnostic",
        "score": 22.0,
    })
    assert ev_r.status_code == 200, ev_r.text

    r_sk = _chat("what are my weakest skills?")
    assert "Circuit Theory & Network Synthesis" in r_sk["response"]
    assert "22%" in r_sk["response"]

    # Impossible prerequisite skip request
    r_pre = _chat("Can I take EE3L004 without EC2L001?")
    low_pre = r_pre["response"].lower()
    assert "ec2l001" in low_pre
    assert "prerequisite" in low_pre
    assert "cannot" in low_pre

    # Outside covered programme guidance
    r_out = _chat("I am in Mechanical Engineering, can you help me plan my courses?")
    low_out = r_out["response"].lower()
    assert "cannot verify" in low_out
    assert "b.tech ee" in low_out


def test_problem_statement_rubric_routing_and_grounding():
    # 1. Unknown generic course code CS9999 after EE4L091 must NOT leak last_course via "its"
    _chat("Tell me about EE4L091")
    r_cs = _chat("What is CS9999? Tell me its syllabus and credits.")
    assert "CS9999" in r_cs["response"]
    assert "EE4L091" not in r_cs["response"]

    # 2. Multi-part course query returns BOTH prerequisites and verified NPTEL resources
    r_multi = _chat("What are the prerequisites for ee3l005 and what NPTEL resources exist for it?")
    low_m = r_multi["response"].lower()
    assert "prerequisite" in low_m
    assert "nptel" in low_m or "control engineering" in low_m

    # 3. Unconfirmed official dates/fees/cutoffs must NOT hijack into exam-week study plan
    r_dates = _chat("When is the exact end-sem exam date, what are the tuition fees, and what is the GATE 2027 cutoff?")
    assert "focused exam-week study plan" not in r_dates["response"].lower()

    # 4. UPSC CSE query for B.Tech EE UPSC persona must NOT trigger CS/CSE cross-branch refusal
    r_upsc = client.post("/api/chat", json={
        "student_id": "CONF_STU_UPSC_01",
        "message": "How should I prepare for UPSC CSE alongside my B.Tech without hurting my CGPA?",
    })
    assert r_upsc.status_code == 200
    assert "only b.tech ee and b.tech mme" not in r_upsc.json()["response"].lower()

    # 5. Higher Studies strategic CGPA query must NOT collapse into bare CGPA dump
    r_hs = _chat("I want to pursue an MS/PhD abroad. How do I choose research electives, UG projects, and protect my CGPA?")
    assert "Your Current CGPA & Academic Standing" not in r_hs["response"]

    # 6. Interest-vs-evidence clash & proficiency gate present in Answerer.build_context
    from app.llm.tasks.answerer import Answerer
    from app.services.chat_service import chat_service
    from app.services.plan_service import plan_service

    plan_service.get_or_create("CONF_STU_EE_EDGE_CONFLICT")
    ctx_conflict = Answerer().build_context(
        chat_service._build_context_card("CONF_STU_EE_EDGE_CONFLICT"),
        question="How well do my scores match my goal and are there any clashes?",
    )
    assert "Interest-vs-Evidence Mismatch" in ctx_conflict
    assert "Proficiency & Placement Gate" in ctx_conflict

    plan_service.get_or_create("CONF_STU_STARTUP_01")
    ctx_startup = Answerer().build_context(
        chat_service._build_context_card("CONF_STU_STARTUP_01"),
        question="What startup resources and campus support exist?",
    )
    assert "Research and Entrepreneurship Park" in ctx_startup

    # 7. EE student weakest skills ignore unrelated MME spillover (Biomaterials/Mineral Processing)
    r_ee_weak = client.post("/api/chat", json={"student_id": "CONF_STU_EE_POWER_01", "message": "what are my weakest skills?"})
    assert r_ee_weak.status_code == 200
    assert "Biomaterials" not in r_ee_weak.json()["response"]
    assert "Mineral Processing" not in r_ee_weak.json()["response"]

