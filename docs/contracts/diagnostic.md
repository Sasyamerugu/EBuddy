# Adaptive Diagnostic Assessment Contract Specification

## 1. Canonical Endpoints & Routes

The adaptive diagnostic system serves strictly four canonical endpoints:

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/diagnostic/start` | Initializes or resumes a persistent diagnostic session for a student and goal. |
| `GET` | `/api/diagnostic/next` | Read-only idempotent retrieval of current question for active session without advancing state. |
| `POST` | `/api/diagnostic/answer` | Grades submitted answer deterministically, updates skill mastery, and selects next item or completes session. |
| `GET` | `/api/diagnostic/{session_id}/review` | Detailed review of questions, answers, and skill mastery breakdown for completed sessions only. |

All legacy route aliases (`/api/diagnostic/{student_id}/next|answer`, `/api/student/{student_id}/diagnostic/*`) have been removed. MBA diagnostic endpoints (`/api/mba/diagnostic/*`) remain isolated under their own router.

---

## 2. Request & Response Shapes

### 2.1. `POST /api/diagnostic/start`
- **Request Body:**
  ```json
  {
    "student_id": "string",
    "goal_id": "string (optional)"
  }
  ```
- **Response Body:**
  ```json
  {
    "session_id": "string",
    "resumed": false,
    "status": "active | completed | abandoned",
    "question": {
      "exercise_id": "string",
      "skill_id": "string",
      "title": "string",
      "question_text": "string",
      "exercise_type": "mcq | numeric",
      "options": ["A: ...", "B: ...", "C: ...", "D: ..."],
      "difficulty_0_100": 50.0,
      "item_status": "draft_for_review"
    },
    "progress": {
      "answered": 0,
      "max_items": 8
    },
    "student_id": "string",
    "completion_reason": null,
    "skills_without_items": ["... (optional, present when pool exhausted)"]
  }
  ```

### 2.2. `GET /api/diagnostic/next`
- **Query Parameters:** `session_id=string&student_id=string`
- **Response Body:**
  ```json
  {
    "session_id": "string",
    "status": "active | completed | abandoned",
    "question": { ... } | null,
    "completion_reason": "string | null",
    "progress": {
      "answered": 1,
      "max_items": 8
    }
  }
  ```

### 2.3. `POST /api/diagnostic/answer`
- **Request Body:**
  ```json
  {
    "student_id": "string",
    "session_id": "string",
    "exercise_id": "string",
    "answer": "string"
  }
  ```
- **Response Body:**
  ```json
  {
    "is_correct": true,
    "score": 100.0,
    "item_status": "draft_for_review",
    "status": "active | completed",
    "next_question": { ... } | null,
    "completion_reason": null | "confidence_reached" | "max_items" | "item_pool_exhausted",
    "progress": {
      "answered": 2,
      "max_items": 8
    },
    "session_id": "string",
    "feedback": "Correct | Incorrect",
    "mastery_update": {
      "skill_states": [...]
    },
    "skills_without_items": ["... (optional)"]
  }
  ```

### 2.4. `GET /api/diagnostic/{session_id}/review`
- **Query Parameters:** `student_id=string`
- **Response Body:**
  ```json
  {
    "session_id": "string",
    "student_id": "string",
    "status": "completed",
    "items": [
      {
        "exercise_id": "string",
        "skill_id": "string",
        "question_text": "string",
        "options": ["A: ...", "B: ..."],
        "student_answer": "string",
        "is_correct": true,
        "correct_option": "string",
        "item_status": "draft_for_review"
      }
    ],
    "skill_summary": {
      "SKILL_ID": {
        "answered": 2,
        "correct": 1
      }
    }
  }
  ```

---

## 3. Error Codes & Detail Specifications

| HTTP Status | Detail Code | Condition |
|---|---|---|
| `404 Not Found` | `session_not_found: ...` | Session ID does not exist or does not belong to the requesting student. |
| `404 Not Found` | `exercise_not_found: ...` | Submitted exercise ID does not exist in `kb.exercise`. |
| `409 Conflict` | `session_not_active: ...` | Review requested while session is still active (`status == 'active'`). |
| `409 Conflict` | `not_current_exercise: ...` | Answer submitted for an exercise other than the session's `current_exercise_id`. |
| `409 Conflict` | `already_answered: ...` | Duplicate answer submission for an already recorded item in the session. |
| `422 Unprocessable` | `empty_answer` | Answer string is `None`, empty, or whitespace-only. |
| `503 Unavailable` | `database_unavailable: ...` | Database connection failure or persistent store inaccessible. |

---

## 4. Candidate Skill Resolution & Item Selection Rules

1. **Candidate Skill Resolution**:
   - Resolved from target goal's required skills (`kb.goal_skill_requirement`).
   - Restricted to candidate skills that possess $\ge 1$ unasked item in the item bank (`kb.exercise`).
2. **Deterministic Next-Item Selection Rule**:
   - **Fewest Answered Items**: The skill with the lowest count of answered items in the current session.
   - **Lowest Confidence**: Ties between skills broken by the lowest running confidence in the student's skill states.
   - **Difficulty Proximity**: Within the chosen skill, select the unasked item whose `difficulty_0_100` is closest to current running ability $\theta$.
   - **Deterministic Tie-Break**: Ties between exercises broken by lowest hexadecimal digest of:
     $$\text{sha256}(f"{session\_id}:{exercise\_id}".\text{encode}("utf-8"))$$
   - Zero use of Python random generators or randomized `hash()`.

---

## 5. Stop Rule & Termination Conditions

A session terminates when any of the following mutually exclusive conditions is satisfied:
1. **`max_items`**: The session has answered 8 items ($N \ge 8$).
2. **`confidence_reached`**: Ability confidence reaches threshold ($\text{confidence} \ge 0.85$, $N \ge 5$) **AND** every candidate skill that has items in the bank has at least 1 answered item.
3. **`item_pool_exhausted`**: All unasked exercises for the goal's candidate skills have been exhausted.

If a goal has zero available items at session start (e.g. `GOAL_UPSC_CSE`), the session immediately completes with `completion_reason = "item_pool_exhausted"` and lists `skills_without_items`.

---

## 6. Privacy & Active Session Evaluation Rules

- While a session is active, no response payload may disclose the `correct_answer`, solution text, or step-by-step explanation.
- Active feedback is restricted strictly to `"Correct"` or `"Incorrect"`.
- Detailed review and solution disclosures are permitted only through `/api/diagnostic/{session_id}/review` once the session status is `"completed"`.

---

## 7. Item Status Semantics

- Every exercise in `kb.exercise` carries an `item_status` field (e.g., `draft_for_review`, `approved`).
- Currently, all generated and calibrated items carry `draft_for_review` until signed off by domain curriculum experts. The UI displays a corresponding "Draft – not yet reviewed" indicator badge.
