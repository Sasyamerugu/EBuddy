"""
Grader task for deterministic evaluation of MCQ/numeric questions and LLM evaluation for open-ended tasks.
"""

from typing import Dict, Any, Optional, List, Set
from app.contracts.kb import Exercise
from app.llm.client import llm_client


class EmptyAnswerError(Exception):
    """Raised when an answer is empty or whitespace-only."""
    def __init__(self, message: str = "empty_answer"):
        super().__init__(message)
        self.status_code = 422
        self.detail = message


def check_mcq_answer(correct_answer: str, given_answer: str, options: Optional[List[str]] = None) -> bool:
    """
    Strict MCQ matching:
    Accepts ONLY:
    (a) The option key ("A"/"a", or "A:" / "A)")
    (b) The exact full option text, or the option text without its key, after whitespace/case normalization.
    """
    given_clean = given_answer.strip().lower()
    if not given_clean:
        return False

    corr_clean = (correct_answer or "").strip().lower()
    corr_key = ""
    corr_text = ""

    if ":" in corr_clean:
        k, t = corr_clean.split(":", 1)
        corr_key = k.strip()
        corr_text = t.strip()
    elif ")" in corr_clean:
        k, t = corr_clean.split(")", 1)
        corr_key = k.strip()
        corr_text = t.strip()
    elif len(corr_clean) <= 2:
        corr_key = corr_clean
    else:
        corr_text = corr_clean

    if options:
        for opt in options:
            opt_lower = opt.strip().lower()
            opt_key = ""
            opt_text = ""
            if ":" in opt_lower:
                k, t = opt_lower.split(":", 1)
                opt_key, opt_text = k.strip(), t.strip()
            elif ")" in opt_lower:
                k, t = opt_lower.split(")", 1)
                opt_key, opt_text = k.strip(), t.strip()

            if (corr_key and opt_key == corr_key) or (corr_text and opt_text == corr_text) or opt_lower == corr_clean:
                corr_key = opt_key
                corr_text = opt_text
                break

    accepted: Set[str] = set()
    if corr_key:
        accepted.add(corr_key)
        accepted.add(f"{corr_key}:")
        accepted.add(f"{corr_key})")
    if corr_key and corr_text:
        accepted.add(f"{corr_key}: {corr_text}")
        accepted.add(f"{corr_key}:{corr_text}")
        accepted.add(f"{corr_key}) {corr_text}")
        accepted.add(f"{corr_key}){corr_text}")
    elif corr_clean:
        accepted.add(corr_clean)
    if corr_text:
        accepted.add(corr_text)

    return given_clean in accepted


class Grader:
    def grade_answer(self, exercise: Exercise, student_answer: str) -> Dict[str, Any]:
        if student_answer is None or not str(student_answer).strip():
            raise EmptyAnswerError("empty_answer")

        given = str(student_answer).strip().lower()
        correct = (exercise.correct_answer or "").strip().lower()

        # Strict deterministic evaluation for MCQ
        if exercise.exercise_type == "mcq":
            is_correct = check_mcq_answer(exercise.correct_answer, student_answer, exercise.options)
            score = 100.0 if is_correct else 0.0
            return {
                "score": score,
                "is_correct": is_correct,
                "feedback": "Correct answer!" if is_correct else f"Incorrect. The correct option is: {exercise.correct_answer}"
            }

        # Deterministic evaluation for Numeric with tolerance
        if exercise.exercise_type == "numeric":
            try:
                val_given = float(given)
                val_correct = float(correct)
                # Numerical tolerance logic: within 0.20 absolute or 1% relative
                is_correct = (abs(val_given - val_correct) <= max(0.20, 0.01 * abs(val_correct))) or (given == correct)
            except (ValueError, TypeError):
                is_correct = (given == correct)
            score = 100.0 if is_correct else 0.0
            return {
                "score": score,
                "is_correct": is_correct,
                "feedback": "Correct answer!" if is_correct else f"Incorrect. The correct value is: {exercise.correct_answer}"
            }

        # Subjective / Short-answer evaluation via LLM
        prompt = (
            f"Grader Task.\n"
            f"Question: {exercise.question_text}\n"
            f"Reference Solution: {exercise.correct_answer}\n"
            f"Student Answer: {student_answer}\n"
            f"Return JSON with 'score' (0-100), 'is_correct' (bool), and 'feedback'."
        )
        res = llm_client.generate(prompt, schema={"type": "object"}, purpose="grader")
        return {
            "score": float(res.get("score", 70.0)),
            "is_correct": bool(res.get("is_correct", True)),
            "feedback": res.get("feedback", "Good effort. Review core principles.")
        }
