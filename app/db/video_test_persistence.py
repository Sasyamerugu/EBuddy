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
                submitted_at = CURRENT_TIMESTAMP
            WHERE attempt_id = %s AND status = 'in_progress'
            """,
            (
                score_percentage,
                correct_count,
                incorrect_count,
                unattempted_count,
                time_taken_seconds,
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
                       total_questions, time_taken_seconds, started_at, submitted_at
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
                       total_questions, time_taken_seconds, started_at, submitted_at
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
            if item.get("score_percentage") is not None:
                item["score_percentage"] = float(item["score_percentage"])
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
