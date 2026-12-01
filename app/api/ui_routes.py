import os
import subprocess
import logging
from pathlib import Path
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, HTTPException, Query, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.config import settings
from app.db.session import get_db
from app.contracts.student import StudentProfile
from app.contracts.goal import Goal
from app.contracts.kb import Exercise
from app.contracts.proposal import ChangeProposal
from app.kb.repositories import CourseRepo, GoalRepo, ResourceRepo
from app.services.onboarding_service import onboarding_service
from app.services.student_repository import StudentNotFoundError, GoalNotFoundError, NoActiveGoalError
from app.services.diagnostic_service import diagnostic_service, DiagnosticError
from app.engine.grader import EmptyAnswerError
from app.services.plan_service import plan_service
from app.services.roadmap_orchestrator import roadmap_orchestrator
from app.core.clock import today as clock_today

logger = logging.getLogger("ebuddy.ui_api")

router = APIRouter(prefix="/api", tags=["UI-Endpoints"])

# In-memory singletons for KB queries
course_repo = CourseRepo()
goal_repo = GoalRepo()
resource_repo = ResourceRepo()

# Pydantic schemas
class GenerateRoadmapRequest(BaseModel):
    student_id: str
    goal_id: Optional[str] = None

class DiagnosticStartRequest(BaseModel):
    student_id: str
    goal_id: Optional[str] = None

class DiagnosticAnswerRequest(BaseModel):
    student_id: Optional[str] = None
    session_id: Optional[str] = None
    exercise_id: str
    answer: str

class ChatQueryRequest(BaseModel):
    student_id: str
    message: str

class ProposalDecisionRequest(BaseModel):
    approve: bool
    feedback: Optional[str] = None

class SetActiveGoalRequest(BaseModel):
    goal_id: str

def _is_llm_configured() -> bool:
    key = (settings.LLM_API_KEY or "").strip()
    return bool(
        key 
        and key.lower() not in ["", "placeholder", "your-api-key-here", "your_key", "sk-placeholder"]
        and not key.startswith("your_api_key")
    )

def _decorate_plan(
    plan_dict: Dict[str, Any],
    student_id: str,
    goal_id: Optional[str] = None,
    goal_name: Optional[str] = None,
    last_updated: Optional[str] = None,
    engine: Optional[str] = None,
) -> Dict[str, Any]:
    """Adds course title, credits, verification status, goal metadata, and KB code badges to each item."""
    resolved_goal_id = goal_id or plan_dict.get("goal_id")
    resolved_goal_name = goal_name
    if not resolved_goal_name and resolved_goal_id:
        kb_g = onboarding_service.repository.get_kb_goal(resolved_goal_id)
        if kb_g:
            resolved_goal_name = kb_g.get("name")

    items = plan_dict.get("items", [])
    enriched_items = []
    total_credits = 0.0

    for it in items:
        cid = it.get("course_id")
        course = course_repo.get_by_id(cid) if cid else None
        
        status = "draft_for_review"
        credits = 0.0
        reason_obj = it.get("reason") or {}
        title = reason_obj.get("intent") or "Self-Directed Activity"
        
        if course:
            status = getattr(course, "status", "verified")
            credits = float(getattr(course, "credits", 0.0))
            title = course.title
            total_credits += credits

        ex_id = it.get("exercise_id")
        res_id = it.get("resource_id")
        kb_refs = it.get("kb_refs") or []

        enriched = dict(it)
        enriched["title"] = title
        enriched["credits"] = credits
        enriched["status"] = status
        enriched["kb_code"] = cid or ex_id or res_id or (kb_refs[0] if kb_refs else "N/A")
        enriched_items.append(enriched)

    # Group by semester
    semesters: Dict[int, List[Dict[str, Any]]] = {}
    for it in enriched_items:
        s = it.get("semester_number", 1)
        semesters.setdefault(s, []).append(it)

    # Warnings from validator
    val_report = plan_dict.get("validation_report") or {}
    warnings = val_report.get("warnings", [])

    # Pending proposals
    pending = roadmap_orchestrator.list_pending_proposals(student_id)

    return {
        "plan_id": plan_dict.get("plan_id"),
        "student_id": student_id,
        "goal_id": resolved_goal_id,
        "goal_name": resolved_goal_name,
        "engine": engine or plan_dict.get("engine"),
        "version": plan_dict.get("version", 1),
        "last_updated": last_updated or plan_dict.get("last_updated"),
        "committed_by": "Agent 1 (Roadmap Planner)",
        "total_items": len(enriched_items),
        "total_credits": total_credits,
        "warnings": warnings,
        "unachievable_explanations": val_report.get("unachievable_requests", []),
        "semesters": [
            {
                "semester_number": s_num,
                "semester_credits": sum(i["credits"] for i in s_items),
                "items": s_items
            }
            for s_num, s_items in sorted(semesters.items())
        ],
        "items": enriched_items,
        "pending_proposals": [p.model_dump() for p in pending]
    }

# -----------------------------------------------------------------------------
# 1. Students Endpoint (Page 1)
# -----------------------------------------------------------------------------
@router.get("/students")
def list_synthetic_students():
    """Lists all persisted student profiles from PostgreSQL."""
    students = onboarding_service.list_students()
    return {
        "count": len(students),
        "students": students
    }

@router.get("/students/{student_id}")
def get_student_details(student_id: str):
    """Returns persisted profile, goals, active_goal, and completed courses for a student."""
    try:
        return onboarding_service.get_student_details(student_id)
    except StudentNotFoundError:
        raise HTTPException(status_code=404, detail="student_not_found")

@router.put("/students/{student_id}/active-goal")
def set_student_active_goal(student_id: str, req: SetActiveGoalRequest):
    """Sets the single active goal for a student in student.goal (is_active=TRUE)."""
    try:
        active_goal = onboarding_service.set_active_goal(student_id, req.goal_id)
        return {
            "student_id": student_id,
            "active_goal": {
                "goal_id": active_goal["goal_id"],
                "name": active_goal["name"],
                "status": active_goal.get("status") or "draft_for_review",
            },
        }
    except StudentNotFoundError:
        raise HTTPException(status_code=404, detail="student_not_found")
    except GoalNotFoundError:
        raise HTTPException(status_code=404, detail="goal_not_found")

@router.get("/skills")
def list_skills(db: Session = Depends(get_db)):
    """Returns mapping of skill_id to human-readable name from kb.skill in PostgreSQL (no CSV fallback)."""
    try:
        rows = db.execute(text("SELECT skill_id, name FROM kb.skill")).fetchall()
        return {r[0]: r[1] for r in rows}
    except Exception as e:
        logger.error(f"Database unavailable querying kb.skill: {e}")
        raise HTTPException(status_code=503, detail="Database unavailable while fetching skills")

# -----------------------------------------------------------------------------
# 2. Goals Endpoint (Page 2)
# -----------------------------------------------------------------------------
@router.get("/goals")
def list_goals(programme_id: Optional[str] = Query(None)):
    """
    Returns goals from PostgreSQL kb.goal filtered by student's branch plus cross-branch goals.
    """
    all_goals = onboarding_service.repository.list_kb_goals()
    filtered = []
    cross_branch_ids = {
        "GOAL_CROSS_SDE_DATA",
        "GOAL_UPSC_COMPETITIVE",
        "GOAL_UPSC_CSE",
        "GOAL_TECH_STARTUP",
        "GOAL_STARTUP_FOUNDER",
        "GOAL_CORE_TO_MBA",
    }

    for g in all_goals:
        gid = g["goal_id"]
        is_cross = gid in cross_branch_ids

        if not programme_id:
            filtered.append(g)
        elif programme_id == "BTECH_EE":
            if gid.startswith("GOAL_EE_") or is_cross:
                filtered.append(g)
        elif programme_id in ["BTECH_MM", "BTECH_MME"]:
            if gid.startswith("GOAL_MM_") or is_cross:
                filtered.append(g)
        else:
            if is_cross:
                filtered.append(g)

    # Enrich with skill requirements count
    result = []
    for g in filtered:
        reqs = plan_service.goal_requirements.get(g["goal_id"], [])
        result.append({
            "goal_id": g["goal_id"],
            "name": g["name"],
            "category": g.get("category"),
            "track": g.get("track"),
            "description": g.get("description"),
            "status": g.get("status", "draft_for_review"),
            "source_id": g.get("source_id"),
            "skill_requirements_count": len(reqs)
        })

    return {
        "count": len(result),
        "programme_id": programme_id,
        "goals": result
    }

# -----------------------------------------------------------------------------
# 3. Roadmap Endpoints (Page 3)
# -----------------------------------------------------------------------------
@router.post("/roadmap/generate")
def generate_roadmap(req: GenerateRoadmapRequest):
    """
    Explicitly builds & persists a new roadmap plan version using Agent 1.
    Decorates all courses with title, credits, skill-gap reason, and draft/verified badges.
    """
    if not onboarding_service.get_student(req.student_id):
        raise HTTPException(status_code=404, detail="student_not_found")
    try:
        if req.goal_id:
            onboarding_service.set_active_goal(req.student_id, req.goal_id)
        res = roadmap_orchestrator.create_initial_roadmap(req.student_id, goal_id=req.goal_id)
        raw_plan = res.get("plan", {})
        decorated = _decorate_plan(
            raw_plan,
            req.student_id,
            goal_id=res.get("goal_id"),
            goal_name=res.get("goal_name"),
            last_updated=res.get("last_updated"),
            engine=res.get("engine"),
        )
        decorated["unchanged"] = bool(res.get("unchanged", False))
        return decorated
    except StudentNotFoundError:
        raise HTTPException(status_code=404, detail="student_not_found")
    except GoalNotFoundError:
        raise HTTPException(status_code=404, detail="goal_not_found")
    except NoActiveGoalError:
        raise HTTPException(status_code=409, detail="no_active_goal")
    except Exception as e:
        logger.error(f"Error generating roadmap: {e}")
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/roadmap/{student_id}")
def get_current_roadmap(student_id: str, goal_id: Optional[str] = None):
    """
    Returns the stored active roadmap plan for the student's active goal (or ?goal_id=).
    Only if none exists in DB does Agent 1 build v1; never rebuilds an existing active plan on GET.
    """
    try:
        res = plan_service.get_or_create_active_plan(student_id, goal_id=goal_id)
        return _decorate_plan(
            res["plan"],
            student_id,
            goal_id=res.get("goal_id"),
            goal_name=res.get("goal_name"),
            last_updated=res.get("last_updated"),
            engine=res.get("engine"),
        )
    except StudentNotFoundError:
        raise HTTPException(status_code=404, detail="student_not_found")
    except GoalNotFoundError:
        raise HTTPException(status_code=404, detail="goal_not_found")
    except NoActiveGoalError:
        raise HTTPException(status_code=409, detail="no_active_goal")

# -----------------------------------------------------------------------------
# 4. Diagnostic Quiz Endpoints (Page 4)
# -----------------------------------------------------------------------------
@router.post("/diagnostic/start")
def start_diagnostic(req: DiagnosticStartRequest):
    """Initializes or resumes adaptive diagnostic assessment session."""
    try:
        res = diagnostic_service.start(req.student_id, req.goal_id)
        ret = {
            "session_id": res["session_id"],
            "resumed": res["resumed"],
            "status": res["status"],
            "question": res["question"],
            "progress": res["progress"],
            "student_id": req.student_id,
            "completion_reason": res.get("completion_reason")
        }
        if "skills_without_items" in res:
            ret["skills_without_items"] = res["skills_without_items"]
        return ret
    except DiagnosticError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)

@router.get("/diagnostic/next")
def get_diagnostic_next(session_id: str = Query(...), student_id: str = Query(...)):
    """READ-ONLY: returns current question for session without advancing."""
    try:
        res = diagnostic_service.next(student_id, session_id)
        return {
            "session_id": res["session_id"],
            "status": res["status"],
            "question": res["question"],
            "completion_reason": res.get("completion_reason"),
            "progress": res["progress"]
        }
    except DiagnosticError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)

@router.post("/diagnostic/answer")
def submit_diagnostic_answer_unified(req: DiagnosticAnswerRequest):
    """Submits answer for current question in session."""
    student_id = req.student_id
    if not student_id:
        raise HTTPException(status_code=400, detail="student_id is required")
    session_id = req.session_id
    if not session_id:
        active = diagnostic_service.repository.get_active_session(student_id)
        if not active:
            raise HTTPException(status_code=404, detail="session_not_found")
        session_id = active["session_id"]

    ans = req.answer
    try:
        res = diagnostic_service.answer(student_id, session_id, req.exercise_id, ans)
        ret = {
            "is_correct": res["is_correct"],
            "score": res["score"],
            "item_status": res["item_status"],
            "status": res["status"],
            "next_question": res["next_question"],
            "completion_reason": res.get("completion_reason"),
            "progress": res["progress"],
            "session_id": res["session_id"],
            "feedback": res.get("feedback"),
            "mastery_update": res.get("mastery_update")
        }
        if "skills_without_items" in res:
            ret["skills_without_items"] = res["skills_without_items"]
        return ret
    except DiagnosticError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    except EmptyAnswerError as e:
        raise HTTPException(status_code=422, detail="empty_answer")

@router.get("/diagnostic/{session_id}/review")
def get_diagnostic_review(session_id: str, student_id: str = Query(...)):
    """Returns detailed review of completed diagnostic session. 409 if not completed; 404 if not found/mismatch."""
    try:
        return diagnostic_service.get_review(student_id, session_id)
    except DiagnosticError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)

# -----------------------------------------------------------------------------
# 5. Tutor Chat Endpoint (Page 5)
# -----------------------------------------------------------------------------
@router.post("/chat")
def handle_chat_message(req: ChatQueryRequest):
    """
    Processes chat through IntentRouter -> Explainer via app/llm/client.py.
    If LLM key is a placeholder, returns clear 'LLM not configured' message.
    Always includes cited KB codes.
    """
    student = onboarding_service.get_student(req.student_id)
    if not student:
        raise HTTPException(status_code=404, detail="student_not_found")
    llm_ready = _is_llm_configured()

    try:
        chat_res = roadmap_orchestrator.chat_turn(req.student_id, req.message)
    except StudentNotFoundError:
        raise HTTPException(status_code=404, detail="student_not_found")
    except NoActiveGoalError:
        raise HTTPException(status_code=409, detail="no_active_goal")
    except Exception as e:
        logger.error(f"Chat execution error: {e}")
        chat_res = {
            "inferred_intent": "general_guidance",
            "response": f"I am your academic assistant. Regarding '{req.message}': please refer to your course syllabus and advisor.",
            "proposal": None
        }

    raw_response = chat_res.get("response", "")
    
    # If LLM is not configured, prepend notification
    if not llm_ready:
        banner = "⚠️ [LLM Not Configured] Running in deterministic mode grounded in verified KB curriculum records.\n\n"
        final_response = banner + raw_response
    else:
        final_response = raw_response

    # Extract cited KB codes
    plan = plan_service.get_plan(req.student_id)
    cited_codes = []
    
    if plan:
        for it in plan.items[:5]:
            if it.course_id and it.course_id not in cited_codes:
                cited_codes.append(it.course_id)
    if not cited_codes:
        cited_codes = ["EE1L001", "CS1L001", "MA1L001"] if (student and student.programme_id == "BTECH_EE") else ["ML2L002", "ML2L003", "PH1L001"]

    return {
        "student_id": req.student_id,
        "inferred_intent": chat_res.get("inferred_intent", "curriculum_query"),
        "response": final_response,
        "proposal": chat_res.get("proposal"),
        "cited_kb_codes": cited_codes,
        "llm_configured": llm_ready,
        "disclaimer": chat_res.get("disclaimer", "Official institutional regulations supersede AI advisories.")
    }

# -----------------------------------------------------------------------------
# 6. Approvals Endpoints (Page 6)
# -----------------------------------------------------------------------------
@router.get("/proposals/{student_id}")
def get_pending_proposals(student_id: str):
    """Lists pending ChangeProposals created by Agents 2, 3, or 4."""
    proposals = roadmap_orchestrator.list_pending_proposals(student_id)
    return {
        "student_id": student_id,
        "pending_count": len(proposals),
        "proposals": [p.model_dump() for p in proposals]
    }

@router.post("/proposals/{student_id}/{proposal_id}/decide")
def decide_proposal_ui(student_id: str, proposal_id: str, req: ProposalDecisionRequest):
    """
    Processes student approval or rejection.
    If approved, triggers Agent 1 to replan and commit Roadmap Version N+1.
    """
    try:
        return roadmap_orchestrator.decide_proposal(
            student_id=student_id,
            proposal_id=proposal_id,
            approve=req.approve,
            feedback=req.feedback
        )
    except Exception as e:
        logger.error(f"Error deciding proposal {proposal_id}: {e}")
        raise HTTPException(status_code=400, detail=str(e))

# -----------------------------------------------------------------------------
# 7. Admin Endpoints (Page 7)
# -----------------------------------------------------------------------------
@router.get("/admin/status")
def get_admin_status(db: Session = Depends(get_db)):
    """Status panel: DB ok, LLM configured yes/no, data row counts."""
    db_healthy = True
    counts = {}
    try:
        tables = [
            ("kb.course", "kb_courses"),
            ("kb.programme_requirement", "kb_slots"),
            ("kb.resource", "kb_resources"),
            ("kb.exercise", "kb_exercises"),
            ("kb.skill", "kb_skills"),
            ("kb.goal", "kb_goals"),
            ("student.student", "students"),
            ("plan.plan", "plans")
        ]
        for tbl, key in tables:
            cnt = db.execute(text(f"SELECT COUNT(*) FROM {tbl}")).scalar()
            counts[key] = cnt
    except Exception as e:
        db_healthy = False
        logger.error(f"DB count error: {e}")

    return {
        "db_healthy": db_healthy,
        "llm_configured": _is_llm_configured(),
        "configured_llm_model": settings.LLM_MODEL,
        "adminer_port": settings.ADMINER_PORT,
        "counts": counts
    }

@router.get("/admin/tables")
def list_available_tables():
    """Returns list of key KB tables viewable in admin."""
    return {
        "tables": [
            "kb.course",
            "kb.programme_requirement",
            "kb.skill",
            "kb.goal",
            "kb.exercise",
            "kb.resource"
        ]
    }

@router.get("/admin/tables/{table_name}")
def get_table_data(table_name: str, db: Session = Depends(get_db)):
    """Read-only viewer returning top 50 rows of selected table."""
    allowed = [
        "kb.course",
        "kb.programme_requirement",
        "kb.skill",
        "kb.goal",
        "kb.exercise",
        "kb.resource"
    ]
    if table_name not in allowed:
        raise HTTPException(status_code=400, detail=f"Table {table_name} is not permitted for preview.")

    try:
        result = db.execute(text(f"SELECT * FROM {table_name} LIMIT 50;"))
        columns = list(result.keys())
        rows = [dict(zip(columns, r)) for r in result.fetchall()]
        return {
            "table": table_name,
            "columns": columns,
            "count": len(rows),
            "rows": rows
        }
    except Exception as e:
        # Graceful fallback to seed CSV files if DB connection is unavailable
        simple_name = table_name.split(".")[-1]
        seed_path = Path("data/seed/kb") / f"{simple_name}.csv"
        if seed_path.exists():
            import csv
            with open(seed_path, mode="r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                rows = [row for _, row in zip(range(50), reader)]
                columns = reader.fieldnames or []
                return {
                    "table": table_name,
                    "columns": columns,
                    "count": len(rows),
                    "rows": rows
                }
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/admin/reload-seed")
def reload_seed_data():
    """Runs scripts/seed_loader.py --reset to reset and reload KB seed data."""
    try:
        res = subprocess.run(
            ["python", "scripts/seed_loader.py", "--reset"],
            capture_output=True,
            text=True,
            check=True
        )
        return {
            "status": "success",
            "message": "Seed data reloaded successfully.",
            "output_summary": res.stdout[-300:] if len(res.stdout) > 300 else res.stdout
        }
    except subprocess.CalledProcessError as e:
        raise HTTPException(status_code=500, detail=f"Seed reset failed: {e.stderr}")


@router.get("/key-dates")
def get_key_dates(
    student_id: Optional[str] = Query(None),
    goal_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Returns upcoming key dates relevant to the resolved goal's track (plus academic calendar),
    sorted by date_start ASC NULLS LAST.
    """
    resolved_goal = None
    if student_id and not goal_id:
        try:
            resolved_goal = plan_service.resolve_goal(student_id, goal_id=None)
        except StudentNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except (GoalNotFoundError, NoActiveGoalError) as e:
            raise HTTPException(status_code=422, detail=str(e))
    elif goal_id:
        if student_id and not onboarding_service.get_student(student_id):
            raise HTTPException(status_code=404, detail=f"student_not_found: {student_id}")
        resolved_goal = goal_repo.get_by_id(goal_id)
        if not resolved_goal:
            raise HTTPException(status_code=404, detail=f"goal_not_found: {goal_id}")

    track = (resolved_goal.track or "").lower() if resolved_goal else ""
    gid = (resolved_goal.goal_id or "").upper() if resolved_goal else ""

    if track == "mba":
        ctx_types = ("exam_cycle", "programme", "calendar")
    elif track == "upsc" or "UPSC" in gid:
        ctx_types = ("upsc", "calendar")
    elif track in ("research", "higher_studies_tech") or "GATE" in gid or "HIGHER_STUDIES" in gid:
        ctx_types = ("gate", "calendar")
    else:
        ctx_types = ("calendar",)

    as_of = clock_today()
    rows = db.execute(
        text(
            """
            SELECT key_date_id, context_type, context_id, event_type,
                   date_start, date_end, precision, certainty,
                   label, basis, source_url, original_text
            FROM kb.key_date
            WHERE context_type = ANY(:ctx_types)
              AND (precision = 'rolling' OR COALESCE(date_end, date_start) >= :as_of)
            ORDER BY date_start ASC NULLS LAST, key_date_id ASC
            """
        ),
        {"ctx_types": list(ctx_types), "as_of": as_of},
    ).mappings().all()

    key_dates = [
        {
            "key_date_id": r["key_date_id"],
            "context_type": r["context_type"],
            "context_id": r["context_id"],
            "event_type": r["event_type"],
            "date_start": r["date_start"].isoformat() if r["date_start"] else None,
            "date_end": r["date_end"].isoformat() if r["date_end"] else None,
            "precision": r["precision"],
            "certainty": r["certainty"],
            "label": r["label"],
            "basis": r["basis"],
            "source_url": r["source_url"],
            "original_text": r["original_text"],
        }
        for r in rows
    ]

    return {
        "as_of": as_of.isoformat(),
        "student_id": student_id,
        "goal_id": resolved_goal.goal_id if resolved_goal else None,
        "track": track or None,
        "count": len(key_dates),
        "key_dates": key_dates,
    }
