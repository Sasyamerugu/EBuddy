"""
Core-to-Core research-readiness submissions (taster tasks and paper summaries).

A written submission cannot be graded deterministically, and the LLM is not allowed to make mastery verdicts. So a
submission is stored as `awaiting_review` with no score, and only a score given by a named human reviewer (mentor or
faculty, entered through the admin API) counts towards the readiness gate. Paper comprehension self-checks are
graded against their answer key but are recorded as self-checks: they never satisfy the gate on their own.

State is held in memory like the other per-student services and is cleared by the admin reset.
"""
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

PASS_SCORE = 60.0
KINDS = ("taster_task", "paper_summary")


class CoreProgressService:
    def __init__(self):
        self._lock = threading.RLock()
        self.submissions: Dict[str, List[Dict[str, Any]]] = {}
        self.self_checks: Dict[str, List[Dict[str, Any]]] = {}

    def clear_all(self) -> None:
        with self._lock:
            self.submissions.clear()
            self.self_checks.clear()

    def submit(self, student_id: str, kind: str, ref_id: str, text: str, title: str = "") -> Dict[str, Any]:
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}")
        text = (text or "").strip()
        if not text:
            raise ValueError("empty_submission")
        entry = {
            "submission_id": f"SUB_{uuid.uuid4().hex[:10]}", "student_id": student_id, "kind": kind,
            "ref_id": ref_id, "title": title, "text": text[:6000], "word_count": len(text.split()),
            "status": "awaiting_review", "score": None, "reviewer": None, "review_note": None,
            "submitted_at": datetime.now(timezone.utc).isoformat(), "reviewed_at": None,
        }
        with self._lock:
            self.submissions.setdefault(student_id, []).append(entry)
        return entry

    def review(self, student_id: str, submission_id: str, score: float, reviewer: str, note: Optional[str] = None) -> Dict[str, Any]:
        reviewer = (reviewer or "").strip()
        if not reviewer:
            raise ValueError("A review needs the reviewer's name.")
        score = float(score)
        if not 0.0 <= score <= 100.0:
            raise ValueError("score must be between 0 and 100")
        with self._lock:
            for e in self.submissions.get(student_id, []):
                if e["submission_id"] == submission_id:
                    e.update(status="reviewed", score=round(score, 1), reviewer=reviewer[:120],
                             review_note=(note or "")[:1000] or None, reviewed_at=datetime.now(timezone.utc).isoformat())
                    return dict(e)
        raise KeyError(f"submission {submission_id} not found for {student_id}")

    def record_self_check(self, student_id: str, paper_id: str, score: float, correct: int, total: int) -> Dict[str, Any]:
        entry = {"paper_id": paper_id, "score": round(score, 1), "correct": correct, "total": total,
                 "checked_at": datetime.now(timezone.utc).isoformat()}
        with self._lock:
            self.self_checks.setdefault(student_id, []).append(entry)
        return entry

    def list_for(self, student_id: str) -> Dict[str, Any]:
        with self._lock:
            return {"submissions": [dict(e) for e in self.submissions.get(student_id, [])],
                    "self_checks": [dict(e) for e in self.self_checks.get(student_id, [])]}

    def list_all(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        """Every student's submissions (copies), optionally only one status (awaiting_review / reviewed)."""
        with self._lock:
            return [dict(e) for rows in self.submissions.values() for e in rows if status is None or e["status"] == status]

    def reviewed(self, student_id: str, kind: str, area_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Reviewed submissions of one kind, in the shape the readiness gate expects ({"score": ...})."""
        with self._lock:
            return [dict(e) for e in self.submissions.get(student_id, [])
                    if e["kind"] == kind and e["status"] == "reviewed"]


core_progress_service = CoreProgressService()
