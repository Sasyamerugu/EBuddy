"""
Video-wise MCQ test session lifecycle, deterministic shuffling, server-side
grading, review payload assembly, and skill/plan evidence integration.
"""
from __future__ import annotations

import logging
import random
import re
import secrets
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.config import MIN_TYPE_QUESTIONS
from app.db import persistence, video_test_persistence
from app.kb.video_test_repo import video_test_repo
from app.services.adaptive_routing_service import _now_iso, adaptive_routing_service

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


_OPT_LETTERS = ("A", "B", "C", "D")
_EXP_AFFIRM_RE = re.compile(
    r"\b(?:option|choice|answer)\s*\(?([A-D])\)?(?:[^.]{0,40}?)\b(?:is\s+(?:the\s+)?correct|correctly)\b|\b([A-D])\s+is\s+(?:the\s+)?correct\b",
    re.I,
)
_EXP_LIST_RE = re.compile(
    r"\b((?:options|choices)\s+)(\(?[A-D]\)?(?:\s*(?:,\s*(?:and|or)|/|and|or|,)\s*\(?[A-D]\)?)+|\(?[A-D]\)?)\b",
    re.I,
)
_EXP_SINGLE_RE = re.compile(r"\b((?:option|choice|answer)\s+\(?)([A-D])(\)?)\b", re.I)
_EXP_PRED_RE = re.compile(r"\b([A-D])(\s+(?:is|are)\s+(?:the\s+)?(?:correct|right|incorrect|wrong)\b)", re.I)
_EXP_WHILE_RE = re.compile(
    r"\b(while\s+)([A-D])(\s+(?:incorrectly|wrongly|only|does|fails|is|returns|misses|introduces|assumes|omits)\b)",
    re.I,
)
_EXP_LETTER_RE = re.compile(r"\b([A-D])\b", re.I)


def remap_explanation_letters(
    explanation: str,
    orig_options: List[Dict[str, Any]],
    shuffled_option_ids: List[str],
) -> str:
    """
    Map canonical option letters (A-D) in an explanation to the attempt's shuffled display letters,
    or strip option-letter references when the explanation's claimed letter conflicts with is_correct.
    """
    if not explanation:
        return explanation
    orig_by_oid = {
        o["option_id"]: _OPT_LETTERS[idx]
        for idx, o in enumerate(orig_options)
        if idx < 4 and o.get("option_id")
    }
    shuf_by_oid = {oid: _OPT_LETTERS[idx] for idx, oid in enumerate(shuffled_option_ids) if idx < 4}
    letter_map = {orig_by_oid[oid]: shuf_by_oid[oid] for oid in orig_by_oid if oid in shuf_by_oid}
    orig_corr = next(
        (_OPT_LETTERS[idx] for idx, o in enumerate(orig_options) if idx < 4 and o.get("is_correct")),
        None,
    )

    reliable = len(orig_options) == 4 and len(letter_map) == 4 and orig_corr is not None
    if reliable:
        for m in _EXP_AFFIRM_RE.finditer(explanation):
            claimed = (m.group(1) or m.group(2) or "").upper()
            if claimed in _OPT_LETTERS and claimed != orig_corr:
                reliable = False
                break

    if not reliable:
        out = re.sub(
            r"\b(?:options|choices)\s+\(?[A-D]\)?(?:\s*(?:,\s*(?:and|or)|/|and|or|,)\s*\(?[A-D]\)?)*",
            "the other options",
            explanation,
            flags=re.I,
        )
        out = re.sub(r"\b(?:option|choice)\s+\(?[A-D]\)?", "this option", out, flags=re.I)
        out = re.sub(r"\banswer\s+\(?[A-D]\)?", "this answer", out, flags=re.I)
        out = re.sub(r"\b[A-D](\s+is\s+(?:the\s+)?(?:correct|right|incorrect|wrong)\b)", r"this choice\1", out, flags=re.I)
        return re.sub(r"(^|[.!?]\s+)this\b", lambda m: f"{m.group(1)}This", out)

    tags = {ch: f"\x00OPT{idx}\x00" for idx, ch in enumerate(_OPT_LETTERS)}

    def _tag(ch: str) -> str:
        t = tags[ch.upper()]
        return t.lower() if ch.islower() else t

    out = _EXP_LIST_RE.sub(
        lambda m: m.group(1) + _EXP_LETTER_RE.sub(lambda lm: _tag(lm.group(1)), m.group(2)),
        explanation,
    )
    out = _EXP_SINGLE_RE.sub(lambda m: m.group(1) + _tag(m.group(2)) + m.group(3), out)
    out = _EXP_PRED_RE.sub(lambda m: _tag(m.group(1)) + m.group(2), out)
    out = _EXP_WHILE_RE.sub(lambda m: m.group(1) + _tag(m.group(2)) + m.group(3), out)

    for idx, orig in enumerate(_OPT_LETTERS):
        shuf = letter_map[orig]
        out = out.replace(f"\x00opt{idx}\x00", shuf.lower()).replace(f"\x00OPT{idx}\x00", shuf)
    return out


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
        adaptive_routing_service.reset()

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

    @staticmethod
    def _allowed_languages_for_video(video_id: str, step_number: Optional[int]) -> Optional[set[str]]:
        """Keep Step 1 / Step 28 playlist language coherent without mixing syntaxes."""
        if video_id == "SDE-R01A":
            return {"python", "agnostic"}
        if video_id == "SDE-R01B":
            return {"agnostic", "python", "c"}
        if video_id == "SDE-R01C":
            return {"java", "cpp", "agnostic"}
        if step_number == 28:
            # Prefer OOP-consistent languages without mixing Python-only & Java-only unless agnostic
            return {"agnostic", "java", "python", "cpp"}
        return None

    @classmethod
    def _draw_balanced_from_pool(
        cls,
        pool_qids: List[str],
        seed: int,
        draw_count: int,
        subtopics: List[str],
        step_number: Optional[int],
        video_id: str,
    ) -> List[str]:
        """
        Draw a seed-reproducible balanced subset from the step's pool:
        - Respects playlist language tag (Step 1: Python / CS50 / Java+C++)
        - Covers every sub-topic in `subtopics` (>= 1 each when available)
        - Aims for ~40% easy / ~40% medium / ~20% hard
        """
        rng = random.Random(seed)
        allowed_langs = cls._allowed_languages_for_video(video_id, step_number)
        if allowed_langs:
            lang_filtered = [
                qid for qid in pool_qids
                if ((video_test_repo.get_question(qid) or {}).get("language_tag") or "agnostic") in allowed_langs
            ]
            eligible = lang_filtered if len(lang_filtered) >= min(draw_count, len(pool_qids)) else list(pool_qids)
        else:
            eligible = list(pool_qids)

        if len(eligible) <= draw_count or draw_count <= 0:
            chosen = list(eligible)
            rng.shuffle(chosen)
            return chosen

        by_sub: Dict[str, List[str]] = defaultdict(list)
        for qid in eligible:
            q = video_test_repo.get_question(qid)
            st_val = video_test_repo.resolve_subtopic(q, subtopics)
            by_sub[st_val if st_val != "General" else ""].append(qid)
        for lst in by_sub.values():
            rng.shuffle(lst)

        quotas = {
            "easy": max(1, round(draw_count * 0.4)),
            "medium": max(1, round(draw_count * 0.4)),
            "hard": max(1, draw_count - 2 * max(1, round(draw_count * 0.4))),
        }
        chosen: List[str] = []
        chosen_set: set[str] = set()
        diff_counts: Dict[str, int] = defaultdict(int)
        type_counts: Dict[str, int] = defaultdict(int)
        covered_subs: set[str] = set()
        # Reserve up to 4 conceptual + up to 4 applied questions when draw_count permits
        half_target = min(4, draw_count // 2) if draw_count >= 2 else 0
        type_quotas = {
            "conceptual": half_target,
            "applied": min(4, draw_count - half_target) if draw_count >= 2 else 0,
        }

        def _pick(qid: str) -> None:
            q = video_test_repo.get_question(qid) or {}
            chosen.append(qid)
            chosen_set.add(qid)
            d = q.get("difficulty", "medium")
            diff_counts[d] += 1
            qt = q.get("question_type") or "unknown"
            type_counts[qt] += 1
            st = video_test_repo.resolve_subtopic(q, subtopics)
            if st and st != "General":
                covered_subs.add(st)

        # 1. Fill question_type balance first (up to 4 conceptual & 4 applied),
        # preferring uncovered sub-topics and unfilled E/M/H difficulty quotas.
        shuffled_eligible = list(eligible)
        rng.shuffle(shuffled_eligible)
        type_order = ["conceptual", "applied"]
        rng.shuffle(type_order)
        for qt in type_order:
            q_target = type_quotas.get(qt, 0)
            while type_counts[qt] < q_target and len(chosen) < draw_count:
                cands = [
                    qid for qid in shuffled_eligible
                    if qid not in chosen_set
                    and ((video_test_repo.get_question(qid) or {}).get("question_type") or "unknown") == qt
                ]
                if not cands:
                    break
                cands.sort(
                    key=lambda qid: (
                        0 if video_test_repo.resolve_subtopic(video_test_repo.get_question(qid), subtopics) not in covered_subs else 1,
                        0
                        if diff_counts[(video_test_repo.get_question(qid) or {}).get("difficulty", "medium")]
                        < quotas.get((video_test_repo.get_question(qid) or {}).get("difficulty", "medium"), 0)
                        else 1,
                    )
                )
                _pick(cands[0])

        # 2. Cover every remaining sub-topic not yet covered (shuffled order per seed)
        st_order = list(subtopics)
        rng.shuffle(st_order)
        for st in st_order:
            if len(chosen) >= draw_count:
                break
            if st in covered_subs:
                continue
            cands = [qid for qid in by_sub.get(st, []) if qid not in chosen_set]
            if not cands:
                continue
            cands.sort(
                key=lambda qid: (
                    0
                    if diff_counts[(video_test_repo.get_question(qid) or {}).get("difficulty", "medium")]
                    < quotas.get((video_test_repo.get_question(qid) or {}).get("difficulty", "medium"), 0)
                    else 1
                )
            )
            _pick(cands[0])

        # 3. Top up matching target E/M/H quotas
        for diff in ("easy", "medium", "hard"):
            while diff_counts[diff] < quotas[diff] and len(chosen) < draw_count:
                nxt = next(
                    (
                        qid for qid in shuffled_eligible
                        if qid not in chosen_set
                        and (video_test_repo.get_question(qid) or {}).get("difficulty", "medium") == diff
                    ),
                    None,
                )
                if nxt is None:
                    break
                _pick(nxt)

        # 4. Fill any remaining slots randomly
        for qid in shuffled_eligible:
            if len(chosen) >= draw_count:
                break
            if qid not in chosen_set:
                _pick(qid)

        rng.shuffle(chosen)
        return chosen

    def list_tests_for_student(
        self,
        student_id: str,
        domain: str = "sde",
        phase_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List all video tests with student's best/latest/in-progress stats shared per step."""
        self._ensure_student_loaded(student_id)
        active_tier = adaptive_routing_service.get_tier(student_id, track_id=domain)
        active_rev = adaptive_routing_service.get_active_revision(student_id, track_id=domain)
        rev_step = int(active_rev["step_number"]) if active_rev else None
        attempts_by_test: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for aid in self._student_attempts.get(student_id, []):
            att = self._attempts_by_id.get(aid)
            if att:
                attempts_by_test[att["test_id"]].append(att)

        out: List[Dict[str, Any]] = []
        for t in video_test_repo.list_tests(domain=domain, phase_id=phase_id, published_only=False):
            vid = t["video_id"]
            vmeta = video_test_repo.get_video(vid) or {}
            step_num = t.get("step_number") or vmeta.get("step_number")
            t_atts = attempts_by_test.get(t["test_id"], [])
            submitted = [a for a in t_atts if a["status"] == "submitted" and a.get("score_percentage") is not None]
            in_prog = next((a for a in t_atts if a["status"] == "in_progress"), None)
            best_score = max((a["score_percentage"] for a in submitted), default=None)
            latest_score = submitted[0]["score_percentage"] if submitted else None
            latest_tier = None
            if submitted:
                lv = str(submitted[0].get("video_id") or "")
                latest_tier = lv[-1] if lv and lv[-1] in ("A", "B", "C") else "A"
            # Effective video for display: completed steps keep their submitted tier; upcoming steps use active_tier
            eff_tier = latest_tier if submitted else active_tier
            eff_vid = vid
            if domain in ("sde", "da") and step_num is not None:
                cand_vid = f"{domain.upper()}-R{int(step_num):02d}{eff_tier}"
                if video_test_repo.get_video(cand_vid):
                    eff_vid = cand_vid
            eff_vmeta = video_test_repo.get_video(eff_vid) or vmeta
            step_revision = bool(rev_step is not None and step_num is not None and int(step_num) == rev_step)
            step_on_hold = bool(rev_step is not None and step_num is not None and int(step_num) > rev_step)
            maps = video_test_repo.get_mappings(vid)
            concepts = [
                {
                    "concept_id": m["concept_id"],
                    "name": (video_test_repo.get_concept(m["concept_id"]) or {}).get("name", m["concept_id"]),
                    "confidence": m.get("confidence", 1.0),
                }
                for m in maps
            ]
            pool_size = len(t.get("question_ids", []))
            draw_cnt = int(t.get("draw_count") or pool_size)
            is_pub = bool(t.get("is_published", True))
            out.append({
                "test_id": t["test_id"],
                "step_number": t.get("step_number") or vmeta.get("step_number"),
                "video_id": vid,
                "playlist_video_ids": t.get("playlist_video_ids") or [vid],
                "domain": t.get("domain", "sde"),
                "phase_id": vmeta.get("phase_id", ""),
                "tier": vmeta.get("tier"),
                "topic_skill": vmeta.get("topic_skill", ""),
                "resource_title": vmeta.get("resource_title", ""),
                "video_url": vmeta.get("url", ""),
                "title": t["title"],
                "test_mode": t.get("test_mode", "step"),
                "subtopics": t.get("subtopics") or [],
                "draw_count": min(draw_cnt, pool_size) if is_pub else 0,
                "pool_size": pool_size,
                "question_count": min(draw_cnt, pool_size) if is_pub else 0,
                "time_limit_seconds": t.get("time_limit_seconds", 600),
                "pass_percentage": t.get("pass_percentage", 70.0),
                "is_published": is_pub,
                "unpublished_reason": t.get("unpublished_reason"),
                "difficulty_breakdown": t.get("difficulty_breakdown", {}),
                "concepts": concepts,
                "attempt_count": len(submitted),
                "best_score": best_score,
                "latest_score": latest_score,
                "latest_submitted_tier": latest_tier,
                "active_tier": active_tier,
                "effective_tier": eff_tier,
                "effective_video_id": eff_vid,
                "effective_resource_title": eff_vmeta.get("resource_title", ""),
                "effective_video_url": eff_vmeta.get("url", ""),
                "revision_active": step_revision,
                "weak_subtopics": list(active_rev.get("weak_subtopics", [])) if step_revision and active_rev else [],
                "on_hold": step_on_hold,
                "in_progress_attempt_id": in_prog["attempt_id"] if in_prog else None,
                "latest_submitted_attempt_id": submitted[0]["attempt_id"] if submitted else None,
            })
        return out

    def get_test_for_video(self, student_id: str, video_id: str) -> Dict[str, Any]:
        """Get test overview + pool metadata WITHOUT correct answers or explanations."""
        test = video_test_repo.get_test_by_video(video_id)
        if not test:
            raise VideoTestNotFoundError(f"No test configured for video {video_id}")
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
        is_pub = bool(test.get("is_published", True))
        valid_subs = list(test.get("subtopics") or [])
        pool_qids = test.get("question_ids", []) if is_pub else []
        questions_meta = []
        for pos, qid in enumerate(pool_qids, start=1):
            q = video_test_repo.get_question(qid)
            if not q:
                continue
            questions_meta.append({
                "position": pos,
                "question_id": qid,
                "difficulty": q.get("difficulty", "medium"),
                "sub_topic": video_test_repo.resolve_subtopic(q, valid_subs),
                "concept_ids": q.get("concept_ids", []),
            })
        past_attempts = self.list_attempts_for_video(student_id, video_id)
        draw_cnt = int(test.get("draw_count") or len(pool_qids))
        return {
            "test_id": test["test_id"],
            "step_number": test.get("step_number") or vmeta.get("step_number"),
            "video_id": video_id,
            "playlist_video_ids": test.get("playlist_video_ids") or [video_id],
            "domain": test.get("domain", "sde"),
            "title": test["title"],
            "description": test.get("description", ""),
            "test_mode": test.get("test_mode", "step"),
            "subtopics": test.get("subtopics") or [],
            "subtopic_coverage": test.get("subtopic_coverage") or {},
            "time_limit_seconds": test.get("time_limit_seconds", 600),
            "pass_percentage": test.get("pass_percentage", 70.0),
            "is_published": is_pub,
            "unpublished_reason": test.get("unpublished_reason"),
            "pool_size": len(pool_qids),
            "draw_count": min(draw_cnt, len(pool_qids)) if is_pub else 0,
            "question_count": min(draw_cnt, len(pool_qids)) if is_pub else 0,
            "difficulty_breakdown": test.get("difficulty_breakdown", {}),
            "video": vmeta,
            "concepts": concepts,
            "questions_meta": questions_meta,
            "history": past_attempts,
        }

    def list_attempts_for_video(self, student_id: str, video_id: str) -> Dict[str, Any]:
        """Return past attempts for a student across any playlist sharing this video's step test."""
        self._ensure_student_loaded(student_id)
        test = video_test_repo.get_test_by_video(video_id)
        target_tid = test["test_id"] if test else None
        v_atts = [
            self._attempts_by_id[aid]
            for aid in self._student_attempts.get(student_id, [])
            if aid in self._attempts_by_id
            and (
                (target_tid and self._attempts_by_id[aid]["test_id"] == target_tid)
                or self._attempts_by_id[aid]["video_id"] == video_id
            )
        ]
        v_atts.sort(key=lambda a: a.get("started_at") or "", reverse=True)
        submitted = [a for a in v_atts if a["status"] == "submitted" and a.get("score_percentage") is not None]
        in_prog = next((a for a in v_atts if a["status"] == "in_progress"), None)
        return {
            "video_id": video_id,
            "test_id": target_tid,
            "attempt_count": len(submitted),
            "best_score": max((a["score_percentage"] for a in submitted), default=None),
            "latest_score": submitted[0]["score_percentage"] if submitted else None,
            "in_progress_attempt_id": in_prog["attempt_id"] if in_prog else None,
            "attempts": [self._attempt_summary(a) for a in v_atts],
        }

    def _serialize_attempt_questions(self, att: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Serialize ordered questions & shuffled options for active attempt (NO answers/explanations)."""
        answers = att.get("answers", {})
        test = video_test_repo.get_test_by_id(att["test_id"]) or {}
        valid_subs = list(test.get("subtopics") or [])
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
                "sub_topic": video_test_repo.resolve_subtopic(q, valid_subs),
                "language_tag": q.get("language_tag") or "agnostic",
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
                if existing and existing["test_id"] == test["test_id"] and existing["status"] == "in_progress":
                    return self._build_attempt_payload(existing, test)

        seed = int(seed_override) if seed_override is not None else (secrets.randbelow(2_000_000_000) + 1)
        pool_qids = list(test.get("question_ids", []))
        draw_cnt = int(test.get("draw_count") or len(pool_qids))
        question_order = self._draw_balanced_from_pool(
            pool_qids=pool_qids,
            seed=seed,
            draw_count=draw_cnt,
            subtopics=list(test.get("subtopics") or []),
            step_number=test.get("step_number"),
            video_id=video_id,
        )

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

    def _compute_type_and_subtopic_metrics(
        self,
        att: Dict[str, Any],
    ) -> Tuple[Optional[float], Optional[float], int, int, List[Dict[str, Any]]]:
        """Compute conceptual/applied type scores (None if < MIN_TYPE_QUESTIONS) and per-subtopic breakdown."""
        test = video_test_repo.get_test_by_id(att["test_id"]) or {}
        valid_subs = list(test.get("subtopics") or [])
        type_totals: Dict[str, int] = {"conceptual": 0, "applied": 0}
        type_correct: Dict[str, int] = {"conceptual": 0, "applied": 0}
        sub_stats: Dict[str, Dict[str, Any]] = {}

        for qid in att["question_order"]:
            q = video_test_repo.get_question(qid)
            if not q:
                continue
            correct_oid = video_test_repo.correct_option_by_question.get(qid)
            ans = att["answers"].get(qid, {})
            sel_oid = ans.get("selected_option_id")
            is_corr = (sel_oid == correct_oid) if sel_oid is not None else None

            qt = q.get("question_type") or "unknown"
            if qt in type_totals:
                type_totals[qt] += 1
                if is_corr is True:
                    type_correct[qt] += 1

            sub = video_test_repo.resolve_subtopic(q, valid_subs)
            ss = sub_stats.setdefault(sub, {
                "sub_topic": sub,
                "total": 0,
                "correct": 0,
                "incorrect": 0,
                "unattempted": 0,
            })
            ss["total"] += 1
            if is_corr is True:
                ss["correct"] += 1
            elif is_corr is False:
                ss["incorrect"] += 1
            else:
                ss["unattempted"] += 1

        c_n = type_totals["conceptual"]
        a_n = type_totals["applied"]
        c_pct = round((type_correct["conceptual"] / c_n) * 100.0, 2) if c_n >= MIN_TYPE_QUESTIONS else None
        a_pct = round((type_correct["applied"] / a_n) * 100.0, 2) if a_n >= MIN_TYPE_QUESTIONS else None

        sub_breakdown: List[Dict[str, Any]] = []
        for ss in sub_stats.values():
            tot = ss["total"]
            pct = round((ss["correct"] / tot) * 100.0, 1) if tot > 0 else 0.0
            attempted = ss["correct"] + ss["incorrect"]
            if attempted == 0 and tot > 0:
                status = "weak"
            elif pct >= 70.0:
                status = "strong"
            else:
                status = "weak"
            sub_breakdown.append({**ss, "accuracy_percentage": pct, "status": status})

        sub_breakdown.sort(key=lambda x: (x["accuracy_percentage"], x["sub_topic"]))
        return c_pct, a_pct, c_n, a_n, sub_breakdown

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

        c_pct, a_pct, c_n, a_n, sub_breakdown = self._compute_type_and_subtopic_metrics(att)

        att["status"] = "submitted"
        att["score_percentage"] = score_pct
        att["correct_count"] = correct_cnt
        att["incorrect_count"] = incorrect_cnt
        att["unattempted_count"] = unattempted_cnt
        att["total_questions"] = total
        att["time_taken_seconds"] = elapsed
        att["conceptual_pct"] = c_pct
        att["applied_pct"] = a_pct
        att["conceptual_n"] = c_n
        att["applied_n"] = a_n
        att["submitted_at"] = _now_iso()

        video_test_persistence.submit_attempt_result(
            attempt_id=attempt_id,
            score_percentage=score_pct,
            correct_count=correct_cnt,
            incorrect_count=incorrect_cnt,
            unattempted_count=unattempted_cnt,
            time_taken_seconds=elapsed,
            graded_answers=graded_rows,
            conceptual_pct=c_pct,
            applied_pct=a_pct,
            conceptual_n=c_n,
            applied_n=a_n,
        )

        all_student_atts = [
            self._attempts_by_id[aid]
            for aid in self._student_attempts.get(student_id, [])
            if aid in self._attempts_by_id
        ]
        created_offer = adaptive_routing_service.evaluate_submission(
            student_id,
            att,
            all_student_atts,
            subtopic_breakdown=sub_breakdown,
        )

        _, skill_tallies = self._compute_concept_breakdown(att)
        self._record_skill_and_plan_evidence(student_id, att, score_pct, skill_tallies)

        review = self.get_attempt_review(student_id, attempt_id)
        review["offer"] = created_offer
        review["idempotent_replay"] = False
        return review

    def get_attempt_review(self, student_id: str, attempt_id: str) -> Dict[str, Any]:
        """Build complete BYJU'S-style post-submission review with explanations & concept analytics."""
        att = self._get_owned_attempt(student_id, attempt_id)
        if att["status"] != "submitted":
            raise AttemptConflictError("Attempt must be submitted before viewing solutions and review")

        test = video_test_repo.get_test_by_id(att["test_id"]) or {}
        valid_subs = list(test.get("subtopics") or [])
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
                "sub_topic": video_test_repo.resolve_subtopic(q, valid_subs),
                "language_tag": q.get("language_tag") or "agnostic",
                "status": q_status,
                "selected_option_id": sel_oid,
                "correct_option_id": correct_oid,
                "marked_for_review": bool(ans.get("marked_for_review", False)),
                "explanation": remap_explanation_letters(
                    q.get("explanation", ""),
                    q.get("options", []),
                    opt_ids,
                ),
                "explanation_generated": bool(q.get("explanation_generated", False)),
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
        c_pct, a_pct, c_n, a_n, sub_breakdown = self._compute_type_and_subtopic_metrics(att)
        if "conceptual_pct" in att:
            c_pct = att["conceptual_pct"]
        if "applied_pct" in att:
            a_pct = att["applied_pct"]
        all_student_atts = [
            self._attempts_by_id[aid]
            for aid in self._student_attempts.get(student_id, [])
            if aid in self._attempts_by_id
        ]
        test_domain = test.get("domain") or "sde"
        adaptive_state = adaptive_routing_service.get_adaptive_state(student_id, all_student_atts, track_id=test_domain)
        matching_offer = next(
            (o for o in adaptive_state.get("pending_offers", []) if o.get("source_attempt_id") == att["attempt_id"]),
            None,
        )
        return {
            "attempt_id": att["attempt_id"],
            "test_id": att["test_id"],
            "video_id": att["video_id"],
            "step_number": test.get("step_number") or vmeta.get("step_number"),
            "title": test.get("title", f"Video Quiz {att['video_id']}"),
            "status": att["status"],
            "score_percentage": score_pct,
            "conceptual_pct": c_pct,
            "applied_pct": a_pct,
            "conceptual_n": att.get("conceptual_n", c_n),
            "applied_n": att.get("applied_n", a_n),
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
            "subtopic_breakdown": sub_breakdown,
            "weak_subtopics": [s["sub_topic"] for s in sub_breakdown if s["status"] == "weak"],
            "strong_concepts": [c for c in breakdown if c["status"] == "strong"],
            "weak_concepts": [c for c in breakdown if c["status"] == "weak"],
            "offer": matching_offer,
            "adaptive_state": adaptive_state,
            "questions": review_questions,
        }

    def get_student_attempts_snapshot(self, student_id: str) -> List[Dict[str, Any]]:
        """Return all in-memory/DB-loaded attempts for a student (including unsynced test mode)."""
        self._ensure_student_loaded(student_id)
        return [
            dict(self._attempts_by_id[aid])
            for aid in self._student_attempts.get(student_id, [])
            if aid in self._attempts_by_id
        ]


video_test_service = VideoTestService()
