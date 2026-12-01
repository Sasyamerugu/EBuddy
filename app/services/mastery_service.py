from typing import Dict, Any, Optional, List
import psycopg
from psycopg.rows import dict_row

from app.contracts.goal import MasteryCriteria, Goal
from app.contracts.student import SkillState
from app.engine.mastery import MasteryEvaluator
from app.engine.skill_state import SkillStateUpdater
from app.services.onboarding_service import onboarding_service
from app.services.evidence_repository import EvidenceRepository, PostgresEvidenceRepository


class MasteryService:
    def __init__(self, evidence_repo: Optional[EvidenceRepository] = None):
        self.evaluator = MasteryEvaluator()
        self.state_updater = SkillStateUpdater()
        self.evidence_repo = evidence_repo or PostgresEvidenceRepository()

    def get_skill_states(
        self,
        student_id: str,
        evidence_repo: Optional[EvidenceRepository] = None
    ) -> List[SkillState]:
        """Single source of truth for deriving skill states on read from EvidenceRepository."""
        repo = evidence_repo or self.evidence_repo
        evidence = repo.list_evidence_items(student_id)
        return self.state_updater.update_states(student_id, evidence)

    def _resolve_skill_names(self, skill_ids: List[str]) -> Dict[str, str]:
        if not skill_ids:
            return {}
        if isinstance(self.evidence_repo, PostgresEvidenceRepository):
            with psycopg.connect(self.evidence_repo.db_url, row_factory=dict_row) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT skill_id, name FROM kb.skill WHERE skill_id = ANY(%s);",
                        (skill_ids,)
                    )
                    return {str(r["skill_id"]): str(r["name"]) for r in cur.fetchall() if r.get("name")}
        return {sid: sid for sid in skill_ids}

    def check_mastery(self, student_id: str) -> Dict[str, Any]:
        goal = None
        if onboarding_service.get_student(student_id):
            goal = onboarding_service.get_active_goal(student_id)
        if not goal:
            goal = Goal(
                goal_id="GOAL_EE_CORE_POWER",
                name="Core Electrical Engineering",
                category="career",
                description="Core EE",
                source_id="KB"
            )

        evidence = self.evidence_repo.list_evidence_items(student_id)

        criteria = MasteryCriteria(
            criteria_id=f"MASTERY_{goal.goal_id}",
            goal_id=goal.goal_id,
            criteria={
                "min_skill_level": 75.0,
                "required_project_milestones": 1,
                "required_timed_assessments": 2
            },
            source_id="DESIGN_TEAM"
        )

        res = self.evaluator.evaluate_mastery(student_id, goal, criteria, evidence)

        # Derived dynamically on read: per-skill state breakdown
        derived_states = self.state_updater.update_states(student_id, evidence)
        skill_counts: Dict[str, int] = {}
        for ev in evidence:
            skill_counts[ev.skill_id] = skill_counts.get(ev.skill_id, 0) + 1

        name_map = self._resolve_skill_names([s.skill_id for s in derived_states])

        skills_list = []
        for s in derived_states:
            skills_list.append({
                "skill_id": s.skill_id,
                "skill_name": name_map.get(s.skill_id, s.skill_id),
                "estimated_level": float(s.estimated_level),
                "confidence": float(s.confidence),
                "evidence_count": skill_counts.get(s.skill_id, 0),
                "last_updated": s.last_updated.isoformat()
            })

        res["skills"] = skills_list
        return res


mastery_service = MasteryService()
