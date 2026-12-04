"""
Reversible SQL migration runner for video-wise MCQ test schema.

Usage:
    python scripts/migrate_video_tests.py --up
    python scripts/migrate_video_tests.py --down
    python scripts/migrate_video_tests.py --status
"""
import argparse
import os
import sys

try:
    import psycopg
except ImportError:
    psycopg = None

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app.config import settings  # noqa: E402

MIGRATIONS_DIR = os.path.join(BASE_DIR, "migrations")
EXPECTED_TABLES = [
    ("kb", "concept"),
    ("kb", "mcq_question"),
    ("kb", "mcq_option"),
    ("kb", "mcq_question_concept"),
    ("kb", "video_concept_map"),
    ("kb", "video_test"),
    ("kb", "video_test_question"),
    ("student", "video_test_attempt"),
    ("student", "video_test_attempt_answer"),
    ("student", "student_tier"),
    ("student", "student_offer"),
    ("student", "student_revision"),
]


def _pg_dsn() -> str:
    return settings.effective_db_url.replace("postgresql+psycopg://", "postgresql://")


def apply_sql_file(conn, sql_path: str) -> None:
    with open(sql_path, "r", encoding="utf-8") as f:
        sql = f.read()
    with conn.cursor() as cur:
        cur.execute(sql)
    conn.commit()


def check_status(conn) -> dict:
    out = {}
    with conn.cursor() as cur:
        for schema, table in EXPECTED_TABLES:
            cur.execute(
                """
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.tables
                    WHERE table_schema = %s AND table_name = %s
                )
                """,
                (schema, table),
            )
            exists = bool(cur.fetchone()[0])
            count = None
            if exists:
                cur.execute(f"SELECT COUNT(*) FROM {schema}.{table}")
                count = int(cur.fetchone()[0])
            out[f"{schema}.{table}"] = {"exists": exists, "rows": count}
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply or rollback video MCQ test migrations.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--up", action="store_true", help="Apply 001_video_mcq_tests_up.sql")
    group.add_argument("--down", action="store_true", help="Rollback via 001_video_mcq_tests_down.sql")
    group.add_argument("--status", action="store_true", help="Show table existence and row counts")
    args = parser.parse_args()

    if psycopg is None:
        print("[ERROR] psycopg is not installed.")
        return 1

    dsn = _pg_dsn()
    try:
        conn = psycopg.connect(dsn, connect_timeout=3)
    except Exception as exc:
        print(f"[ERROR] Could not connect to PostgreSQL ({dsn}): {exc}")
        return 1

    try:
        if args.up:
            up_files = sorted(f for f in os.listdir(MIGRATIONS_DIR) if f.endswith("_up.sql"))
            for fname in up_files:
                apply_sql_file(conn, os.path.join(MIGRATIONS_DIR, fname))
                print(f"[OK] Applied {fname}")
        elif args.down:
            down_files = sorted((f for f in os.listdir(MIGRATIONS_DIR) if f.endswith("_down.sql")), reverse=True)
            for fname in down_files:
                apply_sql_file(conn, os.path.join(MIGRATIONS_DIR, fname))
                print(f"[OK] Rolled back {fname}")
        else:
            status = check_status(conn)
            for tbl, info in status.items():
                state = f"present ({info['rows']} rows)" if info["exists"] else "missing"
                print(f"  {tbl:36s}: {state}")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
