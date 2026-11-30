from typing import Dict, Any, Optional
import psycopg
from psycopg.rows import dict_row

from app.contracts.goal import MasteryCriteria, Goal
from app.engine.mastery import MasteryEvaluator
from app.engine.skill_state import SkillStateUpdater
from app.services.onboarding_service import onboarding_service
from app.services.evidence_repository import EvidenceRepository, PostgresEvidenceRepository
from app.kb.repositories import SkillRepo


class MasteryService:
    def __init__(self, evidence_repo: Optional[EvidenceRepository] = None):
        self.evaluator = MasteryEvaluator()
        self.state_updater = SkillStateUpdater()
        self.evidence_repo = evidence_repo or PostgresEvidenceRepository()
        self._skill_repo = SkillRepo()

    def _resolve_skill_name(self, skill_id: str) -> str:
        # Try database first if Postgres repo is used
        if isinstance(self.evidence_repo, PostgresEvidenceRepository):
            try:
                with psycopg.connect(self.evidence_repo.db_url, row_factory=dict_row) as conn:
                    with conn.cursor() as cur:
                        cur.execute("SELECT name FROM kb.skill WHERE skill_id = %s;", (skill_id,))
                        row = cur.fetchone()
                        if row and row.get("name"):
                            return str(row["name"])
            except Exception:
                pass

        # Fallback to file-based SkillRepo
        sk = self._skill_repo.get_by_id(skill_id)
        if sk and getattr(sk, "name", None):
            return str(sk.name)
        return skill_id

    def check_mastery(self, student_id: str) -> Dict[str, Any]:
        student = onboarding_service.students.get(student_id)
        if not student:
            from app.contracts.student import StudentProfile
            student = StudentProfile(
                student_id=student_id,
                name=student_id,
                programme_id="BTECH_EE",
                current_semester=5,
                cgpa=8.5,
                is_synthetic=True
            )

        goal = onboarding_service.goals.get(student_id)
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

        skills_list = []
        for s in derived_states:
            skill_name = self._resolve_skill_name(s.skill_id)
            skills_list.append({
                "skill_id": s.skill_id,
                "skill_name": skill_name,
                "estimated_level": float(s.estimated_level),
                "confidence": float(s.confidence),
                "evidence_count": skill_counts.get(s.skill_id, 0),
                "last_updated": s.last_updated.isoformat()
            })

        res["skills"] = skills_list
        return res


mastery_service = MasteryService()
