"""
In-Memory Fake Student Repository for Fast Unit Testing (Item 2b).
Provides identical contract, FK checks, and single-active-goal enforcement to PostgresStudentRepository.
"""
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
import csv
import os

from app.services.student_repository import (
    StudentRepository,
    StudentNotFoundError,
    GoalNotFoundError,
    InvalidProgrammeError,
)


def _load_default_kb_goals() -> Dict[str, Dict[str, Any]]:
    path = os.path.join("data", "seed", "kb", "goal.csv")
    goals: Dict[str, Dict[str, Any]] = {}
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                gid = r["goal_id"].strip()
                goals[gid] = {
                    "goal_id": gid,
                    "name": r["name"].strip(),
                    "category": r["category"].strip(),
                    "description": r["description"].strip(),
                    "status": r.get("status", "draft_for_review").strip(),
                    "source_id": r.get("source_id", "DESIGN_TEAM").strip(),
                }
    return goals


def _load_default_kb_programmes() -> set:
    path = os.path.join("data", "seed", "kb", "programme.csv")
    progs = set()
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                progs.add(r["programme_id"].strip())
    return progs or {"BTECH_EE", "BTECH_MM"}


class InMemoryStudentRepository(StudentRepository):
    """In-memory dictionary-backed implementation of StudentRepository."""

    def __init__(
        self,
        kb_goals: Optional[Dict[str, Dict[str, Any]]] = None,
        kb_programmes: Optional[set] = None,
    ):
        self.kb_goals: Dict[str, Dict[str, Any]] = kb_goals if kb_goals is not None else _load_default_kb_goals()
        self.kb_programmes: set = kb_programmes if kb_programmes is not None else _load_default_kb_programmes()
        self.students: Dict[str, Dict[str, Any]] = {}
        self.goals: Dict[str, List[Dict[str, Any]]] = {}  # student_id -> list of student.goal dicts
        self.completed_courses: Dict[str, List[str]] = {}
        self.constraints: Dict[str, List[Dict[str, Any]]] = {}
        self.preferences: Dict[str, List[Dict[str, Any]]] = {}

    def _enrich_student(self, s: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(s)
        active = self.get_active_goal(s["student_id"])
        out["active_goal"] = (
            {
                "goal_id": active["goal_id"],
                "name": active["name"],
                "status": active.get("status") or "draft_for_review",
            }
            if active
            else None
        )
        return out

    def list_students(self) -> List[Dict[str, Any]]:
        return [self._enrich_student(self.students[sid]) for sid in sorted(self.students.keys())]

    def get_student(self, student_id: str) -> Optional[Dict[str, Any]]:
        s = self.students.get(student_id)
        return self._enrich_student(s) if s else None

    def create_student(
        self,
        student_id: str,
        display_name: str,
        programme_id: str,
        current_semester: int,
        cgpa: Optional[float] = 8.0,
        backlogs: int = 0,
        is_synthetic: bool = True,
        persona_tag: Optional[str] = None,
        year: Optional[int] = None,
        completed_courses: Optional[List[str]] = None,
        constraints: Optional[List[Dict[str, Any]]] = None,
        preferences: Optional[List[Dict[str, Any]]] = None,
        active_goal_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if programme_id not in self.kb_programmes:
            raise InvalidProgrammeError(f"programme_not_found: Unknown programme {programme_id}")
        if student_id in self.students:
            raise ValueError(f"Student {student_id} already exists")
        if active_goal_id and active_goal_id not in self.kb_goals:
            raise GoalNotFoundError(f"goal_not_found: Goal {active_goal_id} does not exist in kb.goal")

        yr = year if year is not None else max(1, (int(current_semester) + 1) // 2)
        self.students[student_id] = {
            "student_id": student_id,
            "display_name": display_name,
            "programme_id": programme_id,
            "year": yr,
            "current_semester": int(current_semester),
            "cgpa": float(cgpa) if cgpa is not None else 8.0,
            "backlogs": int(backlogs),
            "is_synthetic": bool(is_synthetic),
            "persona_tag": persona_tag,
            "created_at": datetime.now(timezone.utc),
        }
        self.goals[student_id] = []
        self.completed_courses[student_id] = []
        self.constraints[student_id] = []
        self.preferences[student_id] = []

        if completed_courses:
            self.set_completed_courses(student_id, completed_courses)
        if constraints:
            self.set_constraints(student_id, constraints)
        if preferences:
            self.set_preferences(student_id, preferences)
        if active_goal_id:
            self.set_active_goal(student_id, active_goal_id)

        return self.get_student(student_id)

    def update_student(
        self,
        student_id: str,
        display_name: Optional[str] = None,
        programme_id: Optional[str] = None,
        current_semester: Optional[int] = None,
        cgpa: Optional[float] = None,
        backlogs: Optional[int] = None,
        completed_courses: Optional[List[str]] = None,
        constraints: Optional[List[Dict[str, Any]]] = None,
        preferences: Optional[List[Dict[str, Any]]] = None,
        active_goal_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if student_id not in self.students:
            raise StudentNotFoundError(f"student_not_found: {student_id}")
        if programme_id is not None and programme_id not in self.kb_programmes:
            raise InvalidProgrammeError(f"programme_not_found: Unknown programme {programme_id}")
        if active_goal_id is not None and active_goal_id not in self.kb_goals:
            raise GoalNotFoundError(f"goal_not_found: Goal {active_goal_id} does not exist in kb.goal")

        s = self.students[student_id]
        if display_name is not None:
            s["display_name"] = display_name
        if programme_id is not None:
            s["programme_id"] = programme_id
        if current_semester is not None:
            s["current_semester"] = int(current_semester)
            s["year"] = max(1, (int(current_semester) + 1) // 2)
        if cgpa is not None:
            s["cgpa"] = float(cgpa)
        if backlogs is not None:
            s["backlogs"] = int(backlogs)

        if completed_courses is not None:
            self.set_completed_courses(student_id, completed_courses)
        if constraints is not None:
            self.set_constraints(student_id, constraints)
        if preferences is not None:
            self.set_preferences(student_id, preferences)
        if active_goal_id is not None:
            self.set_active_goal(student_id, active_goal_id)

        return self.get_student(student_id)

    def delete_student(self, student_id: str) -> None:
        self.students.pop(student_id, None)
        self.goals.pop(student_id, None)
        self.completed_courses.pop(student_id, None)
        self.constraints.pop(student_id, None)
        self.preferences.pop(student_id, None)

    def list_goals(self, student_id: str) -> List[Dict[str, Any]]:
        rows = self.goals.get(student_id, [])
        ordered = sorted(rows, key=lambda r: (not r["is_active"], r["priority"], r["goal_id"]))
        return [dict(r) for r in ordered]

    def list_kb_goals(self) -> List[Dict[str, Any]]:
        return [dict(self.kb_goals[gid]) for gid in sorted(self.kb_goals.keys())]

    def get_kb_goal(self, goal_id: str) -> Optional[Dict[str, Any]]:
        g = self.kb_goals.get(goal_id)
        return dict(g) if g else None

    def get_active_goal(self, student_id: str) -> Optional[Dict[str, Any]]:
        for r in self.goals.get(student_id, []):
            if r["is_active"]:
                return dict(r)
        return None

    def set_active_goal(self, student_id: str, goal_id: str) -> Dict[str, Any]:
        if student_id not in self.students:
            raise StudentNotFoundError(f"student_not_found: Student {student_id} not found")
        kb_g = self.kb_goals.get(goal_id)
        if not kb_g:
            raise GoalNotFoundError(f"goal_not_found: Goal {goal_id} does not exist in kb.goal")

        s_goals = self.goals.setdefault(student_id, [])
        for r in s_goals:
            r["is_active"] = False

        existing = next((r for r in s_goals if r["goal_id"] == goal_id), None)
        if existing:
            existing["is_active"] = True
            return dict(existing)

        new_row = dict(kb_g)
        new_row["priority"] = 1
        new_row["is_active"] = True
        new_row["target_date"] = None
        s_goals.append(new_row)
        return dict(new_row)

    def get_completed_courses(self, student_id: str) -> List[str]:
        return list(self.completed_courses.get(student_id, []))

    def set_completed_courses(self, student_id: str, course_ids: List[str]) -> List[str]:
        if student_id not in self.students:
            raise StudentNotFoundError(f"student_not_found: {student_id}")
        deduped = []
        seen = set()
        for c in course_ids:
            cs = c.strip()
            if cs and cs not in seen:
                seen.add(cs)
                deduped.append(cs)
        self.completed_courses[student_id] = deduped
        return list(deduped)

    def get_constraints(self, student_id: str) -> List[Dict[str, Any]]:
        return [dict(c) for c in self.constraints.get(student_id, [])]

    def set_constraints(self, student_id: str, constraints: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if student_id not in self.students:
            raise StudentNotFoundError(f"student_not_found: {student_id}")
        out = []
        for idx, c in enumerate(constraints, start=1):
            ctype = str(c.get("constraint_type") or c.get("type") or "study_hours")
            params = c.get("parameters") if isinstance(c.get("parameters"), dict) else dict(c)
            out.append({
                "constraint_id": f"C_{student_id}_{idx}",
                "student_id": student_id,
                "constraint_type": ctype,
                "parameters": params,
            })
        self.constraints[student_id] = out
        return self.get_constraints(student_id)

    def get_preferences(self, student_id: str) -> List[Dict[str, Any]]:
        return [dict(p) for p in self.preferences.get(student_id, [])]

    def set_preferences(self, student_id: str, preferences: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if student_id not in self.students:
            raise StudentNotFoundError(f"student_not_found: {student_id}")
        mode = "balanced"
        pace = "standard"
        for p in preferences:
            ptype = str(p.get("preference_type") or p.get("type") or "").lower()
            val = str(p.get("value") or "")
            if ptype in ("learning_style", "mode", "preferred_learning_mode") and val:
                mode = val
            elif ptype == "pace" and val:
                pace = val
        out = [
            {
                "preference_id": f"P_{student_id}_mode",
                "student_id": student_id,
                "preference_type": "learning_style",
                "value": mode,
                "weight": 1.0,
            },
            {
                "preference_id": f"P_{student_id}_pace",
                "student_id": student_id,
                "preference_type": "pace",
                "value": pace,
                "weight": 1.0,
            },
        ]
        self.preferences[student_id] = out
        return self.get_preferences(student_id)
