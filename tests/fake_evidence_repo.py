"""
In-Memory Evidence Repository for Fast Unit Testing.
Provides identical contract and idempotency behavior to PostgresEvidenceRepository.
"""
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
import uuid

from app.services.evidence_repository import EvidenceRepository
from app.engine.skill_state import SOURCE_WEIGHTS


class InMemoryEvidenceRepository(EvidenceRepository):
    """In-memory dictionary-backed implementation of EvidenceRepository."""

    def __init__(self):
        self._items: Dict[str, Dict[str, Any]] = {} # evidence_id -> dict
        self._by_source: Dict[tuple, str] = {} # (source_type, source_ref) -> evidence_id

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
        key = (source_type, source_ref)
        if key in self._by_source:
            # Idempotent: return existing record
            existing_id = self._by_source[key]
            return dict(self._items[existing_id])

        eid = evidence_id or f"EV_{uuid.uuid4().hex[:12]}"
        obs = observed_at or datetime.now(timezone.utc)
        record = {
            "evidence_id": eid,
            "student_id": student_id,
            "skill_id": skill_id,
            "source_type": source_type,
            "source_ref": source_ref,
            "score": float(score),
            "weight": float(weight),
            "observed_at": obs,
            "created_at": datetime.now(timezone.utc)
        }
        self._items[eid] = record
        self._by_source[key] = eid
        return dict(record)

    def list_evidence(
        self,
        student_id: str,
        skill_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        results = [
            dict(item) for item in self._items.values()
            if item["student_id"] == student_id and (skill_id is None or item["skill_id"] == skill_id)
        ]
        results.sort(key=lambda x: (x["observed_at"], x["created_at"]))
        return results

    def clear_for_student(self, student_id: str) -> None:
        to_delete = [eid for eid, it in self._items.items() if it["student_id"] == student_id]
        for eid in to_delete:
            item = self._items.pop(eid)
            key = (item["source_type"], item["source_ref"])
            self._by_source.pop(key, None)
