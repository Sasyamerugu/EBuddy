"""
Diagnostic Repository Interface & PostgreSQL Implementation (Item 1a).

Provides persistence for diagnostic sessions and responses in the student schema.
"""

import os
import json
import uuid
from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
import psycopg
from psycopg.rows import dict_row

from app.config import settings


class DuplicateResponseError(Exception):
    """Raised when a response for the same session and exercise already exists."""
    pass


class DiagnosticRepository(ABC):
    """Abstract interface for diagnostic session and response persistence."""

    @abstractmethod
    def create_session(
        self,
        student_id: str,
        goal_id: Optional[str] = None,
        persona_id: Optional[str] = None,
        candidate_skills: Optional[List[str]] = None,
        session_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Creates a new active diagnostic session for student. Raises error if active session exists."""
        pass

    @abstractmethod
    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves session metadata by session_id."""
        pass

    @abstractmethod
    def get_active_session(self, student_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves currently active session for a student, if any."""
        pass

    @abstractmethod
    def set_current_exercise(self, session_id: str, exercise_id: Optional[str]) -> None:
        """Updates the current pending exercise for the session."""
        pass

    @abstractmethod
    def record_response(
        self,
        session_id: str,
        exercise_id: str,
        skill_id: Optional[str],
        answer: str,
        is_correct: bool,
        score: float,
        duration_seconds: int = 0,
        feedback: Optional[str] = None,
        student_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Records an answer response. Unique per (session_id, exercise_id); raises DuplicateResponseError on conflict."""
        pass

    @abstractmethod
    def list_responses(self, session_id: str) -> List[Dict[str, Any]]:
        """Lists all recorded responses for a session in order."""
        pass

    @abstractmethod
    def complete_session(self, session_id: str, reason: str = "completed") -> None:
        """Marks session as completed."""
        pass

    @abstractmethod
    def abandon_session(self, session_id: str) -> None:
        """Marks active session as abandoned."""
        pass


class PostgresDiagnosticRepository(DiagnosticRepository):
    """PostgreSQL implementation of DiagnosticRepository backed by student.* tables."""

    def __init__(self, db_url: Optional[str] = None):
        url = db_url or settings.effective_db_url
        if "+psycopg" in url:
            url = url.replace("+psycopg", "")
        self.db_url = url

    def _get_connection(self):
        return psycopg.connect(self.db_url, row_factory=dict_row)

    def create_session(
        self,
        student_id: str,
        goal_id: Optional[str] = None,
        persona_id: Optional[str] = None,
        candidate_skills: Optional[List[str]] = None,
        session_id: Optional[str] = None
    ) -> Dict[str, Any]:
        sid = session_id or f"DIAG_{uuid.uuid4().hex[:12]}"
        skills_str = json.dumps(candidate_skills) if candidate_skills else None
        query = """
            INSERT INTO student.diagnostic_session
            (session_id, student_id, goal_id, persona_id, status, candidate_skills, ability_estimate, confidence, created_at)
            VALUES (%s, %s, %s, %s, 'active', %s, 50.0, 0.0, CURRENT_TIMESTAMP)
            RETURNING session_id, student_id, goal_id, persona_id, status, current_exercise_id,
                      candidate_skills, ability_estimate, confidence, completion_reason, created_at, completed_at;
        """
        ensure_student_query = """
            INSERT INTO student.student (student_id, programme_id, year, current_semester, cgpa, is_synthetic)
            VALUES (%s, 'BTECH_EE', 3, 5, 8.5, TRUE)
            ON CONFLICT (student_id) DO NOTHING;
        """
        try:
            with self._get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(ensure_student_query, (student_id,))
                    cur.execute(query, (sid, student_id, goal_id, persona_id, skills_str))
                    row = cur.fetchone()
                    conn.commit()
                    return dict(row)
        except psycopg.errors.UniqueViolation as e:
            if "uq_diagnostic_session_student_active" in str(e):
                raise ValueError(f"Student {student_id} already has an active session") from e
            raise

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        query = """
            SELECT session_id, student_id, goal_id, persona_id, status, current_exercise_id,
                   candidate_skills, ability_estimate, confidence, completion_reason, created_at, completed_at
            FROM student.diagnostic_session
            WHERE session_id = %s;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (session_id,))
                row = cur.fetchone()
                return dict(row) if row else None

    def get_active_session(self, student_id: str) -> Optional[Dict[str, Any]]:
        query = """
            SELECT session_id, student_id, goal_id, persona_id, status, current_exercise_id,
                   candidate_skills, ability_estimate, confidence, completion_reason, created_at, completed_at
            FROM student.diagnostic_session
            WHERE student_id = %s AND status = 'active';
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (student_id,))
                row = cur.fetchone()
                return dict(row) if row else None

    def set_current_exercise(self, session_id: str, exercise_id: Optional[str]) -> None:
        query = """
            UPDATE student.diagnostic_session
            SET current_exercise_id = %s
            WHERE session_id = %s;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (exercise_id, session_id))
                conn.commit()

    def record_response(
        self,
        session_id: str,
        exercise_id: str,
        skill_id: Optional[str],
        answer: str,
        is_correct: bool,
        score: float,
        duration_seconds: int = 0,
        feedback: Optional[str] = None,
        student_id: Optional[str] = None
    ) -> Dict[str, Any]:
        query = """
            INSERT INTO student.diagnostic_response
            (session_id, exercise_id, skill_id, answer, is_correct, score, duration_seconds, feedback, responded_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
            RETURNING response_id, session_id, exercise_id, skill_id, answer, is_correct, score, duration_seconds, feedback, responded_at;
        """
        evidence_query = """
            INSERT INTO student.evidence (
                evidence_id, student_id, skill_id, source_type, source_ref, score, weight, observed_at, created_at
            ) VALUES (
                %s, %s, %s, 'diagnostic', %s, %s, 1.0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
            )
            ON CONFLICT (source_type, source_ref) DO NOTHING;
        """
        try:
            with self._get_connection() as conn:
                with conn.cursor() as cur:
                    stu_id = student_id
                    if not stu_id:
                        cur.execute("SELECT student_id FROM student.diagnostic_session WHERE session_id = %s;", (session_id,))
                        s_row = cur.fetchone()
                        if s_row:
                            stu_id = s_row["student_id"]

                    cur.execute(query, (session_id, exercise_id, skill_id, answer, is_correct, score, duration_seconds, feedback))
                    row = cur.fetchone()

                    if stu_id and skill_id:
                        eid = f"EV_{uuid.uuid4().hex[:12]}"
                        source_ref = f"{session_id}:{exercise_id}"
                        cur.execute(evidence_query, (eid, stu_id, skill_id, source_ref, float(score)))

                    conn.commit()
                    return dict(row)
        except psycopg.errors.UniqueViolation as e:
            raise DuplicateResponseError(f"Response for session {session_id} and exercise {exercise_id} already exists") from e

    def list_responses(self, session_id: str) -> List[Dict[str, Any]]:
        query = """
            SELECT response_id, session_id, exercise_id, skill_id, answer, is_correct, score, duration_seconds, feedback, responded_at
            FROM student.diagnostic_response
            WHERE session_id = %s
            ORDER BY responded_at ASC, response_id ASC;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (session_id,))
                rows = cur.fetchall()
                return [dict(r) for r in rows]

    def complete_session(self, session_id: str, reason: str = "completed") -> None:
        query = """
            UPDATE student.diagnostic_session
            SET status = 'completed', completion_reason = %s, completed_at = CURRENT_TIMESTAMP
            WHERE session_id = %s;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (reason, session_id))
                conn.commit()

    def abandon_session(self, session_id: str) -> None:
        query = """
            UPDATE student.diagnostic_session
            SET status = 'abandoned', completed_at = CURRENT_TIMESTAMP
            WHERE session_id = %s;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (session_id,))
                conn.commit()
