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
    "status": "demonstrated_proficiency | completed | in_progress",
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

## 3. Persistence & Determinism Guarantees

1. **Repository-Backed (`student.evidence`):**
   Mastery evidence is stored in PostgreSQL table `student.evidence`, indexed by `UNIQUE(source_type, source_ref)` for strict idempotency.

2. **Derived on Read (Zero Stale Caches):**
   Estimated level and confidence are computed dynamically at request time via `SkillStateUpdater` from repository evidence, guaranteeing that restarts or multiple service instances observe identical mastery state.

3. **Atomic Writes:**
   Diagnostic responses and corresponding evidence records are committed in a single database transaction.
