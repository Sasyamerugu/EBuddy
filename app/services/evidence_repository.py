"""
Evidence Repository Interface and PostgreSQL Implementation (Mastery Persistence).
Backs student evidence persistence with idempotent deduplication by (source_type, source_ref).
"""
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
import uuid
import psycopg
from psycopg.rows import dict_row

from app.config import settings
from app.contracts.student import EvidenceItem
from app.engine.skill_state import SOURCE_WEIGHTS


class DuplicateEvidenceError(Exception):
    """Raised when duplicate evidence is inserted and strict rejection is required."""
    pass


class EvidenceRepository(ABC):
    """Abstract base repository for student evidence."""

    @abstractmethod
    def record_evidence(
        self,
        student_id: str,
        skill_id: str,
        source_type: str,
        source_ref: str,
        score: float,
        weight: float = 1.0,
        observed_at: Optional[datetime] = None,
        evidence_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Records an evidence item.
        Idempotent: Re-submitting the same (source_type, source_ref) returns the existing row without duplicating.
        """
        pass

    @abstractmethod
    def list_evidence(
        self,
        student_id: str,
        skill_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Returns all evidence items for a student, ordered by observation timestamp."""
        pass

    @abstractmethod
    def clear_for_student(self, student_id: str) -> None:
        """Removes all evidence for the given student."""
        pass

    def list_evidence_items(
        self,
        student_id: str,
        skill_id: Optional[str] = None
    ) -> List[EvidenceItem]:
        """Returns typed EvidenceItem models for the student's evidence."""
        rows = self.list_evidence(student_id, skill_id)
        valid_sources = set(SOURCE_WEIGHTS.keys())
        items: List[EvidenceItem] = []
        for r in rows:
            st = r["source_type"] if r["source_type"] in valid_sources else "exercise"
            obs = r["observed_at"]
            if hasattr(obs, "tzinfo") and obs.tzinfo is None:
                obs = obs.replace(tzinfo=timezone.utc)
            items.append(EvidenceItem(
                evidence_id=str(r["evidence_id"]),
                student_id=str(r["student_id"]),
                skill_id=str(r["skill_id"]),
                source_type=st,
                score=float(r["score"]),
                reliability=float(r.get("weight", 1.0) or 1.0),
                attempts=1,
                recorded_at=obs
            ))
        return items


class PostgresEvidenceRepository(EvidenceRepository):
    """PostgreSQL implementation of EvidenceRepository backed by student.evidence."""

    def __init__(self, db_url: Optional[str] = None):
        url = db_url or settings.effective_db_url
        if "+psycopg" in url:
            url = url.replace("+psycopg", "")
        self.db_url = url

    def _get_connection(self):
        return psycopg.connect(self.db_url, row_factory=dict_row)

    def record_evidence(
        self,
        student_id: str,
        skill_id: str,
        source_type: str,
        source_ref: str,
        score: float,
        weight: float = 1.0,
        observed_at: Optional[datetime] = None,
        evidence_id: Optional[str] = None
    ) -> Dict[str, Any]:
        if source_type not in SOURCE_WEIGHTS:
            raise ValueError(f"Invalid source_type '{source_type}'; expected one of {tuple(SOURCE_WEIGHTS.keys())}")
        eid = evidence_id or f"EV_{uuid.uuid4().hex[:12]}"
        obs = observed_at or datetime.now(timezone.utc)

        ensure_student = """
            INSERT INTO student.student (student_id, programme_id, year, current_semester, cgpa, is_synthetic)
            VALUES (%s, 'BTECH_EE', 3, 5, 8.5, TRUE)
            ON CONFLICT (student_id) DO NOTHING;
        """
        insert_query = """
            INSERT INTO student.evidence (
                evidence_id, student_id, skill_id, source_type, source_ref, score, weight, observed_at, created_at
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP
            )
            ON CONFLICT (source_type, source_ref) DO NOTHING
            RETURNING evidence_id, student_id, skill_id, source_type, source_ref, score, weight, observed_at, created_at;
        """
        select_existing = """
            SELECT evidence_id, student_id, skill_id, source_type, source_ref, score, weight, observed_at, created_at
            FROM student.evidence
            WHERE source_type = %s AND source_ref = %s;
        """

        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(ensure_student, (student_id,))
                cur.execute(insert_query, (eid, student_id, skill_id, source_type, source_ref, float(score), float(weight), obs))
                row = cur.fetchone()
                if row is None:
                    # Already exists due to conflict
                    cur.execute(select_existing, (source_type, source_ref))
                    row = cur.fetchone()
                conn.commit()
                return dict(row)

    def list_evidence(
        self,
        student_id: str,
        skill_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        query = """
            SELECT evidence_id, student_id, skill_id, source_type, source_ref, score, weight, observed_at, created_at
            FROM student.evidence
            WHERE student_id = %s
        """
        params: List[Any] = [student_id]
        if skill_id:
            query += " AND skill_id = %s"
            params.append(skill_id)
        query += " ORDER BY observed_at ASC, created_at ASC;"

        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                rows = cur.fetchall()
                return [dict(r) for r in rows]

    def clear_for_student(self, student_id: str) -> None:
        query = "DELETE FROM student.evidence WHERE student_id = %s;"
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (student_id,))
                conn.commit()
