"""
Deterministic SDE adaptive routing service (no LLM calls, no question generation).

Evaluates submitted SDE step quiz outcomes, maintains per-student tier ('A' | 'B' | 'C'),
prioritizes learning offers (SWITCH -> RETURN -> RELEARN), and tracks active step revisions.
"""
from __future__ import annotations

import logging
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.config import (
    MIN_TYPE_QUESTIONS,
    RELEARN_BELOW,
    RETURN_AT_OR_ABOVE,
    STREAK_LEN,
    SWITCH_BELOW,
    enabled_offer_kinds_for_track,
)
from app.db import video_test_persistence
from app.kb.video_test_repo import video_test_repo

logger = logging.getLogger("ebuddy.adaptive_routing")

VALID_TIERS = ("A", "B", "C")
TIER_LABELS: Dict[str, str] = {
    "A": "Tier A — Standard intro",
    "B": "Tier B — Conceptual / alternative explanation",
    "C": "Tier C — Practice-oriented",
}
TIER_MEANINGS: Dict[str, str] = {
    "A": "Standard introduction",
    "B": "Conceptual / alternative explanation",
    "C": "Practice-oriented",
}
KIND_PRIORITY: Dict[str, int] = {
    "switch": 3,
    "return": 2,
    "relearn": 1,
}
# Excluded steps per track:
# - SDE Step 27 is mixed across concepts/projects; Step 35 has no MCQ test.
# - DA Steps 19 & 20 are portfolio projects and interview prep (no MCQ tests).
EXCLUDED_STEPS_BY_TRACK: Dict[str, frozenset[int]] = {
    "sde": frozenset({27, 35}),
    "da": frozenset({19, 20}),
    "upsc": frozenset(),
    "hs_ee": frozenset(),
    "hs_mme": frozenset(),
}
EXCLUDED_STEPS = EXCLUDED_STEPS_BY_TRACK["sde"]
SUPPORTED_TRACKS = frozenset(EXCLUDED_STEPS_BY_TRACK.keys())
TRACK_DISPLAY_NAMES: Dict[str, str] = {"sde": "SDE", "da": "Data Analyst", "upsc": "UPSC", "hs_ee": "Higher Studies (EE)", "hs_mme": "Higher Studies (MME)"}


def _repo():
    import sys
    vts_mod = sys.modules.get("app.services.video_test_service")
    if vts_mod is not None and getattr(vts_mod, "video_test_repo", None) is not None:
        return vts_mod.video_test_repo
    return video_test_repo


class OfferNotFoundError(KeyError):
    pass


class OfferForbiddenError(PermissionError):
    pass


class OfferConflictError(ValueError):
    pass


class RevisionNotFoundError(KeyError):
    pass


_CLOCK_LOCK = threading.Lock()
_LAST_DT: Optional[datetime] = None


def _now_iso() -> str:
    global _LAST_DT
    with _CLOCK_LOCK:
        now = datetime.now(timezone.utc)
        if _LAST_DT is not None and now <= _LAST_DT:
            now = _LAST_DT + timedelta(microseconds=1)
        _LAST_DT = now
        return now.isoformat()


def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _thresholds_dict() -> Dict[str, Any]:
    return {
        "relearn_below": RELEARN_BELOW,
        "switch_below": SWITCH_BELOW,
        "streak_len": STREAK_LEN,
        "return_at_or_above": RETURN_AT_OR_ABOVE,
        "min_type_questions": MIN_TYPE_QUESTIONS,
    }


class AdaptiveRoutingService:
    """In-memory + PostgreSQL-backed deterministic track-partitioned adaptive routing manager."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._loaded_keys: set[Tuple[str, str]] = set()
        self._tiers: Dict[Tuple[str, str], Dict[str, Any]] = {}
        self._offers: Dict[str, Dict[str, Any]] = {}
        self._offers_by_key: Dict[Tuple[str, str], List[str]] = {}
        self._revisions_by_key: Dict[Tuple[str, str], Dict[int, Dict[str, Any]]] = {}
        self._pre_reset_attempt_ids: Dict[Tuple[str, str], set[str]] = {}

    @staticmethod
    def _norm_track(track_id: Optional[str]) -> str:
        if track_id is None or not str(track_id).strip():
            return "sde"
        tid = str(track_id).strip().lower()
        if tid not in SUPPORTED_TRACKS:
            raise ValueError(f"Unsupported track_id: {track_id!r}")
        return tid

    def reset(self) -> None:
        """Clear in-memory cache (used by tests)."""
        with self._lock:
            self._loaded_keys.clear()
            self._tiers.clear()
            self._offers.clear()
            self._offers_by_key.clear()
            self._revisions_by_key.clear()
            self._pre_reset_attempt_ids.clear()

    def _ensure_loaded(self, student_id: str, track_id: str = "sde") -> Tuple[str, str]:
        tid = self._norm_track(track_id)
        key = (student_id, tid)
        if key in self._loaded_keys:
            return key
        tier_row = video_test_persistence.load_student_tier(student_id, track_id=tid)
        if tier_row:
            self._tiers[key] = {
                "tier": tier_row.get("tier") if tier_row.get("tier") in VALID_TIERS else "A",
                "streak_reset_at": tier_row.get("streak_reset_at"),
            }
        else:
            self._tiers[key] = {"tier": "A", "streak_reset_at": None}

        offers = video_test_persistence.load_student_offers(student_id, track_id=tid)
        oids: List[str] = []
        for off in offers:
            off_tid = self._norm_track(off.get("track_id") or tid)
            if off_tid != tid:
                continue
            off["track_id"] = off_tid
            oid = off["offer_id"]
            self._offers[oid] = off
            oids.append(oid)
        self._offers_by_key[key] = oids

        revs = video_test_persistence.load_student_revisions(student_id, track_id=tid)
        self._revisions_by_key[key] = {
            int(r["step_number"]): {**r, "track_id": tid}
            for r in revs
            if (r.get("track_id") or tid) == tid
        }
        self._pre_reset_attempt_ids.setdefault(key, set())
        self._loaded_keys.add(key)
        return key

    def get_tier(self, student_id: str, track_id: str = "sde") -> str:
        with self._lock:
            key = self._ensure_loaded(student_id, track_id)
            return self._tiers[key]["tier"]

    def get_pending_offers(self, student_id: str, track_id: str = "sde") -> List[Dict[str, Any]]:
        with self._lock:
            key = self._ensure_loaded(student_id, track_id)
            oids = self._offers_by_key.get(key, [])
            return [
                dict(self._offers[oid])
                for oid in oids
                if oid in self._offers and self._offers[oid].get("status") == "pending"
            ]

    def list_offers(self, student_id: str, track_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock:
            tracks = [self._norm_track(track_id)] if track_id else sorted(SUPPORTED_TRACKS)
            out: List[Dict[str, Any]] = []
            for tid in tracks:
                key = self._ensure_loaded(student_id, tid)
                for oid in self._offers_by_key.get(key, []):
                    if oid in self._offers:
                        out.append(dict(self._offers[oid]))
            out.sort(key=lambda o: o.get("created_at") or "", reverse=True)
            return out

    def get_active_revision(self, student_id: str, track_id: str = "sde") -> Optional[Dict[str, Any]]:
        with self._lock:
            key = self._ensure_loaded(student_id, track_id)
            revs = self._revisions_by_key.get(key, {})
            active = [r for r in revs.values() if r.get("status") == "active"]
            if not active:
                return None
            active.sort(key=lambda r: int(r["step_number"]))
            return dict(active[0])

    @staticmethod
    def _attempt_step_and_domain(att: Dict[str, Any]) -> Tuple[Optional[int], str]:
        repo = _repo()
        test = repo.get_test_by_id(att.get("test_id", "")) or {}
        vmeta = repo.get_video(att.get("video_id", "")) or {}
        step = test.get("step_number") or vmeta.get("step_number")
        domain = test.get("domain") or vmeta.get("domain") or "sde"
        return (int(step) if step is not None else None), str(domain).strip().lower()

    def _qualifying_submitted_attempts(
        self,
        student_id: str,
        submitted_attempts: List[Dict[str, Any]],
        track_id: str = "sde",
    ) -> List[Dict[str, Any]]:
        """Return student's submitted attempts for `track_id` (newest first) excluding excluded steps & pre-reset attempts."""
        tid = self._norm_track(track_id)
        excluded = EXCLUDED_STEPS_BY_TRACK.get(tid, frozenset())
        with self._lock:
            key = self._ensure_loaded(student_id, tid)
            reset_iso = self._tiers[key].get("streak_reset_at")
            reset_dt = _parse_iso(reset_iso)
            pre_reset_ids = self._pre_reset_attempt_ids.get(key, set())

        qualifying: List[Tuple[datetime, int, Dict[str, Any]]] = []
        for idx, att in enumerate(submitted_attempts):
            if att.get("student_id") and att.get("student_id") != student_id:
                continue
            if att.get("status") != "submitted" or att.get("score_percentage") is None:
                continue
            aid = att.get("attempt_id")
            if aid and aid in pre_reset_ids:
                continue
            step, domain = self._attempt_step_and_domain(att)
            if domain != tid or step is None or step in excluded:
                continue
            sub_dt = _parse_iso(att.get("submitted_at")) or _parse_iso(att.get("started_at")) or datetime.min.replace(tzinfo=timezone.utc)
            if reset_dt is not None and sub_dt <= reset_dt:
                continue
            qualifying.append((sub_dt, -idx, att))

        qualifying.sort(key=lambda row: (row[0], row[1]), reverse=True)
        return [row[2] for row in qualifying]

    def compute_streak(
        self,
        student_id: str,
        submitted_attempts: List[Dict[str, Any]],
        track_id: str = "sde",
    ) -> int:
        """Count trailing consecutive qualifying submitted tests at >= RETURN_AT_OR_ABOVE since last reset."""
        qualifying = self._qualifying_submitted_attempts(student_id, submitted_attempts, track_id=track_id)
        streak = 0
        for att in qualifying:
            if float(att["score_percentage"]) >= RETURN_AT_OR_ABOVE:
                streak += 1
            else:
                break
        return streak

    def get_adaptive_state(
        self,
        student_id: str,
        submitted_attempts: Optional[List[Dict[str, Any]]] = None,
        track_id: str = "sde",
    ) -> Dict[str, Any]:
        tid = self._norm_track(track_id)
        with self._lock:
            key = self._ensure_loaded(student_id, tid)
            tier = self._tiers[key]["tier"]
            reset_at = self._tiers[key].get("streak_reset_at")
            pending = self.get_pending_offers(student_id, track_id=tid)
            active_rev = self.get_active_revision(student_id, track_id=tid)
            all_revs = [
                dict(r) for _, r in sorted(self._revisions_by_key.get(key, {}).items())
            ]
        attempts = submitted_attempts
        if attempts is None:
            attempts = video_test_persistence.load_student_attempts(student_id)
        streak = self.compute_streak(student_id, attempts, track_id=tid)
        return {
            "student_id": student_id,
            "track_id": tid,
            "is_tiered": tid in ("sde", "da", "hs_ee", "hs_mme"),
            "enabled_offer_kinds": sorted(enabled_offer_kinds_for_track(tid)),
            "tier": tier,
            "tier_label": TIER_LABELS.get(tier, TIER_LABELS["A"]),
            "tier_meaning": TIER_MEANINGS.get(tier, TIER_MEANINGS["A"]),
            "streak_count": streak,
            "streak_target": STREAK_LEN,
            "streak_reset_at": reset_at,
            "pending_offer": pending[0] if pending else None,
            "pending_offers": pending,
            "active_revision": active_rev,
            "revisions": all_revs,
            "thresholds": _thresholds_dict(),
        }

    def get_planner_context(
        self,
        student_id: str,
        tests_summary: Optional[List[Dict[str, Any]]] = None,
        track_id: str = "sde",
    ) -> Dict[str, Any]:
        """Lightweight snapshot for Planner._plan_track and buddy endpoints."""
        tid = self._norm_track(track_id)
        with self._lock:
            key = self._ensure_loaded(student_id, tid)
            tier = self._tiers[key]["tier"]
            active_rev = self.get_active_revision(student_id, track_id=tid)
            pending = self.get_pending_offers(student_id, track_id=tid)

        completed_steps: Dict[int, Optional[str]] = {}
        if tests_summary is not None:
            for t in tests_summary:
                sn = t.get("step_number")
                if sn is not None and (t.get("attempt_count") or 0) > 0:
                    completed_steps[int(sn)] = t.get("latest_submitted_tier") or "A"

        return {
            "is_tiered": tid in ("sde", "da", "hs_ee", "hs_mme"),
            "enabled_offer_kinds": sorted(enabled_offer_kinds_for_track(tid)),
            "tier": tier,
            "tier_label": TIER_LABELS.get(tier, TIER_LABELS["A"]),
            "active_revision": active_rev,
            "pending_offer": pending[0] if pending else None,
            "pending_offers": pending,
            "completed_steps": completed_steps,
        }

    @staticmethod
    def _weighted_type_avg(
        window: List[Dict[str, Any]],
        pct_key: str,
        n_key: str,
    ) -> Optional[float]:
        num = 0.0
        den = 0
        for a in window:
            val = a.get(pct_key)
            if val is None:
                continue
            w = int(a.get(n_key) or 0)
            if w <= 0:
                w = 1
            num += float(val) * w
            den += w
        return (num / den) if den > 0 else None

    def evaluate_submission(
        self,
        student_id: str,
        att: Dict[str, Any],
        submitted_attempts: List[Dict[str, Any]],
        subtopic_breakdown: Optional[List[Dict[str, Any]]] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Evaluate a newly submitted attempt against deterministic track-partitioned priority rules:
        1. Lift any active revision matching (student, track, step_number).
        2. Ignore track-excluded steps (SDE 27/35, DA 19/20) for offers & streaks.
        3. Evaluate candidates in strict order: SWITCH -> RETURN -> RELEARN.
        4. Avoid duplicate pending same (student, track, kind); higher priority expires older pending offers on same track.
        """
        step, raw_domain = self._attempt_step_and_domain(att)
        if raw_domain not in SUPPORTED_TRACKS or step is None:
            return None
        tid = raw_domain
        excluded = EXCLUDED_STEPS_BY_TRACK[tid]

        with self._lock:
            key = self._ensure_loaded(student_id, tid)
            # Re-attempting/submitting the step under revision completes the revision automatically
            revs = self._revisions_by_key.setdefault(key, {})
            if step in revs and revs[step].get("status") == "active":
                revs[step]["status"] = "done"
                revs[step]["updated_at"] = _now_iso()
                video_test_persistence.upsert_student_revision(
                    student_id=student_id,
                    step_number=step,
                    status="done",
                    weak_subtopics=revs[step].get("weak_subtopics", []),
                    source_offer_id=revs[step].get("source_offer_id"),
                    track_id=tid,
                )

            if step in excluded:
                return None

            current_tier = self._tiers[key]["tier"]
            score_pct = float(att.get("score_percentage") or 0.0)
            conceptual_pct = att.get("conceptual_pct")
            applied_pct = att.get("applied_pct")
            test = _repo().get_test_by_id(att.get("test_id", "")) or {}
            vmeta = _repo().get_video(att.get("video_id", "")) or {}
            topic = vmeta.get("topic_skill") or test.get("title") or f"Step {step}"

            weak_subtopics = [
                str(s["sub_topic"])
                for s in (subtopic_breakdown or [])
                if s.get("sub_topic") and float(s.get("accuracy_percentage", 0.0)) < 70.0
            ]

            candidate: Optional[Dict[str, Any]] = None
            qualifying = self._qualifying_submitted_attempts(student_id, submitted_attempts, track_id=tid)

            enabled_kinds = enabled_offer_kinds_for_track(tid)

            # Priority 1: SWITCH — requires EXACTLY STREAK_LEN qualifying attempts post-reset, all < SWITCH_BELOW
            if "switch" in enabled_kinds and len(qualifying) >= STREAK_LEN:
                window = qualifying[:STREAK_LEN]
                c_low_all = all(
                    a.get("conceptual_pct") is not None and float(a["conceptual_pct"]) < SWITCH_BELOW
                    for a in window
                )
                a_low_all = all(
                    a.get("applied_pct") is not None and float(a["applied_pct"]) < SWITCH_BELOW
                    for a in window
                )
                overall_low_all = all(
                    float(a.get("score_percentage") or 0.0) < SWITCH_BELOW
                    for a in window
                )
                avg_c = self._weighted_type_avg(window, "conceptual_pct", "conceptual_n")
                avg_a = self._weighted_type_avg(window, "applied_pct", "applied_n")

                switch_target: Optional[str] = None
                switch_reason: Optional[str] = None
                if c_low_all and a_low_all:
                    if current_tier != "B":
                        switch_target = "B"
                        switch_reason = (
                            f"Your last {STREAK_LEN} tests were below {int(SWITCH_BELOW)}% across conceptual and applied questions. "
                            f"Tier B starts with concept-focused explanations first."
                        )
                    else:
                        switch_target = "C"
                        switch_reason = (
                            f"Your last {STREAK_LEN} tests were below {int(SWITCH_BELOW)}% across conceptual and applied questions. "
                            f"Tier C focuses on hands-on practice."
                        )
                elif c_low_all:
                    switch_target = "B"
                    switch_reason = (
                        f"Your last {STREAK_LEN} tests were below {int(SWITCH_BELOW)}%, mostly in conceptual questions. "
                        f"Tier B has concept-focused videos."
                    )
                elif a_low_all:
                    switch_target = "C"
                    switch_reason = (
                        f"Your last {STREAK_LEN} tests were below {int(SWITCH_BELOW)}%, mostly in applied questions. "
                        f"Tier C has practice-focused videos."
                    )
                elif overall_low_all:
                    if avg_c is not None and avg_a is not None:
                        if avg_c < SWITCH_BELOW and avg_a < SWITCH_BELOW:
                            switch_target = "B" if current_tier != "B" else "C"
                        elif avg_c < SWITCH_BELOW:
                            switch_target = "B"
                        elif avg_a < SWITCH_BELOW:
                            switch_target = "C"
                        else:
                            switch_target = "B" if current_tier != "B" else "C"
                    elif avg_c is not None and avg_c < SWITCH_BELOW:
                        switch_target = "B"
                    elif avg_a is not None and avg_a < SWITCH_BELOW:
                        switch_target = "C"
                    else:
                        switch_target = "B" if current_tier != "B" else "C"
                    focus_label = "conceptual" if switch_target == "B" else "applied"
                    tier_desc = "concept-focused videos" if switch_target == "B" else "practice-focused videos"
                    switch_reason = (
                        f"Your last {STREAK_LEN} tests were below {int(SWITCH_BELOW)}%, mostly in {focus_label} questions. "
                        f"Tier {switch_target} has {tier_desc}."
                    )

                if switch_target and switch_target != current_tier:
                    candidate = {
                        "kind": "switch",
                        "step_number": step,
                        "payload": {
                            "track_id": tid,
                            "from_tier": current_tier,
                            "target_tier": switch_target,
                            "target_tier_label": TIER_LABELS[switch_target],
                            "step_number": step,
                            "topic": topic,
                            "streak_count": STREAK_LEN,
                            "score_percentage": score_pct,
                            "conceptual_pct": conceptual_pct,
                            "applied_pct": applied_pct,
                            "weak_subtopics": weak_subtopics,
                            "reason": switch_reason,
                        },
                    }

            # Priority 2: RETURN — on Tier B/C with EXACTLY STREAK_LEN qualifying attempts post-reset, all >= RETURN_AT_OR_ABOVE
            if "return" in enabled_kinds and candidate is None and current_tier != "A" and len(qualifying) >= STREAK_LEN:
                window = qualifying[:STREAK_LEN]
                if all(float(a["score_percentage"]) >= RETURN_AT_OR_ABOVE for a in window):
                    candidate = {
                        "kind": "return",
                        "step_number": step,
                        "payload": {
                            "track_id": tid,
                            "from_tier": current_tier,
                            "target_tier": "A",
                            "target_tier_label": TIER_LABELS["A"],
                            "step_number": step,
                            "topic": topic,
                            "streak_count": STREAK_LEN,
                            "score_percentage": score_pct,
                            "reason": (
                                f"Your last {STREAK_LEN} tests scored {int(RETURN_AT_OR_ABOVE)}%+ on Tier {current_tier}. "
                                f"Tier A resumes the standard intro track."
                            ),
                        },
                    }

            # Priority 3: RELEARN (single attempt strictly below RELEARN_BELOW)
            if "relearn" in enabled_kinds and candidate is None and score_pct < RELEARN_BELOW:
                sub_note = f" Weak sub-topics: {', '.join(weak_subtopics[:4])}." if weak_subtopics else ""
                candidate = {
                    "kind": "relearn",
                    "step_number": step,
                    "payload": {
                        "track_id": tid,
                        "step_number": step,
                        "topic": topic,
                        "score_percentage": score_pct,
                        "weak_subtopics": weak_subtopics,
                        "reason": (
                            f"You scored {score_pct:.0f}% (below {int(RELEARN_BELOW)}%) on Step {step} ({topic}). "
                            f"Revise these topics before moving ahead.{sub_note}"
                        ),
                    },
                }

            if candidate is None:
                return None

            cand_kind = candidate["kind"]
            cand_prio = KIND_PRIORITY[cand_kind]
            pending = self.get_pending_offers(student_id, track_id=tid)

            # Never create duplicate pending same (student, track, kind), and do not emit lower priority beneath an active higher one
            for p in pending:
                p_kind = p.get("kind", "")
                if p_kind == cand_kind:
                    return None
                if KIND_PRIORITY.get(p_kind, 0) > cand_prio:
                    return None

            # Higher priority expires older lower-priority pending offers (without resetting streak)
            now = _now_iso()
            for p in pending:
                if KIND_PRIORITY.get(p.get("kind", ""), 0) < cand_prio:
                    pid = p["offer_id"]
                    self._offers[pid]["status"] = "expired"
                    self._offers[pid]["resolved_at"] = now
                    video_test_persistence.update_student_offer_status(pid, "expired", now)

            offer_id = f"OFR_{uuid.uuid4().hex[:12].upper()}"
            offer = {
                "offer_id": offer_id,
                "student_id": student_id,
                "track_id": tid,
                "kind": cand_kind,
                "step_number": candidate["step_number"],
                "payload": candidate["payload"],
                "status": "pending",
                "source_attempt_id": att.get("attempt_id"),
                "created_at": now,
                "resolved_at": None,
            }
            self._offers[offer_id] = offer
            self._offers_by_key.setdefault(key, []).insert(0, offer_id)
            video_test_persistence.insert_student_offer(offer)
            return dict(offer)

    def _get_owned_offer(self, student_id: str, offer_id: str) -> Dict[str, Any]:
        off = self._offers.get(offer_id)
        if not off:
            for tid in SUPPORTED_TRACKS:
                self._ensure_loaded(student_id, tid)
            off = self._offers.get(offer_id)
        if not off:
            raise OfferNotFoundError(f"Offer {offer_id} not found")
        if off.get("student_id") != student_id:
            raise OfferForbiddenError("You do not have access to this offer")
        return off

    def _mark_streak_reset(
        self,
        student_id: str,
        track_id: str,
        resolved_at: str,
        submitted_attempts: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        key = self._ensure_loaded(student_id, track_id)
        tid = key[1]
        self._tiers[key]["streak_reset_at"] = resolved_at
        if submitted_attempts:
            seen = self._pre_reset_attempt_ids.setdefault(key, set())
            for a in submitted_attempts:
                _, a_dom = self._attempt_step_and_domain(a)
                if a.get("status") == "submitted" and a.get("attempt_id") and a_dom == tid:
                    seen.add(a["attempt_id"])
        video_test_persistence.upsert_student_tier(
            student_id=student_id,
            tier=self._tiers[key]["tier"],
            streak_reset_at=resolved_at,
            track_id=tid,
        )

    @staticmethod
    def _rebuild_plan_non_fatal(student_id: str, trigger: str, reason: str) -> None:
        try:
            from app.services.onboarding_service import onboarding_service
            from app.services.plan_service import plan_service

            if student_id not in onboarding_service.students or student_id not in onboarding_service.goals:
                return
            plan_service.create_or_update_plan(
                student_id,
                trigger=trigger,
                reasons=[reason],
            )
        except Exception as exc:
            logger.warning("Non-fatal error updating plan after adaptive action for %s: %s", student_id, exc)

    def accept_offer(
        self,
        student_id: str,
        offer_id: str,
        submitted_attempts: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            off = self._get_owned_offer(student_id, offer_id)
            if off.get("status") != "pending":
                raise OfferConflictError(f"Offer {offer_id} is already {off.get('status')}")
            tid = self._norm_track(off.get("track_id") or (off.get("payload") or {}).get("track_id"))
            key = self._ensure_loaded(student_id, tid)
            tlabel = TRACK_DISPLAY_NAMES.get(tid, tid.upper())

            now = _now_iso()
            off["status"] = "accepted"
            off["resolved_at"] = now
            video_test_persistence.update_student_offer_status(offer_id, "accepted", now)

            kind = off["kind"]
            payload = off.get("payload") or {}
            msg = ""
            plan_reason = ""

            if kind in ("switch", "return"):
                target_tier = payload.get("target_tier") or "A"
                if target_tier not in VALID_TIERS:
                    target_tier = "A"
                self._tiers[key]["tier"] = target_tier
                msg = (
                    f"Switched upcoming {tlabel} steps to {TIER_LABELS[target_tier]}."
                    if kind == "switch"
                    else f"Returned upcoming {tlabel} steps to {TIER_LABELS['A']}."
                )
                plan_reason = msg
            elif kind == "relearn":
                step_num = int(off.get("step_number") or payload.get("step_number") or 1)
                weak = list(payload.get("weak_subtopics") or [])
                rev = {
                    "student_id": student_id,
                    "track_id": tid,
                    "step_number": step_num,
                    "status": "active",
                    "weak_subtopics": weak,
                    "source_offer_id": offer_id,
                    "updated_at": now,
                }
                self._revisions_by_key.setdefault(key, {})[step_num] = rev
                video_test_persistence.upsert_student_revision(
                    student_id=student_id,
                    step_number=step_num,
                    status="active",
                    weak_subtopics=weak,
                    source_offer_id=offer_id,
                    track_id=tid,
                )
                msg = f"Step {step_num} marked for Revision; later steps placed On hold until you finish revising."
                plan_reason = msg

            self._mark_streak_reset(student_id, tid, now, submitted_attempts=submitted_attempts)

        self._rebuild_plan_non_fatal(student_id, f"adaptive:{kind}_accepted", plan_reason)
        state = self.get_adaptive_state(student_id, submitted_attempts=submitted_attempts, track_id=tid)
        return {
            "offer": dict(off),
            "track_id": tid,
            "tier": state["tier"],
            "tier_label": state["tier_label"],
            "active_revision": state["active_revision"],
            "streak_count": state["streak_count"],
            "message": msg,
        }

    def decline_offer(
        self,
        student_id: str,
        offer_id: str,
        submitted_attempts: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            off = self._get_owned_offer(student_id, offer_id)
            if off.get("status") != "pending":
                raise OfferConflictError(f"Offer {offer_id} is already {off.get('status')}")
            tid = self._norm_track(off.get("track_id") or (off.get("payload") or {}).get("track_id"))

            now = _now_iso()
            off["status"] = "declined"
            off["resolved_at"] = now
            video_test_persistence.update_student_offer_status(offer_id, "declined", now)
            self._mark_streak_reset(student_id, tid, now, submitted_attempts=submitted_attempts)

        state = self.get_adaptive_state(student_id, submitted_attempts=submitted_attempts, track_id=tid)
        return {
            "offer": dict(off),
            "track_id": tid,
            "tier": state["tier"],
            "tier_label": state["tier_label"],
            "active_revision": state["active_revision"],
            "streak_count": state["streak_count"],
            "message": "Offer declined. Continuing on your current roadmap.",
        }

    def complete_revision(
        self,
        student_id: str,
        step_number: Optional[int] = None,
        action: str = "done_revising",
        submitted_attempts: Optional[List[Dict[str, Any]]] = None,
        track_id: str = "sde",
    ) -> Dict[str, Any]:
        """Lift an active step revision ('Done revising, continue' / 'Move ahead') on `track_id`."""
        with self._lock:
            key = self._ensure_loaded(student_id, track_id)
            tid = key[1]
            revs = self._revisions_by_key.get(key, {})
            if step_number is not None:
                rev = revs.get(int(step_number))
                if not rev or rev.get("status") != "active":
                    raise RevisionNotFoundError(f"No active revision found for step {step_number}")
            else:
                active = [r for r in revs.values() if r.get("status") == "active"]
                if not active:
                    raise RevisionNotFoundError("No active revision to complete")
                active.sort(key=lambda r: int(r["step_number"]))
                rev = active[0]

            now = _now_iso()
            rev["status"] = "done"
            rev["updated_at"] = now
            snum = int(rev["step_number"])
            video_test_persistence.upsert_student_revision(
                student_id=student_id,
                step_number=snum,
                status="done",
                weak_subtopics=rev.get("weak_subtopics", []),
                source_offer_id=rev.get("source_offer_id"),
                track_id=tid,
            )

        msg = (
            f"Completed revision for Step {snum}; later steps are unlocked."
            if action != "move_ahead"
            else f"Moved ahead past Step {snum} revision; later steps are unlocked."
        )
        self._rebuild_plan_non_fatal(student_id, "adaptive:revision_done", msg)
        state = self.get_adaptive_state(student_id, submitted_attempts=submitted_attempts, track_id=tid)
        return {
            "revision": dict(rev),
            "track_id": tid,
            "tier": state["tier"],
            "tier_label": state["tier_label"],
            "active_revision": state["active_revision"],
            "message": msg,
        }


adaptive_routing_service = AdaptiveRoutingService()
