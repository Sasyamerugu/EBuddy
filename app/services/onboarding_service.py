from typing import List, Optional, Dict, Any

from app.contracts.student import StudentProfile, Constraint, Preference
from app.contracts.goal import Goal
from app.kb.repositories import GoalRepo
from app.services.student_repository import (
    StudentRepository,
    PostgresStudentRepository,
    StudentNotFoundError,
    GoalNotFoundError,
    NoActiveGoalError,
    InvalidProgrammeError,
)


def _row_to_profile(row: Dict[str, Any]) -> StudentProfile:
    return StudentProfile(
        student_id=row["student_id"],
        name=row.get("display_name") or row.get("name") or row["student_id"],
        programme_id=row["programme_id"],
        current_semester=int(row["current_semester"]),
        cgpa=float(row["cgpa"]) if row.get("cgpa") is not None else None,
        backlogs=int(row.get("backlogs") or 0),
        is_synthetic=bool(row.get("is_synthetic", False)),
        created_at=row.get("created_at"),
    )


class OnboardingService:
    def __init__(self, repository: Optional[StudentRepository] = None):
        self.repository: StudentRepository = repository or PostgresStudentRepository()
        self.goal_repo = GoalRepo()

    def list_students(self) -> List[Dict[str, Any]]:
        """Lists all persisted student records from PostgreSQL."""
        return self.repository.list_students()

    def get_all_synthetic_students(self) -> List[Dict[str, Any]]:
        """Alias listing persisted students (no CSV globbing)."""
        return self.list_students()

    def get_student(self, student_id: str) -> Optional[StudentProfile]:
        """Fetches a student profile from PostgreSQL, or None if not found."""
        row = self.repository.get_student(student_id)
        return _row_to_profile(row) if row else None

    def get_student_raw(self, student_id: str) -> Optional[Dict[str, Any]]:
        """Fetches raw student dict including display_name, persona_tag, active_goal_id."""
        return self.repository.get_student(student_id)

    def get_student_details(self, student_id: str) -> Dict[str, Any]:
        """Returns persisted student profile (display_name + active_goal object), goals, and completed_courses."""
        row = self.repository.get_student(student_id)
        if not row:
            raise StudentNotFoundError(f"student_not_found: {student_id}")
        completed = self.repository.get_completed_courses(student_id)
        goals = self.repository.list_goals(student_id)
        active_goal = self.repository.get_active_goal(student_id)
        active_goal_obj = (
            {
                "goal_id": active_goal["goal_id"],
                "name": active_goal["name"],
                "status": active_goal.get("status") or "draft_for_review",
            }
            if active_goal
            else None
        )
        return {
            **row,
            "completed_courses": completed,
            "goals": goals,
            "active_goal": active_goal_obj,
        }

    def get_active_goal(self, student_id: str) -> Optional[Goal]:
        """Returns the student's active Goal from DB, or None if no active goal is set."""
        if not self.repository.get_student(student_id):
            raise StudentNotFoundError(f"student_not_found: {student_id}")
        g = self.repository.get_active_goal(student_id)
        if not g:
            return None
        return Goal(
            goal_id=g["goal_id"],
            name=g["name"],
            category=g.get("category") or "career",
            track=g.get("track") or "core_course",
            description=g.get("description") or "",
            status=g.get("status") or "draft_for_review",
            source_id=g.get("source_id") or "KB",
        )

    def set_active_goal(self, student_id: str, goal_id: str) -> Dict[str, Any]:
        """Sets the single active goal for an existing student."""
        return self.repository.set_active_goal(student_id, goal_id)

    def get_completed_courses(self, student_id: str) -> List[str]:
        return self.repository.get_completed_courses(student_id)

    def get_constraints(self, student_id: str) -> List[Constraint]:
        rows = self.repository.get_constraints(student_id)
        return [
            Constraint(
                constraint_id=str(r["constraint_id"]),
                student_id=r["student_id"],
                constraint_type=r["constraint_type"],
                parameters=r.get("parameters") or {},
            )
            for r in rows
        ]

    def get_preferences(self, student_id: str) -> List[Preference]:
        rows = self.repository.get_preferences(student_id)
        return [
            Preference(
                preference_id=str(r["preference_id"]),
                student_id=r["student_id"],
                preference_type=r["preference_type"],
                value=r["value"],
                weight=float(r.get("weight", 1.0)),
            )
            for r in rows
        ]

    def update_student(
        self,
        student_id: str,
        name: Optional[str] = None,
        programme_id: Optional[str] = None,
        current_semester: Optional[int] = None,
        cgpa: Optional[float] = None,
        backlogs: Optional[int] = None,
        completed_course_ids: Optional[List[str]] = None,
        constraints: Optional[List[Dict[str, Any]]] = None,
        preferences: Optional[List[Dict[str, Any]]] = None,
        active_goal_id: Optional[str] = None,
    ) -> StudentProfile:
        row = self.repository.update_student(
            student_id=student_id,
            display_name=name,
            programme_id=programme_id,
            current_semester=current_semester,
            cgpa=cgpa,
            backlogs=backlogs,
            completed_courses=completed_course_ids,
            constraints=constraints,
            preferences=preferences,
            active_goal_id=active_goal_id,
        )
        return _row_to_profile(row)

    def onboard_student(
        self,
        student_id: str,
        name: str,
        programme_id: str,
        current_semester: int,
        cgpa: Optional[float] = None,
        backlogs: int = 0,
        goal_id: Optional[str] = None,
        aims_and_aspirations: Optional[str] = None,
        target_timeline: Optional[str] = None,
        completed_course_ids: Optional[List[str]] = None,
        constraints: Optional[List[Dict[str, Any]]] = None,
        preferences: Optional[List[Dict[str, Any]]] = None,
        is_synthetic: bool = True,
        persona_tag: Optional[str] = None,
    ) -> StudentProfile:
        existing = self.repository.get_student(student_id)
        if existing:
            row = self.repository.update_student(
                student_id=student_id,
                display_name=name,
                programme_id=programme_id,
                current_semester=current_semester,
                cgpa=cgpa,
                backlogs=backlogs,
                completed_courses=completed_course_ids,
                constraints=constraints,
                preferences=preferences,
                active_goal_id=goal_id,
            )
        else:
            row = self.repository.create_student(
                student_id=student_id,
                display_name=name,
                programme_id=programme_id,
                current_semester=current_semester,
                cgpa=cgpa,
                backlogs=backlogs,
                is_synthetic=is_synthetic,
                persona_tag=persona_tag,
                completed_courses=completed_course_ids,
                constraints=constraints,
                preferences=preferences,
                active_goal_id=goal_id,
            )
        return _row_to_profile(row)


onboarding_service = OnboardingService()
