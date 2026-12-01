"""
Persistent DB-Backed Diagnostic Service (Item 1 - Piece 1b & 1b-FIX).

Deterministic, DB-backed diagnostic service via DiagnosticRepository.
Strict state machine, single answer path, no answer-key leaks, no LLM.
Runtime strictly requires kb.exercise in PostgreSQL; unit tests inject an exercise pool.
"""

import uuid
import hashlib
import logging
from typing import List, Dict, Any, Optional, Set, Tuple
from datetime import datetime, timezone
import psycopg
from psycopg.rows import dict_row

from app.config import settings
from app.contracts.student import EvidenceItem, SkillState
from app.contracts.kb import Exercise
from app.engine.diagnostic import AdaptiveDiagnostic
from app.engine.skill_state import SkillStateUpdater
from app.engine.grader import Grader, EmptyAnswerError
from app.services.diagnostic_repository import (
    DiagnosticRepository,
    PostgresDiagnosticRepository,
    DuplicateResponseError
)
from app.services.evidence_repository import (
    EvidenceRepository,
    PostgresEvidenceRepository
)
from app.services.mastery_service import mastery_service

logger = logging.getLogger("ebuddy.diagnostic_service")


# Standard Diagnostic Errors with HTTP status codes
class DiagnosticError(Exception):
    def __init__(self, message: str, status_code: int):
        super().__init__(f"{status_code}: {message}")
        self.status_code = status_code
        self.detail = message


class EmptyAnswerError(DiagnosticError):
    def __init__(self, message: str = "empty_answer"):
        super().__init__(message, 422)


class SessionNotFoundError(DiagnosticError):
    def __init__(self, message: str = "session_not_found"):
        super().__init__(message, 404)


class ExerciseNotFoundError(DiagnosticError):
    def __init__(self, message: str = "exercise_not_found"):
        super().__init__(message, 404)


class NotCurrentExerciseError(DiagnosticError):
    def __init__(self, message: str = "not_current_exercise"):
        super().__init__(message, 409)


class AlreadyAnsweredError(DiagnosticError):
    def __init__(self, message: str = "already_answered"):
        super().__init__(message, 409)


class SessionNotActiveError(DiagnosticError):
    def __init__(self, message: str = "session_not_active"):
        super().__init__(message, 409)


class DatabaseUnavailableError(DiagnosticError):
    def __init__(self, message: str = "database_unavailable"):
        super().__init__(message, 503)


def _normalize_exercise_dict(ex: Any) -> Dict[str, Any]:
    if isinstance(ex, dict):
        diff = ex.get("difficulty_0_100")
        if diff is None and "difficulty" in ex:
            d_raw = float(ex["difficulty"])
            diff = d_raw if d_raw > 5 else d_raw * 20.0
        return {
            "exercise_id": ex["exercise_id"],
            "skill_id": ex.get("skill_id", ""),
            "title": ex.get("title", f"Question {ex['exercise_id']}"),
            "question_text": ex.get("question_text", ex.get("prompt", "")),
            "exercise_type": ex.get("exercise_type", "mcq" if ex.get("kind") == "mcq" else "numeric"),
            "options": ex.get("options", []),
            "correct_answer": ex.get("correct_answer", ""),
            "tolerance": ex.get("tolerance"),
            "difficulty_0_100": float(diff if diff is not None else 50.0),
            "status": ex.get("status", ex.get("item_status", "draft_for_review"))
        }
    elif isinstance(ex, Exercise):
        return {
            "exercise_id": ex.exercise_id,
            "skill_id": ex.skill_id,
            "title": ex.title,
            "question_text": ex.question_text,
            "exercise_type": ex.exercise_type,
            "options": list(ex.options) if ex.options else [],
            "correct_answer": ex.correct_answer or "",
            "tolerance": ex.tolerance,
            "difficulty_0_100": float(ex.difficulty_0_100),
            "status": ex.status
        }
    return dict(ex)


class DiagnosticService:
    def __init__(
        self,
        repository: Optional[DiagnosticRepository] = None,
        exercise_pool: Optional[List[Any]] = None,
        evidence_repo: Optional[EvidenceRepository] = None
    ):
        if repository is not None:
            self.repository = repository
        else:
            self.repository = PostgresDiagnosticRepository()

        if evidence_repo is not None:
            self.evidence_repo = evidence_repo
        elif hasattr(self.repository, "evidence_repo") and self.repository.evidence_repo is not None:
            self.evidence_repo = self.repository.evidence_repo
        elif isinstance(self.repository, PostgresDiagnosticRepository):
            self.evidence_repo = PostgresEvidenceRepository(self.repository.db_url)
        else:
            from tests.fake_evidence_repo import InMemoryEvidenceRepository
            self.evidence_repo = InMemoryEvidenceRepository()

        if hasattr(self.repository, "evidence_repo") and self.repository.evidence_repo is None:
            self.repository.evidence_repo = self.evidence_repo

        self._exercise_pool_override = exercise_pool
        if exercise_pool is not None:
            self.exercise_pool = [_normalize_exercise_dict(x) for x in exercise_pool]
        elif hasattr(self.repository, "exercise_pool"):
            self.exercise_pool = [_normalize_exercise_dict(x) for x in self.repository.exercise_pool]
        else:
            self.exercise_pool = self._load_exercise_pool_from_db()

        self.diagnostic_engine = AdaptiveDiagnostic()
        self.state_updater = SkillStateUpdater()
        self.grader = Grader()

    def get_evidence(self, student_id: str) -> List[EvidenceItem]:
        """Returns typed evidence items for student from evidence repository."""
        return self.evidence_repo.list_evidence_items(student_id)

    def _load_exercise_pool_from_db(self) -> List[Dict[str, Any]]:
        """
        Loads exercises from PostgreSQL kb.exercise.
        NO CSV fallback at runtime: if DB is unreachable, raises 503 DatabaseUnavailableError.
        """
        if not isinstance(self.repository, PostgresDiagnosticRepository):
            # Non-postgres repos must inject an exercise pool
            return []

        try:
            query = """
                SELECT exercise_id, skill_id, kind, difficulty, prompt, options, answer_key, status
                FROM kb.exercise;
            """
            with psycopg.connect(self.repository.db_url, row_factory=dict_row) as conn:
                with conn.cursor() as cur:
                    cur.execute(query)
                    rows = cur.fetchall()
                    if not rows:
                        raise DatabaseUnavailableError("kb.exercise table is empty; database must be seeded")
                    items = []
                    for r in rows:
                        opts = r.get("options")
                        options_list = []
                        if isinstance(opts, dict):
                            options_list = [f"{k}: {v}" for k, v in opts.items()]
                        elif isinstance(opts, list):
                            options_list = opts

                        ans = r.get("answer_key")
                        correct_ans = ""
                        tolerance = None
                        if isinstance(ans, dict):
                            tolerance = ans.get("tolerance")
                            opt_letter = ans.get("correct_option", "")
                            if opt_letter:
                                for opt in options_list:
                                    if opt.startswith(f"{opt_letter}:"):
                                        correct_ans = opt
                                        break
                                if not correct_ans:
                                    correct_ans = opt_letter
                            elif ans.get("value") is not None:
                                correct_ans = str(ans["value"])
                        elif ans:
                            correct_ans = str(ans)

                        diff_num = float(r.get("difficulty", 2))
                        items.append({
                            "exercise_id": r["exercise_id"],
                            "skill_id": r.get("skill_id", ""),
                            "title": f"Question {r['exercise_id']}",
                            "question_text": r.get("prompt", ""),
                            "exercise_type": "mcq" if r.get("kind") == "mcq" else "numeric",
                            "options": options_list,
                            "correct_answer": correct_ans,
                            "tolerance": tolerance,
                            "difficulty_0_100": diff_num if diff_num > 5 else diff_num * 20.0,
                            "status": r.get("status", "draft_for_review")
                        })
                    return items
        except Exception as e:
            logger.error("Failed to load exercises from PostgreSQL kb.exercise: %s", e)
            raise DatabaseUnavailableError(f"Database unavailable for exercise pool: {e}") from e

    def _get_exercise(self, exercise_id: str) -> Optional[Dict[str, Any]]:
        """Looks up an exercise by ID in the exercise pool or DB."""
        if self._exercise_pool_override is not None:
            for ex in self.exercise_pool:
                if ex["exercise_id"] == exercise_id:
                    return ex
            return None

        for ex in self.exercise_pool:
            if ex["exercise_id"] == exercise_id:
                return ex

        if isinstance(self.repository, PostgresDiagnosticRepository):
            try:
                query = """
                    SELECT exercise_id, skill_id, kind, difficulty, prompt, options, answer_key, status
                    FROM kb.exercise WHERE exercise_id = %s;
                """
                with psycopg.connect(self.repository.db_url, row_factory=dict_row) as conn:
                    with conn.cursor() as cur:
                        cur.execute(query, (exercise_id,))
                        r = cur.fetchone()
                        if r:
                            opts = r.get("options")
                            options_list = [f"{k}: {v}" for k, v in opts.items()] if isinstance(opts, dict) else (opts or [])
                            ans = r.get("answer_key")
                            tolerance = None
                            if isinstance(ans, dict):
                                tolerance = ans.get("tolerance")
                                opt_letter = ans.get("correct_option", "")
                                if opt_letter:
                                    correct_ans = next((o for o in options_list if o.startswith(f"{opt_letter}:")), opt_letter)
                                elif ans.get("value") is not None:
                                    correct_ans = str(ans["value"])
                                else:
                                    correct_ans = ""
                            else:
                                correct_ans = str(ans) if ans else ""
                            diff_num = float(r.get("difficulty", 2))
                            ex_dict = {
                                "exercise_id": r["exercise_id"],
                                "skill_id": r.get("skill_id", ""),
                                "title": f"Question {r['exercise_id']}",
                                "question_text": r.get("prompt", ""),
                                "exercise_type": "mcq" if r.get("kind") == "mcq" else "numeric",
                                "options": options_list,
                                "correct_answer": correct_ans,
                                "tolerance": tolerance,
                                "difficulty_0_100": diff_num if diff_num > 5 else diff_num * 20.0,
                                "status": r.get("status", "draft_for_review")
                            }
                            self.exercise_pool.append(ex_dict)
                            return ex_dict
            except Exception:
                pass

        return None

    def _to_question_payload(self, ex: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """
        Converts exercise to client-safe QuestionPayload.
        MUST NOT contain correct_answer, solution, explanation, or rubric.
        """
        if not ex:
            return None
        return {
            "exercise_id": ex["exercise_id"],
            "skill_id": ex.get("skill_id", ""),
            "title": ex.get("title", f"Question {ex['exercise_id']}"),
            "question_text": ex.get("question_text", ""),
            "exercise_type": ex.get("exercise_type", "mcq"),
            "options": list(ex.get("options", [])),
            "difficulty_0_100": float(ex.get("difficulty_0_100", 50.0)),
            "item_status": ex.get("status", "draft_for_review")
        }

    def _get_goal_skills(self, goal_id: Optional[str]) -> List[str]:
        """
        Retrieves required skills for the goal reusing goal requirements from plan_service and DB.
        Reuses existing relevance/gaps logic (app/services/plan_service.py:33, app/engine/gaps.py:26).
        """
        if not goal_id:
            return []

        # 1. From in-memory plan_service goal_requirements (app/services/plan_service.py:33)
        try:
            from app.services.plan_service import plan_service
            if goal_id in plan_service.goal_requirements:
                return [req.skill_id for req in plan_service.goal_requirements[goal_id]]
        except Exception:
            pass

        # 2. From PostgreSQL kb.goal_skill_requirement
        if isinstance(self.repository, PostgresDiagnosticRepository):
            try:
                query = "SELECT skill_id FROM kb.goal_skill_requirement WHERE goal_id = %s ORDER BY importance DESC, skill_id ASC;"
                with psycopg.connect(self.repository.db_url, row_factory=dict_row) as conn:
                    with conn.cursor() as cur:
                        cur.execute(query, (goal_id,))
                        rows = cur.fetchall()
                        if rows:
                            return [r["skill_id"] for r in rows]
            except Exception:
                pass

        # 3. From persona diagnostic blueprints
        try:
            from app.personas.registry import registry
            for p in registry.list_personas():
                if p.diagnostic and p.diagnostic.get("blueprint", {}).get("target_skills"):
                    if p.persona_id in goal_id.lower() or goal_id in str(p.spec or ""):
                        return list(p.diagnostic["blueprint"]["target_skills"])
        except Exception:
            pass

        return []

    def _select_next_question(
        self,
        session_id: str,
        goal_id: Optional[str] = None
    ) -> Tuple[Optional[Dict[str, Any]], Optional[str], List[str]]:
        """
        Deterministic selection rule (C2):
        1. Candidate skills = the goal's required skills (reuse relevance/gaps logic: app/services/plan_service.py:33),
           restricted to skills that have >= 1 unasked item.
        2. Next item:
           a. The skill with the fewest answered items (ties -> lowest current confidence).
           b. Then the item whose difficulty_0_100 is closest to the current ability estimate.
           c. Final tie-break = lowest sha256(f"{session_id}:{exercise_id}") hex.
        No random, no hash().
        Returns: (next_item, completion_reason, skills_without_items)
        """
        session = self.repository.get_session(session_id)
        student_id = session.get("student_id") if session else None
        responses = self.repository.list_responses(session_id)
        answered_ids: Set[str] = {r["exercise_id"] for r in responses}

        # Candidate skills from goal
        goal_skills = self._get_goal_skills(goal_id)
        if not goal_skills:
            # Fallback to skills available in exercise pool
            goal_skills = sorted(list({ex.get("skill_id") for ex in self.exercise_pool if ex.get("skill_id")}))

        # Skills that have items in the pool
        skills_with_items = [s for s in goal_skills if any(ex.get("skill_id") == s for ex in self.exercise_pool)]

        # Skills without items in the pool
        skills_without_items = [s for s in goal_skills if not any(ex.get("skill_id") == s for ex in self.exercise_pool)]

        # Check stopping criteria
        n_answers = len(responses)
        if n_answers >= 8:
            return None, "max_items", []
        if n_answers >= 5:
            # D2: confidence_reached may fire only when every candidate skill that has items has at least 1 answered item
            answered_skills = set()
            for r in responses:
                if r.get("skill_id"):
                    answered_skills.add(r["skill_id"])
                else:
                    ex = self._get_exercise(r["exercise_id"])
                    if ex and ex.get("skill_id"):
                        answered_skills.add(ex["skill_id"])

            all_skills_covered = all(s in answered_skills for s in skills_with_items)
            if all_skills_covered:
                ability, conf = self.diagnostic_engine.estimate_ability_and_confidence(responses)
                if conf >= 0.85:
                    return None, "confidence_reached", []

        # Current ability estimate
        if responses:
            current_ability, _ = self.diagnostic_engine.estimate_ability_and_confidence(responses)
        else:
            current_ability = 50.0

        # Confidence map per skill
        student_states = mastery_service.get_skill_states(student_id, evidence_repo=self.evidence_repo) if student_id else []
        conf_map = {s.skill_id: s.confidence for s in student_states}

        # Candidate skills restricted to skills that have >= 1 unasked item
        candidate_skills = [
            s for s in goal_skills
            if any(ex.get("skill_id") == s and ex["exercise_id"] not in answered_ids for ex in self.exercise_pool)
        ]

        if not candidate_skills:
            skills_with_no_remaining = [
                s for s in goal_skills
                if not any(ex.get("skill_id") == s and ex["exercise_id"] not in answered_ids for ex in self.exercise_pool)
            ]
            return None, "item_pool_exhausted", skills_with_no_remaining

        # Skill selection: fewest answered items, ties -> lowest current confidence, then alphabetical
        def skill_answered_count(skill: str) -> int:
            count = 0
            for r in responses:
                if r.get("skill_id") == skill:
                    count += 1
                else:
                    ex = self._get_exercise(r["exercise_id"])
                    if ex and ex.get("skill_id") == skill:
                        count += 1
            return count

        candidate_skills.sort(
            key=lambda s: (skill_answered_count(s), conf_map.get(s, 0.0), s)
        )
        chosen_skill = candidate_skills[0]

        # Item selection within chosen_skill: closest to current ability, tie-break lowest sha256 hex
        unasked_in_skill = [
            ex for ex in self.exercise_pool
            if ex.get("skill_id") == chosen_skill and ex["exercise_id"] not in answered_ids
        ]

        unasked_in_skill.sort(
            key=lambda ex: (
                abs(float(ex.get("difficulty_0_100", 50.0)) - current_ability),
                hashlib.sha256(f"{session_id}:{ex['exercise_id']}".encode("utf-8")).hexdigest()
            )
        )

        best_item = unasked_in_skill[0]
        return best_item, None, []

    def _require_student_if_postgres(self, student_id: str) -> None:
        if isinstance(self.repository, PostgresDiagnosticRepository):
            from app.services.onboarding_service import onboarding_service
            if not onboarding_service.get_student(student_id):
                raise DiagnosticError("student_not_found", 404)

    def start(self, student_id: str, goal_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Starts or resumes a diagnostic session.
        Response shape:
        {session_id, resumed, status, question, progress:{answered, max_items}}
        """
        self._require_student_if_postgres(student_id)
        if isinstance(self.repository, PostgresDiagnosticRepository):
            from app.services.onboarding_service import onboarding_service
            if goal_id is None:
                active_goal = onboarding_service.get_active_goal(student_id)
                if not active_goal:
                    raise DiagnosticError("no_active_goal", 409)
                goal_id = active_goal.goal_id
            elif not onboarding_service.repository.get_kb_goal(goal_id):
                raise DiagnosticError("goal_not_found", 404)

        active = self.repository.get_active_session(student_id)
        resumed = False

        if active is not None:
            if goal_id is not None and active.get("goal_id") != goal_id:
                self.repository.abandon_session(active["session_id"])
                session = self.repository.create_session(student_id, goal_id=goal_id)
            else:
                session = active
                resumed = True
        else:
            session = self.repository.create_session(student_id, goal_id=goal_id)

        sid = session["session_id"]
        curr_ex_id = session.get("current_exercise_id")
        skills_without_items: List[str] = []

        if not curr_ex_id and session.get("status") == "active":
            first_q, reason, skills_without_items = self._select_next_question(sid, goal_id)
            if first_q:
                curr_ex_id = first_q["exercise_id"]
                self.repository.set_current_exercise(sid, curr_ex_id)
            else:
                self.repository.complete_session(sid, reason=reason)
                session["status"] = "completed"
                session["completion_reason"] = reason

        current_question = None
        if curr_ex_id:
            ex = self._get_exercise(curr_ex_id)
            current_question = self._to_question_payload(ex)

        responses = self.repository.list_responses(sid)
        status = session.get("status", "active")
        completion_reason = session.get("completion_reason")
        res = {
            "session_id": sid,
            "resumed": resumed,
            "status": status,
            "question": current_question,
            "progress": {
                "answered": len(responses),
                "max_items": 8
            },
            "student_id": student_id,
            "goal_id": session.get("goal_id"),
            "completion_reason": completion_reason
        }
        if completion_reason == "item_pool_exhausted":
            res["skills_without_items"] = skills_without_items
        return res

    def start_session(self, student_id: str, goal_id: Optional[str] = None) -> Dict[str, Any]:
        """Alias for start()."""
        return self.start(student_id, goal_id=goal_id)

    def next(self, student_id: str, session_id: str) -> Dict[str, Any]:
        """
        READ-ONLY: returns current question for session without advancing.
        Response shape:
        {session_id, status, question|null, completion_reason|null, progress:{answered, max_items}}
        """
        self._require_student_if_postgres(student_id)

        session = self.repository.get_session(session_id)
        if not session or session.get("student_id") != student_id:
            raise SessionNotFoundError(f"session_not_found: Session {session_id} not found for student {student_id}")

        responses = self.repository.list_responses(session_id)
        status = session.get("status", "active")
        completion_reason = session.get("completion_reason")

        if status != "active":
            return {
                "session_id": session_id,
                "status": status,
                "question": None,
                "completion_reason": completion_reason,
                "progress": {
                    "answered": len(responses),
                    "max_items": 8
                }
            }

        curr_ex_id = session.get("current_exercise_id")
        current_question = None
        if curr_ex_id:
            ex = self._get_exercise(curr_ex_id)
            current_question = self._to_question_payload(ex)

        return {
            "session_id": session_id,
            "status": status,
            "question": current_question,
            "completion_reason": None,
            "progress": {
                "answered": len(responses),
                "max_items": 8
            }
        }

    def get_next_question(
        self,
        session_id_or_student_id: str,
        student_id: Optional[str] = None,
        candidate_skills: Optional[List[str]] = None
    ) -> Any:
        """
        Unified get_next_question returning QuestionPayload dict or Exercise contract.
        """
        if isinstance(student_id, list):
            sid = session_id_or_student_id
            active = self.repository.get_active_session(sid)
            if not active:
                active = self.start(sid)
            q_res = self.next(sid, active["session_id"])
            q_dict = q_res.get("question")
            if not q_dict:
                return None
            return Exercise(
                exercise_id=q_dict["exercise_id"],
                skill_id=q_dict["skill_id"],
                title=q_dict["title"],
                question_text=q_dict["question_text"],
                exercise_type=q_dict["exercise_type"],
                options=q_dict["options"],
                correct_answer=None,
                difficulty_0_100=q_dict["difficulty_0_100"],
                status=q_dict["item_status"]
            )

        session_id = session_id_or_student_id
        if student_id is None:
            sess = self.repository.get_session(session_id)
            if not sess:
                raise SessionNotFoundError(f"session_not_found: Session {session_id} not found")
            student_id = sess["student_id"]

        res = self.next(student_id, session_id)
        return res.get("question")

    def answer(
        self,
        student_id: str,
        session_id: str,
        exercise_id: str,
        answer: str
    ) -> Dict[str, Any]:
        """
        Submits answer for current question.
        Response shape:
        {is_correct, score, item_status, status, next_question|null, completion_reason|null, progress:{answered, max_items}}
        """
        # Reject empty or whitespace-only answers with HTTP 422
        if answer is None or not str(answer).strip():
            raise EmptyAnswerError("empty_answer")

        # 1. Session check
        self._require_student_if_postgres(student_id)

        session = self.repository.get_session(session_id)
        if not session or session.get("student_id") != student_id:
            raise SessionNotFoundError(f"session_not_found: Session {session_id} not found for student {student_id}")

        # 2. Status check
        if session.get("status") != "active":
            raise SessionNotActiveError(f"session_not_active: Session {session_id} is {session.get('status')}")

        # 3. Exercise existence in kb.exercise
        exercise = self._get_exercise(exercise_id)
        if not exercise:
            raise ExerciseNotFoundError(f"exercise_not_found: Exercise {exercise_id} not found in question bank")

        # 4. Must match current_exercise_id
        curr_id = session.get("current_exercise_id")
        if exercise_id != curr_id:
            raise NotCurrentExerciseError(f"not_current_exercise: Exercise {exercise_id} is not the current question (current: {curr_id})")

        # 5. Duplicate answer check in DB responses
        existing_responses = self.repository.list_responses(session_id)
        if any(r["exercise_id"] == exercise_id for r in existing_responses):
            raise AlreadyAnsweredError(f"already_answered: Exercise {exercise_id} already answered in session {session_id}")

        # 6. Grade with grader.py against STORED correct_answer
        temp_ex = Exercise(
            exercise_id=exercise["exercise_id"],
            skill_id=exercise["skill_id"],
            title=exercise["title"],
            question_text=exercise["question_text"],
            exercise_type=exercise["exercise_type"],
            options=exercise.get("options", []),
            correct_answer=exercise.get("correct_answer", ""),
            tolerance=exercise.get("tolerance"),
            difficulty_0_100=exercise["difficulty_0_100"]
        )
        grade_result = self.grader.grade_answer(temp_ex, answer)
        is_correct = bool(grade_result.get("is_correct", False))
        score = float(grade_result.get("score", 0.0))

        # 7. Record response and evidence in repository atomically
        try:
            self.repository.record_response(
                session_id=session_id,
                exercise_id=exercise_id,
                skill_id=exercise.get("skill_id"),
                answer=answer,
                is_correct=is_correct,
                score=score,
                feedback=grade_result.get("feedback"),
                student_id=student_id
            )
        except DuplicateResponseError as e:
            raise AlreadyAnsweredError("already_answered") from e

        # Ensure evidence record if repository didn't record it
        if exercise.get("skill_id"):
            self.evidence_repo.record_evidence(
                student_id=student_id,
                skill_id=exercise["skill_id"],
                source_type="diagnostic",
                source_ref=f"{session_id}:{exercise_id}",
                score=score,
                weight=1.0
            )

        updated_states = mastery_service.get_skill_states(student_id, evidence_repo=self.evidence_repo)

        # 9. Select next question
        next_item, comp_reason, skills_without_items = self._select_next_question(session_id, session.get("goal_id"))
        all_responses = self.repository.list_responses(session_id)
        answered_count = len(all_responses)

        if next_item:
            next_ex_id = next_item["exercise_id"]
            self.repository.set_current_exercise(session_id, next_ex_id)
            next_question = self._to_question_payload(next_item)
            status = "active"
            completion_reason = None
        else:
            self.repository.complete_session(session_id, reason=comp_reason)
            self.repository.set_current_exercise(session_id, None)
            next_question = None
            status = "completed"
            completion_reason = comp_reason

        active_feedback = "Correct" if is_correct else "Incorrect"

        res = {
            "is_correct": is_correct,
            "score": score,
            "item_status": exercise.get("status", "draft_for_review"),
            "status": status,
            "next_question": next_question,
            "completion_reason": completion_reason,
            "progress": {
                "answered": answered_count,
                "max_items": 8
            },
            "session_id": session_id,
            "exercise_id": exercise_id,
            "feedback": active_feedback,
            "mastery_update": {
                "skill_states": [s.model_dump() for s in updated_states]
            },
            "demonstrated_mastery": (score >= 75.0)
        }
        if completion_reason == "item_pool_exhausted":
            res["skills_without_items"] = skills_without_items
        return res

    def submit_answer(
        self,
        session_id: str,
        student_id: str,
        exercise_id: str,
        answer: str
    ) -> Dict[str, Any]:
        """Submits answer to active diagnostic session."""
        return self.answer(student_id, session_id, exercise_id, answer)

    def record_answer(
        self,
        student_id: str,
        exercise_id: str,
        skill_id: str,
        is_correct: bool,
        difficulty: float = 0.5
    ) -> None:
        """Helper for legacy callers to append evidence directly."""
        score = 100.0 if is_correct else 0.0
        self.evidence_repo.record_evidence(
            student_id=student_id,
            skill_id=skill_id,
            source_type="diagnostic",
            source_ref=f"diag_legacy_{uuid.uuid4().hex[:12]}",
            score=score,
            weight=1.0
        )

    def get_session(self, session_id: str, student_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Retrieves session with responses attached."""
        sess = self.repository.get_session(session_id)
        if not sess:
            return None
        if student_id and sess.get("student_id") != student_id:
            raise SessionNotFoundError(f"session_not_found: Session {session_id} not found for student {student_id}")
        sess["responses"] = self.repository.list_responses(session_id)
        return sess

    def get_diagnostic_state(self, student_id: str) -> Dict[str, Any]:
        """Provides status for UI."""
        active = self.repository.get_active_session(student_id)
        if not active:
            return {
                "student_id": student_id,
                "answers_count": 0,
                "min_items": 5,
                "max_items": 8,
                "ability_estimate": 50.0,
                "confidence": 0.0,
                "is_complete": False,
                "history": []
            }
        responses = self.repository.list_responses(active["session_id"])
        ability, conf = self.diagnostic_engine.estimate_ability_and_confidence(responses)
        return {
            "session_id": active["session_id"],
            "student_id": student_id,
            "answers_count": len(responses),
            "min_items": 5,
            "max_items": 8,
            "ability_estimate": ability,
            "confidence": conf,
            "is_complete": (active.get("status") == "completed"),
            "history": responses
        }

    def get_review(self, student_id: str, session_id: str) -> Dict[str, Any]:
        """
        Returns full review of completed diagnostic session.
        If session is not completed, raises SessionNotActiveError(409).
        If session does not belong to student_id or not found, raises SessionNotFoundError(404).
        """
        self._require_student_if_postgres(student_id)

        session = self.repository.get_session(session_id)
        if not session or session.get("student_id") != student_id:
            raise SessionNotFoundError(f"session_not_found: Session {session_id} not found for student {student_id}")

        if session.get("status") != "completed":
            raise SessionNotActiveError(f"session_not_active: Session {session_id} is {session.get('status')}, review only available when completed")

        responses = self.repository.list_responses(session_id)
        items = []
        skill_summary: Dict[str, Dict[str, int]] = {}

        for r in responses:
            ex = self._get_exercise(r["exercise_id"])
            skill = r.get("skill_id") or (ex.get("skill_id") if ex else "GENERAL")
            if skill not in skill_summary:
                skill_summary[skill] = {"answered": 0, "correct": 0}
            skill_summary[skill]["answered"] += 1
            if r.get("is_correct"):
                skill_summary[skill]["correct"] += 1

            correct_opt = ex.get("correct_answer", "") if ex else ""
            items.append({
                "exercise_id": r["exercise_id"],
                "skill_id": skill,
                "question_text": ex.get("question_text", "") if ex else "",
                "options": list(ex.get("options", [])) if ex else [],
                "answer": r.get("answer", ""),
                "is_correct": bool(r.get("is_correct")),
                "correct_option": correct_opt,
                "item_status": ex.get("status", "draft_for_review") if ex else "draft_for_review"
            })

        return {
            "session_id": session_id,
            "student_id": student_id,
            "status": "completed",
            "items": items,
            "skill_summary": skill_summary
        }

    def reset_session(self, student_id: str):
        """Abandons any active session and resets state."""
        active = self.repository.get_active_session(student_id)
        if active:
            self.repository.abandon_session(active["session_id"])
        self.evidence_repo.clear_for_student(student_id)


diagnostic_service = DiagnosticService()
