"""Core to MBA quizzes: start, submit, review and history. Solutions are returned only after submit."""
import logging
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import require_existing_student
from app.db import persistence
from app.engine.mba_quiz import QuizError, QuizForbidden, QuizNotFound, mba_quiz_engine
from app.services.diagnostic_service import diagnostic_service

logger = logging.getLogger("ebuddy.mba_quiz")
router = APIRouter(prefix="/api/mba/quiz", tags=["Core to MBA quizzes"], dependencies=[Depends(require_existing_student)])


class SubmitRequest(BaseModel):
    answers: Dict[str, str] = Field(default_factory=dict, max_length=60)


def _errors(exc: Exception) -> HTTPException:
    if isinstance(exc, QuizNotFound):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, QuizForbidden):
        return HTTPException(status_code=403, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


def _record_evidence(student_id: str, result: dict) -> None:
    """Each section's share of correct answers becomes one piece of evidence, so progress and plans can use quiz results later.

    Tier 'medium': the questions are not yet reviewed. The note does not start with 'Diagnostic item', so the
    evaluator counts it as a timed topic test.
    """
    for skill_id, (right, total) in result["skill_tallies"].items():
        if total <= 0:
            continue
        pct = round(100.0 * right / total, 2)
        notes = f"MBA quiz {result['title']} ({result['attempt_id']}) - {right}/{total} ({round(pct)}%)"
        try:
            db_id = persistence.insert_evidence(student_id=student_id, skill_id=skill_id, source_type="topic_test",
                                                score=pct, tier="medium", notes=notes)
            diagnostic_service.add_evidence(student_id, skill_id, "topic_test", pct, notes=notes, reliability_tier="medium",
                                            evidence_id=f"EV_DB_{db_id}" if db_id else None)
        except Exception:
            logger.exception("Could not record MBA quiz evidence for %s", student_id)


@router.get("/{student_id}")
def list_quizzes(student_id: str):
    return mba_quiz_engine.list_quizzes(student_id)


@router.get("/{student_id}/history")
def quiz_history(student_id: str):
    return mba_quiz_engine.history(student_id)


@router.post("/{student_id}/{quiz_id}/start")
def start_quiz(student_id: str, quiz_id: str):
    try:
        return mba_quiz_engine.start(student_id, quiz_id)
    except (QuizNotFound, QuizError) as exc:
        raise _errors(exc)


@router.get("/{student_id}/attempts/{attempt_id}")
def get_attempt(student_id: str, attempt_id: str):
    try:
        return mba_quiz_engine.get_attempt(student_id, attempt_id)
    except (QuizNotFound, QuizForbidden) as exc:
        raise _errors(exc)


@router.post("/{student_id}/attempts/{attempt_id}/submit")
def submit_attempt(student_id: str, attempt_id: str, body: SubmitRequest):
    try:
        first_time = mba_quiz_engine.attempts.get(attempt_id, {}).get("submitted_at") is None
        result = mba_quiz_engine.submit(student_id, attempt_id, body.answers)
    except (QuizNotFound, QuizForbidden, QuizError) as exc:
        raise _errors(exc)
    if first_time:
        _record_evidence(student_id, result)
    return result
