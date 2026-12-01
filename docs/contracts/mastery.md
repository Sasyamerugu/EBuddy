# Student Mastery Contract Specification

## 1. Canonical Endpoints & Routes

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/student/{student_id}/mastery` | Returns overall mastery evaluation and per-skill mastery breakdown derived dynamically from persisted evidence. |

---

## 2. Request & Response Shapes

### 2.1. `GET /api/student/{student_id}/mastery`

- **Path Parameter:** `student_id` (string)
- **Response Shape:**
  ```json
  {
    "student_id": "CONF_STU_EE_POWER_01",
    "goal_id": "GOAL_EE_CORE_POWER",
    "status": "completed | in_progress",
    "demonstrated_proficiency": true,
    "is_completed": true,
    "metrics": {
      "average_score": 85.0,
      "threshold_score": 75.0,
      "completed_projects": 1,
      "required_projects": 1,
      "completed_assessments": 2,
      "required_assessments": 2
    },
    "evidence_count": 3,
    "skills": [
      {
        "skill_id": "SKILL_POWER_SYSTEMS",
        "skill_name": "Power System Analysis",
        "estimated_level": 82.5,
        "confidence": 0.45,
        "evidence_count": 2,
        "last_updated": "2026-11-30T21:40:00Z"
      }
    ]
  }
  ```

---

## 3. Completion & Assessment Semantics

1. **Definition of `completed` (`status == "completed"` and `is_completed == true`):**
   Mastery is marked `completed` (and `demonstrated_proficiency = true`) if and only if **all** mastery thresholds are met:
   - `average_score >= threshold_score` (default `75.0`, computed over objective evidence excluding `self_declaration` and `course_grade`), **AND**
   - `completed_assessments >= required_assessments` (default `2`), **AND**
   - `completed_projects >= required_projects` (default `1`, where a project milestone is `source_type == 'exercise'` with `score >= 70.0`).
   Otherwise, `status = "in_progress"` and `is_completed = false`. Merely answering questions (even wrong answers) does **not** mark mastery as `completed`.

2. **What Counts as an Assessment (`completed_assessments`):**
   Every evidence item whose `source_type` is an objective evaluated assessment:
   `diagnostic`, `quiz`, `topic_test`, `full_mock`, or `official_gate`.

---

## 4. Single Evidence Model, Source Types & Determinism Guarantees

1. **Single Evidence Table (`student.evidence`):**
   All student evidence is persisted in the single PostgreSQL table `student.evidence`, indexed by `UNIQUE(source_type, source_ref)` for strict idempotency. Legacy unused tables (`student.skill_evidence`, `student.skill_state`) have been removed.

2. **Aligned `source_type` Values (Single Source of Truth):**
   The `student.evidence` `CHECK` constraint matches the exact keys of `SOURCE_WEIGHTS` in `app/engine/skill_state.py`:
   - `official_gate` (`1.0`)
   - `full_mock` (`0.9`)
   - `topic_test` (`0.8`)
   - `course_grade` (`0.7`)
   - `quiz` (`0.7`)
   - `diagnostic` (`0.7`)
   - `exercise` (`0.6`)
   - `self_declaration` (`0.2`, hard rule: `self_declaration`-only skills cap `estimated_level <= 40.0` and `confidence = 0.20`)

3. **Derived on Read via `mastery_service.get_skill_states(student_id)`:**
   Skill states (`estimated_level`, `confidence`, `last_updated`) are never stored in memory across requests. They are derived dynamically on read from `EvidenceRepository` via `SkillStateUpdater`, ensuring all planners, advisors, and API endpoints see identical state across restarts.

4. **Deterministic `last_updated`:**
   For each skill, `last_updated` equals the latest `observed_at` timestamp among that skill's evidence rows (never wall-clock read time). Two reads with no intervening evidence produce byte-identical JSON.

5. **Atomic Writes:**
   Diagnostic responses (`student.diagnostic_response`) and corresponding evidence records (`student.evidence`) are committed in a single database transaction.
