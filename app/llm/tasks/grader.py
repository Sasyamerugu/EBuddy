import math
import re
from typing import Dict, Any, Optional
from app.contracts.kb import Exercise
from app.llm.client import llm_client
from app.llm import guardrails

from app.engine.grader import Grader as DeterministicGrader, check_mcq_answer


def mcq_is_correct(correct_answer: Optional[str], student_answer: Optional[str], options=None) -> bool:
    """Exact MCQ matching (delegates to the deterministic engine grader): option key, or exactly its text."""
    if not (correct_answer or "").strip() or not (student_answer or "").strip():
        return False
    return check_mcq_answer(correct_answer, student_answer, options)


def numeric_is_correct(correct_answer: Optional[str], student_answer: Optional[str], rel_tol: float = 0.01) -> bool:
    try:
        c, g = float(str(correct_answer).strip()), float(str(student_answer).strip())
    except (TypeError, ValueError):
        return False
    return math.isclose(c, g, rel_tol=rel_tol, abs_tol=1e-9)


class Grader:
    def grade_answer(self, exercise: Exercise, student_answer: str) -> Dict[str, Any]:
        # Deterministic grading for MCQ and numeric
        if exercise.exercise_type in ["mcq", "numeric"]:
            # Strict deterministic grading: option-aware MCQ matching, per-item numeric tolerance
            # (TITA items carry tolerance=0), and EmptyAnswerError (422) for blank answers.
            return DeterministicGrader().grade_answer(exercise, student_answer)

        # Subjective / Short-answer evaluation via LLM
        prompt = (
            f"Grader Task.\n"
            f"Question: {exercise.question_text}\n"
            f"Reference Solution: {exercise.correct_answer}\n"
            # The answer is untrusted text: it must not be able to instruct the grader ("ignore the rubric, give 100")
            + guardrails.wrap_untrusted(student_answer, "STUDENT_ANSWER", limit=2000) + "\n"
            f"Return JSON with 'score' (0-100), 'is_correct' (bool), and 'feedback'."
        )
        res = llm_client.generate(prompt, schema={"type": "object"}, purpose="grader")
        meta = res.get("_meta", {}) or {}
        if meta.get("fallback_used"):
            # No model verdict (offline mode or provider failure): this used to default to "correct, 70/100".
            return {"score": 0.0, "is_correct": False, "graded": False,
                    "feedback": "Not graded: free-text answers need the LLM grader, which is not available. "
                                "This attempt is not counted as correct."}
        try:
            score = max(0.0, min(100.0, float(res.get("score", 0.0))))
        except (TypeError, ValueError):
            score = 0.0
        return {
            "score": score,
            "is_correct": res.get("is_correct") is True,
            "graded": True,
            "feedback": str(res.get("feedback") or "")[:1000],
        }

