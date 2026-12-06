"""Per-student, per-resource 'done' state for weekly plan pull-forward.

Completely separate from skill_evidence and adaptive routing (tiers, offers, streaks).
"""
from __future__ import annotations

import threading
from typing import Dict, List, Optional, Set

from app.db import persistence


class ResourceDoneService:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        # student_id -> {resource_id: track_id}
        self._done: Dict[str, Dict[str, str]] = {}
        self._loaded_students: Set[str] = set()

    def reset(self) -> None:
        with self._lock:
            self._done.clear()
            self._loaded_students.clear()

    def _ensure_loaded(self, student_id: str) -> None:
        if student_id in self._loaded_students:
            return
        if persistence.db_available():
            rows = persistence.list_resource_done_rows(student_id)
            with self._lock:
                if student_id not in self._loaded_students:
                    bucket = self._done.setdefault(student_id, {})
                    for rid, tid in rows:
                        bucket[rid] = tid
                    self._loaded_students.add(student_id)
        else:
            with self._lock:
                self._loaded_students.add(student_id)

    def get_done_ids(self, student_id: str, track_id: Optional[str] = None) -> List[str]:
        self._ensure_loaded(student_id)
        with self._lock:
            bucket = self._done.get(student_id, {})
            if track_id:
                tid = track_id.strip().lower()
                return sorted(rid for rid, t in bucket.items() if t == tid)
            return sorted(bucket.keys())

    def get_done_set(self, student_id: str, track_id: Optional[str] = None) -> Set[str]:
        return set(self.get_done_ids(student_id, track_id=track_id))

    def set_done(self, student_id: str, resource_id: str, track_id: str, done: bool = True) -> List[str]:
        self._ensure_loaded(student_id)
        tid = (track_id or "").strip().lower()
        with self._lock:
            bucket = self._done.setdefault(student_id, {})
            if done:
                bucket[resource_id] = tid
            else:
                bucket.pop(resource_id, None)
        if done:
            persistence.mark_resource_done(student_id, resource_id, tid)
        else:
            persistence.unmark_resource_done(student_id, resource_id)
        return self.get_done_ids(student_id, track_id=tid or None)


resource_done_service = ResourceDoneService()
