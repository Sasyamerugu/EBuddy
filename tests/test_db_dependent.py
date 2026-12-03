import os
import unittest
import psycopg
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://ebuddy_user:ebuddy_password@127.0.0.1:5432/ebuddy")
if "@db:" in DATABASE_URL and not os.path.exists("/.dockerenv"):
    DATABASE_URL = os.getenv("LOCAL_DATABASE_URL", "postgresql://ebuddy_user:ebuddy_password@127.0.0.1:5432/ebuddy")

if DATABASE_URL.startswith("postgresql+psycopg://"):
    PG_CONN_STRING = DATABASE_URL.replace("postgresql+psycopg://", "postgresql://")
else:
    PG_CONN_STRING = DATABASE_URL

class TestDBDependent(unittest.TestCase):
    """
    Database Integration Tests (Strict Verification):
    Must run against active PostgreSQL service.
    FAILS (does not skip) if Postgres is unreachable.
    """

    @classmethod
    def setUpClass(cls):
        try:
            cls.conn = psycopg.connect(PG_CONN_STRING, connect_timeout=3)
        except Exception as e:
            cls.conn = None
            cls.connection_error = str(e)

    @classmethod
    def tearDownClass(cls):
        if cls.conn and not cls.conn.closed:
            cls.conn.close()

    def setUp(self):
        # Strict requirement: FAIL (not skip) if database is unreachable
        if not self.conn:
            self.fail(f"PostgreSQL database is unreachable at {PG_CONN_STRING}: {self.connection_error}")
        self.conn.rollback()

    def test_01_schemas_exist(self):
        """Verify kb, student, plan, ops schemas exist in Postgres."""
        with self.conn.cursor() as cur:
            cur.execute("""
                SELECT schema_name FROM information_schema.schemata 
                WHERE schema_name IN ('kb', 'student', 'plan', 'ops');
            """)
            found_schemas = {row[0] for row in cur.fetchall()}
            self.assertEqual(found_schemas, {'kb', 'student', 'plan', 'ops'})

    def test_02_foreign_key_enforcement(self):
        """Verify that inserting a course_prerequisite with an unknown course_id fails with ForeignKeyViolation."""
        with self.conn.cursor() as cur:
            with self.assertRaises(psycopg.errors.ForeignKeyViolation):
                cur.execute(
                    "INSERT INTO kb.course_prerequisite (course_id, prereq_id, relation) VALUES (%s, %s, %s);",
                    ("ZZ9L999", "MA1L001", "required")
                )
            self.conn.rollback()

    def test_03_table_row_counts(self):
        """Verify that seed loader populated expected canonical rows in Postgres."""
        expected_counts = {
            "kb.course": 136,
            "kb.programme_requirement": 141,
            "kb.research_project": 196,
            "kb.consultancy_engagement": 17,
            "kb.publication": 102,
            "kb.faculty": 51,
            "kb.data_issue": 56
        }
        with self.conn.cursor() as cur:
            for table_name, expected in expected_counts.items():
                cur.execute(f"SELECT COUNT(*) FROM {table_name};")
                actual = cur.fetchone()[0]
                self.assertEqual(actual, expected, f"Table {table_name} count mismatch")

    def test_04_reprocess_trigger_active(self):
        """Verify notify_reprocess_event trigger is attached in PostgreSQL."""
        with self.conn.cursor() as cur:
            cur.execute("""
                SELECT trigger_name, event_object_table 
                FROM information_schema.triggers 
                WHERE trigger_name LIKE 'trg_%';
            """)
            triggers = cur.fetchall()
            self.assertGreater(len(triggers), 0, "Reprocess triggers must be registered")

    def test_05_interrupted_queue_events_are_requeued(self):
        """An event left in 'processing' by a crashed process goes back to 'pending' when the worker starts."""
        from app.db import persistence
        with self.conn.cursor() as cur:
            cur.execute("""INSERT INTO ops.reprocess_queue (entity_type, entity_id, action, status)
                           VALUES ('test.interrupted', 'T5', 'UPDATE', 'processing') RETURNING event_id""")
            event_id = cur.fetchone()[0]
        self.conn.commit()
        old_sync = os.environ.get("EBUDDY_DB_SYNC")
        os.environ["EBUDDY_DB_SYNC"] = "auto"  # conftest turns the app's DB helpers off for the other tests
        persistence._state.update(ok=None, checked_at=0.0)
        try:
            self.assertGreaterEqual(persistence.requeue_interrupted_events() or 0, 1)
            with self.conn.cursor() as cur:
                cur.execute("SELECT status FROM ops.reprocess_queue WHERE event_id=%s", (event_id,))
                self.assertEqual(cur.fetchone()[0], "pending")
        finally:
            if old_sync is None:
                os.environ.pop("EBUDDY_DB_SYNC", None)
            else:
                os.environ["EBUDDY_DB_SYNC"] = old_sync
            persistence._state.update(ok=None, checked_at=0.0)
            with self.conn.cursor() as cur:
                cur.execute("DELETE FROM ops.reprocess_queue WHERE event_id=%s", (event_id,))
            self.conn.commit()

if __name__ == "__main__":
    unittest.main()


# ----------------------------------------------------------------------------- data accuracy (seeded ebuddy_test)
import json
from collections import Counter


def _rows(sql, params=None):
    with psycopg.connect(PG_CONN_STRING, connect_timeout=3) as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def test_seed_completion_marker_written():
    """The whole seed runs in one transaction and ends by marking ops.seed_state completed."""
    assert _rows("SELECT status FROM ops.seed_state WHERE id = 1") == [("completed",)]


def test_mba_items_loaded_as_exercises():
    """42 CAT items in kb.exercise: GOAL_MBA_CAT skills, draft status, TITA tolerance 0, balanced MCQ letters."""
    rows = _rows("""SELECT exercise_id, skill_id, kind, difficulty, options, answer_key, status, rubric
                    FROM kb.exercise WHERE exercise_id LIKE 'MBA_%' ORDER BY exercise_id""")
    assert len(rows) == 42
    assert Counter(r[1] for r in rows) == {"SKILL_QUANT_APTITUDE": 26, "SKILL_DILR": 8, "SKILL_VERBAL_ABILITY": 8}
    letters = Counter()
    for _id, _skill, kind, diff, opts, ak, status, rubric in rows:
        assert status == "draft_for_review" and "not yet reviewed" in (rubric or "")
        assert diff in (25, 50, 75)
        ak = json.loads(ak) if isinstance(ak, str) else ak
        if kind == "mcq":
            opts = json.loads(opts) if isinstance(opts, str) else opts
            assert set(opts) == {"A", "B", "C", "D"}
            letters[ak["correct_option"]] += 1
        else:
            assert kind == "numeric" and opts is None and ak.get("tolerance") == 0 and "value" in ak
    assert sum(letters.values()) == 12 and max(letters.values()) / 12.0 <= 0.40


def test_mba_answer_texts_unchanged():
    """Rebalancing only rotates option order: every key still points at the source answer text."""
    import csv
    path = os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba", "mba_practice_items.csv")
    with open(path, encoding="utf-8") as f:
        expected = {f"MBA_{r['id'].strip()}": r for r in csv.DictReader(f)}
    rows = _rows("SELECT exercise_id, kind, options, answer_key FROM kb.exercise WHERE exercise_id LIKE 'MBA_%'")
    assert len(rows) == len(expected)
    for ex_id, kind, opts, ak in rows:
        src = expected[ex_id]
        ak = json.loads(ak) if isinstance(ak, str) else ak
        if kind == "mcq":
            opts = json.loads(opts) if isinstance(opts, str) else opts
            assert opts[ak["correct_option"]] == src[f"option_{src['answer'].strip().lower()}"].strip()
        else:
            assert str(ak["value"]).strip() == src["answer"].strip()


def test_mba_practice_items_not_marked_reviewed():
    """No reviewer is claimed for the team-written CAT items."""
    assert _rows("SELECT COUNT(*) FROM kb.mba_practice_item WHERE reviewed IS TRUE") == [(0,)]


def test_every_goal_has_a_track():
    assert _rows("SELECT COUNT(*) FROM kb.goal WHERE track IS NULL") == [(0,)]
    assert ("GOAL_MBA_CAT", "mba") in _rows("SELECT goal_id, track FROM kb.goal")


def test_key_dates_seeded_with_certainty_and_basis():
    rows = _rows("SELECT certainty, basis FROM kb.key_date")
    assert rows, "kb.key_date is empty"
    assert all(b and b.strip() for c, b in rows if c == "indicative")


def _rejects(sql, params):
    with psycopg.connect(PG_CONN_STRING, connect_timeout=3) as conn, conn.cursor() as cur:
        try:
            cur.execute(sql, params)
        except psycopg.errors.IntegrityError:
            conn.rollback()
            return True
        conn.rollback()
        return False


def test_evidence_rejects_unknown_source_and_out_of_range_score():
    sid = _rows("SELECT student_id FROM student.student ORDER BY student_id LIMIT 1")[0][0]
    ins = "INSERT INTO student.skill_evidence (student_id, skill_id, source_type, score) VALUES (%s, 'SKILL_CIRCUIT_ANALYSIS', %s, %s)"
    assert _rejects(ins, (sid, "self-declared", 50))
    assert _rejects(ins, (sid, "diagnostic", 140))


def test_at_most_one_active_goal_per_student():
    assert _rows("""SELECT COUNT(*) FROM (SELECT student_id FROM student.goal WHERE status = 'active'
                    GROUP BY student_id HAVING COUNT(*) > 1) t""") == [(0,)]
    sid, gid = _rows("SELECT student_id, goal_id FROM student.goal WHERE status = 'active' LIMIT 1")[0]
    other = _rows("SELECT goal_id FROM kb.goal WHERE goal_id <> %s LIMIT 1", (gid,))[0][0]
    assert _rejects("INSERT INTO student.goal (student_id, goal_id, status) VALUES (%s, %s, 'active')", (sid, other))


def test_plan_trigger_vocabulary_enforced():
    sid, gid = _rows("SELECT student_id, goal_id FROM student.goal WHERE status = 'active' LIMIT 1")[0]
    ins = "INSERT INTO plan.plan (plan_id, student_id, goal_id, version, status, trigger) VALUES (%s, %s, %s, 1, 'draft', %s)"
    assert _rejects(ins, ("PLAN_TEST_BAD_TRIGGER", sid, gid, "made_up_trigger"))
    assert not _rejects(ins, ("PLAN_TEST_SIM_TRIGGER", sid, gid, "simulator:weak_quiz"))
