# Adaptive Diagnostic Specification & Selection Rules

## 1. Candidate Skill Resolution
- **Goal-Derived Candidate Skills**: The candidate skills for an adaptive diagnostic assessment are dynamically resolved from the target goal's required skills (`kb.goal_skill_requirement`, matching `app/services/plan_service.py:33` and `app/engine/gaps.py:26`).
- **Unasked Item Restriction**: Candidate skills are strictly restricted to skills that possess at least one unasked item in the question bank (`kb.exercise`).
- **Empty Item Bank Handling**: If none of the goal's required skills possess items in the pool, `start` immediately completes with `status = "completed"`, `question = null`, `completion_reason = "item_pool_exhausted"`, and `skills_without_items = [...]`.

## 2. Deterministic Next-Item Selection Rule
Selection is strictly deterministic without random numbers or Python object `hash()`:
1. **Skill Selection**: Select the candidate skill with the **fewest answered items** in the active session. If there is a tie, select the skill with the **lowest current confidence** in the student's calibrated skill state.
2. **Item Selection within Skill**: Among unasked items for the chosen skill, select the item whose `difficulty_0_100` is closest to the student's current running ability estimate $\theta$.
3. **Deterministic Final Tie-Break**: If multiple items share identical difficulty gaps, break ties by selecting the lowest hexadecimal digest of:
   $$\text{sha256}(f"{session\_id}:{exercise\_id}")$$

## 3. Active Evaluation vs. Review After Completion
- While active, responses never leak correct options, solutions, or explanations. Feedback is strictly `"Correct"` or `"Incorrect"`.
- `GET /api/diagnostic/{session_id}/review?student_id=...`:
  - Returns HTTP 409 `session_not_active` unless `status == "completed"`.
  - Returns HTTP 404 if `student_id` does not match session ownership.
  - Upon completion, returns per-item review records and skill summaries.
