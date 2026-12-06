"""
API v2 endpoints for video-wise MCQ tests, attempts, autosave, grading, and review.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.deps import require_existing_student
from app.kb.track_repo import track_repo
from app.services.onboarding_service import onboarding_service
from app.services.adaptive_routing_service import (
    OfferConflictError,
    OfferForbiddenError,
    OfferNotFoundError,
    RevisionNotFoundError,
    adaptive_routing_service,
)
from app.services.video_test_service import (
    AttemptConflictError,
    AttemptForbiddenError,
    AttemptNotFoundError,
    InvalidQuestionOrOptionError,
    VideoTestNotFoundError,
    video_test_service,
)

router = APIRouter(
    prefix="/api/v2",
    tags=["Video MCQ Tests"],
    dependencies=[Depends(require_existing_student)],
)

# Sliding-window rate limit for grading/submit endpoint (per student)
SUBMIT_RATE_LIMIT = 30
SUBMIT_RATE_WINDOW_SEC = 60.0
_submit_timestamps: Dict[str, Deque[float]] = defaultdict(deque)
_rate_lock = threading.Lock()


def _enforce_submit_rate_limit(student_id: str) -> None:
    now = time.monotonic()
    with _rate_lock:
        dq = _submit_timestamps[student_id]
        while dq and now - dq[0] > SUBMIT_RATE_WINDOW_SEC:
            dq.popleft()
        if len(dq) >= SUBMIT_RATE_LIMIT:
            raise HTTPException(
                status_code=429,
                detail="Too many test submissions in a short window. Please wait a moment and try again.",
            )
        dq.append(now)


class StartAttemptRequest(BaseModel):
    force_new: bool = Field(default=False, description="Start a fresh attempt even if an in-progress attempt exists.")


class SaveAnswerRequest(BaseModel):
    question_id: str = Field(..., min_length=1, max_length=100)
    selected_option_id: Optional[str] = Field(default=None, max_length=120)
    marked_for_review: bool = Field(default=False)


class SubmitAttemptRequest(BaseModel):
    time_taken_seconds: Optional[int] = Field(default=0, ge=0, le=86400)
    answers_snapshot: Optional[Dict[str, Optional[str]]] = Field(default=None)


class CompleteRevisionRequest(BaseModel):
    step_number: Optional[int] = Field(default=None, ge=1, le=50)
    action: str = Field(default="done_revising", max_length=30)
    track_id: Optional[str] = Field(default=None, max_length=20)


def _handle_service_error(exc: Exception) -> HTTPException:
    if isinstance(exc, (AttemptForbiddenError, OfferForbiddenError)):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, (VideoTestNotFoundError, AttemptNotFoundError, OfferNotFoundError, RevisionNotFoundError)):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, (AttemptConflictError, OfferConflictError)):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, InvalidQuestionOrOptionError):
        return HTTPException(status_code=422, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


def _resolve_track_domain(student_id: str, domain: Optional[str]) -> str:
    if domain and domain.strip().lower() not in ("", "auto"):
        return domain.strip().lower()
    goal = onboarding_service.goals.get(student_id)
    tid = track_repo.track_id_for_goal(goal.goal_id) if goal else None
    return tid or "sde"


@router.get("/students/{student_id}/videos/tests")
async def list_video_tests(
    student_id: str,
    domain: Optional[str] = Query(default=None, max_length=50),
    phase_id: Optional[str] = Query(default=None, max_length=100),
):
    """List video-wise tests with the student's best/latest score and active attempt status."""
    resolved = _resolve_track_domain(student_id, domain)
    if resolved == "startup":
        return {"student_id": student_id, "domain": resolved, "tests": []}
    tests = video_test_service.list_tests_for_student(student_id, domain=resolved, phase_id=phase_id)
    return {"student_id": student_id, "domain": resolved, "tests": tests}


@router.get("/students/{student_id}/videos/{video_id}/test")
async def get_video_test(student_id: str, video_id: str):
    """Fetch per-video test overview and past attempt summary (no correct answers/explanations exposed)."""
    try:
        return video_test_service.get_test_for_video(student_id, video_id)
    except Exception as exc:
        raise _handle_service_error(exc)


@router.get("/students/{student_id}/videos/{video_id}/attempts")
async def list_video_attempts(student_id: str, video_id: str):
    """List a student's past attempts for a specific video with best and latest score."""
    return video_test_service.list_attempts_for_video(student_id, video_id)


@router.post("/students/{student_id}/videos/{video_id}/attempts")
async def start_or_resume_video_attempt(
    student_id: str,
    video_id: str,
    body: Optional[StartAttemptRequest] = None,
):
    """Start a newly shuffled test attempt or resume an existing in-progress attempt."""
    try:
        req = body or StartAttemptRequest()
        return video_test_service.start_or_resume_attempt(
            student_id,
            video_id,
            force_new=req.force_new,
        )
    except Exception as exc:
        raise _handle_service_error(exc)


@router.put("/students/{student_id}/video-test-attempts/{attempt_id}/answer")
async def save_video_test_answer(student_id: str, attempt_id: str, body: SaveAnswerRequest):
    """Autosave an option selection and/or mark-for-review flag inside an active attempt."""
    try:
        return video_test_service.save_answer(
            student_id,
            attempt_id,
            question_id=body.question_id,
            selected_option_id=body.selected_option_id,
            marked_for_review=body.marked_for_review,
        )
    except Exception as exc:
        raise _handle_service_error(exc)


@router.post("/students/{student_id}/video-test-attempts/{attempt_id}/submit")
async def submit_video_test_attempt(
    student_id: str,
    attempt_id: str,
    body: Optional[SubmitAttemptRequest] = None,
):
    """Grade attempt strictly server-side (idempotent on re-submission) and update skill evidence."""
    _enforce_submit_rate_limit(student_id)
    try:
        req = body or SubmitAttemptRequest()
        return video_test_service.submit_attempt(
            student_id,
            attempt_id,
            time_taken_seconds=req.time_taken_seconds,
            answers_snapshot=req.answers_snapshot,
        )
    except Exception as exc:
        raise _handle_service_error(exc)


@router.get("/students/{student_id}/video-test-attempts/{attempt_id}/review")
async def get_video_test_attempt_review(student_id: str, attempt_id: str):
    """Retrieve complete post-submission review with explanations, concept breakdown, and citations."""
    try:
        return video_test_service.get_attempt_review(student_id, attempt_id)
    except Exception as exc:
        raise _handle_service_error(exc)


@router.get("/students/{student_id}/adaptive-state")
async def get_student_adaptive_state(
    student_id: str,
    track_id: Optional[str] = Query(default=None, max_length=20),
):
    """Return current track-scoped adaptive routing tier, active revision, pending offers, and streak."""
    try:
        tid = _resolve_track_domain(student_id, track_id)
        if tid not in ("sde", "da", "upsc", "hs_ee", "hs_mme"):
            return {
                "student_id": student_id,
                "track_id": tid,
                "is_tiered": False,
                "enabled_offer_kinds": [],
                "tier": None,
                "tier_label": None,
                "tier_meaning": None,
                "streak_count": 0,
                "streak_target": 0,
                "streak_reset_at": None,
                "pending_offer": None,
                "pending_offers": [],
                "active_revision": None,
                "revisions": [],
            }
        atts = video_test_service.get_student_attempts_snapshot(student_id)
        return adaptive_routing_service.get_adaptive_state(student_id, submitted_attempts=atts, track_id=tid)
    except Exception as exc:
        raise _handle_service_error(exc)


@router.get("/students/{student_id}/offers")
async def list_student_offers(
    student_id: str,
    track_id: Optional[str] = Query(default=None, max_length=20),
):
    """List pending and historical track adaptive routing offers for a student."""
    try:
        tid = _resolve_track_domain(student_id, track_id)
        if tid not in ("sde", "da", "upsc", "hs_ee", "hs_mme"):
            return {"student_id": student_id, "track_id": tid, "offers": [], "pending_offers": []}
        offers = adaptive_routing_service.list_offers(student_id, track_id=tid)
        pending = [o for o in offers if o.get("status") == "pending"]
        return {"student_id": student_id, "track_id": tid, "offers": offers, "pending_offers": pending}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.post("/students/{student_id}/offers/{offer_id}/accept")
async def accept_student_offer(student_id: str, offer_id: str):
    """Accept a pending SWITCH, RETURN, or RELEARN offer and update tier/revision/roadmap."""
    try:
        atts = video_test_service.get_student_attempts_snapshot(student_id)
        return adaptive_routing_service.accept_offer(student_id, offer_id, submitted_attempts=atts)
    except Exception as exc:
        raise _handle_service_error(exc)


@router.post("/students/{student_id}/offers/{offer_id}/decline")
async def decline_student_offer(student_id: str, offer_id: str):
    """Decline a pending offer, reset streak, and stay on the current roadmap."""
    try:
        atts = video_test_service.get_student_attempts_snapshot(student_id)
        return adaptive_routing_service.decline_offer(student_id, offer_id, submitted_attempts=atts)
    except Exception as exc:
        raise _handle_service_error(exc)


@router.post("/students/{student_id}/revision/complete")
async def complete_student_revision(
    student_id: str,
    body: Optional[CompleteRevisionRequest] = None,
):
    """Lift active step revision ('Done revising, continue' or 'Move ahead') and unhold later steps."""
    try:
        req = body or CompleteRevisionRequest()
        tid = _resolve_track_domain(student_id, req.track_id)
        atts = video_test_service.get_student_attempts_snapshot(student_id)
        return adaptive_routing_service.complete_revision(
            student_id,
            step_number=req.step_number,
            action=req.action,
            submitted_attempts=atts,
            track_id=tid,
        )
    except Exception as exc:
        raise _handle_service_error(exc)
