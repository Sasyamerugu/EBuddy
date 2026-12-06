"""
Learning-Buddy API (v2) used by the web UI: profile picker, first-class career tracks, multi-semester
plan, learn/practise, completion-vs-mastery progress. All planning data is deterministic; resource
links, events and questions are read from the knowledge base and are never generated.
"""
import os
import csv
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.kb.track_repo import track_repo, GOAL_TRACKS
from app.kb.aiml_quiz_repo import aiml_quiz_repo
from app.personas.registry import persona_registry
from app.services.onboarding_service import onboarding_service
from app.services.diagnostic_service import diagnostic_service
from app.services.plan_service import plan_service
from app.services.mastery_service import mastery_service
from app.services.adaptive_routing_service import adaptive_routing_service
from app.services.resource_done_service import resource_done_service
from app.services.video_test_service import video_test_service
from app.engine.skill_state import reliability_tier_for, TIER_WEIGHTS, SOURCE_WEIGHTS
from app.db import persistence
from app.api.validation import validate_new_profile, resolve_course_codes
from app.kb.course_notes import course_notes

router = APIRouter(prefix="/api/v2", tags=["Learning Buddy v2"])

GOAL_FAMILY = {
    "GOAL_TRACK_SDE": "SDE", "GOAL_TRACK_DA": "Data Analyst", "GOAL_TRACK_AIML": "AI / ML",
    "GOAL_MBA_CAT": "MBA", "GOAL_UPSC_CSE": "UPSC", "GOAL_STARTUP_FOUNDER": "Startup",
    "GOAL_EE_RES_HIGHER_STUDIES": "Higher Studies", "GOAL_MM_RES_HIGHER_STUDIES": "Higher Studies",
}
LEGACY_GOALS = {"GOAL_CROSS_SDE_DATA", "GOAL_UPSC_COMPETITIVE", "GOAL_TECH_STARTUP"}


class SelectRequest(BaseModel):
    goal_id: Optional[str] = None


class NewStudentRequest(BaseModel):
    student_id: str
    name: str
    programme_id: str
    current_semester: int
    cgpa: Optional[float] = None
    backlogs: int = 0
    goal_id: str
    aims: Optional[str] = None
    weekly_hours_cap: Optional[float] = None
    credit_cap: Optional[float] = None
    completed_course_ids: Optional[List[str]] = None
    interests: Optional[List[str]] = None
    learning_style: Optional[str] = None  # "video" | "reading" | "practice": remembered by the chat buddy


LEARNING_STYLES = {"video": "prefers video lectures", "reading": "prefers reading (books, notes)",
                   "practice": "prefers hands-on practice and projects"}


class PracticeRequest(BaseModel):
    question_id: str
    answer: str


class EvidenceRequest(BaseModel):
    skill_id: str
    source_type: str
    score: float
    notes: Optional[str] = None


def _family(goal_id: str) -> str:
    if goal_id in GOAL_FAMILY:
        return GOAL_FAMILY[goal_id]
    return "Core"


def _need(student_id: str):
    # ensure_student_onboarded invents a placeholder profile for unknown ids; the web app must get a 404 instead.
    if not onboarding_service.student_exists(student_id):
        raise HTTPException(status_code=404, detail=f"Student {student_id} not found. Pick a profile or create one first.")
    try:
        return onboarding_service.ensure_student_onboarded(student_id)
    except (ValueError, KeyError) as e:  # expected errors only; anything else is a logged 500
        raise HTTPException(status_code=404, detail=str(e))


def _mba_target_skill(res_type: Optional[str]) -> str:
    tl = (res_type or "").lower()
    if "varc" in tl:
        return "SKILL_VERBAL_ABILITY"
    if "dilr" in tl:
        return "SKILL_DILR"
    if tl.startswith("qa") or tl == "video course":
        return "SKILL_QUANT_APTITUDE"
    return res_type or "MBA Preparation"


def _persona_resources(persona_id: str) -> List[Dict[str, Any]]:
    folder = {"btech_upsc": "upsc", "student_startup": "startup"}.get(persona_id)
    if not folder:
        return []
    path = os.path.join("data", "raw", "higher_studies", folder, "resources.csv")
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8-sig") as f:
        return [dict(r) for r in csv.DictReader(f)]


@router.get("/students")
def list_students():
    rows = onboarding_service.get_all_synthetic_students()
    for r in rows:
        g = onboarding_service.goal_repo.get_by_id(r.get("goal_id") or "")
        r["goal_name"] = g.name if g else r.get("goal_id")
        r["goal_family"] = _family(r.get("goal_id") or "")
    tags: Dict[str, int] = {}
    for r in rows:
        for t in r.get("edge_case_tags", []):
            tags[t] = tags.get(t, 0) + 1
    return {"count": len(rows), "students": rows, "edge_case_counts": tags, "is_synthetic": True}


@router.get("/goals")
def list_goals(programme_id: Optional[str] = None):
    out = []
    for g in onboarding_service.goal_repo.list_all():
        gid = g.goal_id
        if programme_id == "BTECH_EE" and gid.startswith("GOAL_MM_"):
            continue
        if programme_id in ("BTECH_MM", "BTECH_MME") and gid.startswith("GOAL_EE_"):
            continue
        pkg = persona_registry.for_goal(gid)
        out.append({
            "goal_id": gid, "name": g.name, "category": g.category, "description": g.description, "status": g.status,
            "family": _family(gid), "track_id": GOAL_TRACKS.get(gid) if gid.startswith("GOAL_TRACK_") else None,
            "persona_id": pkg.spec.persona_id if pkg else None, "first_class": pkg is not None and gid not in LEGACY_GOALS,
            "legacy": gid in LEGACY_GOALS, "skill_requirements": len(plan_service.requirements_for(gid)),
        })
    out.sort(key=lambda x: (not x["first_class"], x["family"], x["name"]))
    return {"count": len(out), "goals": out}


@router.get("/tracks")
def list_tracks():
    stats = track_repo.stats()
    return {"tracks": [{
        "track_id": t["track_id"], "goal_id": t["goal_id"], "name": t["name"], "stats": stats[t["track_id"]],
        "phases": [{"phase_id": p["phase_id"], "order": p["order"], "name": p["name"], "objective": p["objective"],
                    "est_hours": p["est_hours"], "hours_basis": p["hours_basis"], "topics": p["topics"][:10],
                    "kb_skills": p["kb_skills"], "resources": len(p["resources"]), "projects": len(p["projects"])} for p in t["phases"]],
    } for t in track_repo.list_tracks()]}


@router.post("/students/{student_id}/select")
def select_student(student_id: str, req: SelectRequest = SelectRequest()):
    """Loads a profile (seed or database), optionally switches the goal, and makes sure a validated plan exists."""
    _need(student_id)
    cur = onboarding_service.goals[student_id].goal_id
    if req.goal_id and req.goal_id != cur:
        if onboarding_service.goal_repo.get_by_id(req.goal_id) is None:
            raise HTTPException(status_code=400, detail=f"Unknown goal {req.goal_id}")
        old = onboarding_service.goals[student_id]
        onboarding_service.switch_goal(student_id, req.goal_id)
        plan_service.create_or_update_plan(student_id, trigger="goal_switch", reasons=[
            f"Goal changed from {old.name} to {onboarding_service.goals[student_id].name} at your request; completed courses and evidence were kept."])
    else:
        plan_service.get_or_create(student_id)
    return overview(student_id)


@router.get("/skills")
def skill_names():
    """Skill id -> display name, so screens never show raw tags such as "databases sql"."""
    return {"skills": dict(plan_service.planner.skill_names)}


# ------------------------------------------------------------------ AI/ML resource quizzes (read only)
class QuizAnswers(BaseModel):
    answers: Dict[str, str] = {}


@router.get("/quizzes")
def quiz_index():
    """Resources that have a quiz: id -> title and number of questions (used to put a quiz link on each card)."""
    return {"resources": aiml_quiz_repo.index()}


@router.get("/quizzes/{resource_id}")
def quiz_for_resource(resource_id: str):
    """All questions of one resource's quiz. Correct answers are not included; they come back only after grading."""
    q = aiml_quiz_repo.quiz(resource_id)
    if not q:
        raise HTTPException(status_code=404, detail="There is no quiz for this resource.")
    return q


@router.post("/quizzes/{resource_id}/grade")
def grade_quiz(resource_id: str, body: QuizAnswers):
    """Grades by the text of the chosen option (options are shuffled on screen). Saves nothing."""
    r = aiml_quiz_repo.grade(resource_id, body.answers)
    if not r:
        raise HTTPException(status_code=404, detail="There is no quiz for this resource.")
    return r


@router.get("/resources/names")
def resource_names():
    """Resource id -> title, so a stored note such as "Added: RS01" can be shown as the resource's name."""
    repo = plan_service.agent_1.resource_repo
    return {"resources": {r.resource_id: r.title for r in repo.list_all() if getattr(r, "title", None)}}


@router.get("/programmes/{programme_id}/earlier-courses")
def earlier_courses(programme_id: str, semester: int):
    """Compulsory courses of the semesters before `semester`, for the sign-up's "which have you passed?" step."""
    from app.api.validation import PROGRAMMES
    if programme_id not in PROGRAMMES:
        raise HTTPException(status_code=400, detail=f"programme_id must be one of {sorted(PROGRAMMES)}")
    if not 1 <= semester <= 8:
        raise HTTPException(status_code=400, detail="semester must be between 1 and 8")
    planner = plan_service.planner
    out = []
    for s in range(1, semester):
        seen, courses, assumed = set(), [], False
        for r in planner.requirement_rows(programme_id, s, "A"):
            cid = (r.get("course_id") or "").strip()
            if not cid or cid in seen:
                continue
            # The source has no first-year list for this branch: show the Institute's common first year, marked as
            # such. The planner still never assumes these were passed; only the student's own tick records them.
            is_assumed = (r.get("status") or "verified") == "assumed_common_first_year"
            assumed = assumed or is_assumed
            seen.add(cid)
            info = planner.course_info.get(cid, {})
            courses.append({"course_id": cid, "display_code": course_notes.display_code(cid),
                            "title": info.get("title") or cid, "credits": info.get("credits"), "assumed": is_assumed})
        if courses:
            out.append({"semester": s, "courses": courses, "common_first_year_assumed": assumed})
    return {"programme_id": programme_id, "semester": semester, "semesters": out,
            "note": "First-year courses follow group A; students from group B can untick and add courses later in Admin."}


@router.get("/students/{student_id}/available")
def student_id_available(student_id: str):
    return {"student_id": student_id, "available": not onboarding_service.student_exists(student_id)}


@router.post("/students")
def create_student(req: NewStudentRequest):
    sid = validate_new_profile(req.student_id, req.name, req.programme_id, req.current_semester, req.cgpa, req.backlogs,
                               req.goal_id, req.completed_course_ids, plan_service.planner.course_info,
                               req.weekly_hours_cap, req.credit_cap)
    completed = resolve_course_codes(req.completed_course_ids, plan_service.planner.course_info)
    req = req.model_copy(update={"student_id": sid, "completed_course_ids": completed})
    cons = []
    if req.weekly_hours_cap:
        cons.append({"constraint_type": "weekly_hours", "parameters": {"max_hours": req.weekly_hours_cap}})
    if req.credit_cap:
        cons.append({"constraint_type": "credit_cap", "parameters": {"max_credits": req.credit_cap}})
    onboarding_service.onboard_student(
        student_id=req.student_id, name=req.name, programme_id=req.programme_id, current_semester=req.current_semester,
        cgpa=req.cgpa, backlogs=req.backlogs, goal_id=req.goal_id, aims_and_aspirations=req.aims,
        completed_course_ids=req.completed_course_ids, constraints=cons,
        interests=[{"topic": t, "weight": 1.0, "reliability_tier": "weak"} for t in (req.interests or [])])
    diagnostic_service.set_ledger(req.student_id, [])
    persistence.upsert_student(dict(student_id=req.student_id, programme_id=req.programme_id, year=(req.current_semester + 1) // 2,
                                    current_semester=req.current_semester, cgpa=req.cgpa or 0.0, persona_tag="manual", name=req.name,
                                    backlogs=req.backlogs, first_year_track="A", edge_case_tags="", aims=req.aims))
    plan_service.create_or_update_plan(req.student_id, trigger="initial")
    if req.learning_style in LEARNING_STYLES:  # the chat buddy remembers how this student likes to learn
        from app.services.roadmap_orchestrator import roadmap_orchestrator
        from app.services.chat_memory import StudentMemory
        mem = StudentMemory()
        mem.preferences["learning_style"] = {"value": req.learning_style, "label": LEARNING_STYLES[req.learning_style],
                                             "said": "Chosen at sign-up", "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        roadmap_orchestrator._save_memory_summary(req.student_id, mem.dump())
    return overview(req.student_id)


@router.get("/students/{student_id}/overview")
def overview(student_id: str):
    st = _need(student_id)
    goal = onboarding_service.goals[student_id]
    pkg = persona_registry.for_goal(goal.goal_id)
    cons = plan_service.planner.parse_constraints(onboarding_service.constraints.get(student_id, []))
    plan = plan_service.get_plan(student_id)
    ev = diagnostic_service.evidence_ledger.get(student_id, [])
    tiers = {"strong": 0, "medium": 0, "weak": 0}
    for e in ev:
        tiers[e.reliability_tier or reliability_tier_for(e.source_type)] += 1
    return {
        "student_id": student_id, "name": st.name, "programme_id": st.programme_id, "year": st.year or (st.current_semester + 1) // 2,
        "current_semester": st.current_semester, "cgpa": st.cgpa, "backlogs": st.backlogs,
        "backlog_courses": onboarding_service.backlog_courses.get(student_id, []),
        "completed_count": len(onboarding_service.completed_courses.get(student_id, [])),
        "edge_case_tags": st.edge_case_tags, "aims": onboarding_service.aims_and_aspirations.get(student_id),
        "goal_id": goal.goal_id, "goal_name": goal.name, "goal_family": _family(goal.goal_id),
        "previous_goal_ids": onboarding_service.previous_goals.get(student_id, []),
        "persona_id": pkg.spec.persona_id if pkg else None, "track_id": track_repo.track_id_for_goal(goal.goal_id),
        "weekly_hours_cap": cons["weekly_hours"], "credit_cap": cons["credit_cap"], "avoid_courses": sorted(cons["avoid"]),
        "interests": onboarding_service.interests.get(student_id, []),
        "evidence_by_tier": tiers, "plan_version": plan.version if plan else None, "is_synthetic": True,
    }


@router.get("/students/{student_id}/plan")
def get_plan(student_id: str):
    st = _need(student_id)
    plan = plan_service.get_or_create(student_id)
    goal = onboarding_service.goals[student_id]
    pkg = persona_registry.for_goal(goal.goal_id)
    sems: Dict[int, Dict[str, Any]] = {}
    for it in plan.items:
        s = it.semester_number or st.current_semester
        d = sems.setdefault(s, {"semester_number": s, "is_current": s == st.current_semester, "credits": 0.0,
                                "courses": [], "practice": [], "goal_items": [], "remediation": []})
        row = it.model_dump()
        if it.course_id:
            # printed code (codes are not unique) + official-source notes such as the duplicate-code warning
            row["display_code"] = course_notes.display_code(it.course_id)
            row["course_notes"] = course_notes.notes_for(it.course_id)
        if it.item_type == "course":
            d["courses"].append(row)
            d["credits"] += it.credits or 0.0
        elif it.item_type == "remediation":
            d["remediation"].append(row)
        elif it.item_type == "exercise" and it.course_id and not it.track_id:
            d["practice"].append(row)
        else:
            d["goal_items"].append(row)
    for d in sems.values():
        d["credits"] = round(d["credits"], 1)
    pointers = []
    if pkg:
        for r in _persona_resources(pkg.spec.persona_id):
            if any(k in (r.get("title", "") + r.get("provider", "")).lower() for k in ("the institute", "startup india", "startup [state]", "upsc")):
                pointers.append({"resource_id": r["resource_id"], "title": r["title"], "provider": r.get("provider"), "url": r.get("url"),
                                 "verified": (r.get("verified", "").upper() == "TRUE"), "note": r.get("note"), "type": r.get("type")})
    return {
        "student_id": student_id, "plan_id": plan.plan_id, "version": plan.version, "goal_id": plan.goal_id, "goal_name": goal.name,
        "goal_family": _family(goal.goal_id), "persona_id": pkg.spec.persona_id if pkg else None,
        "semesters": [sems[k] for k in sorted(sems)],
        "validation": plan.validation_report.model_dump() if plan.validation_report else None,
        "plan_diff": plan.plan_diff.model_dump() if plan.plan_diff else None,
        "what_changed_and_why": plan.what_changed_and_why, "mismatch_warning": plan.mismatch_warning,
        "conflict_flag": plan.conflict_flag, "evidence_summary": plan.evidence_summary, "horizon": plan.horizon,
        "adaptive_state": _sde_adaptive_context(student_id, goal.goal_id)[0],
        "advisories": plan.advisories, "proposals": plan.optional_overload_proposals,
        "versions": plan_service.version_log.get(student_id, []),
        "persona_milestones": pkg.milestones if pkg else [], "official_pointers": pointers,
        "committed_by": "Agent 1 (Roadmap Planner) - deterministic", "total_items": len(plan.items),
    }


class WeeklyHoursRequest(BaseModel):
    weekly_hours: float


def _check_hours(h: float) -> float:
    if not 1 <= h <= 80:
        raise HTTPException(status_code=400, detail="weekly_hours must be between 1 and 80")
    return float(h)


@router.post("/students/{student_id}/preview/weekly-hours")
def preview_weekly_hours(student_id: str, req: WeeklyHoursRequest):
    """Slider preview: how much of the career track fits at this many hours a week. Nothing is saved."""
    _need(student_id)
    plan_service.get_or_create(student_id)
    return plan_service.preview_weekly_hours(student_id, _check_hours(req.weekly_hours))


@router.post("/students/{student_id}/weekly-hours")
def set_weekly_hours(student_id: str, req: WeeklyHoursRequest):
    """The student keeps a new weekly study time: saved as their limit and the plan is rebuilt (new version)."""
    _need(student_id)
    hours = _check_hours(req.weekly_hours)
    onboarding_service.set_constraint(student_id, "weekly_hours", {"max_hours": hours})
    out = plan_service.create_or_update_plan(student_id, trigger="weekly_hours_change",
                                             reasons=[f"You set your weekly study time to {hours:g} h."])
    return {"version": out["version"], "what_changed_and_why": out["what_changed_and_why"]}


@router.post("/students/{student_id}/options/{course_id}/accept")
def accept_optional_course(student_id: str, course_id: str):
    """The student takes an optional course the planner kept out (e.g. a minor course over the credit cap or hours budget)."""
    _need(student_id)
    plan = plan_service.get_or_create(student_id)
    offered = {p.get("course_id") for p in (plan.optional_overload_proposals or []) if str(p.get("proposal_id", "")).startswith("PROP_OPTIONAL_")}
    if course_id not in offered:
        raise HTTPException(status_code=400, detail=f"{course_id} is not an optional course on offer in your current plan.")
    current = plan_service.planner.parse_constraints(onboarding_service.constraints.get(student_id, []))["include"]
    onboarding_service.set_constraint(student_id, "include_courses", {"courses": sorted(current | {course_id})})
    res = plan_service.create_or_update_plan(student_id, trigger="student_opt_in", reasons=[
        f"You chose to take the optional course {course_id} although it goes over your credit or weekly-hours limit."])
    return {"version": res["version"], "what_changed_and_why": res["what_changed_and_why"], "validation": res["validation"]}


@router.post("/students/{student_id}/replan")
def replan(student_id: str):
    _need(student_id)
    res = plan_service.create_or_update_plan(student_id, trigger="manual_regen")
    return {"version": res["version"], "what_changed_and_why": res["what_changed_and_why"], "validation": res["validation"]}


def _sde_adaptive_context(student_id: str, goal_id: str) -> tuple[Optional[Dict[str, Any]], Dict[int, str]]:
    """Return (adaptive_state, completed_tiers_by_step) for adaptive track students, else (None, {})."""
    tid = track_repo.track_id_for_goal(goal_id)
    if tid not in ("sde", "da", "upsc", "hs_ee", "hs_mme"):
        return None, {}
    atts = video_test_service.get_student_attempts_snapshot(student_id)
    state = adaptive_routing_service.get_adaptive_state(student_id, submitted_attempts=atts, track_id=tid)
    tests = video_test_service.list_tests_for_student(student_id, domain=tid)
    completed = {
        int(t["step_number"]): (t.get("latest_submitted_tier") or "A")
        for t in tests
        if t.get("step_number") is not None and (t.get("attempt_count") or 0) > 0
    }
    return state, completed


def _select_phase_resources_per_step(
    resources: List[Dict[str, Any]],
    track_id: str,
    tier: str = "A",
    completed_tiers_by_step: Optional[Dict[int, str]] = None,
    active_revision: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    For tiered tracks (SDE and DA), select ONE resource per step:
    - Steps that already have a submitted test attempt keep their submitted tier (so Completed status holds).
    - Upcoming steps select the student's active tier ('A' | 'B' | 'C'), falling back to Tier A / first row.
    Non-tiered tracks (AI/ML) retain up to 9 phase resources unchanged.
    """
    if not resources:
        return []
    is_tiered = track_id in ("sde", "da", "upsc", "startup", "hs_ee", "hs_mme") or any((r.get("tier") or "") in ("A", "B", "C") for r in resources)
    if not is_tiered:
        return list(resources[:9])
    completed_map = completed_tiers_by_step or {}
    rev_step = int(active_revision["step_number"]) if active_revision and active_revision.get("step_number") is not None else None
    weak_subs = list(active_revision.get("weak_subtopics") or []) if active_revision else []

    groups: Dict[str, List[Dict[str, Any]]] = {}
    step_by_key: Dict[str, Optional[int]] = {}
    order: List[str] = []
    for r in resources:
        rid = str(r.get("resource_id") or "")
        m = re.match(r"^([A-Z0-9_]+-R(\d+))[A-Z]$", rid)
        key = m.group(1) if m else (r.get("topic") or rid or str(len(order)))
        step_num = int(m.group(2)) if m else None
        if key not in groups:
            groups[key] = []
            step_by_key[key] = step_num
            order.append(key)
        groups[key].append(r)

    selected: List[Dict[str, Any]] = []
    for key in order:
        cands = groups[key]
        step_num = step_by_key[key]
        target_tier = completed_map.get(step_num, tier) if step_num is not None else tier
        chosen = (
            next((r for r in cands if (r.get("tier") or "") == target_tier), None)
            or next((r for r in cands if (r.get("tier") or "") in ("A", "primary", "Code-First")), None)
            or cands[0]
        )
        row = dict(chosen)
        if step_num is not None:
            row["step_number"] = step_num
            row["revision_active"] = bool(rev_step is not None and step_num == rev_step)
            row["on_hold"] = bool(rev_step is not None and step_num > rev_step)
            if row["revision_active"]:
                row["weak_subtopics"] = weak_subs
        selected.append(row)
    return selected


def _goal_skill_resources(student_id: str, goal, plan) -> List[Dict[str, Any]]:
    """
    Resources for each skill the goal needs, weakest first. Every link is a knowledge-base row: a resource tagged with
    the skill, or one linked to a course that teaches the skill (course_skill -> resource_course). Courses in the
    student's own plan come first, earlier semesters before later ones. Every resource the KB links is listed, none is
    capped; one that serves several goal skills appears under each, tagged with the others (also_for). Nothing is added
    that the KB does not hold.
    """
    planner = plan_service.planner
    repo = planner.resource_repo
    try:
        m = mastery_service.check_mastery(student_id)
        skills = list(((m.get("proficiency") or m.get("demonstrated_proficiency") or {}).get("skills")) or [])
    except Exception:
        skills = []
    if not skills:
        skills = [{"skill_id": r.skill_id, "skill_name": planner.skill_names.get(r.skill_id, r.skill_id), "status": "no_evidence",
                   "required_level": r.required_level, "estimated_level": 0.0} for r in plan_service.requirements_for(goal.goal_id)]
    proven = lambda s: s.get("status") == "demonstrated"
    skills.sort(key=lambda s: (proven(s), -((s.get("required_level") or 0) - (s.get("estimated_level") or 0))))

    plan_sem = {}
    for it in plan.items:
        if it.course_id and it.item_type == "course":
            plan_sem.setdefault(it.course_id, it.semester_number or 99)
    # the goal's curated track: each phase names the KB skills it builds, so its resources count for those skills
    track_by_skill: Dict[str, List[tuple]] = {}
    tid = track_repo.track_id_for_goal(goal.goal_id)
    if tid:
        for x in (track_repo.get(tid).get("phases") or []):
            ph = track_repo.phase(tid, x["phase_id"])
            for sk in ph.get("kb_skills", []):
                track_by_skill.setdefault(sk["skill_id"], []).extend((r, ph) for r in ph["resources"])
    # UPSC and startup roadmaps: each curated row names its target skill
    persona_by_skill: Dict[str, List[Dict[str, Any]]] = {}
    pkg = persona_registry.for_goal(goal.goal_id)
    if pkg:
        for r in _persona_resources(pkg.spec.persona_id):
            persona_by_skill.setdefault((r.get("target_skill") or "").strip(), []).append(r)
    out = []
    for s in skills:
        sid = s["skill_id"]
        picks: List[tuple] = [(r, None) for r in repo.get_resources_for_skill(sid)]
        courses = sorted(planner.skill_courses.get(sid, []), key=lambda c: (c not in plan_sem, plan_sem.get(c, 99), c))
        for cid in courses:
            picks.extend((r, cid) for r in repo.get_resources_for_course(cid))
        rows = []
        seen: set = set()
        for r, ph in track_by_skill.get(sid, []):
            key = r.get("resource_id") or r.get("url")
            if not r.get("url") or key in seen:
                continue
            seen.add(key)
            tier = r.get("tier") or ""
            rows.append({"resource_id": key, "title": r.get("title"), "provider": r.get("provider"), "url": r.get("url"),
                         "media_type": r.get("type") or r.get("format"), "coverage_status": None, "link_verified": None,
                         "via_course_id": None, "via_course_title": None, "via_display_code": None,
                         "via_track_phase": f"Track phase {ph['order']}: {ph['name']}",
                         "tier": tier or None, "in_your_plan": False, "plan_semester": None})
        for r in persona_by_skill.get(sid, []):
            key = r.get("resource_id") or r.get("title")
            if key in seen:
                continue
            seen.add(key)
            ok = (r.get("verified") or "").upper() == "TRUE"
            rows.append({"resource_id": key, "title": r.get("title"), "provider": r.get("provider"), "url": r.get("url") if ok else None,
                         "media_type": r.get("type"), "coverage_status": None, "link_verified": ok, "verified": ok,
                         "via_course_id": None, "via_course_title": None, "via_display_code": None,
                         "via_track_phase": "Startup roadmap" if pkg.spec.persona_id == "student_startup" else "UPSC roadmap",
                         "tier": None, "in_your_plan": False, "plan_semester": None})
        for r, cid in picks:
            if r.resource_id in seen or not r.url:
                continue
            seen.add(r.resource_id)
            info = planner.course_info.get(cid, {}) if cid else {}
            rows.append({"resource_id": r.resource_id, "title": r.title, "provider": r.provider, "url": r.url,
                         "media_type": r.media_type, "coverage_status": r.coverage_status, "link_verified": r.link_verified,
                         "via_course_id": cid, "via_course_title": info.get("title") or None,
                         "via_display_code": course_notes.display_code(cid) if cid else None,
                         "in_your_plan": bool(cid and cid in plan_sem), "plan_semester": plan_sem.get(cid) if cid else None})
        out.append({"skill_id": sid, "skill_name": s.get("skill_name") or planner.skill_names.get(sid, sid),
                    "status": s.get("status"), "required_level": s.get("required_level"),
                    "estimated_level": s.get("estimated_level"), "resources": rows})
    # tag a resource that also serves other goal skills, so the student sees one link covers several
    where: Dict[str, List[str]] = {}
    for g in out:
        for r in g["resources"]:
            where.setdefault(r["resource_id"], []).append(g["skill_name"])
    for g in out:
        for r in g["resources"]:
            r["also_for"] = [n for n in where[r["resource_id"]] if n != g["skill_name"]]
    return out


@router.get("/students/{student_id}/learn")
def learn(student_id: str):
    st = _need(student_id)
    plan = plan_service.get_or_create(student_id)
    goal = onboarding_service.goals[student_id]
    planner = plan_service.planner
    course_cards = []
    for it in plan.items:
        if it.item_type != "course" or not it.course_id or (it.semester_number or 0) != st.current_semester:
            continue
        prim = planner.resource_repo.get_primary_resource_for_course(it.course_id)
        backs = planner.resource_repo.get_backup_resources_for_course(it.course_id)
        course_cards.append({
            "course_id": it.course_id, "display_code": course_notes.display_code(it.course_id),
            "course_notes": course_notes.notes_for(it.course_id), "title": it.title, "credits": it.credits, "why": it.reason.why_this,
            "skills": it.reason.target_skills, "weekly_hours": it.prep_hours_weekly,
            "primary": ({"resource_id": prim.resource_id, "title": prim.title, "provider": prim.provider, "url": prim.url,
                         "coverage_status": prim.coverage_status, "link_verified": prim.link_verified} if prim else None),
            "backups": [{"resource_id": b.resource_id, "title": b.title, "provider": b.provider, "url": b.url,
                         "coverage_status": b.coverage_status} for b in backs],
        })
    remediation = [it.model_dump() for it in plan.items if it.item_type == "remediation"]
    track_block = None
    tid = track_repo.track_id_for_goal(goal.goal_id)
    adaptive_state, completed_steps = _sde_adaptive_context(student_id, goal.goal_id)
    if tid:
        tr = (plan.horizon or {}).get("track") or {}
        statuses = tr.get("phase_status", [])
        cur = next((p for p in statuses if p["status"] != "demonstrated"), None)
        ph = track_repo.phase(tid, cur["phase_id"]) if cur else None
        hi = tr.get("highest_completed_phase_order", 0)
        ev = track_repo.recommend_events(tid, hi, datetime.now(timezone.utc).strftime("%Y-%m"))
        qs = track_repo.questions(tid)
        skills_needed = [s["skill_id"] for s in (ph or {}).get("kb_skills", [])]
        qs_now = [q for q in qs if q["question_type"] == "mcq" and (not skills_needed or q["kb_skill_id"] in skills_needed)][:5]
        active_tier = (adaptive_state or {}).get("tier", "A")
        active_rev = (adaptive_state or {}).get("active_revision")
        picked = _select_phase_resources_per_step(ph["resources"], tid, tier=active_tier, completed_tiers_by_step=completed_steps, active_revision=active_rev) if ph else []
        picked_ids = {r.get("resource_id") or r.get("url") for r in picked}
        # the phase's other rows: the same steps at the other levels (tiered tracks) or past the first nine
        other_res = [dict(r) for r in (ph["resources"] if ph else []) if (r.get("resource_id") or r.get("url")) not in picked_ids]
        nxt = None
        if cur:
            later = [p for p in statuses if p["status"] != "demonstrated" and p["phase_id"] != cur["phase_id"]]
            nph = track_repo.phase(tid, later[0]["phase_id"]) if later else None
            if nph:
                nxt = {"phase_id": nph["phase_id"], "name": nph["name"], "order": nph["order"],
                       "resources": _select_phase_resources_per_step(nph["resources"], tid, tier=active_tier)}
        track_block = {
            "track_id": tid, "track_name": track_repo.get(tid)["name"], "phase_status": statuses,
            "schedule": tr.get("schedule", []),
            "weekly_plan": tr.get("weekly_plan"),
            "done_resource_ids": resource_done_service.get_done_ids(student_id, tid),

            "next_phase": nxt,
            "library": [{"phase_id": p["phase_id"], "name": p["name"], "order": p["order"],
                         "status": next((x["status"] for x in statuses if x["phase_id"] == p["phase_id"]), None),
                         "resources": [dict(r) for r in p["resources"]]}
                        for p in sorted((track_repo.phase(tid, x["phase_id"]) for x in (track_repo.get(tid).get("phases") or [])), key=lambda p: p["order"])],
            "tier": active_tier if tid in ("sde", "da", "hs_ee", "hs_mme") else None,

            "adaptive_state": adaptive_state,
            "current_phase": ({"phase_id": ph["phase_id"], "name": ph["name"], "order": ph["order"], "objective": ph["objective"],
                               "outcome": ph["outcome"], "est_hours": ph["est_hours"], "hours_basis": ph["hours_basis"],
                               "topics": ph["topics"], "resources": picked, "other_resources": other_res, "checkpoints": ph["checkpoints"][:6],
                               "projects": ph["projects"], "pass_threshold_pct": ph["pass_threshold_pct"]} if ph else None),
            "practice_questions": [{"question_id": q["question_id"], "skill": q["track_skill_name"], "kb_skill_id": q["kb_skill_id"],
                                    "difficulty_num": q["difficulty_num"], "stem": q["stem"], "options": sorted(q["options"])} for q in qs_now],
            "practice_problems": track_repo.practice_problems(tid, ph["phase_id"] if ph else None, 6),
            "events": ev,
            "question_bank_note": None if qs else "This track's knowledge base has no auto-gradable question bank yet; checkpoints are logged as timed-quiz or project evidence.",
        }
    pkg = persona_registry.for_goal(goal.goal_id)
    persona_block = None
    if pkg and pkg.spec.persona_id in ("btech_upsc", "student_startup") and not track_block:
        res = _persona_resources(pkg.spec.persona_id)
        persona_block = {
            "persona_id": pkg.spec.persona_id,
            "milestones": pkg.milestones,
            "resources": [{"resource_id": r["resource_id"], "title": r["title"], "provider": r.get("provider"), "type": r.get("type"),
                           "target_skill": r.get("target_skill"), "url": r.get("url") if r.get("verified", "").upper() == "TRUE" else None,
                           "verified": r.get("verified", "").upper() == "TRUE",
                           "note": r.get("note") if r.get("verified", "").upper() == "TRUE" else "not confirmed yet"} for r in res],
            "incubation_and_club_pointers": [
                {"title": r["title"], "provider": r.get("provider"), "url": r.get("url"), "note": r.get("note")}
                for r in res if r.get("verified", "").upper() == "TRUE" and "the institute" in (r.get("provider", "")).lower()],
            "advisories": pkg.policy.get_advisories(st),
        }
    elif pkg and pkg.spec.persona_id == "core_to_mba":
        from app.kb.core_to_mba_repo import core_to_mba_repo
        persona_block = {
            "persona_id": pkg.spec.persona_id,
            "milestones": pkg.milestones,
            "resources": [{
                "resource_id": r.id, "title": r.title, "provider": r.provider, "type": r.type,
                "target_skill": _mba_target_skill(r.type), "url": r.url,
                "verified": False, "show_unverified_link": True,
                "free": r.free, "exam_ids": r.exam_ids,
                "note": f"{'Free' if r.free else 'Paid'} · {r.type or 'Resource'} (not yet reviewed)",
            } for r in core_to_mba_repo.resources.values()],
            "incubation_and_club_pointers": [],
            "advisories": pkg.policy.get_advisories(st),
        }
    return {"student_id": student_id, "goal_name": goal.name, "current_semester": st.current_semester, "courses": course_cards,
            "remediation": remediation, "track": track_block, "persona": persona_block, "adaptive_state": adaptive_state,
            "goal_skill_resources": _goal_skill_resources(student_id, goal, plan),
            "disclaimer": "Every link comes from a knowledge-base row. Links have not been checked automatically yet unless marked as checked."}


@router.post("/students/{student_id}/practice")
def practice(student_id: str, req: PracticeRequest):
    """Grades one track-bank question by option text (position-independent) and records it as assessed evidence."""
    _need(student_id)
    goal = onboarding_service.goals[student_id]
    tid = track_repo.track_id_for_goal(goal.goal_id)
    q = next((x for x in track_repo.questions(tid or "", auto_gradable_only=True) if x["question_id"] == req.question_id), None)
    if not q:
        raise HTTPException(status_code=404, detail="Question not found in this track's bank.")
    correct = req.answer.strip().lower() == q["correct_option_text"].strip().lower()
    before = plan_service.get_or_create(student_id).version
    db_id = persistence.insert_evidence(student_id, q["kb_skill_id"], "quiz", 100.0 if correct else 0.0, "strong", f"Track question {q['question_id']}")
    diagnostic_service.add_evidence(student_id, q["kb_skill_id"], "quiz", 100.0 if correct else 0.0, notes=f"Track question {q['question_id']}",
                                    evidence_id=f"EV_DB_{db_id}" if db_id else None)
    res = plan_service.create_or_update_plan(student_id, trigger="practice_answer")
    return {"is_correct": correct, "correct_answer": q["correct_option_text"], "explanation": q["explanation"],
            "skill_id": q["kb_skill_id"], "old_version": before, "new_version": res["version"],
            "what_changed_and_why": res["what_changed_and_why"]}


@router.get("/students/{student_id}/recommendations")
def course_recommendations(student_id: str, query: Optional[str] = None, overload_approved: bool = False):
    """
    Elective recommendations for this semester from the course recommender (app/recommender), filled in from the
    student's own profile: branch, semester, CGPA, goal, transcript, active backlogs and courses they chose to avoid.
    Eligibility, credits and ranking are rule-based; the LLM (when configured) only writes the explanation, and a
    hallucination guard falls back to a fixed template if it cites a course that is not in the shortlist.
    """
    from app.recommender.engine import recommend
    from app.recommender.explain import explain
    st = _need(student_id)
    goal = onboarding_service.goals[student_id]
    cons = plan_service.planner.parse_constraints(onboarding_service.constraints.get(student_id, []))
    student = {
        "branch": "EE" if "EE" in st.programme_id else "MME",
        "semester": st.current_semester,
        "cgpa": st.cgpa if st.cgpa is not None else 0.0,
        "goal": goal.name,
        "completed": list(onboarding_service.completed_courses.get(student_id, [])),
        "avoid": sorted(cons["avoid"]),
        "backlogs": list(onboarding_service.backlog_courses.get(student_id, [])),
        "overload_approved": overload_approved,
    }
    q = (query or "").strip()[:500] or None
    result = recommend(student=student, query=q)
    answer, llm_used, llm_error = explain(result=result, student=student)
    return {"student_id": student_id, "inputs": {**student, "query": q}, "answer": answer,
            "llm_used": llm_used, "llm_error": llm_error, "data": result}


@router.get("/search")
def search_kb(q: str, kinds: str = "course,skill,resource", k: int = 8):
    """Finds courses, skills and learning resources for a free-text query. Uses the precomputed embeddings when they
    match the configured embedding model and a live model can embed the query; keyword overlap otherwise
    (the response's `method` says which)."""
    from app.services.embedding_index import embedding_index
    q = (q or "").strip()
    if not q or len(q) > 300:
        raise HTTPException(status_code=400, detail="q must be 1-300 characters.")
    wanted = [x for x in (p.strip() for p in kinds.split(",")) if x in ("course", "skill", "resource")] or ["course", "skill", "resource"]
    return {"query": q, **embedding_index.search(q, kinds=wanted, k=max(1, min(k, 25)))}


@router.get("/students/{student_id}/books")
def student_books(student_id: str):
    """
    Books for the Learn & practise screen (read-only, additive):
      this_semester  textbooks / reference books the official syllabus lists for this semester's courses
      for_your_goal  the same for upcoming plan courses that teach skills the goal needs
      written_at_institute  books and book chapters by Institute authors whose titles match the goal (keyword match)
    The dataset has no library holdings data, so nothing claims a copy is on the shelf.
    """
    from app.kb.textbooks_repo import books_for_course, faculty_books_matching
    st = _need(student_id)
    goal = onboarding_service.goals[student_id]
    plan = plan_service.get_or_create(student_id)
    planner = plan_service.planner
    goal_skills = {r.skill_id for r in plan_service.requirements_for(goal.goal_id)}

    def row(it, skills=None):
        code = course_notes.display_code(it.course_id) or it.course_id
        b = books_for_course(code)
        return {"course_id": it.course_id, "course_code": code, "title": it.title or planner.course_info.get(it.course_id, {}).get("title", code),
                "semester": it.semester_number, "goal_skills": [planner.skill_names.get(s, s) for s in (skills or [])],
                "textbooks": b["textbooks"], "references": b["references"]}

    courses = [it for it in plan.items if it.item_type == "course" and it.course_id]
    now = [row(it) for it in courses if (it.semester_number or 0) == st.current_semester]
    later = []
    for it in sorted(courses, key=lambda x: (x.semester_number or 99, x.course_id)):
        if (it.semester_number or 0) <= st.current_semester:
            continue
        hit = [s for s in planner.course_skills.get(it.course_id, []) if s in goal_skills]
        if hit:
            later.append(row(it, hit))
    keywords = [goal.name, goal.description or ""] + [planner.skill_names.get(s, s) for s in goal_skills]
    branch_mme = "EE" not in st.programme_id
    with_books = sum(1 for r in now + later if r["textbooks"] or r["references"])
    return {
        "student_id": student_id, "goal_name": goal.name,
        "this_semester": now, "for_your_goal": later,
        "written_at_institute": faculty_books_matching(keywords, limit=12),
        "library_note": ("These are the books your course syllabus lists. The app has no record of which copies the "
                         "Institute Central Library holds: check the library catalogue or ask at the issue desk."),
        "coverage_note": (("The MME syllabus source used here has no textbook list for most courses yet, so many courses "
                           "show none. Ask your course instructor for the prescribed books.") if branch_mme and with_books < len(now + later)
                          else None),
    }


@router.get("/students/{student_id}/progress")
def progress(student_id: str):
    _need(student_id)
    plan_service.get_or_create(student_id)
    m = mastery_service.check_mastery(student_id)
    goal = onboarding_service.goals[student_id]
    adaptive_state, _ = _sde_adaptive_context(student_id, goal.goal_id)
    names = plan_service.planner.skill_names
    ev = sorted(diagnostic_service.evidence_ledger.get(student_id, []), key=lambda e: e.recorded_at, reverse=True)
    return {
        **m,
        "goal_name": goal.name,
        "adaptive_state": adaptive_state,
        "evidence_weights": {"tier_weights": TIER_WEIGHTS, "source_weights": SOURCE_WEIGHTS},
        "evidence": [{"evidence_id": e.evidence_id, "skill_id": e.skill_id, "skill_name": names.get(e.skill_id, e.skill_id),
                      "source_type": e.source_type, "score": e.score, "reliability_tier": e.reliability_tier or reliability_tier_for(e.source_type),
                      "recorded_at": e.recorded_at.isoformat(), "notes": e.notes} for e in ev[:60]],
        "skill_states": [s.model_dump(mode="json") for s in diagnostic_service.skill_states.get(student_id, [])],
    }


class ResourceDoneRequest(BaseModel):
    done: bool = True
    track_id: Optional[str] = None


@router.get("/students/{student_id}/resources/done")
def list_resources_done(student_id: str, track_id: Optional[str] = None):
    _need(student_id)
    goal = onboarding_service.goals.get(student_id)
    tid = track_id or (track_repo.track_id_for_goal(goal.goal_id) if goal else None)
    return {
        "student_id": student_id,
        "track_id": tid,
        "done_resource_ids": resource_done_service.get_done_ids(student_id, tid),
    }


@router.post("/students/{student_id}/resources/{resource_id}/done")
def set_resource_done(student_id: str, resource_id: str, req: ResourceDoneRequest = ResourceDoneRequest()):
    """Mark or unmark a track resource as done; completes an active step revision when all step resources are done."""
    _need(student_id)
    res_obj = track_repo.resource(resource_id)
    if not res_obj:
        raise HTTPException(status_code=404, detail=f"Unknown track resource {resource_id}")
    goal = onboarding_service.goals.get(student_id)
    tid = (req.track_id or res_obj.get("track_id") or (track_repo.track_id_for_goal(goal.goal_id) if goal else "") or "").lower()
    done_ids = resource_done_service.set_done(student_id, resource_id, tid, done=req.done)
    revision_completed = False
    rev_msg = None
    if req.done and tid in ("sde", "da", "upsc", "hs_ee", "hs_mme"):
        active_rev = adaptive_routing_service.get_active_revision(student_id, track_id=tid)
        if active_rev and active_rev.get("step_number") is not None:
            rev_step = int(active_rev["step_number"])
            tr = track_repo.get(tid) or {}
            active_tier = adaptive_routing_service.get_tier(student_id, track_id=tid)
            tests = video_test_service.list_tests_for_student(student_id, domain=tid)
            completed_map = {
                int(t["step_number"]): (t.get("latest_submitted_tier") or "A")
                for t in tests
                if t.get("step_number") is not None and (t.get("attempt_count") or 0) > 0
            }
            step_rids = [
                r["resource_id"]
                for ph in tr.get("phases", [])
                for r in _select_phase_resources_per_step(
                    ph.get("resources", []), tid, tier=active_tier,
                    completed_tiers_by_step=completed_map, active_revision=active_rev,
                )
                if r.get("step_number") == rev_step and r.get("resource_id")
            ]
            if step_rids and all(rid in done_ids for rid in step_rids):
                atts = video_test_service.get_student_attempts_snapshot(student_id)
                rev_res = adaptive_routing_service.complete_revision(
                    student_id, step_number=rev_step, action="done_revising",
                    submitted_attempts=atts, track_id=tid,
                )
                revision_completed = True
                rev_msg = rev_res.get("message")
    action_label = "marked done" if req.done else "unmarked"
    plan_res = plan_service.create_or_update_plan(
        student_id,
        trigger="resource_done" if req.done else "resource_undone",
        reasons=[f"Resource {resource_id} {action_label} by student."],
    )
    return {
        "student_id": student_id,
        "resource_id": resource_id,
        "track_id": tid,
        "done": req.done,
        "done_resource_ids": done_ids,
        "plan_version": plan_res.get("version"),
        "revision_completed": revision_completed,
        "message": rev_msg,
    }


@router.post("/students/{student_id}/evidence")
def add_evidence(student_id: str, req: EvidenceRequest):
    """Logs a timed quiz / rubric project / mock interview result and re-plans immediately."""
    _need(student_id)
    allowed = {"timed_quiz", "project_rubric", "mock_interview", "quiz", "exercise", "self_declaration"}
    if req.source_type not in allowed:
        raise HTTPException(status_code=400, detail=f"source_type must be one of {sorted(allowed)}")
    if req.skill_id not in plan_service.planner.skill_names:
        raise HTTPException(status_code=400, detail=f"Unknown skill {req.skill_id}")
    if not 0 <= req.score <= 100:
        raise HTTPException(status_code=400, detail="score must be between 0 and 100")
    before = plan_service.get_or_create(student_id).version
    tier = reliability_tier_for(req.source_type)
    db_id = persistence.insert_evidence(student_id, req.skill_id, req.source_type, req.score, tier, req.notes)
    ev = diagnostic_service.add_evidence(student_id, req.skill_id, req.source_type, req.score, notes=req.notes,
                                         evidence_id=f"EV_DB_{db_id}" if db_id else None)
    res = plan_service.create_or_update_plan(student_id, trigger=f"evidence:{req.source_type}", reasons=[
        f"New {req.source_type} evidence ({tier} reliability): {req.score:.0f}% on {plan_service.planner.skill_names[req.skill_id]}."])
    return {"evidence_id": ev.evidence_id, "reliability_tier": tier, "old_version": before, "new_version": res["version"],
            "what_changed_and_why": res["what_changed_and_why"], "plan_diff": res["plan_diff"]}
