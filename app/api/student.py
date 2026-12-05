import os
import csv
import json
import uuid
import logging
from fastapi import APIRouter, Depends, HTTPException, Query
from app.api.deps import require_existing_student
from app.api.validation import validate_new_profile, resolve_course_codes
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any

from app.services.onboarding_service import onboarding_service
from app.services.diagnostic_service import diagnostic_service
from app.services.plan_service import plan_service
from app.services.mastery_service import mastery_service
from app.services.chat_service import chat_service
from app.services.roadmap_orchestrator import roadmap_orchestrator
from app.contracts.kb import Exercise
from app.contracts.plan import PlanItem, StructuredReason, PlanDiff
from app.contracts.student import EvidenceItem

from app.engine.budget import budget_engine
from app.engine.weekly_guidance import weekly_guidance_engine
from app.engine.readiness_gate import readiness_gate_engine
from app.engine.faculty_matcher import faculty_matcher_engine
from app.services.approach_service import approach_service
from app.services.paper_reader_service import paper_reader_service
from app.services.project_kickoff_service import project_kickoff_service
from app.contracts.core_to_core import ReflectionSubmission
from app.kb.core_to_core_repo import core_kb_repo
from app.services.core_progress_service import core_progress_service

router = APIRouter(prefix="/api/student", tags=["Student"], dependencies=[Depends(require_existing_student)])

class OnboardRequest(BaseModel):
    student_id: str
    name: Optional[str] = None
    full_name: Optional[str] = None
    programme_id: str
    current_semester: int
    cgpa: Optional[float] = None
    backlogs: int = 0
    goal_id: Optional[str] = None
    target_goal_id: Optional[str] = None
    aims_and_aspirations: Optional[str] = None
    target_timeline: Optional[str] = None
    completed_course_ids: Optional[List[str]] = None
    constraints: Optional[List[Dict[str, Any]]] = None
    preferences: Optional[List[Dict[str, Any]]] = None

class DiagnosticSubmissionRequest(BaseModel):
    answers: Dict[str, str] = Field(max_length=50)  # { exercise_id: student_answer }

class AnswerRequest(BaseModel):
    """Only exercise_id and student_answer are used. The other fields are accepted so older clients keep working,
    but they are ignored: the skill, options and answer key always come from the server's item bank."""
    exercise_id: str
    student_answer: str = Field(max_length=2000)
    skill_id: Optional[str] = None
    title: Optional[str] = None
    question_text: Optional[str] = None
    exercise_type: Optional[str] = None
    options: Optional[List[str]] = None
    correct_answer: Optional[str] = None

class MicroTaskSubmission(BaseModel):
    skill_id: str
    exercise_id: Optional[str] = None
    student_answer: str

class ChatRequest(BaseModel):
    message: str

class ProposalDecisionRequest(BaseModel):
    approve: bool
    feedback: Optional[str] = None

class ReflectionRequest(BaseModel):
    week_number: int
    week_start: str
    worked: str
    didnt_work: str
    self_rating: int
    hours_spent: float

class TasterSubmission(BaseModel):
    task_id: str
    submission_text: str = Field(min_length=1, max_length=6000)

class PaperSummaryRequest(BaseModel):
    summary_text: str = Field(min_length=1, max_length=6000)

class ApproachCreateRequest(BaseModel):
    faculty_id: str
    available_hours_weekly: Optional[float] = 12.0

class ApproachStatusUpdateRequest(BaseModel):
    faculty_id: str
    status: str
    days_since_sent: Optional[int] = 0
    alternative_faculty_id: Optional[str] = None

class PaperQuizRequest(BaseModel):
    answers: Dict[str, str]

class ProjectKickoffRequest(BaseModel):
    faculty_id: str
    project_title: str

class ResearchLogRequest(BaseModel):
    week_number: int
    summary: str
    findings: str
    blockers: Optional[str] = None

@router.post("/onboard")
def onboard(req: OnboardRequest):
    s_name = req.full_name or req.name or "Student"
    g_id = req.target_goal_id or req.goal_id or ("GOAL_EE_CORE_POWER" if req.programme_id == "BTECH_EE" else "GOAL_MM_ADVANCED_MATERIALS")
    # Same rules as POST /api/v2/students; this route used to accept anything and overwrite existing students
    sid = validate_new_profile(req.student_id, s_name, req.programme_id, req.current_semester, req.cgpa, req.backlogs,
                               g_id, req.completed_course_ids, plan_service.planner.course_info)
    completed = resolve_course_codes(req.completed_course_ids, plan_service.planner.course_info)
    student = onboarding_service.onboard_student(
        student_id=sid,
        name=s_name,
        programme_id=req.programme_id,
        current_semester=req.current_semester,
        cgpa=req.cgpa,
        backlogs=req.backlogs,
        goal_id=g_id,
        aims_and_aspirations=req.aims_and_aspirations,
        target_timeline=req.target_timeline,
        completed_course_ids=completed,
        constraints=req.constraints,
        preferences=req.preferences
    )
    return {"status": "success", "student": student.model_dump(), "profile": student.model_dump()}

def _public_item(ex: Exercise) -> Dict[str, Any]:
    """An exercise as sent to the browser: everything except the answer key."""
    return ex.model_dump(exclude={"correct_answer"})


def _candidate_skills(student_id: str) -> List[str]:
    """Skills of the student's goal that have bank items; branch defaults otherwise (it used to be EE skills for everyone)."""
    goal = onboarding_service.goals.get(student_id)
    bank_skills = {ex.skill_id for ex in diagnostic_service.diagnostic_engine.item_bank}
    skills = [r.skill_id for r in plan_service.requirements_for(goal.goal_id if goal else "") if r.skill_id in bank_skills]
    if skills:
        return skills
    st = onboarding_service.students.get(student_id)
    if st and "MM" in st.programme_id:
        return ["SKILL_PHYSICAL_METALLURGY", "SKILL_THERMODYNAMICS_MAT"]
    return ["SKILL_CIRCUIT_ANALYSIS", "SKILL_POWER_ELECTRONICS", "SKILL_ELECTRIC_MACHINES"]


@router.get("/{student_id}/diagnostic/next")
def next_diagnostic_question(student_id: str):
    ex = diagnostic_service.get_next_question(student_id, _candidate_skills(student_id))
    if not ex:
        return {"complete": True, "message": "Diagnostic assessment complete."}
    return {"complete": False, "exercise": _public_item(ex)}

@router.post("/{student_id}/diagnostic/answer")
def submit_diagnostic_answer(student_id: str, req: AnswerRequest):
    """
    Grades one answer against the server's copy of an item served to this student. It used to build the item from
    the request, answer key and skill included, so any client could record 100% "strong" evidence for any skill.
    """
    if not (req.student_answer or "").strip():
        # rejected before the served item is consumed, so the student can still answer it
        raise HTTPException(status_code=422, detail="empty_answer")
    ex = diagnostic_service.take_served(student_id, req.exercise_id)
    if ex is None:
        raise HTTPException(status_code=409, detail=(f"Exercise {req.exercise_id} was not served to this student or was "
                                                     f"already answered. Request a question first."))
    return roadmap_orchestrator.submit_assessment(student_id, ex, req.student_answer)

@router.get("/{student_id}/diagnostic")
def get_diagnostic_test(student_id: str):
    """
    Returns a short fixed-form diagnostic for the student's branch. The items are registered as served (one answer
    each); the answer keys stay on the server (they used to be sent to the browser).
    """
    student = onboarding_service.students.get(student_id)
    goal = onboarding_service.goals.get(student_id)
    prog = student.programme_id if student else "BTECH_EE"
    prefix = "EX_MM_" if prog == "BTECH_MM" else "EX_EE_"
    items = [ex for ex in diagnostic_service.diagnostic_engine.item_bank if ex.exercise_id.startswith(prefix)][:5]
    questions = []
    for ex in items:
        diagnostic_service.serve(student_id, ex)
        level = ex.difficulty_0_100 / 20.0  # bank stores difficulty 1-5 as 20-100
        questions.append({
            "exercise_id": ex.exercise_id, "skill_id": ex.skill_id, "prompt": ex.question_text, "question_text": ex.question_text,
            "options": ex.options or [], "difficulty": level / 5.0, "difficulty_level": "Intermediate" if level <= 3 else "Advanced",
        })
    return {
        "student_id": student_id,
        "programme_id": prog,
        "goal_name": goal.name if goal else "Core Track",
        "questions": questions
    }

@router.post("/{student_id}/diagnostic")
def submit_diagnostic(student_id: str, req: DiagnosticSubmissionRequest):
    """
    Grades answers to served fixed-form items with the same grader as the adaptive diagnostic. It used to read a key
    field that does not exist ("correct" instead of "correct_option") and accept any answer that *starts with* the
    key, so every answer - including ones for made-up exercise ids - was marked correct.
    """
    results, rejected = [], []
    correct_count = 0
    for ex_id, ans in req.answers.items():
        if not (ans or "").strip():
            # blank = not answered: not graded, and the item stays served so it can still be answered
            rejected.append({"exercise_id": ex_id, "reason": "empty_answer"})
            continue
        ex = diagnostic_service.take_served(student_id, ex_id)
        if ex is None:
            rejected.append({"exercise_id": ex_id, "reason": "not served to this student or already answered"})
            continue
        graded = diagnostic_service.grader.grade_answer(ex, ans)
        is_corr = bool(graded.get("is_correct", False))
        correct_count += int(is_corr)
        results.append({"exercise_id": ex_id, "skill_id": ex.skill_id, "student_answer": ans,
                        "correct_answer": ex.correct_answer, "is_correct": is_corr})
        diagnostic_service.record_answer(student_id, ex_id, ex.skill_id, is_corr, ex.difficulty_0_100 / 100.0)

    total = len(results)
    if total == 0:
        raise HTTPException(status_code=409, detail={"message": "None of the answers were for served, unanswered items. "
                                                                "Fetch the test first (GET /diagnostic).", "rejected": rejected})
    score_pct = correct_count / total * 100.0
    return {
        "student_id": student_id,
        "total_items": total,
        "correct_items": correct_count,
        "score_percentage": score_pct,
        "performance_tier": "Strong" if score_pct >= 80 else ("Moderate" if score_pct >= 50 else "Needs Foundation"),
        "results": results,
        "rejected": rejected,
    }

@router.post("/{student_id}/micro-task/submit")
def submit_micro_task(student_id: str, req: MicroTaskSubmission):
    """
    Logs a free-text micro-task. There is no answer key for free text, so it is recorded as a weak self-reported
    attempt (it cannot raise mastery). It used to count any answer longer than 3 characters as a correct
    *diagnostic* (strong evidence) for whatever skill the request named.
    """
    if req.skill_id not in plan_service.planner.skill_names:
        raise HTTPException(status_code=400, detail=f"Unknown skill {req.skill_id}")
    if not req.student_answer.strip():
        raise HTTPException(status_code=400, detail="student_answer is empty")
    diagnostic_service.add_evidence(
        student_id, req.skill_id, "self_declaration", 50.0, reliability_tier="weak",
        notes=f"Ungraded micro-task {req.exercise_id or ''}".strip())
    return {
        "status": "recorded_ungraded",
        "skill_id": req.skill_id,
        "feedback": ("Logged. Free-text answers are not auto-graded, so this counts as a weak self-reported attempt; "
                     "take a timed quiz or the diagnostic to show proficiency."),
        "points_earned": 0
    }

@router.post("/{student_id}/plan")
def generate_plan(student_id: str):
    try:
        return roadmap_orchestrator.create_initial_roadmap(student_id)
    except (ValueError, KeyError) as e:  # expected errors only; anything else is a logged 500
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/{student_id}/plan")
def get_plan(student_id: str):
    try:
        onboarding_service.ensure_student_onboarded(student_id)
        plan = plan_service.get_or_create(student_id)
    except (ValueError, KeyError) as e:  # expected errors only; anything else is a logged 500
        raise HTTPException(status_code=404, detail=f"Plan not found: {e}")
    data = plan.model_dump()
    data["plan"] = plan.model_dump()
    data["version"] = plan.version
    data["plan_diff"] = plan.plan_diff.model_dump() if plan.plan_diff else None
    data["what_changed_and_why"] = plan.what_changed_and_why
    data["mismatch_warning"] = plan.mismatch_warning
    data["validation"] = plan.validation_report.model_dump() if plan.validation_report else {"passed": True, "checks": []}
    return data

@router.get("/{student_id}/mismatch")
def get_interest_evidence_mismatch(student_id: str):
    plan = plan_service.get_plan(student_id)
    if not plan:
        try:
            plan_service.create_or_update_plan(student_id)
            plan = plan_service.get_plan(student_id)
        except ValueError:
            logging.getLogger("ebuddy.api.student").exception("Could not build a plan for %s", student_id)
    return {
        "student_id": student_id,
        "mismatch_warning": plan.mismatch_warning if plan else None
    }

@router.get("/{student_id}/learn")
def get_learn_resources(student_id: str, skill_id: Optional[str] = None):
    student = onboarding_service.students.get(student_id)
    prog = student.programme_id if student else "BTECH_EE"
    plan = plan_service.get_plan(student_id)

    course_ids = set()
    if plan:
        for it in plan.items:
            if it.course_id:
                course_ids.add(it.course_id)
    if not course_ids:
        course_ids = {"EE2L001", "EE3L004", "EE3L007"} if prog == "BTECH_EE" else {"ML2L002", "ML2L005", "ML3L003"}

    res_file = os.path.join("data", "seed", "kb", "resource.csv")
    resources = []
    if os.path.exists(res_file):
        with open(res_file, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for r in reader:
                if len(resources) < 8:
                    resources.append({
                        "resource_id": r["resource_id"],
                        "title": r["title"],
                        "platform": r["provider"],
                        "url": r["url"],
                        "coverage_status": r.get("coverage_status", "playlist found"),
                        "channel_or_instructor": "NPTEL / IIT Faculty"
                    })

    ex_file = os.path.join("data", "seed", "kb", "exercise.csv")
    exercises = []
    if os.path.exists(ex_file):
        with open(ex_file, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for r in reader:
                if len(exercises) < 5:
                    exercises.append({
                        "exercise_id": r["exercise_id"],
                        "skill_id": r["skill_id"],
                        "prompt": r.get("prompt", ""),
                        "difficulty": float(r.get("difficulty", 3)) / 5.0
                    })

    return {
        "student_id": student_id,
        "active_courses": list(course_ids),
        "video_resources": resources,
        "practice_exercises": exercises
    }

@router.get("/{student_id}/roadmap/weekly")
def get_weekly_roadmap(student_id: str, week: int = Query(1, ge=1, le=16)):
    try:
        weekly = roadmap_orchestrator.get_weekly_roadmap(student_id, week_number=week)
        return weekly.model_dump()
    except (ValueError, KeyError) as e:  # expected errors only; anything else is a logged 500
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/{student_id}/roadmap/versions")
def get_roadmap_versions(student_id: str):
    versions = roadmap_orchestrator.get_version_history(student_id)
    return {"student_id": student_id, "versions": [v.model_dump() for v in versions],
            "version_log": plan_service.version_log.get(student_id, [])}

@router.get("/{student_id}/learn/today")
def get_learn_today(student_id: str):
    try:
        return roadmap_orchestrator.get_today_learning(student_id)
    except (ValueError, KeyError) as e:  # expected errors only; anything else is a logged 500
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/{student_id}/proposals")
def get_proposals(student_id: str):
    proposals = roadmap_orchestrator.list_pending_proposals(student_id)
    return {"student_id": student_id, "pending_count": len(proposals), "proposals": [p.model_dump() for p in proposals]}

@router.post("/{student_id}/proposals/{proposal_id}/decide")
def decide_proposal(student_id: str, proposal_id: str, req: ProposalDecisionRequest):
    try:
        return roadmap_orchestrator.decide_proposal(
            student_id=student_id,
            proposal_id=proposal_id,
            approve=req.approve,
            feedback=req.feedback
        )
    except (ValueError, KeyError) as e:  # expected errors only; anything else is a logged 500
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/{student_id}/mastery")
def get_mastery(student_id: str):
    try:
        return mastery_service.check_mastery(student_id)
    except (ValueError, KeyError) as e:  # expected errors only; anything else is a logged 500
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/{student_id}/chat/history")
def chat_history(student_id: str, limit: int = Query(100, ge=1, le=200)):
    messages = roadmap_orchestrator.get_chat_history(student_id, limit=limit)
    return {"student_id": student_id, "count": len(messages), "messages": messages}


@router.post("/{student_id}/chat")
def chat(student_id: str, req: ChatRequest):
    try:
        return roadmap_orchestrator.chat_turn(student_id, req.message)
    except Exception:
        # The legacy chat service is a degraded fallback; record why it was needed instead of hiding it.
        logging.getLogger("ebuddy.api.student").exception("Agent 4 chat failed for %s; using the legacy chat service", student_id)
        res = chat_service.handle_message(student_id, req.message)
        res["fallback_used"] = True
        return res

# =========================================================================
# Core-to-Core Domain Endpoints (Adobe PS Learning Loop)
# =========================================================================

@router.get("/{student_id}/budget")
def get_student_budget(student_id: str, week_number: Optional[int] = None):
    if week_number is None:  # the current institute week (Asia/Kolkata clock, official calendar)
        from app.core.clock import get_current_week_number
        week_number = get_current_week_number()
    student = onboarding_service.students.get(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")
    
    # The student's own current-semester courses and weekly-hours limit. This route used to read an attribute that
    # does not exist (it crashed for everyone) and assumed EE2L001 + EE3L004 / ML2L002 + ML2L005 and 15 h for all.
    plan = plan_service.get_or_create(student_id)
    enrolled = [it.course_id for it in plan.items
                if it.item_type == "course" and it.course_id and (it.semester_number or 0) == student.current_semester]
    limits = plan_service.planner.parse_constraints(onboarding_service.constraints.get(student_id, []))
    declared = float(limits["weekly_hours"]) if limits.get("weekly_hours") else 15.0

    budget = budget_engine.calculate_weekly_budget(
        declared_hours=declared,
        enrolled_course_ids=enrolled,
        week_number=week_number,
        cgpa=student.cgpa,
        backlogs=student.backlogs
    )
    return budget

@router.get("/{student_id}/weekly-focus")
def get_weekly_focus(student_id: str, week_number: Optional[int] = None):
    if week_number is None:  # the current institute week (Asia/Kolkata clock, official calendar)
        from app.core.clock import get_current_week_number
        week_number = get_current_week_number()
    student = onboarding_service.students.get(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")

    states = diagnostic_service.skill_states.get(student_id, [])
    # the student's own current-semester courses and weekly-hours limit (it used to assume two fixed courses and 15 h)
    plan = plan_service.get_or_create(student_id)
    enrolled = [it.course_id for it in plan.items
                if it.item_type == "course" and it.course_id and (it.semester_number or 0) == student.current_semester]
    limits = plan_service.planner.parse_constraints(onboarding_service.constraints.get(student_id, []))
    declared = float(limits["weekly_hours"]) if limits.get("weekly_hours") else 15.0
    goal = onboarding_service.goals.get(student_id)
    gtype = "core_industry" if (goal and "industry" in goal.name.lower()) else "core_research"

    plan = weekly_guidance_engine.generate_weekly_focus(
        student_id=student_id,
        programme_id=student.programme_id,
        declared_hours=declared,
        enrolled_course_ids=enrolled,
        skill_states=states,
        week_number=week_number,
        cgpa=student.cgpa,
        backlogs=student.backlogs,
        goal_type=gtype
    )
    return plan.model_dump()

@router.post("/{student_id}/reflection")
def submit_reflection(student_id: str, req: ReflectionRequest):
    sub = ReflectionSubmission(
        week_number=req.week_number,
        week_start=req.week_start,
        worked=req.worked,
        didnt_work=req.didnt_work,
        self_rating=req.self_rating,
        hours_spent=req.hours_spent
    )
    result = weekly_guidance_engine.process_reflection(student_id, sub)
    return result

class MTechMockRequest(BaseModel):
    name: str = Field(default="Full mock", max_length=80)
    score: float = Field(ge=0, le=1000)
    concept_mistakes: int = Field(default=0, ge=0, le=200)
    other_mistakes: int = Field(default=0, ge=0, le=200)

class MTechResultRequest(BaseModel):
    score: float = Field(ge=0, le=1000)
    rank: Optional[int] = Field(default=None, ge=1)

MTECH_ROUTES = [("ROUTE_MTECH_INDIA", "M.Tech in India (GATE)"), ("ROUTE_MSR_INDIA", "MS by Research"),
                ("ROUTE_PHD_INDIA", "Direct PhD"), ("ROUTE_PSU_GATE", "PSU recruitment via GATE"),
                ("ROUTE_CORE_INDUSTRY", "Core industry")]
MTECH_DATA_NOTE = ("All Core-to-M.Tech seed data (papers, cycles, programmes, cut-offs, PSUs, practice questions) is SAMPLE data "
                   "marked verified=FALSE. Results computed from it are illustrations, not advice. Confirm every date and "
                   "cut-off on the official GATE / COAP / institute sites.")


def _mtech_bundle(student_id: str) -> Dict[str, Any]:
    """Everything the Core-to-M.Tech screen shows, computed from the student's own profile and logged mocks."""
    from app.core.clock import get_current_week_number
    from app.engine.eligibility import eligibility_engine
    from app.engine.gate_planner import gate_planner_engine
    from app.engine.gate_readiness_shortlist import gate_readiness_shortlist_engine
    from app.engine.gate_conflicts_and_tracker import gate_conflicts_and_tracker_engine
    from app.services.mtech_progress_service import mtech_progress_service

    st = onboarding_service.ensure_student_onboarded(student_id)
    year = st.year or (st.current_semester + 1) // 2
    paper = "EE" if "EE" in st.programme_id else "MT"
    cgpa = st.cgpa if st.cgpa is not None else 0.0
    plan = plan_service.get_or_create(student_id)
    current_courses = [it.course_id for it in plan.items if it.item_type == "course" and it.course_id
                       and (it.semester_number or 0) == st.current_semester]
    limits = plan_service.planner.parse_constraints(onboarding_service.constraints.get(student_id, []))
    hours = float(limits["weekly_hours"]) if limits.get("weekly_hours") else 12.0
    week = get_current_week_number()

    weeks = gate_planner_engine.compute_weeks_remaining("2027")
    mocks = mtech_progress_service.list_mocks(student_id)
    scores = [m["score"] for m in mocks]
    band = gate_readiness_shortlist_engine.compute_predicted_score_band(scores)
    topic_masteries: Dict[str, float] = {}  # no topic-level GATE evidence is stored yet: priorities use weightage only
    return {
        "student": {"student_id": student_id, "name": st.name, "programme_id": st.programme_id, "year": year,
                    "current_semester": st.current_semester, "cgpa": st.cgpa, "backlogs": st.backlogs},
        "paper_code": paper, "data_note": MTECH_DATA_NOTE,
        "eligibility": eligibility_engine.check_gate_exam_eligibility(year=year, semester=st.current_semester,
                                                                       branch=st.programme_id, primary_paper=paper).model_dump(),
        "routes": [{"route_id": rid, "label": label,
                    **eligibility_engine.evaluate_route_fit(branch=st.programme_id, year=year, cgpa=cgpa, backlogs=st.backlogs,
                                                            target_route=rid, paper_code=paper).model_dump()}
                   for rid, label in MTECH_ROUTES],
        "weeks_remaining": weeks, "weeks_basis": getattr(gate_planner_engine, "last_weeks_basis", ""),
        "template": gate_planner_engine.select_template_and_phases(paper, weeks),
        "topic_priorities": gate_planner_engine.compute_topic_priorities(paper, topic_masteries, current_courses)[:8],
        "topic_note": "No topic-level GATE test results are stored yet, so priorities rank topics by past weightage and prerequisite links only.",
        "weekly_guidance": gate_planner_engine.generate_weekly_guidance(
            student_id, week, paper, cgpa, st.backlogs, hours, current_courses, topic_masteries, weeks),
        "conflicts": [c.model_dump() for c in gate_conflicts_and_tracker_engine.detect_conflicts(week)],
        "milestones": gate_conflicts_and_tracker_engine.get_milestones_schedule("2027"),
        "mocks": mocks,
        "score_band": band.model_dump() if band else None,
        "score_band_note": None if band else f"A score band needs at least 2 full mocks ({len(scores)} logged).",
        "readiness": gate_readiness_shortlist_engine.evaluate_readiness(scores, topic_masteries, mtech_progress_service.error_logs(student_id)),
        "shortlist": gate_readiness_shortlist_engine.compute_shortlist_and_tiers(
            st.programme_id, cgpa, st.backlogs, paper, score_band=band).model_dump() if band else None,
        "excluded_programmes": _mtech_excluded(st.programme_id, cgpa, st.backlogs, paper),
    }


def _mtech_excluded(branch: str, cgpa: float, backlogs: int, paper: str) -> List[Dict[str, Any]]:
    """Programmes the shortlist leaves out because the student is not eligible, with the rule that excludes them."""
    from app.engine.eligibility import eligibility_engine
    from app.kb.core_to_mtech_repo import core_to_mtech_repo
    out = []
    for pid, prog in core_to_mtech_repo.programmes.items():
        e = eligibility_engine.check_programme_eligibility(student_branch=branch, student_cgpa=cgpa, backlogs=backlogs,
                                                           programme_id=pid, paper_code=paper)
        if not e.is_eligible:
            inst = core_to_mtech_repo.institutions.get(prog.institution_id)
            out.append({"programme_id": pid, "institution": getattr(inst, "name", prog.institution_id),
                        "degree": prog.degree, "rule_id": e.rule_id, "reason": (e.reasons or [e.rule_text])[0]})
    return out


@router.get("/{student_id}/mtech")
def get_mtech(student_id: str):
    return _mtech_bundle(student_id)


@router.post("/{student_id}/mtech/mocks")
def record_mtech_mock(student_id: str, req: MTechMockRequest):
    """Logs a full-length GATE mock; the band, readiness and shortlist are recomputed from the logged mocks."""
    from app.services.mtech_progress_service import mtech_progress_service
    onboarding_service.ensure_student_onboarded(student_id)
    try:
        mtech_progress_service.record_mock(student_id, req.name, req.score, req.concept_mistakes, req.other_mistakes)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return _mtech_bundle(student_id)


@router.post("/{student_id}/mtech/post-result")
def mtech_post_result(student_id: str, req: MTechResultRequest):
    """Re-plans after an official GATE result: realistic alternatives when the score is below every Target programme."""
    from app.engine.gate_interview_and_replan import gate_interview_and_replan_engine
    st = onboarding_service.ensure_student_onboarded(student_id)
    out = gate_interview_and_replan_engine.replan_post_result(
        student_id=student_id, actual_score=req.score, actual_rank=req.rank, paper_code="EE" if "EE" in st.programme_id else "MT",
        branch=st.programme_id, cgpa=st.cgpa if st.cgpa is not None else 0.0, backlogs=st.backlogs)
    out["data_note"] = MTECH_DATA_NOTE
    return out


class MTechInterviewRequest(BaseModel):
    topic_id: str = Field(default="GENERAL", max_length=100)
    response: str = Field(min_length=1, max_length=4000)

@router.post("/{student_id}/mtech/interview/evaluate")
def evaluate_mtech_interview(student_id: str, req: MTechInterviewRequest):
    """Scores a typed technical-interview answer with the deterministic GATE interview rubric (no LLM)."""
    from app.engine.gate_interview_and_replan import gate_interview_and_replan_engine
    return gate_interview_and_replan_engine.evaluate_interview_response(req.topic_id, req.response)


def _default_area(programme_id: str) -> str:
    return "AREA_EE_POWER_SYS" if "EE" in programme_id else "AREA_MM_PHYSICAL_MET"


def _dept_code(programme_id: str) -> str:
    return "EE" if "EE" in programme_id else "MM"


@router.get("/{student_id}/research-areas")
def list_research_areas(student_id: str):
    """Research areas of the student's department with their foundation skills (Core-to-Core research route)."""
    student = onboarding_service.ensure_student_onboarded(student_id)
    dept = _dept_code(student.programme_id)
    names = plan_service.planner.skill_names
    areas = []
    for a in core_kb_repo.research_areas.values():
        if a.department != dept:
            continue
        skills = [{"skill_id": x.skill_id, "skill_name": names.get(x.skill_id, x.skill_id), "required_level": x.required_level}
                  for x in core_kb_repo.area_skills if x.area_id == a.area_id]
        areas.append({"area_id": a.area_id, "name": a.name, "description": a.description, "parent_area_id": a.parent_area_id,
                      "foundation_skills": skills, "taster_tasks": len(core_kb_repo.get_tasks_for_area(a.area_id))})
    areas.sort(key=lambda x: (x["parent_area_id"] is not None, x["name"]))
    return {"department": dept, "default_area_id": _default_area(student.programme_id), "areas": areas}

@router.get("/{student_id}/readiness-gate")
def check_readiness_gate(student_id: str, area_id: Optional[str] = None):
    student = onboarding_service.students.get(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")

    target_area = area_id or _default_area(student.programme_id)
    states = diagnostic_service.skill_states.get(student_id, [])
    ev_list = diagnostic_service.evidence_ledger.get(student_id, [])
    # only scores given by a named reviewer count; taster tasks count for the area they belong to
    tasters = [t for t in core_progress_service.reviewed(student_id, "taster_task")
               if getattr(core_kb_repo.taster_tasks.get(t["ref_id"]), "area_id", None) == target_area]
    papers = core_progress_service.reviewed(student_id, "paper_summary")

    res = readiness_gate_engine.evaluate_gate(
        student_id=student_id,
        target_area_id=target_area,
        skill_states=states,
        evidence_ledger=ev_list,
        completed_taster_tasks=tasters,
        completed_paper_summaries=papers,
    )
    out = res.model_dump()
    out["area_id"] = target_area
    out["rule"] = ("Foundation skills need >= 75 with assessed evidence; taster tasks and paper summaries count only "
                   "after a mentor scores them (>= 60). Self-declarations and self-checks never count.")
    return out

@router.get("/{student_id}/taster-tasks")
def get_taster_tasks(student_id: str, area_id: Optional[str] = None):
    student = onboarding_service.ensure_student_onboarded(student_id)
    target_area = area_id or _default_area(student.programme_id)
    
    tasks = core_kb_repo.get_tasks_for_area(target_area)
    # no silent fallback to another area's tasks: an area without tasks says so
    return {"area_id": target_area, "tasks": [t.model_dump() for t in tasks],
            "note": None if tasks else "No taster task is defined for this research area yet."}

@router.post("/{student_id}/taster-tasks/submit")
def submit_taster_task(student_id: str, req: TasterSubmission):
    """
    Stores a taster-task write-up for mentor review. It used to "grade" it by word count (>= 15 words = 85%), which
    is not an assessment. A written answer is scored only by a named reviewer (admin API) before it counts.
    """
    onboarding_service.ensure_student_onboarded(student_id)
    task = core_kb_repo.taster_tasks.get(req.task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Taster task not found.")
    try:
        entry = core_progress_service.submit(student_id, "taster_task", task.id, req.submission_text, title=task.prompt[:120])
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {**entry, "rubric": task.rubric,
            "message": "Submitted for mentor review. It counts towards the readiness gate once a mentor scores it 60 or more."}


@router.get("/{student_id}/core-progress")
def get_core_progress(student_id: str):
    """Taster-task and paper-summary submissions (with review status) and paper self-checks."""
    onboarding_service.ensure_student_onboarded(student_id)
    return core_progress_service.list_for(student_id)


@router.get("/{student_id}/faculty-matches")
def get_faculty_matches(student_id: str, area_ids: Optional[str] = None):
    student = onboarding_service.students.get(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")

    dept = student.programme_id
    states = diagnostic_service.skill_states.get(student_id, [])
    target_areas = [a.strip() for a in area_ids.split(",")] if area_ids else (["AREA_EE_POWER_SYS", "AREA_EE_POWER_ELEC"] if "EE" in dept else ["AREA_MM_PHYSICAL_MET", "AREA_MM_CORROSION"])

    matches = faculty_matcher_engine.rank_faculty(
        student_department=dept,
        target_area_ids=target_areas,
        skill_states=states,
        top_k=5
    )
    return {"matches": [m.model_dump() for m in matches]}

@router.get("/{student_id}/faculty-projects")
def get_faculty_projects(student_id: str, faculty_ids: str = Query(..., max_length=2000)):
    """
    Research projects of the given faculty (comma-separated ids), read from the institute project seed data.
    Read-only and additive: used by the Core-to-Core screen's "Projects" dropdown on each professor.
    """
    from app.kb.research_projects_repo import projects_for
    onboarding_service.ensure_student_onboarded(student_id)
    ids = [x.strip() for x in faculty_ids.split(",") if x.strip()][:25]
    return {"projects": projects_for(ids),
            "note": ("From the institute's research-project lists. Rows marked compiled were gathered from secondary "
                     "pages and are not verified; confirm details with the professor or the department.")}


@router.post("/{student_id}/approach")
def create_approach_package(student_id: str, req: ApproachCreateRequest):
    student = onboarding_service.students.get(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")

    states = diagnostic_service.skill_states.get(student_id, [])
    draft = approach_service.generate_approach_package(
        student=student,
        faculty_id=req.faculty_id,
        skill_states=states,
        available_hours_weekly=req.available_hours_weekly or 12.0
    )
    return draft.model_dump()

@router.patch("/{student_id}/approach")
def update_approach_status(student_id: str, req: ApproachStatusUpdateRequest):
    try:
        updated = approach_service.update_approach_status(
            student_id=student_id,
            faculty_id=req.faculty_id,
            status=req.status,
            days_since_sent=req.days_since_sent or 0,
            alternative_faculty_id=req.alternative_faculty_id
        )
        return updated.model_dump()
    except (ValueError, KeyError) as e:  # expected errors only; anything else is a logged 500
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/{student_id}/papers")
def list_papers(student_id: str, area_id: Optional[str] = None, limit: int = Query(30, ge=1, le=120)):
    """Papers in the institute library for the student's department, open-access first, newest first."""
    student = onboarding_service.ensure_student_onboarded(student_id)
    prefix = f"PAPER_{_dept_code(student.programme_id)}_"
    wanted_skills = {x.skill_id for x in core_kb_repo.area_skills if x.area_id == area_id} if area_id else set()
    rows = []
    for p in core_kb_repo.papers.values():
        if not p.id.startswith(prefix):
            continue
        # only reviewed paper-to-skill mappings say anything about relevance (ISSUE_PAPER_SKILL_PLACEHOLDER)
        skills = sorted({ps.skill_id for ps in core_kb_repo.paper_skills if ps.paper_id == p.id and ps.reviewed})
        overlap = len(wanted_skills & set(skills))
        rows.append({"paper_id": p.id, "title": p.title, "year": p.year, "venue": p.venue, "open_access": p.open_access,
                     "skills": skills, "area_skill_overlap": overlap})
    # most relevant to the area first (shared foundation skills), then open access, then newest
    rows.sort(key=lambda r: (-r["area_skill_overlap"], not r["open_access"], -(r["year"] or 0), r["paper_id"]))
    mapped = any(r["skills"] for r in rows)
    note = "Library records cite the institute library page generally, not per paper; full text is served only for open-access papers."
    if area_id and not mapped:
        note = ("Papers are not mapped to research areas yet (the existing mapping is a department-wide placeholder), so this is "
                "the whole department library, not a list chosen for this area. ") + note
    return {"count": len(rows), "papers": rows[:limit], "area_relevance": mapped, "note": note}


@router.get("/{student_id}/paper/{paper_id}")
def get_paper_insights(student_id: str, paper_id: str):
    try:
        insights = paper_reader_service.get_paper_insights(paper_id)
        return insights
    except (ValueError, KeyError) as e:  # expected errors only; anything else is a logged 500
        raise HTTPException(status_code=404, detail=str(e))

@router.post("/{student_id}/paper/{paper_id}/quiz")
def check_paper_quiz(student_id: str, paper_id: str, req: PaperQuizRequest):
    """
    Grades the comprehension self-check against each question's own key. It used to mark any answer "A" as correct
    whatever the question. The questions are generic, so the result is a self-check only: the readiness gate's paper
    criterion needs a mentor-reviewed summary (POST .../paper/{paper_id}/summary).
    """
    onboarding_service.ensure_student_onboarded(student_id)
    try:
        quiz = paper_reader_service.get_paper_insights(paper_id)["comprehension_quiz"]
    except (ValueError, KeyError) as e:
        raise HTTPException(status_code=404, detail=str(e))
    keys = {q["question_id"]: q["correct_option"] for q in quiz}
    unknown = [qid for qid in req.answers if qid not in keys]
    if unknown or not req.answers:
        raise HTTPException(status_code=422, detail=f"Answer the questions of this paper's check (unknown: {unknown}).")
    results = {qid: (str(ans).strip().upper()[:1] == keys[qid]) for qid, ans in req.answers.items()}
    correct, total = sum(results.values()), len(keys)
    score = 100.0 * correct / total
    core_progress_service.record_self_check(student_id, paper_id, score, correct, total)
    return {"paper_id": paper_id, "score": round(score, 1), "correct": correct, "total": total, "results": results,
            "counts_towards_gate": False,
            "feedback": "Self-check recorded. Write a short summary of the paper for mentor review to meet the readiness gate."}


@router.post("/{student_id}/paper/{paper_id}/summary")
def submit_paper_summary(student_id: str, paper_id: str, req: PaperSummaryRequest):
    """Stores a paper summary for mentor review (counts towards the readiness gate once scored >= 60)."""
    onboarding_service.ensure_student_onboarded(student_id)
    paper = core_kb_repo.papers.get(paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail="Paper not found.")
    try:
        return core_progress_service.submit(student_id, "paper_summary", paper_id, req.summary_text, title=paper.title[:160])
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/{student_id}/project/kickoff")
def kickoff_project(student_id: str, req: ProjectKickoffRequest):
    proj = project_kickoff_service.kickoff_research_project(
        student_id=student_id,
        faculty_id=req.faculty_id,
        project_title=req.project_title
    )
    return proj

@router.post("/{student_id}/project/log")
def log_project_entry(student_id: str, req: ResearchLogRequest):
    entry = project_kickoff_service.log_research_progress(
        student_id=student_id,
        week_number=req.week_number,
        summary=req.summary,
        findings=req.findings,
        blockers=req.blockers
    )
    return entry.model_dump()

@router.get("/{student_id}/industry-roadmap")
def get_industry_roadmap(student_id: str):
    student = onboarding_service.students.get(student_id)
    dept = student.programme_id if student else "BTECH_EE"
    roadmap = project_kickoff_service.get_industry_roadmap(dept)
    return roadmap
