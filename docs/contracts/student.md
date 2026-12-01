# Student & Goal Contract Specification

## 1. Canonical Endpoints & Routes

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/students` | Lists all persisted students from `student.student` with their active goal (`active_goal_id`, `active_goal_name`). |
| `GET` | `/api/students/{student_id}` | Returns persisted student profile, `goals`, `active_goal`, and `completed_courses`. Returns `404 student_not_found` if absent. |
| `PUT` | `/api/students/{student_id}/active-goal` | Sets the student's single active goal (`is_active = TRUE`), deactivating any prior active goal atomically. |
| `POST` | `/api/student/onboard` | Creates or updates a persisted student in `student.student` (no hard-coded goal defaults). |
| `GET` | `/api/goals` | Queries `kb.goal` in PostgreSQL (optionally filtered by `programme_id`), returning goal metadata and `status`. |

---

## 2. Request & Response Shapes

### 2.1. `GET /api/students`

```json
{
  "count": 16,
  "students": [
    {
      "student_id": "CONF_STU_EE_POWER_01",
      "display_name": "Aarav Sharma",
      "name": "Aarav Sharma",
      "programme_id": "BTECH_EE",
      "year": 3,
      "current_semester": 5,
      "cgpa": 8.4,
      "backlogs": 0,
      "is_synthetic": true,
      "persona_tag": "ee_power_core",
      "active_goal_id": "GOAL_EE_CORE_POWER",
      "active_goal_name": "Core EE - Power & Energy Systems"
    }
  ]
}
```

### 2.2. `GET /api/students/{student_id}`

- **Unknown `student_id`:** HTTP `404` with `detail = "student_not_found"` (never auto-creates placeholder rows).
- **Response (`200 OK`):** Includes all student profile fields plus:
  - `completed_courses`: `string[]` from `student.completed_course`
  - `goals`: list of `student.goal` rows joined with `kb.goal`
  - `active_goal`: object (`goal_id`, `name`, `category`, `description`, `status`, `source_id`, `priority`, `is_active`) or `null`
  - `active_goal_id` / `goal_id`: `string | null`
  - `active_goal_name` / `goal_name`: `string | null`

### 2.3. `PUT /api/students/{student_id}/active-goal`

- **Request Body:**
  ```json
  { "goal_id": "GOAL_EE_CORE_VLSI" }
  ```
- **Response (`200 OK`):**
  ```json
  {
    "student_id": "CONF_STU_EE_POWER_01",
    "active_goal": {
      "goal_id": "GOAL_EE_CORE_VLSI",
      "name": "Core EE - VLSI & Embedded Systems",
      "category": "career",
      "description": "...",
      "status": "draft_for_review",
      "source_id": "SRC_INTERNAL_DESIGN_TEAM",
      "is_active": true,
      "priority": 1
    },
    "goal_id": "GOAL_EE_CORE_VLSI",
    "goal_name": "Core EE - VLSI & Embedded Systems"
  }
  ```
- **Errors:**
  - `404 student_not_found`: Student does not exist in `student.student`.
  - `404 goal_not_found`: Goal does not exist in `kb.goal`.

### 2.4. `GET /api/goals?programme_id=...`

- Queries `kb.goal` directly from PostgreSQL (including `status`).
- Filters to department goals matching `programme_id` plus cross-branch goals (`GOAL_CROSS_SDE_DATA`, `GOAL_UPSC_COMPETITIVE`, `GOAL_UPSC_CSE`, `GOAL_TECH_STARTUP`, `GOAL_STARTUP_FOUNDER`).

---

## 3. Domain Invariants & Error Semantics

1. **PostgreSQL Single Source of Truth (No CSV/In-Memory Shadow Store):**
   All persona students (`data/seed/personas/*/students.csv` + `persona.yaml`) are loaded directly into `student.student`, `student.completed_course`, and `student.goal` by `scripts/seed_loader.py` at seed time. Application endpoints read and mutate PostgreSQL directly via `StudentRepository` (`PostgresStudentRepository`).
2. **Single Active Goal Per Student:**
   `student.goal` enforces partial unique index `uq_student_goal_active ON student.goal (student_id) WHERE is_active = TRUE`. Switching goals runs atomically inside a single DB transaction (`UPDATE ... SET is_active = FALSE` then `INSERT ... ON CONFLICT (student_id, goal_id) DO UPDATE SET is_active = TRUE`).
3. **No Auto-Created Placeholder Students (`404 student_not_found`):**
   No API endpoint or repository creates placeholder `BTECH_EE` rows for unknown `student_id`s. Any unknown `student_id` on `/api/students/{id}`, `/api/diagnostic/*`, `/api/roadmap/*`, `/api/chat`, or `/api/student/{id}/*` fails with HTTP `404 student_not_found`.
4. **No Hard-Coded Default Goals (`409 no_active_goal`):**
   When an existing student has no active goal (`active_goal_id IS NULL`):
   - `POST /api/diagnostic/start` (without explicit `goal_id`) -> HTTP `409` `"no_active_goal"`
   - `POST /api/roadmap/generate` / `GET /api/roadmap/{id}` / `POST /api/student/{id}/plan` -> HTTP `409` `"no_active_goal"`
   - `POST /api/chat` / `POST /api/student/{id}/chat` -> HTTP `409` `"no_active_goal"`
   - `GET /api/student/{id}/mastery` -> still returns derived per-skill states (`skills`), with `goal_id: null`, `status: null`, `is_completed: null`, `demonstrated_proficiency: null`, `metrics: null`.
