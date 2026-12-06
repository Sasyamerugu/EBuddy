"""
Plan service: the single place where a student's roadmap version is built, validated, diffed,
explained and stored. Building is delegated to Agent 1 (the sole roadmap writer); everything here
is deterministic - the LLM is never asked to choose courses or schedule anything.
"""
import os
import csv
import logging
import threading
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple
from app.contracts.goal import GoalRequirement
from app.contracts.plan import Plan, PlanItem, PlanDiff
from app.engine.gaps import GapAnalyzer
from app.agents.agent_1_planner import RoadmapPlannerAgent
from app.services.onboarding_service import onboarding_service
from app.services.diagnostic_service import diagnostic_service
from app.db import persistence

logger = logging.getLogger("ebuddy.plan")

APPROVED_PRACTICE_DONE_LEVEL = 75.0  # the mastery bar an extra-practice suggestion is raised against


def is_approved_practice(it: PlanItem) -> bool:
    """Extra practice the student approved (committed from a suggestion), not a block the planner made."""
    # the planner's own catch-up blocks are ITEM_REM_PREREQ_*; approved ones carry the "Mastery Remediation" intent
    return (it.item_type == "remediation" and not str(it.item_id).startswith("ITEM_REM_PREREQ_")
            and getattr(it.reason, "intent", "") == "Mastery Remediation")


def item_key(it: PlanItem) -> Tuple[str, str]:
    ident = it.course_id or it.resource_id or it.track_phase_id or it.exercise_id or it.title or it.item_id
    if it.item_type in ("exercise", "remediation", "milestone") and (it.course_id or it.track_phase_id):
        ident = f"{ident}|{it.reason.intent.split(':')[0][:24]}"
    return (it.item_type, str(ident))


_UNTITLED_KIND = {"remediation": "Extra practice", "exercise": "Practice", "resource": "Study material",
                  "milestone": "Milestone", "track_phase": "Career-track step"}


def item_label(it: PlanItem) -> str:
    if it.item_type == "course" and it.course_id:
        return f"{it.course_id} {it.title or ''}".strip()
    if it.title:
        return it.title
    # Untitled items (extra practice approved under an older version, generated practice) are named from the skill
    # they target, so a student never reads an internal id such as ITEM_REM_acd2ce.
    skills = [s for s in ((it.reason.target_skills if it.reason else None) or []) if s and s != "REMEDIATION"]
    if skills:
        names = ", ".join(plan_service.planner.skill_names.get(s, s) for s in skills) if "plan_service" in globals() else ", ".join(skills)
        return f"{_UNTITLED_KIND.get(it.item_type, 'Plan step')}: {names}"
    if it.resource_id and "plan_service" in globals():
        res = plan_service.agent_1.resource_repo.get_by_id(it.resource_id)
        if res is not None and getattr(res, "title", None):
            return res.title
    return it.course_id or it.resource_id or it.item_id


class PlanService:
    def __init__(self, seed_dir: str = "data/seed/kb"):
        self.seed_dir = seed_dir
        self.agent_1 = RoadmapPlannerAgent(seed_dir)          # sole writer of roadmap versions
        self.planner = self.agent_1.planner_engine
        self.validator = self.agent_1.validator_engine
        self.gap_analyzer = GapAnalyzer()
        self.plans: Dict[str, Plan] = {}
        self.plan_history: Dict[str, List[Plan]] = {}
        self.version_log: Dict[str, List[Dict[str, Any]]] = {}
        self.input_snapshots: Dict[str, Dict[str, Any]] = {}
        self.goal_requirements: Dict[str, List[GoalRequirement]] = {}
        self._stale_restored: set = set()
        self._lock = threading.RLock()
        self._load_requirements()
        self.apply_db_overlay()

    def apply_db_overlay(self):
        """Overlays persisted PostgreSQL KB changes onto in-memory planner/validator on startup."""
        if not persistence.db_available():
            return
        ov = persistence.fetch_kb_overlay()
        if not ov:
            return
        from app.kb.course_notes import course_notes
        from app.contracts.kb import Course
        from app.services.course_intake_service import course_intake_service
        p, v = self.planner, self.validator
        for sk in ov.get("skills", []):
            sid = sk["skill_id"]
            if sid not in p.skill_names:
                p.skill_names[sid] = sk["name"]
                course_intake_service.added_skills[sid] = sk
        for c in ov.get("courses", []):
            cid = c["course_id"]
            p.course_info[cid] = {
                "credits": c["credits"], "title": c["title"],
                "display_code": c.get("display_code") or cid,
                "code_conflict": bool(c.get("code_conflict", False)),
                "status": c.get("status") or "verified",
                "department_id": c.get("department_id") or cid[:2],
                "syllabus_text": c.get("syllabus_text") or "",
                "learning_objectives": c.get("learning_objectives") or "",
            }
            v.valid_courses[cid] = {"credits": c["credits"], "title": c["title"], "display_code": c.get("display_code") or cid}
            course_notes.upsert_course(cid, title=c["title"], credits=c["credits"],
                                       display_code=c.get("display_code") or cid,
                                       department_id=c.get("department_id"), status=c.get("status"))
            repo_c = self.agent_1.course_repo._courses.get(cid)
            if repo_c is not None:
                self.agent_1.course_repo._courses[cid] = repo_c.model_copy(update={"title": c["title"], "credits": c["credits"], "status": c.get("status") or repo_c.status})
            else:
                self.agent_1.course_repo._courses[cid] = Course(
                    course_id=cid, course_code=c.get("display_code") or cid, display_code=c.get("display_code") or cid,
                    title=c["title"], credits=c["credits"], department_id=c.get("department_id") or cid[:2],
                    status=c.get("status") or "admin_added", source_id=c.get("source_id") or "ADMIN_ENTRY", verified=False,
                )
        # Rebuild course_skills, prereqs, slot_options from DB
        p.course_skills.clear(); p.skill_courses.clear(); p.relevance_engine.course_skills.clear()
        for cid, sid in ov.get("course_skills", []):
            p.course_skills.setdefault(cid, []).append(sid)
            p.skill_courses.setdefault(sid, []).append(cid)
            p.relevance_engine.course_skills.setdefault(cid, set()).add(sid)
        v.prereqs.clear(); p.rule_engine.prereqs.clear()
        for cid, pid in ov.get("prereqs", []):
            v.prereqs.setdefault(cid, []).append(pid)
            p.rule_engine.prereqs.setdefault(cid, set()).add(pid)
        p.slot_options.clear()
        for slot_id, cid in ov.get("slot_options", []):
            p.slot_options.setdefault(slot_id, []).append(cid)
        if ov.get("offerings"):
            by_c: Dict[str, List[Dict[str, Any]]] = {}
            for o in ov["offerings"]:
                by_c.setdefault(o["course_id"], []).append(o)
            p.offering_overrides = by_c
        for rid, params in ov.get("rules", []):
            if rid in v.academic_rules:
                v.academic_rules[rid]["parameters"] = params
                p.rule_engine._rule_params(rid)
                p.rule_engine._rules_cache[rid] = params
        try:
            from app.recommender.kb import invalidate_recommender_cache
            invalidate_recommender_cache()
        except Exception:
            pass

    def _load_requirements(self):
        self.goal_requirements.clear()
        path = os.path.join(self.seed_dir, "goal_skill_requirement.csv")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    gid = r["goal_id"]
                    self.goal_requirements.setdefault(gid, []).append(GoalRequirement(
                        goal_id=gid, skill_id=r["skill_id"], required_level=float(r["required_level"]),
                        importance=float(r.get("importance", 1.0)), source_id=r.get("source_id", "DESIGN_TEAM")))

    def reset(self):
        self.plans.clear(); self.plan_history.clear(); self.version_log.clear(); self.input_snapshots.clear(); self._stale_restored.clear()

    def requirements_for(self, goal_id: str) -> List[GoalRequirement]:
        reqs = self.goal_requirements.get(goal_id)
        if reqs:
            return reqs
        try:
            from app.personas.registry import persona_registry
            pkg = persona_registry.for_goal(goal_id)
            if pkg:
                return [GoalRequirement(goal_id=goal_id, skill_id=r["skill_id"], required_level=float(r["required_level"]),
                                        importance=float(r.get("importance", 1.0)), source_id="PERSONA") for r in pkg.requirements]
        except Exception:
            logger.exception("Persona requirements for goal %s could not be loaded; planning without them", goal_id)
        return []

    # ------------------------------------------------------------------ diff + explanation
    def _compute_plan_diff(self, old_plan: Optional[Plan], new_plan: Plan, trigger: Optional[str] = None,
                           reasons: Optional[List[str]] = None) -> PlanDiff:
        if not old_plan:
            return PlanDiff(
                previous_plan_id="NONE", new_plan_id=new_plan.plan_id, added_items=new_plan.items, removed_items=[],
                modified_items=[], trigger=trigger or "initial", reasons=list(reasons or []),
                summary="Initial study plan generated based on diagnostic assessment and curriculum prerequisite analysis.")

        old_map = {item_key(it): it for it in old_plan.items}
        new_map = {item_key(it): it for it in new_plan.items}
        added = [it for k, it in new_map.items() if k not in old_map]
        removed = [it for k, it in old_map.items() if k not in new_map]
        modified = []
        for k, new_it in new_map.items():
            old_it = old_map.get(k)
            if not old_it:
                continue
            changes = {}
            if (old_it.semester_number or 0) != (new_it.semester_number or 0):
                changes["semester"] = [old_it.semester_number, new_it.semester_number]
            if old_it.phase != new_it.phase:
                changes["phase"] = [old_it.phase, new_it.phase]
            if abs((old_it.prep_hours_weekly or 0.0) - (new_it.prep_hours_weekly or 0.0)) >= 0.1:
                changes["weekly_hours"] = [old_it.prep_hours_weekly, new_it.prep_hours_weekly]
            if (old_it.planning_status or "") != (new_it.planning_status or ""):
                changes["status"] = [old_it.planning_status, new_it.planning_status]
            if changes:
                modified.append({"item_type": new_it.item_type, "course_id": new_it.course_id, "label": item_label(new_it), "changes": changes,
                                 "old_phase": old_it.phase, "new_phase": new_it.phase,
                                 "old_hours": old_it.prep_hours_weekly, "new_hours": new_it.prep_hours_weekly})

        parts = []
        if added:
            parts.append(f"Added {len(added)}: " + ", ".join(item_label(it) for it in added[:6]) + (" ..." if len(added) > 6 else ""))
        if removed:
            parts.append(f"No longer needed ({len(removed)}): " + ", ".join(item_label(it) for it in removed[:6]) + (" ..." if len(removed) > 6 else ""))
        if modified:
            parts.append(f"Weekly hours or timing changed for {len(modified)} item(s)")
        summary = "; ".join(parts) if parts else "No change to your courses; the plan was checked again."
        return PlanDiff(previous_plan_id=old_plan.plan_id, new_plan_id=new_plan.plan_id, added_items=added, removed_items=removed,
                        modified_items=modified, summary=summary, trigger=trigger, reasons=list(reasons or []))

    def _snapshot(self, student_id: str) -> Dict[str, Any]:
        st = onboarding_service.students[student_id]
        goal = onboarding_service.goals.get(student_id)
        cons = self.planner.parse_constraints(onboarding_service.constraints.get(student_id, []))
        states = diagnostic_service.skill_states.get(student_id, [])
        from app.services.adaptive_routing_service import adaptive_routing_service
        rev = adaptive_routing_service.get_active_revision(student_id)
        return {
            "goal_id": goal.goal_id if goal else None, "goal_name": goal.name if goal else None,
            "cgpa": st.cgpa, "backlogs": st.backlogs, "current_semester": st.current_semester,
            "credit_cap": cons["credit_cap"], "weekly_hours": cons["weekly_hours"], "avoid": sorted(cons["avoid"]),
            "completed": sorted(onboarding_service.completed_courses.get(student_id, [])),
            "skills": {s.skill_id: s.estimated_level for s in states},
            "evidence_count": len(diagnostic_service.evidence_ledger.get(student_id, [])),
            "minor_eligible": self.planner.rule_engine.check_minor_eligibility(st),
            "sde_tier": adaptive_routing_service.get_tier(student_id),
            "sde_revision_step": rev.get("step_number") if rev else None,
        }

    def _explain_input_changes(self, old: Optional[Dict[str, Any]], new: Dict[str, Any]) -> List[str]:
        """Deterministic 'why' derived from what actually changed in the inputs."""
        if not old:
            return []
        out = []
        if old["goal_id"] != new["goal_id"]:
            out.append(f"Goal changed from {old['goal_name'] or old['goal_id']} to {new['goal_name'] or new['goal_id']}: electives and goal "
                       f"preparation were re-ranked for the new goal; completed courses and all evidence were kept.")
        if old["cgpa"] != new["cgpa"]:
            msg = f"CGPA changed from {old['cgpa']} to {new['cgpa']}."
            if old["minor_eligible"] != new["minor_eligible"]:
                cut = self.planner.rule_engine.minor_cutoff()
                msg += (f" Minor eligibility is now {'met' if new['minor_eligible'] else 'not met'} (cutoff {cut:.2f}, "
                        f"RULE_MINOR_ELIGIBILITY, unsourced baseline).")
            out.append(msg)
        if old["backlogs"] != new["backlogs"]:
            out.append(f"Active backlogs changed from {old['backlogs']} to {new['backlogs']}: backlog clearance is always scheduled before electives.")
        if old["current_semester"] != new["current_semester"]:
            out.append(f"Current semester changed from {old['current_semester']} to {new['current_semester']}: the planning horizon was rebuilt.")
        if old["credit_cap"] != new["credit_cap"]:
            out.append(f"Your credit limit changed from {old['credit_cap']} to {new['credit_cap']} (hard constraint).")
        if old["weekly_hours"] != new["weekly_hours"]:
            out.append(f"Your weekly-hours cap changed from {old['weekly_hours']} to {new['weekly_hours']} h (hard constraint): weekly hours were re-budgeted.")
        newly_avoided = sorted(set(new["avoid"]) - set(old["avoid"]))
        if newly_avoided:
            out.append(f"You rejected {', '.join(newly_avoided)}: it is excluded and the next-best option of the same slot was selected.")
        if old["completed"] != new["completed"]:
            out.append("Your transcript changed: completed courses are never re-assigned and their dependents are unlocked.")
        for sid in sorted(set(old["skills"]) | set(new["skills"])):
            a, b = old["skills"].get(sid), new["skills"].get(sid)
            if a is None and b is not None:
                out.append(f"New test result for {self.planner.skill_names.get(sid, sid)}: level {b:.0f} out of 100.")
            elif a is not None and b is not None and abs(a - b) >= 1.0:
                out.append(f"Your level in {self.planner.skill_names.get(sid, sid)} moved from {a:.0f} to {b:.0f}.")
        if old.get("sde_tier") != new.get("sde_tier"):
            out.append(f"SDE learning tier changed from Tier {old.get('sde_tier') or 'A'} to Tier {new.get('sde_tier') or 'A'}.")
        if old.get("sde_revision_step") != new.get("sde_revision_step"):
            if new.get("sde_revision_step") is not None:
                out.append(f"Step {new['sde_revision_step']} marked for Revision; later steps placed On hold.")
            else:
                out.append("Active SDE revision completed; later steps are unlocked.")
        return out

    def _generate_explanation(self, old_plan: Optional[Plan], new_plan: Plan, diff: PlanDiff, mismatch: Optional[Dict[str, Any]]) -> str:
        if not old_plan:
            base = (f"Generated Version 1 of your roadmap for {new_plan.goal_id}. "
                    f"Curriculum sequencing strictly respects institutional prerequisite trees and regular credit caps. ")
            if mismatch and mismatch.get("mismatch_detected"):
                base += f" Note: {mismatch['explanation']}"
            return base
        lines = [f"**Plan updated (version {old_plan.version} to {new_plan.version})**",
                 f"- **What changed:** {diff.summary}"]
        if diff.reasons:
            lines.append("- **Why:** " + " ".join(diff.reasons))
        elif mismatch and mismatch.get("mismatch_detected"):
            lines.append(f"- **Why:** {mismatch['explanation']}")
        else:
            lines.append("- **Why:** Rebuilt from your current results, limits and the course rules; "
                         "nothing that affects the plan has changed.")
        return "\n".join(lines)

    # ------------------------------------------------------------------ build
    WEEKLY_HOUR_TYPES = {"weekly_hours", "max_weekly_hours", "study_hours", "weekly_study_hours", "max_hours_per_week"}

    def preview_weekly_hours(self, student_id: str, hours: float) -> Dict[str, Any]:
        """What the career track would look like at a different weekly study time. Nothing is stored or versioned:
        the plan is built in memory with the hours swapped, and only the parts the slider shows are returned."""
        from app.contracts.student import Constraint
        student = onboarding_service.students.get(student_id)
        if not student:
            raise ValueError(f"Student {student_id} not onboarded")
        goal = onboarding_service.goals.get(student_id)
        completed = onboarding_service.completed_courses.get(student_id, [])
        constraints = [c for c in onboarding_service.constraints.get(student_id, [])
                       if (c.constraint_type or "").lower() not in self.WEEKLY_HOUR_TYPES]
        constraints.append(Constraint(constraint_id=f"C_{student_id}_weekly_hours_preview", student_id=student_id,
                                      constraint_type="weekly_hours", parameters={"max_hours": float(hours)}))
        evidence = diagnostic_service.evidence_ledger.get(student_id, [])
        states = diagnostic_service.skill_states.get(student_id, [])
        gaps = self.gap_analyzer.analyze_gaps(goal, self.requirements_for(goal.goal_id), states, evidence=evidence)
        cand = self.agent_1.build_roadmap(
            student=student, goal=goal, gaps=gaps, constraints=constraints,
            preferences=onboarding_service.preferences.get(student_id, []), completed_course_ids=completed, skill_states=states,
            aims_text=onboarding_service.aims_and_aspirations.get(student_id) or student.aims,
            version=0, horizon="degree", evidence=evidence, interests=onboarding_service.interests.get(student_id, []))
        h = cand.horizon or {}
        track = h.get("track") or {}
        sched = [{"phase_id": x.get("phase_id"), "name": x.get("name"), "est_hours": x.get("est_hours"), "status": x.get("status"),
                  "start_semester": x.get("start_semester"), "end_semester": x.get("end_semester")} for x in track.get("schedule", [])]
        done = {p.get("phase_id") for p in track.get("phase_status", []) if p.get("status") == "demonstrated"}
        for x in sched:
            x["done"] = x["phase_id"] in done
        open_steps = [x for x in sched if not x["done"]]
        fits = [x for x in open_steps if x["status"] != "beyond_horizon"]
        return {"weekly_hours": float(hours), "track_name": track.get("track_name"), "schedule": sched,
                "steps_open": len(open_steps), "steps_fit": len(fits),
                "weekly_budget": h.get("weekly_budget") or {},
                "weekly_goal_hours_by_semester": track.get("weekly_goal_hours_by_semester") or {}}

    def create_or_update_plan(self, student_id: str, trigger: str = "manual_regen", reasons: Optional[List[str]] = None,
                              horizon: str = "degree") -> Dict[str, Any]:
        # FastAPI runs sync endpoints on a thread pool: without this, two concurrent edits could both read
        # version N and both write N+1, losing one change. Re-entrant because commit() is called inside.
        with self._lock:
            return self._create_or_update_plan(student_id, trigger, reasons, horizon)

    def _create_or_update_plan(self, student_id: str, trigger: str, reasons: Optional[List[str]], horizon: str) -> Dict[str, Any]:
        final_plan, gaps, new_snap = self._build_candidate(student_id, trigger, reasons, horizon)
        return self.commit(student_id, final_plan, trigger, gaps=gaps, snapshot=new_snap)

    def _build_candidate(self, student_id: str, trigger: str, reasons: Optional[List[str]], horizon: str,
                         evidence_override: Optional[List[Any]] = None):
        """Builds, diffs, explains and validates the next version without storing it.

        evidence_override lets a preview plan with hypothetical evidence (e.g. a simulated quiz) that is never saved.
        """
        student = onboarding_service.students.get(student_id)
        if not student:
            raise ValueError(f"Student {student_id} not onboarded")
        goal = onboarding_service.goals.get(student_id)
        completed = onboarding_service.completed_courses.get(student_id, [])
        constraints = onboarding_service.constraints.get(student_id, [])
        preferences = onboarding_service.preferences.get(student_id, [])
        interests = onboarding_service.interests.get(student_id, [])
        if evidence_override is None:
            evidence = diagnostic_service.evidence_ledger.get(student_id, [])
            states = diagnostic_service.skill_states.get(student_id, [])
        else:
            evidence = list(evidence_override)
            states = diagnostic_service.state_updater.update_states(student_id, evidence)

        old_plan = self.get_plan(student_id)  # restores the stored version after a restart, so numbering continues
        new_version = (old_plan.version + 1) if old_plan else 1
        reqs = self.requirements_for(goal.goal_id)
        gaps = self.gap_analyzer.analyze_gaps(goal, reqs, states, evidence=evidence)

        from app.services.adaptive_routing_service import adaptive_routing_service
        from app.services.resource_done_service import resource_done_service
        from app.services.video_test_service import video_test_service
        from app.kb.track_repo import track_repo
        tid = track_repo.track_id_for_goal(goal.goal_id)
        if tid in ("sde", "da", "upsc", "hs_ee", "hs_mme"):
            track_tests = video_test_service.list_tests_for_student(student_id, domain=tid)
            adaptive_ctx = adaptive_routing_service.get_planner_context(
                student_id,
                tests_summary=track_tests,
                track_id=tid,
            )
        else:
            adaptive_ctx = {}
        if tid:
            adaptive_ctx["done_resource_ids"] = resource_done_service.get_done_ids(student_id, tid)
            old_tr = (old_plan.horizon or {}).get("track") if old_plan else None
            if old_tr and old_tr.get("track_id") == tid and old_tr.get("weekly_plan"):
                adaptive_ctx["prev_weekly_plan"] = old_tr["weekly_plan"]
            for c in constraints:
                ctype = (getattr(c, "constraint_type", "") or "").lower()
                if ctype in ("target_date", "exam_date", "deadline"):
                    params = getattr(c, "parameters", None) or getattr(c, "params", None) or {}
                    t_val = params.get("target_date") or params.get("exam_date") or params.get("date") or getattr(c, "value", None)
                    if t_val:
                        adaptive_ctx["target_date"] = str(t_val)
                        break

        candidate = self.agent_1.build_roadmap(
            student=student, goal=goal, gaps=gaps, constraints=constraints, preferences=preferences,
            completed_course_ids=completed, skill_states=states,
            aims_text=onboarding_service.aims_and_aspirations.get(student_id) or student.aims,
            version=new_version, horizon=horizon, evidence=evidence, interests=interests,
            adaptive_state=adaptive_ctx)

        candidate = self._carry_approved_practice(old_plan, candidate, student, states, completed, constraints)

        if evidence_override is None:
            new_snap = self._snapshot(student_id)
            auto_reasons = self._explain_input_changes(self.input_snapshots.get(student_id), new_snap)
        else:
            new_snap, auto_reasons = None, []
        wp_cand = ((candidate.horizon or {}).get("track") or {}).get("weekly_plan") or {}
        pf_reason = (wp_cand.get("pull_forward") or {}).get("reason")
        co_reason = (wp_cand.get("carry_over") or {}).get("reason")
        extra_reasons = [r for r in (pf_reason, co_reason) if r]
        all_reasons = list(dict.fromkeys(list(reasons or []) + auto_reasons + extra_reasons))
        diff = self._compute_plan_diff(old_plan, candidate, trigger=trigger, reasons=all_reasons)
        what_changed = self._generate_explanation(old_plan, candidate, diff, candidate.mismatch_warning)
        report = self.validator.validate_plan(candidate, student, completed_course_ids=completed, constraints=constraints)
        if not report.passed:
            # The version is still stored (the old one is stale once inputs change), but it must never look approved.
            errors = [c.message for c in report.checks if not c.passed and c.severity == "error"]
            logger.warning("Plan v%s for %s failed validation: %s", new_version, student_id, "; ".join(errors))
            what_changed = ("**This version did not pass validation; do not act on it until it is fixed.** "
                            "Failed checks: " + ("; ".join(errors) or "see the validation report") + "\n\n" + (what_changed or ""))

        final_plan = candidate.model_copy(update={"validation_report": report, "plan_diff": diff, "what_changed_and_why": what_changed})
        return final_plan, gaps, new_snap

    def _carry_approved_practice(self, old_plan: Optional[Plan], candidate: Plan, student, states,
                                 completed, constraints) -> Plan:
        """Keep extra practice the student approved when the plan is rebuilt.

        A block stays until the student reaches the mastery bar in that skill, or a catch-up block for
        the same skill already covers it. If keeping them would break a hard check, they are left out.
        """
        if not old_plan:
            return candidate
        level = {s.skill_id: s.estimated_level for s in states}
        covered = {sid for it in candidate.items if it.item_type == "remediation" for sid in (it.reason.target_skills or [])}
        have = {it.item_id for it in candidate.items}
        keep = []
        for it in old_plan.items:
            if not is_approved_practice(it) or it.item_id in have:
                continue
            sid = next(iter(it.reason.target_skills or []), None)
            if sid in covered or level.get(sid, 0.0) >= APPROVED_PRACTICE_DONE_LEVEL:
                continue
            sem = max(it.semester_number or student.current_semester, student.current_semester)
            keep.append(it.model_copy(update={"semester_number": sem}))
        if not keep:
            return candidate
        merged = candidate.model_copy(update={"items": list(candidate.items) + keep})
        if not self.validator.validate_plan(merged, student, completed_course_ids=completed, constraints=constraints).passed:
            logger.info("Approved practice for %s left out: keeping it would fail validation", student.student_id)
            return candidate
        return merged

    def preview_plan(self, student_id: str, evidence_override: List[Any], trigger: str, reasons: Optional[List[str]] = None,
                     horizon: str = "degree") -> Dict[str, Any]:
        """What the next version WOULD be with this evidence. Nothing is stored: no evidence, no version, no database write."""
        with self._lock:
            plan, gaps, _ = self._build_candidate(student_id, trigger, reasons, horizon, evidence_override=evidence_override)
            states = diagnostic_service.state_updater.update_states(student_id, list(evidence_override))
            return {"plan": plan, "gaps": gaps, "states": states}

    def commit(self, student_id: str, final_plan: Plan, trigger: str, gaps: Optional[List[Dict[str, Any]]] = None,
               snapshot: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Stores a validated plan version (memory + best-effort PostgreSQL) and logs it."""
        with self._lock:
            return self._commit(student_id, final_plan, trigger, gaps, snapshot)

    def _commit(self, student_id: str, final_plan: Plan, trigger: str, gaps: Optional[List[Dict[str, Any]]],
                snapshot: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        old_plan = self.plans.get(student_id)
        if final_plan.created_at is None:
            # The planner output is deterministic (no wall-clock inside); the timestamp is the commit time.
            final_plan = final_plan.model_copy(update={"created_at": datetime.now(timezone.utc)})
        if old_plan:
            self.plan_history.setdefault(student_id, []).append(old_plan)
        self.plans[student_id] = final_plan
        if snapshot is not None:
            self.input_snapshots[student_id] = snapshot
        diff = final_plan.plan_diff
        credits = round(sum((it.credits or 0.0) for it in final_plan.items if it.item_type == "course"), 1)
        self.version_log.setdefault(student_id, []).append({
            "version": final_plan.version, "plan_id": final_plan.plan_id, "trigger": trigger,
            "summary": diff.summary if diff else "", "reasons": list(diff.reasons) if diff else [],
            "validation_passed": bool(final_plan.validation_report.passed) if final_plan.validation_report else None,
            "total_items": len(final_plan.items), "total_credits": credits,
            "created_at": final_plan.created_at.isoformat(), "committed_by": "agent_1_planner",
        })
        diff_small = None
        if diff:
            diff_small = {"summary": diff.summary, "trigger": diff.trigger, "reasons": diff.reasons,
                          "added": [item_label(i) for i in diff.added_items], "removed": [item_label(i) for i in diff.removed_items],
                          "modified": diff.modified_items}
        persistence.persist_plan(final_plan.model_dump(mode="json"), trigger, final_plan.what_changed_and_why or "",
                                 diff_small, old_plan.plan_id if old_plan else None)
        report = final_plan.validation_report
        return {
            "plan": final_plan.model_dump(),
            "version": final_plan.version,
            "plan_diff": diff.model_dump() if diff else None,
            "what_changed_and_why": final_plan.what_changed_and_why,
            "mismatch_warning": final_plan.mismatch_warning,
            "gaps": gaps or [],
            "validation": report.model_dump() if report else {"passed": True, "checks": [], "messages": []},
        }

    def goal_repo_has(self, goal_id: str) -> bool:
        return onboarding_service.goal_repo.get_by_id(goal_id) is not None

    def restore_from_db(self, student_id: str) -> Optional[Plan]:
        """
        Reloads a student's stored roadmap versions from PostgreSQL after a restart, so the next change continues
        from the last committed version instead of starting again at version 1. Returns None when the database is
        off or holds no snapshot; a snapshot that no longer matches the Plan contract is skipped, not fatal.
        """
        if not persistence.db_available():
            return None
        rows = persistence.fetch_plan_history(student_id)
        restored: List[Plan] = []
        for r in rows:
            try:
                restored.append(Plan.model_validate(r["snapshot"]))
            except Exception as e:
                logger.warning("Skipping stored plan %s for %s: snapshot does not match the Plan contract (%s)",
                               r["plan_id"], student_id, str(e)[:160])
        if not restored:
            return None
        trig = {r["plan_id"]: r["trigger"] for r in rows}
        with self._lock:
            if student_id in self.plans:  # a request built a plan meanwhile; keep it
                return self.plans[student_id]
            self.plans[student_id] = restored[-1]
            self.plan_history[student_id] = restored[:-1]
            if rows[-1].get("status") == "stale":
                self._stale_restored.add(student_id)
            self.version_log[student_id] = [{
                "version": p.version, "plan_id": p.plan_id, "trigger": trig.get(p.plan_id, "restored"),
                "summary": p.plan_diff.summary if p.plan_diff else "", "reasons": list(p.plan_diff.reasons) if p.plan_diff else [],
                "validation_passed": bool(p.validation_report.passed) if p.validation_report else None,
                "total_items": len(p.items),
                "total_credits": round(sum((it.credits or 0.0) for it in p.items if it.item_type == "course"), 1),
                "created_at": p.created_at.isoformat(), "committed_by": "agent_1_planner", "restored_from_db": True,
            } for p in restored]
        logger.info("Restored %s stored plan version(s) for %s (active v%s)", len(restored), student_id, restored[-1].version)
        return restored[-1]

    def get_plan(self, student_id: str) -> Optional[Plan]:
        plan = self.plans.get(student_id)
        if plan is None and student_id in onboarding_service.students:
            plan = self.restore_from_db(student_id)
        return plan

    def get_plan_history(self, student_id: str) -> List[Plan]:
        return self.plan_history.get(student_id, [])

    def get_or_create(self, student_id: str) -> Plan:
        plan = self.plans.get(student_id)
        if plan is None:
            with self._lock:  # re-check inside the lock so two first requests don't both build "version 1"
                plan = self.plans.get(student_id)
                if plan is None:
                    onboarding_service.ensure_student_onboarded(student_id)
                    plan = self.restore_from_db(student_id)
                    if plan is not None:
                        if student_id in self._stale_restored:
                            self._stale_restored.discard(student_id)
                            self.create_or_update_plan(student_id, trigger="course_edit",
                                                       reasons=["Course or academic rule data changed; plan rebuilt."])
                            return self.plans[student_id]
                        return plan
                    self.create_or_update_plan(student_id, trigger="initial")
                    plan = self.plans[student_id]
        elif student_id in self._stale_restored:
            with self._lock:
                if student_id in self._stale_restored:
                    self._stale_restored.discard(student_id)
                    self.create_or_update_plan(student_id, trigger="course_edit",
                                               reasons=["Course or academic rule data changed; plan rebuilt."])
                    plan = self.plans[student_id]
        wp = ((plan.horizon or {}).get("track") or {}).get("weekly_plan") if plan else None
        if wp and wp.get("as_of_date"):
            from app.core.clock import today as clock_today
            if wp["as_of_date"] != clock_today().isoformat():
                with self._lock:
                    cur_plan = self.plans.get(student_id)
                    cur_wp = ((cur_plan.horizon or {}).get("track") or {}).get("weekly_plan") if cur_plan else None
                    if cur_wp and cur_wp.get("as_of_date") != clock_today().isoformat():
                        self.create_or_update_plan(student_id, trigger="weekly_sync")
                        plan = self.plans[student_id]
        return plan

plan_service = PlanService()
