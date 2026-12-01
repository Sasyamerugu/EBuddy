import uuid
import json
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
import psycopg

from app.contracts.student import StudentProfile, EvidenceItem, SkillState, Constraint, Preference
from app.contracts.goal import Goal
from app.contracts.plan import Plan, PlanDiff
from app.contracts.proposal import ChangeProposal
from app.core.clock import get_current_week_number
from app.contracts.roadmap import WeeklyRoadmap, RoadmapVersionRecord
from app.contracts.kb import Exercise
from app.contracts.chat import ContextCard

from app.agents.agent_1_planner import RoadmapPlannerAgent
from app.agents.agent_2_learning import LearningResourceAgent
from app.agents.agent_3_assessment import AssessmentMasteryAgent
from app.agents.agent_4_query import QueryAdaptationAgent

from app.db.session import get_psycopg_dsn
from app.services.onboarding_service import onboarding_service
from app.services.student_repository import StudentNotFoundError, GoalNotFoundError, NoActiveGoalError
from app.services.mastery_service import mastery_service
from app.services.plan_service import plan_service

logger = logging.getLogger("ebuddy.orchestrator")


class RoadmapOrchestrator:
    """
    Central Orchestrator enforcing the Four-Agent System and Single-Writer Rule:

    Workflow:
      Agent 2 / 3 / 4 -> ChangeProposal
          ↓
      Student Reviews Proposal
          ↓
      Student Approves?
        /          \
     NO             YES
      ↓              ↓
    REJECTED    Deterministic Validation (PlanValidator)
    Roadmap          ↓
    Unchanged   Agent 1 (Sole Writer) Commits Version N+1
    """
    def __init__(self, seed_dir: str = "data/seed/kb"):
        self.seed_dir = seed_dir
        self.agent_1 = RoadmapPlannerAgent(seed_dir)
        self.agent_2 = LearningResourceAgent(seed_dir)
        self.agent_3 = AssessmentMasteryAgent()
        self.agent_4 = QueryAdaptationAgent()

        # Proposals / weekly cache (proposals DB read-back is Item 3)
        self.proposals: Dict[str, ChangeProposal] = {}
        self.student_proposals: Dict[str, List[str]] = {}
        self.weekly_roadmaps: Dict[str, WeeklyRoadmap] = {}
        self.memory_summaries: Dict[str, str] = {}

    def _load_memory_summary(self, student_id: str) -> Optional[str]:
        try:
            with psycopg.connect(get_psycopg_dsn(), connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT summary_text FROM ops.memory_summary WHERE student_id = %s ORDER BY updated_at DESC LIMIT 1;",
                        (student_id,),
                    )
                    row = cur.fetchone()
                    if row:
                        return row[0]
        except Exception as e:
            logger.error("Failed to load memory summary for %s: %s", student_id, e)
            raise
        return self.memory_summaries.get(student_id)

    def _save_memory_summary(self, student_id: str, summary_text: str) -> None:
        self.memory_summaries[student_id] = summary_text
        try:
            with psycopg.connect(get_psycopg_dsn(), connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO ops.memory_summary (student_id, summary_text) VALUES (%s, %s);",
                        (student_id, summary_text),
                    )
                conn.commit()
        except Exception as e:
            logger.error("Failed to save memory summary for %s: %s", student_id, e)
            raise

    def _persist_proposal_to_db(self, proposal: ChangeProposal) -> None:
        """Persists change proposal to PostgreSQL plan.change_proposal."""
        try:
            with psycopg.connect(get_psycopg_dsn(), connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO plan.change_proposal
                        (proposal_id, student_id, proposer_agent, proposal_type, status, reasoning, target_week, target_semester, proposed_modifications, impact_summary, student_feedback)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (proposal_id) DO UPDATE SET
                        status = EXCLUDED.status,
                        student_feedback = EXCLUDED.student_feedback,
                        resolved_at = CURRENT_TIMESTAMP
                        """,
                        (
                            proposal.proposal_id,
                            proposal.student_id,
                            proposal.proposer_agent,
                            proposal.proposal_type,
                            proposal.status,
                            proposal.reasoning,
                            proposal.target_week,
                            proposal.target_semester,
                            json.dumps(proposal.proposed_modifications),
                            proposal.impact_summary,
                            proposal.student_feedback,
                        ),
                    )
                conn.commit()
        except Exception as e:
            logger.error("Failed to persist proposal %s to DB: %s", proposal.proposal_id, e)
            raise

    def _persist_version_to_db(
        self,
        record: RoadmapVersionRecord,
        plan: Plan,
        diff_id: Optional[int] = None,
    ) -> int:
        """Persists committed roadmap version record to PostgreSQL plan.roadmap_version linked to plan.plan."""
        try:
            return plan_service.plan_repo.save_roadmap_version(record, plan, diff_id=diff_id)
        except Exception as e:
            logger.error("Failed to persist roadmap version for plan %s to DB: %s", record.plan_id, e)
            raise

    def create_initial_roadmap(
        self,
        student_id: str,
        goal_id: Optional[str] = None,
        trigger: str = "manual_regen",
    ) -> Dict[str, Any]:
        """Invokes Agent 1 via PlanService to build and persist a new plan version in DB."""
        student = onboarding_service.get_student(student_id)
        if not student:
            raise StudentNotFoundError(f"student_not_found: {student_id}")

        res = plan_service.create_or_update_plan(student_id, goal_id=goal_id, trigger=trigger)
        saved_plan: Plan = res["plan_obj"]

        weekly = self.agent_1.generate_weekly_roadmap(
            plan=saved_plan,
            semester_number=student.current_semester,
            week_number=get_current_week_number(),
            daily_hours=2.0,
        )
        self.weekly_roadmaps[student_id] = weekly

        return {
            "plan_id": res["plan_id"],
            "goal_id": res["goal_id"],
            "goal_name": res["goal_name"],
            "engine": res.get("engine"),
            "plan": res["plan"],
            "weekly_roadmap": weekly.model_dump(),
            "version": res["version"],
            "last_updated": res.get("last_updated"),
            "unchanged": bool(res.get("unchanged", False)),
            "plan_diff": res.get("plan_diff"),
            "what_changed_and_why": res.get("what_changed_and_why"),
            "mismatch_warning": res.get("mismatch_warning"),
            "validation": res["validation"],
        }

    def get_weekly_roadmap(
        self,
        student_id: str,
        week_number: Optional[int] = None,
        goal_id: Optional[str] = None,
    ) -> WeeklyRoadmap:
        """Retrieves stored active plan (building v1 once if absent) and produces weekly roadmap."""
        student = onboarding_service.get_student(student_id)
        if not student:
            raise StudentNotFoundError(f"student_not_found: {student_id}")

        active = plan_service.get_or_create_active_plan(student_id, goal_id=goal_id)
        current_plan: Plan = active["plan_obj"]

        resolved_week = week_number if week_number is not None else get_current_week_number()

        budget = None
        for c in onboarding_service.get_constraints(student_id):
            if getattr(c, "is_active", True) and getattr(c, "constraint_type", "") in ["weekly_hours", "max_weekly_hours", "study_hours"]:
                p = getattr(c, "parameters", {})
                budget = float(p.get("max_hours") or p.get("weekly_hours") or p.get("hours") or 0.0)
                break

        weekly = self.agent_1.generate_weekly_roadmap(
            current_plan,
            semester_number=student.current_semester,
            week_number=resolved_week,
            weekly_hours_budget=budget,
        )
        self.weekly_roadmaps[student_id] = weekly
        return weekly

    def get_today_learning(self, student_id: str, goal_id: Optional[str] = None, current_week: Optional[int] = None) -> Dict[str, Any]:
        """Invokes Agent 2 to recommend today's verified resources for the resolved goal's active plan."""
        active = plan_service.get_or_create_active_plan(student_id, goal_id=goal_id)
        current_plan: Plan = active["plan_obj"]

        states = {s.skill_id: s for s in mastery_service.get_skill_states(student_id)}
        prefs = onboarding_service.get_preferences(student_id)
        resolved_week = current_week if current_week is not None else get_current_week_number()
        res = self.agent_2.get_daily_recommendations(
            current_plan,
            current_week=resolved_week,
            student_skill_states=states,
            preferences=prefs,
        )
        res["goal_id"] = active["goal_id"]
        res["goal_name"] = active["goal_name"]
        res["plan_id"] = active["plan_id"]
        res["version"] = active["version"]
        return res

    def submit_assessment(self, student_id: str, exercise: Exercise, student_answer: str) -> Dict[str, Any]:
        """
        Invokes Agent 3 to evaluate the student's submission.
        Strict Single-Writer Rule: If performance is poor, Agent 3 emits an AdaptationProposal.
        The roadmap is NOT changed until the student reviews and approves it.
        """
        existing_ev = mastery_service.evidence_repo.list_evidence_items(student_id)
        eval_result = self.agent_3.evaluate_submission(student_id, exercise, student_answer, existing_ev)

        new_ev = eval_result["new_evidence_item"]
        mastery_service.evidence_repo.record_evidence(
            student_id=student_id,
            skill_id=new_ev.skill_id,
            source_type=new_ev.source_type,
            source_ref=f"submission_{uuid.uuid4().hex[:12]}",
            score=new_ev.score,
            weight=new_ev.reliability,
        )

        proposal: Optional[ChangeProposal] = None
        if eval_result["score"] < 75.0:
            proposal = self.agent_3.propose_remediation(
                student_id=student_id,
                skill_id=exercise.skill_id,
                score=eval_result["score"],
                target_week=1,
                course_id=None,
            )
            self.proposals[proposal.proposal_id] = proposal
            self.student_proposals.setdefault(student_id, []).append(proposal.proposal_id)
            self._persist_proposal_to_db(proposal)

        return {
            "exercise_id": exercise.exercise_id,
            "score": eval_result["score"],
            "is_correct": eval_result["is_correct"],
            "feedback": eval_result["feedback"],
            "demonstrated_mastery": eval_result["demonstrated_mastery"],
            "proposal": proposal.model_dump() if proposal else None,
        }

    def chat_turn(self, student_id: str, message: str, goal_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Invokes Agent 4 for conversational guidance using resolved active goal (or explicit ?goal_id=).
        """
        student = onboarding_service.get_student(student_id)
        if not student:
            raise StudentNotFoundError(f"student_not_found: {student_id}")
        goal = plan_service.resolve_goal(student_id, goal_id)
        plan = plan_service.get_plan(student_id, goal.goal_id)
        states = mastery_service.get_skill_states(student_id)

        plan_items = [it.model_dump() for it in plan.items] if plan else []
        skill_gaps = [{"skill_id": s.skill_id, "estimated_level": s.estimated_level} for s in states]

        memory = self._load_memory_summary(student_id)

        card = ContextCard(
            student_id=student_id,
            programme_id=student.programme_id,
            current_semester=student.current_semester,
            cgpa=student.cgpa if student.cgpa is not None else 8.0,
            goal_id=goal.goal_id,
            goal_name=goal.name,
            skill_gaps=skill_gaps,
            current_plan_items=plan_items,
            long_term_memory=memory,
            verified_facts=[
                {"fact": "Programme Curriculum", "value": "B.Tech Curriculum 2016-17", "verified": True},
                {"fact": "Credit Cap Rule", "value": "Regular Semester Credit Cap: 16-26 credits", "verified": True},
            ],
            unverified_advisories=[
                {"advisory": "Examination Dates", "value": "Not confirmed yet (contact Academic Section)", "verified": False}
            ],
        )

        res = self.agent_4.handle_query(student_id, message, card)
        if "turn_id" not in res:
            res["turn_id"] = f"TURN_{uuid.uuid4().hex[:8]}"

        turn_brief = f"Turn: User asked '{message[:40]}' -> Intent: {res.get('inferred_intent', 'general')}. Replied: '{res.get('response', '')[:50]}'."
        updated_memory = f"{memory} | {turn_brief}" if memory else turn_brief
        if len(updated_memory) > 400:
            updated_memory = updated_memory[-400:]
        self._save_memory_summary(student_id, updated_memory)

        raw_prop = res.get("proposal")
        if raw_prop:
            proposal = ChangeProposal.model_validate(raw_prop)
            self.proposals[proposal.proposal_id] = proposal
            self.student_proposals.setdefault(student_id, []).append(proposal.proposal_id)
            self._persist_proposal_to_db(proposal)

        return res

    def list_pending_proposals(self, student_id: str) -> List[ChangeProposal]:
        """Returns all unapproved change proposals for the student."""
        pids = self.student_proposals.get(student_id, [])
        return [self.proposals[p] for p in pids if p in self.proposals and self.proposals[p].status == "pending_student_approval"]

    def decide_proposal(self, student_id: str, proposal_id: str, approve: bool, feedback: Optional[str] = None) -> Dict[str, Any]:
        """
        Processes student decision on a ChangeProposal:
        - If REJECTED: Mark rejected, roadmap is NOT modified.
        - If APPROVED: Invokes Agent 1 to commit the change into Roadmap Version N+1 in DB.
        """
        proposal = self.proposals.get(proposal_id)
        if not proposal or proposal.student_id != student_id:
            raise ValueError(f"Proposal {proposal_id} not found for student {student_id}")

        if proposal.status != "pending_student_approval":
            raise ValueError(f"Proposal {proposal_id} is already in state '{proposal.status}'")

        if not approve:
            proposal = proposal.model_copy(update={
                "status": "rejected",
                "student_feedback": feedback,
                "resolved_at": datetime.now(timezone.utc),
            })
            self.proposals[proposal_id] = proposal
            self._persist_proposal_to_db(proposal)
            return {
                "proposal_id": proposal_id,
                "status": "rejected",
                "message": "Proposal rejected. The current roadmap remains unchanged.",
                "roadmap_modified": False,
            }

        approved_prop = proposal.model_copy(update={
            "status": "approved",
            "student_feedback": feedback,
            "resolved_at": datetime.now(timezone.utc),
        })
        self.proposals[proposal_id] = approved_prop

        student = onboarding_service.get_student(student_id)
        if not student:
            raise StudentNotFoundError(f"student_not_found: {student_id}")
        goal = plan_service.resolve_goal(student_id)
        active = plan_service.get_or_create_active_plan(student_id, goal.goal_id)
        current_plan: Plan = active["plan_obj"]
        completed = onboarding_service.get_completed_courses(student_id)

        new_plan, committed_prop = self.agent_1.commit_approved_proposal(
            current_plan=current_plan,
            student=student,
            proposal=approved_prop,
            completed_course_ids=completed,
        )
        self.proposals[proposal_id] = committed_prop

        states = mastery_service.get_skill_states(student_id)
        fp = plan_service.compute_inputs_fingerprint(student, completed, goal, states)
        saved = plan_service.plan_repo.save_new_version(
            new_plan,
            trigger="proposal_commit",
            engine="agent_1",
            inputs_fingerprint=fp,
        )
        persisted_plan: Plan = saved["plan"]

        updated_weekly = self.agent_1.generate_weekly_roadmap(
            plan=persisted_plan,
            semester_number=student.current_semester,
            week_number=committed_prop.target_week or 1,
        )
        self.weekly_roadmaps[student_id] = updated_weekly

        diff_summary = f"Roadmap adapted via {committed_prop.proposer_agent} ({committed_prop.proposal_type}): {committed_prop.impact_summary}"
        ver_record = RoadmapVersionRecord(
            version_id=f"VER_{student_id}_{persisted_plan.version}_{uuid.uuid4().hex[:6]}",
            plan_id=persisted_plan.plan_id,
            student_id=student_id,
            version_number=persisted_plan.version,
            commit_reason=committed_prop.reasoning,
            approved_proposal_id=proposal_id,
            total_items=len(persisted_plan.items),
            total_credits=sum(
                self.agent_1.course_repo.get_by_id(it.course_id).credits
                for it in persisted_plan.items
                if it.course_id and self.agent_1.course_repo.get_by_id(it.course_id)
            ),
            diff_summary=diff_summary,
            committed_at=datetime.now(timezone.utc),
        )
        self._persist_proposal_to_db(committed_prop)
        self._persist_version_to_db(ver_record, persisted_plan, diff_id=saved.get("diff_id"))

        return {
            "proposal_id": proposal_id,
            "status": "committed",
            "message": f"Proposal approved! Agent 1 committed Roadmap Version {persisted_plan.version}.",
            "roadmap_modified": True,
            "plan_id": persisted_plan.plan_id,
            "goal_id": goal.goal_id,
            "goal_name": goal.name,
            "new_version": persisted_plan.version,
            "diff_summary": diff_summary,
            "new_plan": persisted_plan.model_dump(),
            "updated_weekly_roadmap": updated_weekly.model_dump(),
        }

    def get_version_history(self, student_id: str, goal_id: Optional[str] = None) -> List[RoadmapVersionRecord]:
        """Returns persisted roadmap version audit history from plan.roadmap_version."""
        records = plan_service.plan_repo.list_roadmap_versions(student_id)
        if goal_id is not None:
            goal_plan_ids = {v["plan_id"] for v in plan_service.plan_repo.list_versions(student_id, goal_id)}
            records = [r for r in records if r.plan_id in goal_plan_ids]
        return records


roadmap_orchestrator = RoadmapOrchestrator()
