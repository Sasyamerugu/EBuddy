"""
Video-wise MCQ test session lifecycle, deterministic shuffling, server-side
grading, review payload assembly, and skill/plan evidence integration.
"""
from __future__ import annotations

import logging
import random
import secrets
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.db import persistence, video_test_persistence
from app.kb.video_test_repo import video_test_repo

logger = logging.getLogger("ebuddy.video_test_service")


class VideoTestNotFoundError(LookupError):
    """Raised when a video or its configured MCQ test does not exist."""


class AttemptNotFoundError(LookupError):
    """Raised when a test attempt ID cannot be found."""


class AttemptForbiddenError(PermissionError):
    """Raised when a user tries to access another student's test attempt."""


class AttemptConflictError(ValueError):
    """Raised on invalid state transitions (e.g. editing submitted attempt, reviewing unsubmitted)."""


class InvalidQuestionOrOptionError(ValueError):
    """Raised when a question_id or option_id is invalid for the attempt."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class VideoTestService:
    """Manages per-video MCQ test retrieval, attempts, autosave, grading, and review."""

    def __init__(self) -> None:
        self._attempts_by_id: Dict[str, Dict[str, Any]] = {}
        self._student_attempts: Dict[str, List[str]] = defaultdict(list)
        self._loaded_students: set[str] = set()

    def clear_all(self) -> None:
        self._attempts_by_id.clear()
        self._student_attempts.clear()
        self._loaded_students.clear()

    def _ensure_student_loaded(self, student_id: str) -> None:
        if student_id in self._loaded_students:
            return
        self._loaded_students.add(student_id)
        db_rows = video_test_persistence.load_student_attempts(student_id)
        for row in db_rows:
            aid = row["attempt_id"]
            if aid not in self._attempts_by_id:
                self._attempts_by_id[aid] = row
                self._student_attempts[student_id].append(aid)

    def _get_owned_attempt(self, student_id: str, attempt_id: str) -> Dict[str, Any]:
        self._ensure_student_loaded(student_id)
        att = self._attempts_by_id.get(attempt_id)
        if att is None:
            raise AttemptNotFoundError(f"Attempt {attempt_id} not found")
        if att["student_id"] != student_id:
            raise AttemptForbiddenError("You do not have access to this test attempt")
        return att

    @staticmethod
    def _attempt_summary(att: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "attempt_id": att["attempt_id"],
            "test_id": att["test_id"],
            "video_id": att["video_id"],
            "status": att["status"],
            "score_percentage": att.get("score_percentage"),
            "correct_count": att.get("correct_count", 0),
            "incorrect_count": att.get("incorrect_count", 0),
            "unattempted_count": att.get("unattempted_count", 0),
            "total_questions": att.get("total_questions", 0),
            "time_taken_seconds": att.get("time_taken_seconds"),
            "started_at": att.get("started_at"),
            "submitted_at": att.get("submitted_at"),
        }

    def list_tests_for_student(
        self,
        student_id: str,
        domain: str = "sde",
        phase_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List all video tests with student's past best/latest/in-progress stats (constant-time in-memory join)."""
        self._ensure_student_loaded(student_id)
        attempts_by_video: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for aid in self._student_attempts.get(student_id, []):
            att = self._attempts_by_id.get(aid)
            if att:
                attempts_by_video[att["video_id"]].append(att)

        out: List[Dict[str, Any]] = []
        for t in video_test_repo.list_tests(domain=domain, phase_id=phase_id):
            vid = t["video_id"]
            vmeta = video_test_repo.get_video(vid) or {}
            v_atts = attempts_by_video.get(vid, [])
            submitted = [a for a in v_atts if a["status"] == "submitted" and a.get("score_percentage") is not None]
            in_prog = next((a for a in v_atts if a["status"] == "in_progress"), None)
            best_score = max((a["score_percentage"] for a in submitted), default=None)
            latest_score = submitted[0]["score_percentage"] if submitted else None
            maps = video_test_repo.get_mappings(vid)
            concepts = [
                {
                    "concept_id": m["concept_id"],
                    "name": (video_test_repo.get_concept(m["concept_id"]) or {}).get("name", m["concept_id"]),
                    "confidence": m.get("confidence", 1.0),
                }
                for m in maps
            ]
            out.append({
                "test_id": t["test_id"],
                "video_id": vid,
                "domain": t.get("domain", "sde"),
                "phase_id": vmeta.get("phase_id", ""),
                "step_number": vmeta.get("step_number"),
                "tier": vmeta.get("tier"),
                "topic_skill": vmeta.get("topic_skill", ""),
                "resource_title": vmeta.get("resource_title", ""),
                "video_url": vmeta.get("url", ""),
                "title": t["title"],
                "question_count": len(t.get("question_ids", [])),
                "time_limit_seconds": t.get("time_limit_seconds", 600),
                "pass_percentage": t.get("pass_percentage", 70.0),
                "is_published": bool(t.get("is_published", True)),
                "difficulty_breakdown": t.get("difficulty_breakdown", {}),
                "concepts": concepts,
                "attempt_count": len(submitted),
                "best_score": best_score,
                "latest_score": latest_score,
                "in_progress_attempt_id": in_prog["attempt_id"] if in_prog else None,
                "latest_submitted_attempt_id": submitted[0]["attempt_id"] if submitted else None,
            })
        return out

    def get_test_for_video(self, student_id: str, video_id: str) -> Dict[str, Any]:
        """Get test overview + question previews WITHOUT correct answers or explanations."""
        test = video_test_repo.get_test_by_video(video_id)
        if not test or not test.get("is_published", True):
            raise VideoTestNotFoundError(f"No published test found for video {video_id}")
        self._ensure_student_loaded(student_id)
        vmeta = video_test_repo.get_video(video_id) or {}
        maps = video_test_repo.get_mappings(video_id)
        concepts = [
            {
                "concept_id": m["concept_id"],
                "name": (video_test_repo.get_concept(m["concept_id"]) or {}).get("name", m["concept_id"]),
                "kb_skill_id": (video_test_repo.get_concept(m["concept_id"]) or {}).get("kb_skill_id"),
                "confidence": m.get("confidence", 1.0),
                "verified": bool(m.get("verified", False)),
            }
            for m in maps
        ]
        questions_meta = []
        for pos, qid in enumerate(test.get("question_ids", []), start=1):
            q = video_test_repo.get_question(qid)
            if not q:
                continue
            questions_meta.append({
                "position": pos,
                "question_id": qid,
                "difficulty": q.get("difficulty", "medium"),
                "concept_ids": q.get("concept_ids", []),
            })
        past_attempts = self.list_attempts_for_video(student_id, video_id)
        return {
            "test_id": test["test_id"],
            "video_id": video_id,
            "domain": test.get("domain", "sde"),
            "title": test["title"],
            "description": test.get("description", ""),
            "time_limit_seconds": test.get("time_limit_seconds", 600),
            "pass_percentage": test.get("pass_percentage", 70.0),
            "is_published": bool(test.get("is_published", True)),
            "question_count": len(test.get("question_ids", [])),
            "difficulty_breakdown": test.get("difficulty_breakdown", {}),
            "video": vmeta,
            "concepts": concepts,
            "questions_meta": questions_meta,
            "history": past_attempts,
        }

    def list_attempts_for_video(self, student_id: str, video_id: str) -> Dict[str, Any]:
        """Return past attempts for a student + video with best and latest score."""
        self._ensure_student_loaded(student_id)
        v_atts = [
            self._attempts_by_id[aid]
            for aid in self._student_attempts.get(student_id, [])
            if aid in self._attempts_by_id and self._attempts_by_id[aid]["video_id"] == video_id
        ]
        v_atts.sort(key=lambda a: a.get("started_at") or "", reverse=True)
        submitted = [a for a in v_atts if a["status"] == "submitted" and a.get("score_percentage") is not None]
        in_prog = next((a for a in v_atts if a["status"] == "in_progress"), None)
        return {
            "video_id": video_id,
            "attempt_count": len(submitted),
            "best_score": max((a["score_percentage"] for a in submitted), default=None),
            "latest_score": submitted[0]["score_percentage"] if submitted else None,
            "in_progress_attempt_id": in_prog["attempt_id"] if in_prog else None,
            "attempts": [self._attempt_summary(a) for a in v_atts],
        }

    def _serialize_attempt_questions(self, att: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Serialize ordered questions & shuffled options for active attempt (NO answers/explanations)."""
        answers = att.get("answers", {})
        out: List[Dict[str, Any]] = []
        for idx, qid in enumerate(att["question_order"], start=1):
            q = video_test_repo.get_question(qid)
            if not q:
                continue
            opt_ids = att["option_orders"].get(qid) or [o["option_id"] for o in q.get("options", [])]
            options_out = []
            for oid in opt_ids:
                opt = video_test_repo.options_by_id.get(oid)
                if opt:
                    options_out.append({"option_id": oid, "text": opt["text"]})
            saved = answers.get(qid, {})
            out.append({
                "position": idx,
                "question_id": qid,
                "stem": q["stem"],
                "difficulty": q.get("difficulty", "medium"),
                "concept_ids": q.get("concept_ids", []),
                "concepts": [
                    {
                        "concept_id": cid,
                        "name": (video_test_repo.get_concept(cid) or {}).get("name", cid),
                    }
                    for cid in q.get("concept_ids", [])
                ],
                "options": options_out,
                "selected_option_id": saved.get("selected_option_id"),
                "marked_for_review": bool(saved.get("marked_for_review", False)),
            })
        return out

    def start_or_resume_attempt(
        self,
        student_id: str,
        video_id: str,
        *,
        force_new: bool = False,
        seed_override: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Create a new shuffled attempt or resume the active in_progress attempt for this student/video."""
        test = video_test_repo.get_test_by_video(video_id)
        if not test or not test.get("is_published", True):
            raise VideoTestNotFoundError(f"No published test found for video {video_id}")
        self._ensure_student_loaded(student_id)

        if not force_new:
            for aid in self._student_attempts.get(student_id, []):
                existing = self._attempts_by_id.get(aid)
                if existing and existing["video_id"] == video_id and existing["status"] == "in_progress":
                    return self._build_attempt_payload(existing, test)

        seed = int(seed_override) if seed_override is not None else (secrets.randbelow(2_000_000_000) + 1)
        rng = random.Random(seed)
        question_order = list(test.get("question_ids", []))
        rng.shuffle(question_order)

        option_orders: Dict[str, List[str]] = {}
        for qid in question_order:
            q = video_test_repo.get_question(qid)
            if not q:
                continue
            oids = [o["option_id"] for o in q.get("options", [])]
            opt_rng = random.Random(f"{seed}:{qid}")
            opt_rng.shuffle(oids)
            option_orders[qid] = oids

        attempt_id = f"ATT_{secrets.token_hex(6).upper()}"
        att: Dict[str, Any] = {
            "attempt_id": attempt_id,
            "student_id": student_id,
            "test_id": test["test_id"],
            "video_id": video_id,
            "status": "in_progress",
            "seed": seed,
            "question_order": question_order,
            "option_orders": option_orders,
            "score_percentage": None,
            "correct_count": 0,
            "incorrect_count": 0,
            "unattempted_count": len(question_order),
            "total_questions": len(question_order),
            "time_taken_seconds": None,
            "started_at": _now_iso(),
            "submitted_at": None,
            "answers": {},
        }
        self._attempts_by_id[attempt_id] = att
        self._student_attempts[student_id].insert(0, attempt_id)

        video_test_persistence.create_attempt(
            attempt_id=attempt_id,
            student_id=student_id,
            test_id=test["test_id"],
            video_id=video_id,
            seed=seed,
            question_order=question_order,
            option_orders=option_orders,
            total_questions=len(question_order),
        )
        return self._build_attempt_payload(att, test)

    def _build_attempt_payload(self, att: Dict[str, Any], test: Dict[str, Any]) -> Dict[str, Any]:
        vmeta = video_test_repo.get_video(att["video_id"]) or {}
        return {
            "attempt_id": att["attempt_id"],
            "test_id": att["test_id"],
            "video_id": att["video_id"],
            "status": att["status"],
            "title": test["title"],
            "time_limit_seconds": test.get("time_limit_seconds", 600),
            "pass_percentage": test.get("pass_percentage", 70.0),
            "total_questions": att["total_questions"],
            "started_at": att["started_at"],
            "video": vmeta,
            "questions": self._serialize_attempt_questions(att),
        }

    def save_answer(
        self,
        student_id: str,
        attempt_id: str,
        *,
        question_id: str,
        selected_option_id: Optional[str] = None,
        marked_for_review: bool = False,
    ) -> Dict[str, Any]:
        """Autosave a single response / review flag inside an in-progress attempt."""
        att = self._get_owned_attempt(student_id, attempt_id)
        if att["status"] != "in_progress":
            raise AttemptConflictError("Cannot modify answers after the attempt has been submitted")
        if question_id not in att["question_order"]:
            raise InvalidQuestionOrOptionError(f"Question {question_id} does not belong to attempt {attempt_id}")
        valid_oids = att["option_orders"].get(question_id, [])
        if selected_option_id is not None and selected_option_id not in valid_oids:
            raise InvalidQuestionOrOptionError(
                f"Option {selected_option_id} does not belong to question {question_id}"
            )

        att["answers"][question_id] = {
            "selected_option_id": selected_option_id,
            "marked_for_review": bool(marked_for_review),
            "is_correct": None,
        }
        video_test_persistence.upsert_attempt_answer(
            attempt_id=attempt_id,
            question_id=question_id,
            selected_option_id=selected_option_id,
            marked_for_review=bool(marked_for_review),
        )
        answered_count = sum(1 for v in att["answers"].values() if v.get("selected_option_id"))
        marked_count = sum(1 for v in att["answers"].values() if v.get("marked_for_review"))
        return {
            "attempt_id": attempt_id,
            "question_id": question_id,
            "selected_option_id": selected_option_id,
            "marked_for_review": bool(marked_for_review),
            "answered_count": answered_count,
            "unattempted_count": max(0, att["total_questions"] - answered_count),
            "marked_count": marked_count,
        }

    def _compute_concept_breakdown(self, att: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Dict[str, List[int]]]:
        """Compute per-concept stats and per-kb_skill_id tallies ([correct, total])."""
        concept_stats: Dict[str, Dict[str, Any]] = {}
        skill_tallies: Dict[str, List[int]] = defaultdict(lambda: [0, 0])

        for qid in att["question_order"]:
            q = video_test_repo.get_question(qid)
            if not q:
                continue
            correct_oid = video_test_repo.correct_option_by_question.get(qid)
            ans = att["answers"].get(qid, {})
            sel_oid = ans.get("selected_option_id")
            is_corr = (sel_oid == correct_oid) if sel_oid is not None else None

            cids = q.get("concept_ids", []) or []
            seen_skills_for_q = set()
            for cid in cids:
                c = video_test_repo.get_concept(cid) or {}
                cs = concept_stats.setdefault(cid, {
                    "concept_id": cid,
                    "name": c.get("name", cid),
                    "kb_skill_id": c.get("kb_skill_id"),
                    "total": 0,
                    "correct": 0,
                    "incorrect": 0,
                    "unattempted": 0,
                })
                cs["total"] += 1
                if is_corr is True:
                    cs["correct"] += 1
                elif is_corr is False:
                    cs["incorrect"] += 1
                else:
                    cs["unattempted"] += 1

                sk = c.get("kb_skill_id")
                if sk and sk not in seen_skills_for_q:
                    seen_skills_for_q.add(sk)
                    skill_tallies[sk][1] += 1
                    if is_corr is True:
                        skill_tallies[sk][0] += 1

        breakdown: List[Dict[str, Any]] = []
        for cs in concept_stats.values():
            tot = cs["total"]
            pct = round((cs["correct"] / tot) * 100.0, 1) if tot > 0 else 0.0
            attempted = cs["correct"] + cs["incorrect"]
            if attempted == 0:
                strength = "unattempted"
            elif pct >= 70.0:
                strength = "strong"
            else:
                strength = "weak"
            breakdown.append({**cs, "accuracy_percentage": pct, "status": strength})

        breakdown.sort(key=lambda x: (x["accuracy_percentage"], x["name"]))
        return breakdown, skill_tallies

    def _record_skill_and_plan_evidence(
        self,
        student_id: str,
        att: Dict[str, Any],
        score_pct: float,
        skill_tallies: Dict[str, List[int]],
    ) -> None:
        """Feed topic_test evidence into diagnostic_service, DB ledger, and plan_service."""
        try:
            from app.services.diagnostic_service import diagnostic_service
            from app.services.plan_service import plan_service

            for skill_id, (corr_cnt, tot_cnt) in skill_tallies.items():
                if tot_cnt <= 0:
                    continue
                skill_pct = round((corr_cnt / tot_cnt) * 100.0, 2)
                # Note: intentionally do not prefix with "Diagnostic item"/"Track question"/"Adaptive item"
                # so MasteryEvaluator.timed_results() treats each submitted video quiz as a timed topic_test.
                notes = (
                    f"Video test {att['video_id']} ({att['attempt_id']}) - "
                    f"{corr_cnt}/{tot_cnt} ({round(skill_pct)}%)"
                )
                diagnostic_service.add_evidence(
                    student_id=student_id,
                    skill_id=skill_id,
                    source_type="topic_test",
                    score=skill_pct,
                    notes=notes,
                    reliability_tier="strong",
                )
                persistence.insert_evidence(
                    student_id=student_id,
                    skill_id=skill_id,
                    source_type="topic_test",
                    score=skill_pct,
                    notes=notes,
                )
                for st in diagnostic_service.skill_states.get(student_id, []):
                    if st.skill_id == skill_id:
                        persistence.upsert_skill_state(
                            student_id=student_id,
                            skill_id=st.skill_id,
                            status=st.status.value,
                            score=st.score,
                            confidence=st.confidence,
                            evidence_count=st.evidence_count,
                        )
                        break

            plan_service.create_or_update_plan(
                student_id,
                trigger="evidence:topic_test",
                reasons=[f"Video quiz {att['video_id']} submitted ({score_pct:.0f}%)"],
            )
        except Exception as exc:
            logger.warning("Non-fatal error feeding video test evidence for %s: %s", student_id, exc)

    def submit_attempt(
        self,
        student_id: str,
        attempt_id: str,
        *,
        time_taken_seconds: Optional[int] = None,
        answers_snapshot: Optional[Dict[str, Optional[str]]] = None,
    ) -> Dict[str, Any]:
        """Grade attempt server-side (idempotent on re-submission) and feed skill evidence."""
        att = self._get_owned_attempt(student_id, attempt_id)
        if att["status"] == "submitted":
            review = self.get_attempt_review(student_id, attempt_id)
            review["idempotent_replay"] = True
            return review

        # Apply optional final snapshot (safely validated) in case client flushed pending clicks on submit
        if answers_snapshot:
            for qid, sel_oid in answers_snapshot.items():
                if qid not in att["question_order"]:
                    continue
                valid_oids = att["option_orders"].get(qid, [])
                if sel_oid is not None and sel_oid not in valid_oids:
                    raise InvalidQuestionOrOptionError(
                        f"Option {sel_oid} does not belong to question {qid}"
                    )
                prev_marked = bool(att["answers"].get(qid, {}).get("marked_for_review", False))
                att["answers"][qid] = {
                    "selected_option_id": sel_oid,
                    "marked_for_review": prev_marked,
                    "is_correct": None,
                }

        correct_cnt = 0
        incorrect_cnt = 0
        unattempted_cnt = 0
        graded_rows: List[Dict[str, Any]] = []

        for qid in att["question_order"]:
            correct_oid = video_test_repo.correct_option_by_question.get(qid)
            ans = att["answers"].setdefault(qid, {"selected_option_id": None, "marked_for_review": False, "is_correct": None})
            sel_oid = ans.get("selected_option_id")
            if sel_oid is None:
                ans["is_correct"] = None
                unattempted_cnt += 1
            elif sel_oid == correct_oid:
                ans["is_correct"] = True
                correct_cnt += 1
            else:
                ans["is_correct"] = False
                incorrect_cnt += 1
            graded_rows.append({
                "question_id": qid,
                "selected_option_id": sel_oid,
                "marked_for_review": bool(ans.get("marked_for_review", False)),
                "is_correct": ans["is_correct"],
            })

        total = len(att["question_order"])
        score_pct = round((correct_cnt / total) * 100.0, 2) if total > 0 else 0.0
        elapsed = max(0, int(time_taken_seconds)) if time_taken_seconds is not None else 0

        att["status"] = "submitted"
        att["score_percentage"] = score_pct
        att["correct_count"] = correct_cnt
        att["incorrect_count"] = incorrect_cnt
        att["unattempted_count"] = unattempted_cnt
        att["total_questions"] = total
        att["time_taken_seconds"] = elapsed
        att["submitted_at"] = _now_iso()

        video_test_persistence.submit_attempt_result(
            attempt_id=attempt_id,
            score_percentage=score_pct,
            correct_count=correct_cnt,
            incorrect_count=incorrect_cnt,
            unattempted_count=unattempted_cnt,
            time_taken_seconds=elapsed,
            graded_answers=graded_rows,
        )

        _, skill_tallies = self._compute_concept_breakdown(att)
        self._record_skill_and_plan_evidence(student_id, att, score_pct, skill_tallies)

        review = self.get_attempt_review(student_id, attempt_id)
        review["idempotent_replay"] = False
        return review

    def get_attempt_review(self, student_id: str, attempt_id: str) -> Dict[str, Any]:
        """Build complete BYJU'S-style post-submission review with explanations & concept analytics."""
        att = self._get_owned_attempt(student_id, attempt_id)
        if att["status"] != "submitted":
            raise AttemptConflictError("Attempt must be submitted before viewing solutions and review")

        test = video_test_repo.get_test_by_id(att["test_id"]) or {}
        vmeta = video_test_repo.get_video(att["video_id"]) or {}
        breakdown, _ = self._compute_concept_breakdown(att)

        review_questions: List[Dict[str, Any]] = []
        for idx, qid in enumerate(att["question_order"], start=1):
            q = video_test_repo.get_question(qid)
            if not q:
                continue
            correct_oid = video_test_repo.correct_option_by_question.get(qid)
            ans = att["answers"].get(qid, {})
            sel_oid = ans.get("selected_option_id")
            if sel_oid is None:
                q_status = "unattempted"
            elif sel_oid == correct_oid:
                q_status = "correct"
            else:
                q_status = "incorrect"

            opt_ids = att["option_orders"].get(qid) or [o["option_id"] for o in q.get("options", [])]
            options_out = []
            for oid in opt_ids:
                opt = video_test_repo.options_by_id.get(oid)
                if opt:
                    options_out.append({
                        "option_id": oid,
                        "text": opt["text"],
                        "is_correct": bool(oid == correct_oid),
                    })

            review_questions.append({
                "position": idx,
                "question_id": qid,
                "stem": q["stem"],
                "difficulty": q.get("difficulty", "medium"),
                "status": q_status,
                "selected_option_id": sel_oid,
                "correct_option_id": correct_oid,
                "marked_for_review": bool(ans.get("marked_for_review", False)),
                "explanation": q.get("explanation", ""),
                "explanation_generated": bool(q.get("explanation_generated", False)),
                "source_name": q.get("source_name", ""),
                "source_url": q.get("source_url", ""),
                "licence": q.get("licence", ""),
                "options": options_out,
                "concepts": [
                    {
                        "concept_id": cid,
                        "name": (video_test_repo.get_concept(cid) or {}).get("name", cid),
                        "kb_skill_id": (video_test_repo.get_concept(cid) or {}).get("kb_skill_id"),
                    }
                    for cid in q.get("concept_ids", [])
                ],
            })

        pass_pct = float(test.get("pass_percentage", 70.0))
        score_pct = float(att.get("score_percentage") or 0.0)
        return {
            "attempt_id": att["attempt_id"],
            "test_id": att["test_id"],
            "video_id": att["video_id"],
            "title": test.get("title", f"Video Quiz {att['video_id']}"),
            "status": att["status"],
            "score_percentage": score_pct,
            "pass_percentage": pass_pct,
            "passed": score_pct >= pass_pct,
            "correct_count": att["correct_count"],
            "incorrect_count": att["incorrect_count"],
            "unattempted_count": att["unattempted_count"],
            "total_questions": att["total_questions"],
            "time_taken_seconds": att.get("time_taken_seconds") or 0,
            "started_at": att.get("started_at"),
            "submitted_at": att.get("submitted_at"),
            "video": vmeta,
            "concept_breakdown": breakdown,
            "strong_concepts": [c for c in breakdown if c["status"] == "strong"],
            "weak_concepts": [c for c in breakdown if c["status"] == "weak"],
            "questions": review_questions,
        }


video_test_service = VideoTestService()
