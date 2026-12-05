"""
PostgreSQL persistence helpers for video-wise MCQ test attempts and answers.

Uses app.db.persistence._run so all operations cleanly no-op / fall back when
EBUDDY_DB_SYNC=off or Postgres is offline (matching EBuddy's dual-mode pattern).
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from app.db.persistence import _run


def create_attempt(
    *,
    attempt_id: str,
    student_id: str,
    test_id: str,
    video_id: str,
    seed: int,
    question_order: List[str],
    option_orders: Dict[str, List[str]],
    total_questions: int,
) -> bool:
    def _q(cur):
        cur.execute(
            """
            INSERT INTO student.video_test_attempt
                (attempt_id, student_id, test_id, video_id, status, seed,
                 question_order, option_orders, total_questions, unattempted_count)
            VALUES (%s, %s, %s, %s, 'in_progress', %s, %s::jsonb, %s::jsonb, %s, %s)
            ON CONFLICT (attempt_id) DO NOTHING
            """,
            (
                attempt_id,
                student_id,
                test_id,
                video_id,
                seed,
                json.dumps(question_order),
                json.dumps(option_orders),
                total_questions,
                total_questions,
            ),
        )
        return True

    return bool(_run(_q, default=False))


def upsert_attempt_answer(
    *,
    attempt_id: str,
    question_id: str,
    selected_option_id: Optional[str],
    marked_for_review: bool,
) -> bool:
    def _q(cur):
        cur.execute(
            """
            INSERT INTO student.video_test_attempt_answer
                (attempt_id, question_id, selected_option_id, marked_for_review, updated_at)
            VALUES (%s, %s, %s, %s, CURRENT_TIMESTAMP)
            ON CONFLICT (attempt_id, question_id) DO UPDATE SET
                selected_option_id = EXCLUDED.selected_option_id,
                marked_for_review = EXCLUDED.marked_for_review,
                updated_at = CURRENT_TIMESTAMP
            """,
            (attempt_id, question_id, selected_option_id, marked_for_review),
        )
        return True

    return bool(_run(_q, default=False))


def submit_attempt_result(
    *,
    attempt_id: str,
    score_percentage: float,
    correct_count: int,
    incorrect_count: int,
    unattempted_count: int,
    time_taken_seconds: int,
    graded_answers: List[Dict[str, Any]],
    conceptual_pct: Optional[float] = None,
    applied_pct: Optional[float] = None,
    conceptual_n: int = 0,
    applied_n: int = 0,
) -> bool:
    def _q(cur):
        cur.execute(
            """
            UPDATE student.video_test_attempt
            SET status = 'submitted',
                score_percentage = %s,
                correct_count = %s,
                incorrect_count = %s,
                unattempted_count = %s,
                time_taken_seconds = %s,
                conceptual_pct = %s,
                applied_pct = %s,
                conceptual_n = %s,
                applied_n = %s,
                submitted_at = CURRENT_TIMESTAMP
            WHERE attempt_id = %s AND status = 'in_progress'
            """,
            (
                score_percentage,
                correct_count,
                incorrect_count,
                unattempted_count,
                time_taken_seconds,
                conceptual_pct,
                applied_pct,
                int(conceptual_n or 0),
                int(applied_n or 0),
                attempt_id,
            ),
        )
        for ans in graded_answers:
            cur.execute(
                """
                INSERT INTO student.video_test_attempt_answer
                    (attempt_id, question_id, selected_option_id, marked_for_review, is_correct, updated_at)
                VALUES (%s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
                ON CONFLICT (attempt_id, question_id) DO UPDATE SET
                    is_correct = EXCLUDED.is_correct,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    attempt_id,
                    ans["question_id"],
                    ans.get("selected_option_id"),
                    bool(ans.get("marked_for_review", False)),
                    ans.get("is_correct"),
                ),
            )
        return True

    return bool(_run(_q, default=False))


def load_student_attempts(student_id: str, video_id: Optional[str] = None) -> List[Dict[str, Any]]:
    def _q(cur):
        if video_id:
            cur.execute(
                """
                SELECT attempt_id, student_id, test_id, video_id, status, seed,
                       question_order, option_orders, score_percentage,
                       correct_count, incorrect_count, unattempted_count,
                       total_questions, time_taken_seconds,
                       conceptual_pct, applied_pct, conceptual_n, applied_n,
                       started_at, submitted_at
                FROM student.video_test_attempt
                WHERE student_id = %s AND video_id = %s
                ORDER BY started_at DESC
                """,
                (student_id, video_id),
            )
        else:
            cur.execute(
                """
                SELECT attempt_id, student_id, test_id, video_id, status, seed,
                       question_order, option_orders, score_percentage,
                       correct_count, incorrect_count, unattempted_count,
                       total_questions, time_taken_seconds,
                       conceptual_pct, applied_pct, conceptual_n, applied_n,
                       started_at, submitted_at
                FROM student.video_test_attempt
                WHERE student_id = %s
                ORDER BY started_at DESC
                """,
                (student_id,),
            )
        rows = cur.fetchall()
        cols = [d[0] for d in cur.description]
        out: List[Dict[str, Any]] = []
        attempt_ids: List[str] = []
        for r in rows:
            item = dict(zip(cols, r))
            for num_col in ("score_percentage", "conceptual_pct", "applied_pct"):
                if item.get(num_col) is not None:
                    item[num_col] = float(item[num_col])
            for int_col in ("conceptual_n", "applied_n"):
                item[int_col] = int(item.get(int_col) or 0)
            for ts_col in ("started_at", "submitted_at"):
                if item.get(ts_col) is not None:
                    item[ts_col] = item[ts_col].isoformat()
            item["answers"] = {}
            out.append(item)
            attempt_ids.append(item["attempt_id"])

        if attempt_ids:
            cur.execute(
                """
                SELECT attempt_id, question_id, selected_option_id, marked_for_review, is_correct
                FROM student.video_test_attempt_answer
                WHERE attempt_id = ANY(%s)
                """,
                (attempt_ids,),
            )
            by_id = {it["attempt_id"]: it for it in out}
            for aid, qid, sel_oid, marked, is_corr in cur.fetchall():
                if aid in by_id:
                    by_id[aid]["answers"][qid] = {
                        "selected_option_id": sel_oid,
                        "marked_for_review": bool(marked),
                        "is_correct": is_corr,
                    }
        return out

    return _run(_q, default=[]) or []


def load_student_tier(student_id: str, track_id: str = "sde") -> Optional[Dict[str, Any]]:
    tid = (track_id or "sde").strip().lower()

    def _q(cur):
        cur.execute(
            """
            SELECT student_id, track_id, tier, streak_reset_at, updated_at
            FROM student.student_tier
            WHERE student_id = %s AND track_id = %s
            """,
            (student_id, tid),
        )
        row = cur.fetchone()
        if not row:
            return None
        return {
            "student_id": row[0],
            "track_id": row[1] or tid,
            "tier": row[2] or "A",
            "streak_reset_at": row[3].isoformat() if row[3] is not None else None,
            "updated_at": row[4].isoformat() if row[4] is not None else None,
        }

    return _run(_q, default=None)


def upsert_student_tier(
    student_id: str,
    tier: str,
    streak_reset_at: Optional[str] = None,
    track_id: str = "sde",
) -> bool:
    tid = (track_id or "sde").strip().lower()

    def _q(cur):
        cur.execute(
            """
            INSERT INTO student.student_tier (student_id, track_id, tier, streak_reset_at, updated_at)
            VALUES (%s, %s, %s, %s, CURRENT_TIMESTAMP)
            ON CONFLICT (student_id, track_id) DO UPDATE SET
                tier = EXCLUDED.tier,
                streak_reset_at = COALESCE(EXCLUDED.streak_reset_at, student.student_tier.streak_reset_at),
                updated_at = CURRENT_TIMESTAMP
            """,
            (student_id, tid, tier, streak_reset_at),
        )
        return True

    return bool(_run(_q, default=False))


def load_student_offers(student_id: str, track_id: Optional[str] = "sde") -> List[Dict[str, Any]]:
    tid = (track_id or "sde").strip().lower() if track_id else None

    def _q(cur):
        if tid:
            cur.execute(
                """
                SELECT offer_id, student_id, track_id, kind, step_number, payload, status,
                       source_attempt_id, created_at, resolved_at
                FROM student.student_offer
                WHERE student_id = %s AND track_id = %s
                ORDER BY created_at DESC
                """,
                (student_id, tid),
            )
        else:
            cur.execute(
                """
                SELECT offer_id, student_id, track_id, kind, step_number, payload, status,
                       source_attempt_id, created_at, resolved_at
                FROM student.student_offer
                WHERE student_id = %s
                ORDER BY created_at DESC
                """,
                (student_id,),
            )
        cols = [d[0] for d in cur.description]
        out: List[Dict[str, Any]] = []
        for r in cur.fetchall():
            item = dict(zip(cols, r))
            if isinstance(item.get("payload"), str):
                item["payload"] = json.loads(item["payload"])
            item["payload"] = item.get("payload") or {}
            for ts_col in ("created_at", "resolved_at"):
                if item.get(ts_col) is not None:
                    item[ts_col] = item[ts_col].isoformat()
            out.append(item)
        return out

    return _run(_q, default=[]) or []


def insert_student_offer(offer: Dict[str, Any]) -> bool:
    tid = (offer.get("track_id") or "sde").strip().lower()

    def _q(cur):
        cur.execute(
            """
            INSERT INTO student.student_offer
                (offer_id, student_id, track_id, kind, step_number, payload, status,
                 source_attempt_id, created_at, resolved_at)
            VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s)
            ON CONFLICT (offer_id) DO UPDATE SET
                status = EXCLUDED.status,
                payload = EXCLUDED.payload,
                resolved_at = EXCLUDED.resolved_at
            """,
            (
                offer["offer_id"],
                offer["student_id"],
                tid,
                offer["kind"],
                offer.get("step_number"),
                json.dumps(offer.get("payload") or {}),
                offer.get("status", "pending"),
                offer.get("source_attempt_id"),
                offer.get("created_at"),
                offer.get("resolved_at"),
            ),
        )
        return True

    return bool(_run(_q, default=False))


def update_student_offer_status(
    offer_id: str,
    status: str,
    resolved_at: Optional[str] = None,
) -> bool:
    def _q(cur):
        cur.execute(
            """
            UPDATE student.student_offer
            SET status = %s,
                resolved_at = COALESCE(%s, CURRENT_TIMESTAMP)
            WHERE offer_id = %s
            """,
            (status, resolved_at, offer_id),
        )
        return True

    return bool(_run(_q, default=False))


def load_student_revisions(student_id: str, track_id: str = "sde") -> List[Dict[str, Any]]:
    tid = (track_id or "sde").strip().lower()

    def _q(cur):
        cur.execute(
            """
            SELECT student_id, track_id, step_number, status, weak_subtopics, source_offer_id, updated_at
            FROM student.student_revision
            WHERE student_id = %s AND track_id = %s
            ORDER BY step_number ASC
            """,
            (student_id, tid),
        )
        cols = [d[0] for d in cur.description]
        out: List[Dict[str, Any]] = []
        for r in cur.fetchall():
            item = dict(zip(cols, r))
            if isinstance(item.get("weak_subtopics"), str):
                item["weak_subtopics"] = json.loads(item["weak_subtopics"])
            item["weak_subtopics"] = item.get("weak_subtopics") or []
            if item.get("updated_at") is not None:
                item["updated_at"] = item["updated_at"].isoformat()
            out.append(item)
        return out

    return _run(_q, default=[]) or []


def upsert_student_revision(
    *,
    student_id: str,
    step_number: int,
    status: str,
    weak_subtopics: List[str],
    source_offer_id: Optional[str] = None,
    track_id: str = "sde",
) -> bool:
    tid = (track_id or "sde").strip().lower()

    def _q(cur):
        cur.execute(
            """
            INSERT INTO student.student_revision
                (student_id, track_id, step_number, status, weak_subtopics, source_offer_id, updated_at)
            VALUES (%s, %s, %s, %s, %s::jsonb, %s, CURRENT_TIMESTAMP)
            ON CONFLICT (student_id, track_id, step_number) DO UPDATE SET
                status = EXCLUDED.status,
                weak_subtopics = EXCLUDED.weak_subtopics,
                source_offer_id = COALESCE(EXCLUDED.source_offer_id, student.student_revision.source_offer_id),
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                student_id,
                tid,
                int(step_number),
                status,
                json.dumps(list(weak_subtopics or [])),
                source_offer_id,
            ),
        )
        return True

    return bool(_run(_q, default=False))
