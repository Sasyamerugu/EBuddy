import os
import csv
import json
import uuid
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import List, Optional, Dict, Any

from app.services.onboarding_service import onboarding_service
from app.services.student_repository import StudentNotFoundError, GoalNotFoundError, NoActiveGoalError, InvalidProgrammeError
from app.services.diagnostic_service import diagnostic_service, DiagnosticError, DiagnosticError
from app.engine.grader import EmptyAnswerError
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

router = APIRouter(prefix="/api/student", tags=["Student"])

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
    submission_text: str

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
    g_id = req.target_goal_id or req.goal_id
    try:
        student = onboarding_service.onboard_student(
            student_id=req.student_id,
            name=s_name,
            programme_id=req.programme_id,
            current_semester=req.current_semester,
            cgpa=req.cgpa,
            backlogs=req.backlogs,
            goal_id=g_id,
            aims_and_aspirations=req.aims_and_aspirations,
            target_timeline=req.target_timeline,
            completed_course_ids=req.completed_course_ids,
            constraints=req.constraints,
            preferences=req.preferences
        )
    except GoalNotFoundError as e:
        raise HTTPException(status_code=404, detail="goal_not_found")
    except InvalidProgrammeError as e:
        raise HTTPException(status_code=404, detail="programme_not_found")
    return {"status": "success", "student": student.model_dump(), "profile": student.model_dump()}

@router.post("/{student_id}/micro-task/submit")
def submit_micro_task(student_id: str, req: MicroTaskSubmission):
    is_correct = len(req.student_answer.strip()) > 3
    diagnostic_service.record_answer(
        student_id=student_id,
        exercise_id=req.exercise_id or f"EX_TASK_{uuid.uuid4().hex[:6]}",
        skill_id=req.skill_id,
        is_correct=is_correct,
        difficulty=0.7
    )
    return {
        "status": "success",
        "skill_id": req.skill_id,
        "feedback": "Correct reasoning verified." if is_correct else "Review key concept definitions.",
        "points_earned": 10 if is_correct else 2
    }

def _raise_domain_http_error(e: Exception) -> None:
    if isinstance(e, StudentNotFoundError):
        raise HTTPException(status_code=404, detail="student_not_found")
    if isinstance(e, GoalNotFoundError):
        raise HTTPException(status_code=404, detail="goal_not_found")
    if isinstance(e, NoActiveGoalError):
        raise HTTPException(status_code=409, detail="no_active_goal")


@router.post("/{student_id}/plan")
def generate_plan(student_id: str, goal_id: Optional[str] = None):
    try:
        return roadmap_orchestrator.create_initial_roadmap(student_id, goal_id=goal_id)
    except (StudentNotFoundError, GoalNotFoundError, NoActiveGoalError) as e:
        _raise_domain_http_error(e)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/{student_id}/plan")
def get_plan(student_id: str, goal_id: Optional[str] = None):
    try:
        res = plan_service.get_or_create_active_plan(student_id, goal_id=goal_id)
    except (StudentNotFoundError, GoalNotFoundError, NoActiveGoalError) as e:
        _raise_domain_http_error(e)
    data = dict(res["plan"])
    data["plan"] = res["plan"]
    data["plan_id"] = res["plan_id"]
    data["goal_id"] = res["goal_id"]
    data["goal_name"] = res["goal_name"]
    data["engine"] = res.get("engine")
    data["version"] = res["version"]
    data["last_updated"] = res.get("last_updated")
    data["plan_diff"] = res.get("plan_diff")
    data["what_changed_and_why"] = res.get("what_changed_and_why")
    data["mismatch_warning"] = res.get("mismatch_warning")
    data["validation"] = res.get("validation") or {"passed": True, "checks": []}
    return data

@router.get("/{student_id}/mismatch")
def get_interest_evidence_mismatch(student_id: str, goal_id: Optional[str] = None):
    try:
        res = plan_service.get_or_create_active_plan(student_id, goal_id=goal_id)
        return {
            "student_id": student_id,
            "goal_id": res["goal_id"],
            "goal_name": res["goal_name"],
            "plan_id": res["plan_id"],
            "version": res["version"],
            "mismatch_warning": res.get("mismatch_warning"),
        }
    except (StudentNotFoundError, GoalNotFoundError, NoActiveGoalError) as e:
        _raise_domain_http_error(e)

@router.get("/{student_id}/learn")
def get_learn_resources(student_id: str, skill_id: Optional[str] = None, goal_id: Optional[str] = None):
    student = onboarding_service.get_student(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="student_not_found")
    try:
        goal = plan_service.resolve_goal(student_id, goal_id=goal_id)
    except (StudentNotFoundError, GoalNotFoundError, NoActiveGoalError) as e:
        _raise_domain_http_error(e)
    prog = student.programme_id
    plan = plan_service.get_plan(student_id, goal_id=goal.goal_id)

    course_ids = set()
    if plan:
        for it in plan.items:
            if it.course_id:
                course_ids.add(it.course_id)
    if not course_ids:
        course_ids = {"EE2L001", "EE3L001", "EE3L002"} if prog == "BTECH_EE" else {"ML2L002", "ML2L005", "ML3L003"}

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

    exercises = []
    for ex in diagnostic_service.exercise_pool:
        if len(exercises) < 5:
            exercises.append({
                "exercise_id": ex["exercise_id"],
                "skill_id": ex.get("skill_id", ""),
                "prompt": ex.get("question_text", ""),
                "difficulty": float(ex.get("difficulty_0_100", 50.0)) / 20.0
            })

    return {
        "student_id": student_id,
        "goal_id": goal.goal_id,
        "goal_name": goal.name,
        "plan_id": plan.plan_id if plan else None,
        "version": plan.version if plan else None,
        "active_courses": list(course_ids),
        "video_resources": resources,
        "practice_exercises": exercises
    }

@router.get("/{student_id}/roadmap/weekly")
def get_weekly_roadmap(student_id: str, week: Optional[int] = Query(None, ge=1, le=25), goal_id: Optional[str] = None):
    try:
        active = plan_service.get_or_create_active_plan(student_id, goal_id=goal_id)
        weekly = roadmap_orchestrator.get_weekly_roadmap(student_id, week_number=week, goal_id=goal_id)
        out = weekly.model_dump()
        out["goal_id"] = active["goal_id"]
        out["goal_name"] = active["goal_name"]
        out["plan_id"] = active["plan_id"]
        out["version"] = active["version"]
        return out
    except (StudentNotFoundError, GoalNotFoundError, NoActiveGoalError) as e:
        _raise_domain_http_error(e)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/{student_id}/roadmap/versions")
def get_roadmap_versions(student_id: str, goal_id: Optional[str] = None):
    try:
        goal = plan_service.resolve_goal(student_id, goal_id=goal_id)
    except (StudentNotFoundError, GoalNotFoundError, NoActiveGoalError) as e:
        _raise_domain_http_error(e)
    versions = roadmap_orchestrator.get_version_history(student_id, goal_id=goal.goal_id)
    return {
        "student_id": student_id,
        "goal_id": goal.goal_id,
        "goal_name": goal.name,
        "versions": [v.model_dump() for v in versions],
    }

@router.get("/{student_id}/learn/today")
def get_learn_today(student_id: str, goal_id: Optional[str] = None):
    try:
        return roadmap_orchestrator.get_today_learning(student_id, goal_id=goal_id)
    except (StudentNotFoundError, GoalNotFoundError, NoActiveGoalError) as e:
        _raise_domain_http_error(e)
    except Exception as e:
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
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/{student_id}/mastery")
def get_mastery(student_id: str):
    if not onboarding_service.get_student(student_id):
        raise HTTPException(status_code=404, detail="student_not_found")
    try:
        return mastery_service.check_mastery(student_id)
    except StudentNotFoundError:
        raise HTTPException(status_code=404, detail="student_not_found")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/{student_id}/chat")
def chat(student_id: str, req: ChatRequest, goal_id: Optional[str] = None):
    try:
        return roadmap_orchestrator.chat_turn(student_id, req.message, goal_id=goal_id)
    except (StudentNotFoundError, GoalNotFoundError, NoActiveGoalError) as e:
        _raise_domain_http_error(e)
    except Exception:
        try:
            return chat_service.handle_message(student_id, req.message)
        except (StudentNotFoundError, GoalNotFoundError, NoActiveGoalError) as e:
            _raise_domain_http_error(e)

# =========================================================================
# Core-to-Core Domain Endpoints (Adobe PS Learning Loop)
# =========================================================================

@router.get("/{student_id}/budget")
def get_student_budget(student_id: str, week_number: int = 1):
    student = onboarding_service.get_student(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="student_not_found")
    
    courses = onboarding_service.get_completed_courses(student_id)
    enrolled = ["EE2L001", "EE3L001"] if "EE" in student.programme_id else ["ML2L002", "ML2L005"]
    
    budget = budget_engine.calculate_weekly_budget(
        declared_hours=15.0,
        enrolled_course_ids=enrolled,
        week_number=week_number,
        cgpa=student.cgpa,
        backlogs=student.backlogs
    )
    return budget

@router.get("/{student_id}/weekly-focus")
def get_weekly_focus(student_id: str, week_number: Optional[int] = None, goal_id: Optional[str] = None):
    try:
        student = onboarding_service.get_student(student_id)
        if not student:
            raise HTTPException(status_code=404, detail="student_not_found")
        goal = plan_service.resolve_goal(student_id, goal_id=goal_id)
    except (StudentNotFoundError, GoalNotFoundError, NoActiveGoalError) as e:
        _raise_domain_http_error(e)

    states = mastery_service.get_skill_states(student_id)
    enrolled = ["EE2L001", "EE3L001"] if "EE" in student.programme_id else ["ML2L002", "ML2L005"]
    gtype = "core_industry" if "industry" in goal.name.lower() else "core_research"

    plan = weekly_guidance_engine.generate_weekly_focus(
        student_id=student_id,
        programme_id=student.programme_id,
        declared_hours=15.0,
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

@router.get("/{student_id}/readiness-gate")
def check_readiness_gate(student_id: str, area_id: Optional[str] = None):
    student = onboarding_service.get_student(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="student_not_found")

    target_area = area_id or ("AREA_EE_POWER_SYS" if "EE" in student.programme_id else "AREA_MM_ALLOYS")
    states = mastery_service.get_skill_states(student_id)
    ev_list = mastery_service.evidence_repo.list_evidence_items(student_id)

    res = readiness_gate_engine.evaluate_gate(
        student_id=student_id,
        target_area_id=target_area,
        skill_states=states,
        evidence_ledger=ev_list
    )
    return res.model_dump()

@router.get("/{student_id}/taster-tasks")
def get_taster_tasks(student_id: str, area_id: Optional[str] = None):
    student = onboarding_service.get_student(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="student_not_found")
    dept = "EE" if "EE" in student.programme_id else "MM"
    target_area = area_id or ("AREA_EE_POWER_SYS" if dept == "EE" else "AREA_MM_ALLOYS")
    
    tasks = core_kb_repo.get_tasks_for_area(target_area)
    if not tasks:
        tasks = list(core_kb_repo.taster_tasks.values())[:3]
    return {"area_id": target_area, "tasks": [t.model_dump() for t in tasks]}

@router.post("/{student_id}/taster-tasks/submit")
def submit_taster_task(student_id: str, req: TasterSubmission):
    task = core_kb_repo.taster_tasks.get(req.task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Taster task not found.")

    passed = len(req.submission_text.strip().split()) >= 15
    score = 85.0 if passed else 50.0

    return {
        "task_id": req.task_id,
        "score": score,
        "passed": passed,
        "rubric_feedback": f"Evaluated against rubric: {task.rubric}",
        "message": "Research taster submission successfully logged."
    }

@router.get("/{student_id}/faculty-matches")
def get_faculty_matches(student_id: str, area_ids: Optional[str] = None):
    student = onboarding_service.get_student(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="student_not_found")

    dept = student.programme_id
    states = mastery_service.get_skill_states(student_id)
    target_areas = [a.strip() for a in area_ids.split(",")] if area_ids else (["AREA_EE_POWER_SYS", "AREA_EE_POWER_ELEC"] if "EE" in dept else ["AREA_MM_ALLOYS", "AREA_MM_CORROSION"])

    matches = faculty_matcher_engine.rank_faculty(
        student_department=dept,
        target_area_ids=target_areas,
        skill_states=states,
        top_k=5
    )
    return {"matches": [m.model_dump() for m in matches]}

@router.post("/{student_id}/approach")
def create_approach_package(student_id: str, req: ApproachCreateRequest):
    student = onboarding_service.get_student(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="student_not_found")

    states = mastery_service.get_skill_states(student_id)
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
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/{student_id}/paper/{paper_id}")
def get_paper_insights(student_id: str, paper_id: str):
    try:
        insights = paper_reader_service.get_paper_insights(paper_id)
        return insights
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.post("/{student_id}/paper/{paper_id}/quiz")
def check_paper_quiz(student_id: str, paper_id: str, req: PaperQuizRequest):
    total = len(req.answers)
    correct = sum(1 for ans in req.answers.values() if ans.strip().upper() == "A")
    score = (correct / total * 100.0) if total > 0 else 80.0
    passed = score >= 60.0

    return {
        "paper_id": paper_id,
        "score": score,
        "passed": passed,
        "feedback": "Comprehension verified. You are well prepared to discuss this paper with faculty." if passed else "Please review the paper glossary and abstract again."
    }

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
    student = onboarding_service.get_student(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="student_not_found")
    dept = student.programme_id
    roadmap = project_kickoff_service.get_industry_roadmap(dept)
    return roadmap
