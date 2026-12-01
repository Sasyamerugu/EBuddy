import os
import csv
import json
import hashlib
from typing import Dict, Any, List, Optional
import psycopg

from app.contracts.student import StudentProfile, SkillState
from app.contracts.goal import Goal, GoalRequirement
from app.contracts.plan import Plan, PlanItem, PlanDiff
from app.contracts.roadmap import RoadmapVersionRecord
from app.engine.planner import Planner
from app.engine.mba_plan_builder import MbaPlanBuilder
from app.engine.validator import PlanValidator
from app.engine.gaps import GapAnalyzer
from app.kb.core_to_mba_repo import core_to_mba_repo
from app.services.onboarding_service import onboarding_service
from app.services.student_repository import StudentNotFoundError, GoalNotFoundError, NoActiveGoalError
from app.services.mastery_service import MasteryService, mastery_service
from app.services.plan_repository import PlanRepository, PostgresPlanRepository, compute_items_diff


class PlanService:
    def __init__(
        self,
        seed_dir: str = "data/seed/kb",
        mastery_svc: Optional[MasteryService] = None,
        plan_repo: Optional[PlanRepository] = None,
    ):
        self.seed_dir = seed_dir
        self.planner = Planner(seed_dir)
        self.validator = PlanValidator(seed_dir)
        self.gap_analyzer = GapAnalyzer()
        self.mastery_service = mastery_svc or mastery_service
        self.plan_repo: PlanRepository = plan_repo or PostgresPlanRepository()
        self.goal_requirements: Dict[str, List[GoalRequirement]] = {}
        self._agent_1 = None
        self._load_requirements()

    def _get_agent_1(self):
        if self._agent_1 is None:
            from app.agents.agent_1_planner import RoadmapPlannerAgent
            self._agent_1 = RoadmapPlannerAgent(self.seed_dir)
        return self._agent_1

    def _load_requirements(self):
        path = os.path.join(self.seed_dir, "goal_skill_requirement.csv")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for r in reader:
                    gid = r["goal_id"]
                    self.goal_requirements.setdefault(gid, []).append(GoalRequirement(
                        goal_id=gid,
                        skill_id=r["skill_id"],
                        required_level=float(r["required_level"]),
                        importance=float(r.get("importance", 1.0)),
                        source_id=r.get("source_id", "DESIGN_TEAM")
                    ))

    def resolve_goal(self, student_id: str, goal_id: Optional[str] = None) -> Goal:
        """
        Resolves the target goal for student_id:
        - If goal_id is None -> returns the student's active goal (409 NoActiveGoalError if unset).
        - If goal_id is given -> must belong to student.goal for this student (404 GoalNotFoundError otherwise).
        """
        if not onboarding_service.get_student(student_id):
            raise StudentNotFoundError(f"student_not_found: {student_id}")

        if goal_id is None:
            goal = onboarding_service.get_active_goal(student_id)
            if not goal:
                raise NoActiveGoalError(f"no_active_goal: {student_id}")
            return goal

        student_goals = onboarding_service.repository.list_goals(student_id)
        match = next((g for g in student_goals if g["goal_id"] == goal_id), None)
        if not match:
            raise GoalNotFoundError(f"goal_not_found: {goal_id}")
        return Goal(
            goal_id=match["goal_id"],
            name=match["name"],
            category=match.get("category") or "career",
            track=match.get("track") or "core_course",
            description=match.get("description") or "",
            status=match.get("status") or "draft_for_review",
            source_id=match.get("source_id") or "KB",
        )

    def _get_seed_version(self) -> str:
        if isinstance(self.plan_repo, PostgresPlanRepository):
            try:
                with psycopg.connect(self.plan_repo.db_url, connect_timeout=2) as conn:
                    with conn.cursor() as cur:
                        cur.execute("SELECT COALESCE(seed_version, status || ':' || total_rows::text) FROM ops.seed_state WHERE id = 1;")
                        row = cur.fetchone()
                        if row and row[0]:
                            return str(row[0])
            except Exception:
                pass
        return "seed_v1"

    def compute_inputs_fingerprint(
        self,
        student: StudentProfile,
        completed: List[str],
        goal: Goal,
        states: List[SkillState],
    ) -> str:
        payload = {
            "student": {
                "student_id": student.student_id,
                "programme_id": student.programme_id,
                "current_semester": student.current_semester,
                "cgpa": float(student.cgpa) if student.cgpa is not None else None,
                "backlogs": int(student.backlogs or 0),
            },
            "completed_courses": sorted(completed),
            "goal_id": goal.goal_id,
            "mastery": sorted(
                (s.skill_id, round(float(s.estimated_level), 4), round(float(s.confidence), 4))
                for s in states
            ),
            "seed_version": self._get_seed_version(),
        }
        if getattr(goal, "track", "core_course") == "mba":
            core_to_mba_repo.reload()
            payload["mba_phases"] = [
                (p.id, p.template_id, p.order, p.name, p.share_of_weeks, p.sections, p.checkpoint)
                for p in sorted(core_to_mba_repo.template_phases, key=lambda x: (x.template_id, x.order, x.id or 0))
            ]
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _generate_explanation(
        self,
        old_plan: Optional[Plan],
        new_plan: Plan,
        diff: PlanDiff,
        mismatch: Optional[Dict[str, Any]],
    ) -> str:
        if not old_plan:
            base_exp = (
                f"Generated Version 1 of your semester roadmap for {new_plan.goal_id}. "
                f"Curriculum sequencing strictly respects institutional prerequisite trees and regular credit caps. "
            )
            if mismatch and mismatch.get("mismatch_detected"):
                base_exp += f" Note: {mismatch['explanation']}"
            return base_exp

        reasons = [
            f"**Plan Version Adaptation (v{old_plan.version} -> v{new_plan.version}):**",
            f"- **What Changed:** {diff.summary}"
        ]
        if mismatch and mismatch.get("mismatch_detected"):
            reasons.append(f"- **Why:** {mismatch['explanation']}")
        else:
            reasons.append(
                "- **Why:** Adapted study sequence in response to updated objective evidence, quiz performances, "
                "and academic calendar load adjustments to safeguard your CGPA and ensure readiness."
            )
        return "\n".join(reasons)

    def _build_and_save_plan(
        self,
        student: StudentProfile,
        goal: Goal,
        trigger: str,
        old_plan: Optional[Plan],
        next_version: int,
    ) -> Dict[str, Any]:
        completed = onboarding_service.get_completed_courses(student.student_id)
        constraints = onboarding_service.get_constraints(student.student_id)
        preferences = onboarding_service.get_preferences(student.student_id)
        states = self.mastery_service.get_skill_states(student.student_id)

        reqs = self.goal_requirements.get(goal.goal_id, [])
        gaps = self.gap_analyzer.analyze_gaps(goal, reqs, states)

        track = getattr(goal, "track", "core_course") or "core_course"
        builder_registry = {
            "core_course": ("generic_planner", "generic"),
            "mba": ("mba_planner", "mba"),
        }
        engine_name, builder_kind = builder_registry.get(track, ("generic_planner", "generic"))

        if builder_kind == "mba":
            mba_builder = MbaPlanBuilder(repo=core_to_mba_repo)
            candidate_plan = mba_builder.build_plan(
                student=student,
                goal=goal,
                skill_states=states,
                version=next_version,
            )
        else:
            agent_1 = self._get_agent_1()
            candidate_plan = agent_1.create_initial_roadmap(
                student=student,
                goal=goal,
                gaps=gaps,
                constraints=constraints,
                preferences=preferences,
                completed_course_ids=completed,
                skill_states=states,
                aims_text=getattr(student, "aims_and_aspirations", None),
                version=next_version,
            )

        raw_diff = compute_items_diff(old_plan, candidate_plan)
        diff = PlanDiff(
            previous_plan_id=old_plan.plan_id if old_plan else "NONE",
            new_plan_id=candidate_plan.plan_id,
            added_items=[PlanItem.model_validate(it) for it in raw_diff["added_items"]],
            removed_items=[PlanItem.model_validate(it) for it in raw_diff["removed_items"]],
            modified_items=raw_diff["modified_items"],
            summary=raw_diff["summary"],
        )
        what_changed = self._generate_explanation(old_plan, candidate_plan, diff, candidate_plan.mismatch_warning)
        report = candidate_plan.validation_report or self.validator.validate_plan(candidate_plan, student, completed_course_ids=completed)
        final_plan = candidate_plan.model_copy(update={
            "validation_report": report,
            "plan_diff": diff,
            "what_changed_and_why": what_changed,
        })

        fp = self.compute_inputs_fingerprint(student, completed, goal, states)
        saved = self.plan_repo.save_new_version(
            final_plan,
            trigger=trigger,
            engine=engine_name,
            inputs_fingerprint=fp,
        )
        persisted_plan: Plan = saved["plan"]

        commit_reason = (
            "Initial baseline roadmap created by Agent 1 (Roadmap Planner)"
            if next_version == 1
            else f"Regenerated roadmap v{persisted_plan.version} by Agent 1 ({trigger})"
        )
        created_ts = saved.get("created_at")
        rv = RoadmapVersionRecord(
            version_id=f"VER_{student.student_id}_{persisted_plan.version}",
            plan_id=persisted_plan.plan_id,
            student_id=student.student_id,
            version_number=persisted_plan.version,
            commit_reason=commit_reason,
            approved_proposal_id=None,
            total_items=len(persisted_plan.items),
            total_credits=0.0,
            diff_summary=diff.summary,
            committed_at=created_ts,
        )
        self.plan_repo.save_roadmap_version(rv, persisted_plan, diff_id=saved.get("diff_id"))

        last_updated_str = created_ts.isoformat() if hasattr(created_ts, "isoformat") else (str(created_ts) if created_ts else None)

        return {
            "plan_id": persisted_plan.plan_id,
            "student_id": student.student_id,
            "goal_id": goal.goal_id,
            "goal_name": goal.name,
            "engine": engine_name,
            "plan": persisted_plan.model_dump(),
            "plan_obj": persisted_plan,
            "version": persisted_plan.version,
            "last_updated": last_updated_str,
            "unchanged": False,
            "plan_diff": persisted_plan.plan_diff.model_dump() if persisted_plan.plan_diff else None,
            "what_changed_and_why": persisted_plan.what_changed_and_why,
            "mismatch_warning": persisted_plan.mismatch_warning,
            "gaps": gaps,
            "validation": report.model_dump(),
        }

    def get_or_create_active_plan(
        self,
        student_id: str,
        goal_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Returns the stored active plan for (student_id, goal_id).
        ONLY if none exists does Agent 1 build v1 and save it. GET never rebuilds.
        """
        student = onboarding_service.get_student(student_id)
        if not student:
            raise StudentNotFoundError(f"student_not_found: {student_id}")
        goal = self.resolve_goal(student_id, goal_id)

        existing = self.plan_repo.get_active(student_id, goal.goal_id)
        if existing is not None:
            stored_plan: Plan = existing["plan"]
            report_dump = (
                stored_plan.validation_report.model_dump()
                if stored_plan.validation_report
                else {"passed": True, "checks": []}
            )
            created_ts = existing.get("created_at")
            last_updated_str = created_ts.isoformat() if hasattr(created_ts, "isoformat") else (str(created_ts) if created_ts else None)
            return {
                "plan_id": stored_plan.plan_id,
                "student_id": student_id,
                "goal_id": goal.goal_id,
                "goal_name": goal.name,
                "engine": existing.get("engine"),
                "plan": stored_plan.model_dump(),
                "plan_obj": stored_plan,
                "version": stored_plan.version,
                "last_updated": last_updated_str,
                "plan_diff": stored_plan.plan_diff.model_dump() if stored_plan.plan_diff else None,
                "what_changed_and_why": stored_plan.what_changed_and_why,
                "mismatch_warning": stored_plan.mismatch_warning,
                "validation": report_dump,
            }

        return self._build_and_save_plan(
            student=student,
            goal=goal,
            trigger="initial",
            old_plan=None,
            next_version=1,
        )

    def create_or_update_plan(
        self,
        student_id: str,
        goal_id: Optional[str] = None,
        trigger: str = "manual_regen",
    ) -> Dict[str, Any]:
        """Explicit regeneration: builds a new version ONLY when inputs_fingerprint changed (else returns existing plan with unchanged=True)."""
        student = onboarding_service.get_student(student_id)
        if not student:
            raise StudentNotFoundError(f"student_not_found: {student_id}")
        goal = self.resolve_goal(student_id, goal_id)

        completed = onboarding_service.get_completed_courses(student_id)
        states = self.mastery_service.get_skill_states(student_id)
        fp = self.compute_inputs_fingerprint(student, completed, goal, states)

        old_rec = self.plan_repo.get_active(student_id, goal.goal_id)
        if old_rec is not None and old_rec.get("inputs_fingerprint") == fp:
            stored_plan: Plan = old_rec["plan"]
            report_dump = (
                stored_plan.validation_report.model_dump()
                if stored_plan.validation_report
                else {"passed": True, "checks": []}
            )
            created_ts = old_rec.get("created_at")
            last_updated_str = created_ts.isoformat() if hasattr(created_ts, "isoformat") else (str(created_ts) if created_ts else None)
            return {
                "plan_id": stored_plan.plan_id,
                "student_id": student_id,
                "goal_id": goal.goal_id,
                "goal_name": goal.name,
                "engine": old_rec.get("engine"),
                "plan": stored_plan.model_dump(),
                "plan_obj": stored_plan,
                "version": stored_plan.version,
                "last_updated": last_updated_str,
                "unchanged": True,
                "plan_diff": stored_plan.plan_diff.model_dump() if stored_plan.plan_diff else None,
                "what_changed_and_why": stored_plan.what_changed_and_why,
                "mismatch_warning": stored_plan.mismatch_warning,
                "gaps": [],
                "validation": report_dump,
            }

        old_plan = old_rec["plan"] if old_rec else None
        versions = self.plan_repo.list_versions(student_id, goal.goal_id)
        next_version = max((v["version"] for v in versions), default=0) + 1
        effective_trigger = "initial" if next_version == 1 else trigger

        return self._build_and_save_plan(
            student=student,
            goal=goal,
            trigger=effective_trigger,
            old_plan=old_plan,
            next_version=next_version,
        )

    def get_plan(self, student_id: str, goal_id: Optional[str] = None) -> Optional[Plan]:
        """Read-only lookup of the active plan for (student_id, goal_id) from DB. Never rebuilds."""
        goal = self.resolve_goal(student_id, goal_id)
        rec = self.plan_repo.get_active(student_id, goal.goal_id)
        return rec["plan"] if rec else None

    def get_plan_history(self, student_id: str, goal_id: Optional[str] = None) -> List[Plan]:
        """Lists all saved plan versions for (student_id, goal_id)."""
        goal = self.resolve_goal(student_id, goal_id)
        return [r["plan"] for r in self.plan_repo.list_versions(student_id, goal.goal_id) if r.get("plan")]


plan_service = PlanService()
