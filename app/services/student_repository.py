"""
Student Repository Interface and PostgreSQL Implementation.
Manages student profiles, completed courses, constraints, preferences, and active goals in PostgreSQL.
"""
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
import json
import psycopg
from psycopg.rows import dict_row

from app.config import settings


class StudentNotFoundError(Exception):
    """Raised when a student_id does not exist."""
    pass


class GoalNotFoundError(ValueError):
    """Raised when a goal_id does not exist in kb.goal."""
    pass


class NoActiveGoalError(Exception):
    """Raised when an operation requires an active goal and the student has none."""
    pass


class InvalidProgrammeError(ValueError):
    """Raised when a programme_id does not exist in kb.programme."""
    pass


class StudentRepository(ABC):
    """Abstract base repository for student records, goals, completed courses, constraints, and preferences."""

    @abstractmethod
    def list_students(self) -> List[Dict[str, Any]]:
        """Lists all students with their active goal id and name."""
        pass

    @abstractmethod
    def get_student(self, student_id: str) -> Optional[Dict[str, Any]]:
        """Returns student record dict or None if not found."""
        pass

    @abstractmethod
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
        """Creates a new student record with optional courses, constraints, preferences, and active goal."""
        pass

    @abstractmethod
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
        """Updates an existing student record and optionally its related collections."""
        pass

    @abstractmethod
    def delete_student(self, student_id: str) -> None:
        """Removes a student record (cascades to completed courses, goals, constraints, preferences)."""
        pass

    @abstractmethod
    def list_goals(self, student_id: str) -> List[Dict[str, Any]]:
        """Lists all student.goal rows joined with kb.goal for the student."""
        pass

    @abstractmethod
    def list_kb_goals(self) -> List[Dict[str, Any]]:
        """Lists all goals in kb.goal."""
        pass

    @abstractmethod
    def get_kb_goal(self, goal_id: str) -> Optional[Dict[str, Any]]:
        """Returns kb.goal row by goal_id, or None."""
        pass

    @abstractmethod
    def get_active_goal(self, student_id: str) -> Optional[Dict[str, Any]]:
        """Returns active goal dict for student (is_active=TRUE) or None."""
        pass

    @abstractmethod
    def set_active_goal(self, student_id: str, goal_id: str) -> Dict[str, Any]:
        """Atomically deactivates prior active goals and upserts/activates goal_id for student."""
        pass

    @abstractmethod
    def get_completed_courses(self, student_id: str) -> List[str]:
        """Returns completed course_ids for the student."""
        pass

    @abstractmethod
    def set_completed_courses(self, student_id: str, course_ids: List[str]) -> List[str]:
        """Replaces completed courses for the student."""
        pass

    @abstractmethod
    def get_constraints(self, student_id: str) -> List[Dict[str, Any]]:
        """Returns constraints list for the student."""
        pass

    @abstractmethod
    def set_constraints(self, student_id: str, constraints: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Replaces constraints list for the student."""
        pass

    @abstractmethod
    def get_preferences(self, student_id: str) -> List[Dict[str, Any]]:
        """Returns preferences list for the student."""
        pass

    @abstractmethod
    def set_preferences(self, student_id: str, preferences: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Sets preference row for the student."""
        pass


class PostgresStudentRepository(StudentRepository):
    """PostgreSQL implementation of StudentRepository backed by student.* tables."""

    def __init__(self, db_url: Optional[str] = None):
        url = db_url or settings.effective_db_url
        if "+psycopg" in url:
            url = url.replace("+psycopg", "")
        self.db_url = url

    def _get_connection(self):
        return psycopg.connect(self.db_url, row_factory=dict_row)

    @staticmethod
    def _row_to_student_dict(r: Dict[str, Any]) -> Dict[str, Any]:
        dname = r.get("display_name") or r["student_id"]
        ag_id = r.get("active_goal_id")
        active_goal = (
            {
                "goal_id": ag_id,
                "name": r.get("active_goal_name"),
                "status": r.get("active_goal_status") or "draft_for_review",
            }
            if ag_id
            else None
        )
        return {
            "student_id": r["student_id"],
            "display_name": dname,
            "programme_id": r["programme_id"],
            "year": int(r["year"]),
            "current_semester": int(r["current_semester"]),
            "cgpa": float(r["cgpa"]) if r.get("cgpa") is not None else 8.0,
            "backlogs": int(r.get("backlogs") or 0),
            "is_synthetic": bool(r.get("is_synthetic", True)),
            "persona_tag": r.get("persona_tag"),
            "active_goal": active_goal,
            "created_at": r.get("created_at"),
        }

    def list_students(self) -> List[Dict[str, Any]]:
        query = """
            SELECT
                s.student_id, s.display_name, s.programme_id, s.year,
                s.current_semester, s.cgpa, s.backlogs, s.is_synthetic,
                s.persona_tag, s.created_at,
                g.goal_id AS active_goal_id,
                kg.name AS active_goal_name,
                kg.status AS active_goal_status
            FROM student.student s
            LEFT JOIN student.goal g
                ON g.student_id = s.student_id AND g.is_active = TRUE
            LEFT JOIN kb.goal kg
                ON kg.goal_id = g.goal_id
            ORDER BY s.student_id ASC;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query)
                return [self._row_to_student_dict(dict(r)) for r in cur.fetchall()]

    def get_student(self, student_id: str) -> Optional[Dict[str, Any]]:
        query = """
            SELECT
                s.student_id, s.display_name, s.programme_id, s.year,
                s.current_semester, s.cgpa, s.backlogs, s.is_synthetic,
                s.persona_tag, s.created_at,
                g.goal_id AS active_goal_id,
                kg.name AS active_goal_name,
                kg.status AS active_goal_status
            FROM student.student s
            LEFT JOIN student.goal g
                ON g.student_id = s.student_id AND g.is_active = TRUE
            LEFT JOIN kb.goal kg
                ON kg.goal_id = g.goal_id
            WHERE s.student_id = %s;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (student_id,))
                row = cur.fetchone()
                return self._row_to_student_dict(dict(row)) if row else None

    def _insert_completed_courses_cur(self, cur, student_id: str, course_ids: List[str]) -> None:
        cur.execute("DELETE FROM student.completed_course WHERE student_id = %s;", (student_id,))
        seen = set()
        rows = []
        for cid in course_ids:
            c = cid.strip()
            if c and c not in seen:
                seen.add(c)
                rows.append((student_id, c, "PASS", 1, False, True))
        if rows:
            cur.executemany(
                """
                INSERT INTO student.completed_course
                (student_id, course_id, grade, semester, is_backlog, is_placeholder_grade)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (student_id, course_id) DO NOTHING;
                """,
                rows,
            )

    def _insert_constraints_cur(self, cur, student_id: str, constraints: List[Dict[str, Any]]) -> None:
        cur.execute("DELETE FROM student.constraint WHERE student_id = %s;", (student_id,))
        for c in constraints:
            ctype = str(c.get("constraint_type") or c.get("type") or "study_hours")
            params = c.get("parameters") if isinstance(c.get("parameters"), dict) else dict(c)
            cur.execute(
                "INSERT INTO student.constraint (student_id, constraint_type, parameters) VALUES (%s, %s, %s);",
                (student_id, ctype, json.dumps(params)),
            )

    def _upsert_preferences_cur(self, cur, student_id: str, preferences: List[Dict[str, Any]]) -> None:
        mode = "balanced"
        pace = "standard"
        for p in preferences:
            ptype = str(p.get("preference_type") or p.get("type") or "").lower()
            val = str(p.get("value") or "")
            if ptype in ("learning_style", "mode", "preferred_learning_mode") and val:
                mode = val
            elif ptype == "pace" and val:
                pace = val
        cur.execute(
            """
            INSERT INTO student.preference (student_id, preferred_learning_mode, pace)
            VALUES (%s, %s, %s)
            ON CONFLICT (student_id) DO UPDATE SET
                preferred_learning_mode = EXCLUDED.preferred_learning_mode,
                pace = EXCLUDED.pace;
            """,
            (student_id, mode, pace),
        )

    def _set_active_goal_cur(self, cur, student_id: str, goal_id: str) -> Dict[str, Any]:
        cur.execute(
            "SELECT goal_id, name, category, track, description, status, source_id FROM kb.goal WHERE goal_id = %s;",
            (goal_id,),
        )
        kb_goal = cur.fetchone()
        if not kb_goal:
            raise GoalNotFoundError(f"goal_not_found: Goal {goal_id} does not exist in kb.goal")

        cur.execute(
            "UPDATE student.goal SET is_active = FALSE WHERE student_id = %s AND is_active = TRUE;",
            (student_id,),
        )
        cur.execute(
            """
            INSERT INTO student.goal (student_id, goal_id, priority, is_active)
            VALUES (%s, %s, 1, TRUE)
            ON CONFLICT (student_id, goal_id) DO UPDATE SET is_active = TRUE;
            """,
            (student_id, goal_id),
        )
        res = dict(kb_goal)
        res["is_active"] = True
        res["priority"] = 1
        return res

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
        yr = year if year is not None else max(1, (int(current_semester) + 1) // 2)
        cgpa_val = float(cgpa) if cgpa is not None else 8.0
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM kb.programme WHERE programme_id = %s;", (programme_id,))
                if not cur.fetchone():
                    raise InvalidProgrammeError(f"programme_not_found: Unknown programme {programme_id}")

                cur.execute("SELECT 1 FROM student.student WHERE student_id = %s;", (student_id,))
                if cur.fetchone():
                    raise ValueError(f"Student {student_id} already exists")

                cur.execute(
                    """
                    INSERT INTO student.student
                    (student_id, display_name, programme_id, year, current_semester, cgpa, backlogs, is_synthetic, persona_tag)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s);
                    """,
                    (student_id, display_name, programme_id, yr, int(current_semester), cgpa_val, int(backlogs), bool(is_synthetic), persona_tag),
                )

                if completed_courses:
                    self._insert_completed_courses_cur(cur, student_id, completed_courses)
                if constraints:
                    self._insert_constraints_cur(cur, student_id, constraints)
                if preferences:
                    self._upsert_preferences_cur(cur, student_id, preferences)
                if active_goal_id:
                    self._set_active_goal_cur(cur, student_id, active_goal_id)

                conn.commit()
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
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM student.student WHERE student_id = %s;", (student_id,))
                existing = cur.fetchone()
                if not existing:
                    raise StudentNotFoundError(f"student_not_found: {student_id}")

                if programme_id is not None:
                    cur.execute("SELECT 1 FROM kb.programme WHERE programme_id = %s;", (programme_id,))
                    if not cur.fetchone():
                        raise InvalidProgrammeError(f"programme_not_found: Unknown programme {programme_id}")

                new_name = display_name if display_name is not None else existing["display_name"]
                new_prog = programme_id if programme_id is not None else existing["programme_id"]
                new_sem = int(current_semester) if current_semester is not None else int(existing["current_semester"])
                new_year = max(1, (new_sem + 1) // 2)
                new_cgpa = float(cgpa) if cgpa is not None else float(existing["cgpa"])
                new_backlogs = int(backlogs) if backlogs is not None else int(existing["backlogs"])

                cur.execute(
                    """
                    UPDATE student.student
                    SET display_name = %s, programme_id = %s, year = %s,
                        current_semester = %s, cgpa = %s, backlogs = %s
                    WHERE student_id = %s;
                    """,
                    (new_name, new_prog, new_year, new_sem, new_cgpa, new_backlogs, student_id),
                )

                if completed_courses is not None:
                    self._insert_completed_courses_cur(cur, student_id, completed_courses)
                if constraints is not None:
                    self._insert_constraints_cur(cur, student_id, constraints)
                if preferences is not None:
                    self._upsert_preferences_cur(cur, student_id, preferences)
                if active_goal_id is not None:
                    self._set_active_goal_cur(cur, student_id, active_goal_id)

                conn.commit()
        return self.get_student(student_id)

    def delete_student(self, student_id: str) -> None:
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM student.student WHERE student_id = %s;", (student_id,))
                conn.commit()

    def list_goals(self, student_id: str) -> List[Dict[str, Any]]:
        query = """
            SELECT
                sg.goal_id, kg.name, kg.category, kg.track, kg.description,
                kg.status, kg.source_id, sg.priority, sg.is_active, sg.target_date
            FROM student.goal sg
            JOIN kb.goal kg ON kg.goal_id = sg.goal_id
            WHERE sg.student_id = %s
            ORDER BY sg.is_active DESC, sg.priority ASC, sg.id ASC;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (student_id,))
                return [dict(r) for r in cur.fetchall()]

    def list_kb_goals(self) -> List[Dict[str, Any]]:
        query = """
            SELECT goal_id, name, category, track, description, status, source_id
            FROM kb.goal
            ORDER BY goal_id ASC;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query)
                return [dict(r) for r in cur.fetchall()]

    def get_kb_goal(self, goal_id: str) -> Optional[Dict[str, Any]]:
        query = """
            SELECT goal_id, name, category, track, description, status, source_id
            FROM kb.goal
            WHERE goal_id = %s;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (goal_id,))
                row = cur.fetchone()
                return dict(row) if row else None

    def get_active_goal(self, student_id: str) -> Optional[Dict[str, Any]]:
        query = """
            SELECT
                sg.goal_id, kg.name, kg.category, kg.track, kg.description,
                kg.status, kg.source_id, sg.priority, sg.is_active, sg.target_date
            FROM student.goal sg
            JOIN kb.goal kg ON kg.goal_id = sg.goal_id
            WHERE sg.student_id = %s AND sg.is_active = TRUE
            LIMIT 1;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (student_id,))
                row = cur.fetchone()
                return dict(row) if row else None

    def set_active_goal(self, student_id: str, goal_id: str) -> Dict[str, Any]:
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM student.student WHERE student_id = %s;", (student_id,))
                if not cur.fetchone():
                    raise StudentNotFoundError(f"student_not_found: Student {student_id} not found")
                res = self._set_active_goal_cur(cur, student_id, goal_id)
                conn.commit()
                return res

    def get_completed_courses(self, student_id: str) -> List[str]:
        query = """
            SELECT course_id
            FROM student.completed_course
            WHERE student_id = %s
            ORDER BY semester ASC, id ASC;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (student_id,))
                return [str(r["course_id"]) for r in cur.fetchall()]

    def set_completed_courses(self, student_id: str, course_ids: List[str]) -> List[str]:
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM student.student WHERE student_id = %s;", (student_id,))
                if not cur.fetchone():
                    raise StudentNotFoundError(f"student_not_found: {student_id}")
                self._insert_completed_courses_cur(cur, student_id, course_ids)
                conn.commit()
        return self.get_completed_courses(student_id)

    def get_constraints(self, student_id: str) -> List[Dict[str, Any]]:
        query = """
            SELECT constraint_id, student_id, constraint_type, parameters
            FROM student.constraint
            WHERE student_id = %s
            ORDER BY constraint_id ASC;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (student_id,))
                rows = []
                for r in cur.fetchall():
                    d = dict(r)
                    d["constraint_id"] = str(d["constraint_id"])
                    if isinstance(d.get("parameters"), str):
                        d["parameters"] = json.loads(d["parameters"])
                    rows.append(d)
                return rows

    def set_constraints(self, student_id: str, constraints: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM student.student WHERE student_id = %s;", (student_id,))
                if not cur.fetchone():
                    raise StudentNotFoundError(f"student_not_found: {student_id}")
                self._insert_constraints_cur(cur, student_id, constraints)
                conn.commit()
        return self.get_constraints(student_id)

    def get_preferences(self, student_id: str) -> List[Dict[str, Any]]:
        query = """
            SELECT student_id, preferred_learning_mode, pace
            FROM student.preference
            WHERE student_id = %s;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (student_id,))
                row = cur.fetchone()
                if not row:
                    return []
                out = []
                if row.get("preferred_learning_mode"):
                    out.append({
                        "preference_id": f"P_{student_id}_mode",
                        "student_id": student_id,
                        "preference_type": "learning_style",
                        "value": row["preferred_learning_mode"],
                        "weight": 1.0,
                    })
                if row.get("pace"):
                    out.append({
                        "preference_id": f"P_{student_id}_pace",
                        "student_id": student_id,
                        "preference_type": "pace",
                        "value": row["pace"],
                        "weight": 1.0,
                    })
                return out

    def set_preferences(self, student_id: str, preferences: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM student.student WHERE student_id = %s;", (student_id,))
                if not cur.fetchone():
                    raise StudentNotFoundError(f"student_not_found: {student_id}")
                self._upsert_preferences_cur(cur, student_id, preferences)
                conn.commit()
        return self.get_preferences(student_id)
