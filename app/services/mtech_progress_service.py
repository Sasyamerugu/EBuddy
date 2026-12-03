"""
Core-to-M.Tech student progress: full-length GATE mock results and the mistakes the student logged for each.

The score band (>= 2 mocks), the readiness checklist and the shortlist are computed from these entries only; with no
entries nothing is estimated. State is held in memory like the other per-student services and is cleared by the
admin reset.
"""
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

from app.contracts.core_to_mtech import ErrorLogItem

MAX_GATE_SCORE = 1000.0


class MTechProgressService:
    def __init__(self):
        self._lock = threading.RLock()
        self.mocks: Dict[str, List[Dict[str, Any]]] = {}

    def clear_all(self) -> None:
        with self._lock:
            self.mocks.clear()

    def record_mock(self, student_id: str, name: str, score: float, concept_mistakes: int = 0, other_mistakes: int = 0) -> Dict[str, Any]:
        score = float(score)
        if not 0.0 <= score <= MAX_GATE_SCORE:
            raise ValueError(f"GATE scores run from 0 to {MAX_GATE_SCORE:.0f}")
        if concept_mistakes < 0 or other_mistakes < 0:
            raise ValueError("mistake counts cannot be negative")
        entry = {"mock_id": f"MOCK_{uuid.uuid4().hex[:8]}", "name": (name or "Full mock").strip()[:80], "score": round(score, 1),
                 "concept_mistakes": int(concept_mistakes), "other_mistakes": int(other_mistakes),
                 "recorded_at": datetime.now(timezone.utc).isoformat()}
        with self._lock:
            self.mocks.setdefault(student_id, []).append(entry)
        return entry

    def list_mocks(self, student_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(m) for m in self.mocks.get(student_id, [])]

    def scores(self, student_id: str) -> List[float]:
        return [m["score"] for m in self.list_mocks(student_id)]

    def error_logs(self, student_id: str) -> List[ErrorLogItem]:
        """One ErrorLogItem per logged mistake, typed 'concept' or 'other', for the readiness checklist."""
        out: List[ErrorLogItem] = []
        for m in self.list_mocks(student_id):
            for kind, n in (("concept", m["concept_mistakes"]), ("other", m["other_mistakes"])):
                for i in range(n):
                    out.append(ErrorLogItem(id=f"{m['mock_id']}_{kind}_{i}", student_id=student_id, item_ref=m["mock_id"],
                                            topic_id="UNSPECIFIED", mistake_type=kind, created_at=m["recorded_at"]))
        return out


mtech_progress_service = MTechProgressService()
