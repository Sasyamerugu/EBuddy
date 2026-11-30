import os
import csv
import json
from typing import List, Dict, Any, Optional, Tuple
from app.contracts.kb import Exercise
from app.engine.interfaces import IAdaptiveDiagnostic

def _load_default_item_bank(csv_path: Optional[str] = None) -> List[Exercise]:
    if not csv_path or not os.path.exists(csv_path):
        return []
    items = []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            opts_raw = r.get("options")
            options_list = []
            if opts_raw:
                try:
                    parsed = json.loads(opts_raw)
                    if isinstance(parsed, dict):
                        options_list = [f"{k}: {v}" for k, v in parsed.items()]
                    elif isinstance(parsed, list):
                        options_list = parsed
                except Exception:
                    options_list = [opts_raw]

            ans_raw = r.get("answer_key")
            correct_ans = ""
            if ans_raw:
                try:
                    parsed_ans = json.loads(ans_raw)
                    opt_letter = parsed_ans.get("correct_option", "")
                    # Match full option text if available
                    for opt in options_list:
                        if opt.startswith(f"{opt_letter}:"):
                            correct_ans = opt
                            break
                    if not correct_ans:
                        correct_ans = opt_letter
                except Exception:
                    correct_ans = ans_raw

            diff_num = float(r.get("difficulty", 2))
            diff_score = diff_num * 20.0

            items.append(Exercise(
                exercise_id=r["exercise_id"],
                skill_id=r["skill_id"],
                title=f"Question {r['exercise_id']}",
                question_text=r["prompt"],
                exercise_type="mcq" if r.get("kind") == "mcq" else "numeric",
                options=options_list,
                correct_answer=correct_ans,
                difficulty_0_100=diff_score,
                status=r.get("status", "draft_for_review"),
                source_id="AI_DRAFT",
                verified=False
            ))
    return items

class AdaptiveDiagnostic(IAdaptiveDiagnostic):
    """
    Adaptive Diagnostic Engine.
    Rules:
    1. Starts at medium difficulty (50.0).
    2. Raises difficulty (+15.0) after a correct answer; lowers difficulty (-15.0) after an incorrect answer.
    3. Requires a minimum of 5 items and terminates at a maximum of 8 items.
    4. Stops early between 5-8 items once ability estimation confidence reaches threshold (>= 0.85).
    """
    def __init__(
        self,
        item_bank: Optional[List[Exercise]] = None,
        min_items: int = 5,
        max_items: int = 8,
        confidence_threshold: float = 0.85,
        seed_dir: Optional[str] = None
    ):
        if item_bank is not None:
            self.item_bank = item_bank
        else:
            self.item_bank = []
        self.min_items = min_items
        self.max_items = max_items
        self.confidence_threshold = confidence_threshold

    def compute_running_ability(self, answers: List[Dict[str, Any]]) -> float:
        """
        Computes running ability estimate with CAT step adjustments.
        Initial baseline: 50.0.
        Each step size: 25.0 / (1.0 + 0.25 * k).
        Bounded within [10.0, 95.0].
        """
        theta = 50.0
        for k, a in enumerate(answers, 1):
            step = 25.0 / (1.0 + 0.25 * k)
            if a.get("is_correct"):
                theta = min(95.0, theta + step)
            else:
                theta = max(10.0, theta - step)
        return round(theta, 2)

    def estimate_ability_and_confidence(self, previous_answers: List[Dict[str, Any]]) -> Tuple[float, float]:
        if not previous_answers:
            return 50.0, 0.0

        n = len(previous_answers)
        current_ability = self.compute_running_ability(previous_answers)

        if n < 3:
            return current_ability, round(min(0.80, 0.30 + n * 0.15), 2)

        # Compute spread (range) across the last 3 running theta ability estimates
        theta_n = current_ability
        theta_n_minus_1 = self.compute_running_ability(previous_answers[:-1])
        theta_n_minus_2 = self.compute_running_ability(previous_answers[:-2])

        last_3 = [theta_n, theta_n_minus_1, theta_n_minus_2]
        spread = max(last_3) - min(last_3)

        # Confidence is derived strictly from the spread of the last 3 theta values
        # spread <= 4.0 yields confidence >= 0.84 (converged); higher spread reduces confidence
        confidence = max(0.20, min(0.95, 1.0 - (spread / 25.0)))

        return current_ability, round(confidence, 2)

    def select_next_item(
        self,
        candidate_skills: List[str],
        previous_answers: List[Dict[str, Any]]
    ) -> Optional[Exercise]:
        if self.is_complete(previous_answers):
            return None

        asked_exercise_ids = {a["exercise_id"] for a in previous_answers}

        if not previous_answers:
            target_diff = 50.0
        else:
            last_ans = previous_answers[-1]
            last_diff = float(last_ans.get("difficulty", 50.0))
            if last_ans.get("is_correct"):
                target_diff = min(95.0, last_diff + 15.0)
            else:
                target_diff = max(15.0, last_diff - 15.0)

        best_item = None
        best_diff_gap = 999.0

        for ex in self.item_bank:
            if ex.exercise_id not in asked_exercise_ids and ex.skill_id in candidate_skills:
                gap = abs(ex.difficulty_0_100 - target_diff)
                if gap < best_diff_gap:
                    best_diff_gap = gap
                    best_item = ex

        return best_item

    def is_complete(self, previous_answers: List[Dict[str, Any]]) -> bool:
        n = len(previous_answers)
        if n < self.min_items:
            return False
        if n >= self.max_items:
            return True

        # Stop rule: stop when n >= 5 and the range (spread) of the last 3 theta values <= 4.0
        theta_n = self.compute_running_ability(previous_answers)
        theta_n_minus_1 = self.compute_running_ability(previous_answers[:-1])
        theta_n_minus_2 = self.compute_running_ability(previous_answers[:-2])

        last_3 = [theta_n, theta_n_minus_1, theta_n_minus_2]
        spread = max(last_3) - min(last_3)

        return spread <= 4.0

    def verify_question(self, question: Exercise) -> Dict[str, Any]:
        """
        Validates generated or bank question against curriculum and assessment constraints.
        Fails if skill_id is missing, options are malformed, or answer key doesn't match options.
        """
        errors = []
        if not question.skill_id or not question.skill_id.startswith("SKILL_"):
            errors.append(f"Invalid skill_id '{question.skill_id}'. Must start with 'SKILL_'.")
        if not question.question_text or len(question.question_text.strip()) < 15:
            errors.append("Question prompt is too short (< 15 characters) or empty.")
        if not question.options or len(question.options) < 2:
            errors.append("Question must have at least 2 selectable options.")
        if question.correct_answer:
            matches_option = any(
                question.correct_answer.strip().lower() == opt.strip().lower() 
                or opt.strip().startswith(question.correct_answer[:2]) 
                for opt in (question.options or [])
            )
            if not matches_option:
                errors.append(f"Correct answer '{question.correct_answer}' does not match any provided option.")
        else:
            errors.append("Question is missing correct_answer.")

        return {
            "is_valid": len(errors) == 0,
            "errors": errors
        }
