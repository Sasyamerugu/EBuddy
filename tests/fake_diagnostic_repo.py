"""
In-Memory Fake Diagnostic Repository for Testing (Item 1a).

Stores diagnostic sessions and responses in memory to support unit testing without PostgreSQL.
"""

import uuid
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from app.services.diagnostic_repository import DiagnosticRepository, DuplicateResponseError


DEFAULT_TEST_EXERCISES = [
    {
        "exercise_id": f"EX_TEST_{i:02d}",
        "skill_id": ["SKILL_POWER_SYSTEMS", "SKILL_POWER_ELECTRONICS", "SKILL_ELECTRIC_MACHINES"][i % 3],
        "title": f"Question {i}",
        "question_text": f"Test question prompt {i}",
        "exercise_type": "mcq",
        "options": ["A: 5.0 mA", "B: 10.0 mA", "C: 2.5 mA", "D: 1.0 mA"],
        "correct_answer": "A: 5.0 mA",
        "difficulty_0_100": 30.0 + i * 5.0,
        "status": "approved"
    }
    for i in range(1, 15)
] + [
    {
        "exercise_id": "EX_DIFFERENT_01",
        "skill_id": "SKILL_POWER_SYSTEMS",
        "title": "Different Question",
        "question_text": "Different question prompt",
        "exercise_type": "mcq",
        "options": ["A: 1", "B: 2"],
        "correct_answer": "A: 1",
        "difficulty_0_100": 90.0,
        "status": "approved"
    }
]


class InMemoryDiagnosticRepository(DiagnosticRepository):
    """Test-only in-memory implementation of DiagnosticRepository."""

    def __init__(
        self,
        exercise_pool: Optional[List[Dict[str, Any]]] = None,
        evidence_repo: Optional[Any] = None
    ):
        self.sessions: Dict[str, Dict[str, Any]] = {}
        self.responses: Dict[str, List[Dict[str, Any]]] = {}
        self.exercise_pool = exercise_pool if exercise_pool is not None else list(DEFAULT_TEST_EXERCISES)
        self.evidence_repo = evidence_repo
        self._fail_evidence_insert = False

    def create_session(
        self,
        student_id: str,
        goal_id: Optional[str] = None,
        persona_id: Optional[str] = None,
        candidate_skills: Optional[List[str]] = None,
        session_id: Optional[str] = None,
        status: str = "active"
    ) -> Dict[str, Any]:
        if status not in ("active", "completed", "abandoned"):
            raise ValueError(f"Invalid status: {status}. Must be active, completed, or abandoned.")

        # Enforce partial unique index: single active session per student
        if status == "active":
            for s in self.sessions.values():
                if s["student_id"] == student_id and s["status"] == "active":
                    raise ValueError(f"Student {student_id} already has an active session {s['session_id']}")

        sid = session_id or f"DIAG_{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc)
        record = {
            "session_id": sid,
            "student_id": student_id,
            "goal_id": goal_id,
            "persona_id": persona_id,
            "status": status,
            "current_exercise_id": None,
            "candidate_skills": candidate_skills or [],
            "ability_estimate": 50.0,
            "confidence": 0.0,
            "completion_reason": None,
            "created_at": now,
            "completed_at": None,
        }
        self.sessions[sid] = record
        self.responses[sid] = []
        return dict(record)

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        sess = self.sessions.get(session_id)
        if not sess:
            return None
        out = dict(sess)
        out["responses"] = list(self.responses.get(session_id, []))
        return out

    def get_active_session(self, student_id: str) -> Optional[Dict[str, Any]]:
        for sess in self.sessions.values():
            if sess["student_id"] == student_id and sess["status"] == "active":
                out = dict(sess)
                out["responses"] = list(self.responses.get(sess["session_id"], []))
                return out
        return None

    def set_current_exercise(self, session_id: str, exercise_id: Optional[str]) -> None:
        if session_id in self.sessions:
            self.sessions[session_id]["current_exercise_id"] = exercise_id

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
        resp_list = self.responses.setdefault(session_id, [])
        for r in resp_list:
            if r["exercise_id"] == exercise_id:
                raise DuplicateResponseError(f"Duplicate response for session {session_id} and exercise {exercise_id}")

        resp = {
            "response_id": len(resp_list) + 1,
            "session_id": session_id,
            "exercise_id": exercise_id,
            "skill_id": skill_id,
            "answer": answer,
            "is_correct": is_correct,
            "score": score,
            "duration_seconds": duration_seconds,
            "feedback": feedback,
            "responded_at": datetime.now(timezone.utc)
        }
        resp_list.append(resp)

        if self._fail_evidence_insert:
            resp_list.pop()
            raise RuntimeError("Forced evidence insertion failure")

        if self.evidence_repo:
            sess = self.sessions.get(session_id, {})
            stu_id = student_id or sess.get("student_id")
            if stu_id and skill_id:
                self.evidence_repo.record_evidence(
                    student_id=stu_id,
                    skill_id=skill_id,
                    source_type="diagnostic",
                    source_ref=f"{session_id}:{exercise_id}",
                    score=score,
                    weight=1.0
                )

        return dict(resp)

    def list_responses(self, session_id: str) -> List[Dict[str, Any]]:
        return list(self.responses.get(session_id, []))

    def complete_session(self, session_id: str, reason: str = "completed") -> None:
        if session_id in self.sessions:
            self.sessions[session_id]["status"] = "completed"
            self.sessions[session_id]["completion_reason"] = reason
            self.sessions[session_id]["completed_at"] = datetime.now(timezone.utc)

    def abandon_session(self, session_id: str) -> None:
        if session_id in self.sessions:
            self.sessions[session_id]["status"] = "abandoned"
            self.sessions[session_id]["completed_at"] = datetime.now(timezone.utc)
