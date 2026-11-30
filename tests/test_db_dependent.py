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
            "kb.data_issue": 41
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

    def test_diagnostic_postgres_persistence(self):
        """
        Verify persistent diagnostic schema in PostgreSQL (Item 1a):
        - Writes diagnostic_session and diagnostic_response
        - Re-reads and asserts fields match
        - Verifies partial unique index rejects a 2nd active session for the same student.
        """
        import psycopg
        student_id = "TEST_STU_DIAG_PERSIST_01"
        session_id_1 = "DIAG_SESS_TEST_01"
        session_id_2 = "DIAG_SESS_TEST_02"
        
        with self.conn.cursor() as cur:
            # Clean up test rows if present
            cur.execute("DELETE FROM student.diagnostic_session WHERE session_id IN (%s, %s);", (session_id_1, session_id_2))
            cur.execute("""
                INSERT INTO student.student (student_id, programme_id, year, current_semester, cgpa, is_synthetic)
                VALUES (%s, 'BTECH_EE', 3, 5, 8.5, TRUE)
                ON CONFLICT (student_id) DO NOTHING;
            """, (student_id,))
            
            # 1. Insert active session
            cur.execute("""
                INSERT INTO student.diagnostic_session 
                (session_id, student_id, goal_id, persona_id, status, ability_estimate, confidence)
                VALUES (%s, %s, %s, %s, 'active', 55.0, 0.45);
            """, (session_id_1, student_id, "GOAL_EE_CORE_POWER", "ee_power_core"))
            
            # 2. Insert response
            cur.execute("""
                INSERT INTO student.diagnostic_response
                (session_id, exercise_id, skill_id, answer, is_correct, score)
                VALUES (%s, %s, %s, %s, TRUE, 1.0);
            """, (session_id_1, "EX_EE_CIRC_001", "SKILL_CIRCUIT_ANALYSIS", "B"))
            
            # 3. Re-read and assert fields match
            cur.execute("SELECT status, ability_estimate, confidence FROM student.diagnostic_session WHERE session_id = %s;", (session_id_1,))
            row = cur.fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row[0], "active")
            self.assertEqual(float(row[1]), 55.0)
            self.assertEqual(float(row[2]), 0.45)
            
            cur.execute("SELECT exercise_id, is_correct, score FROM student.diagnostic_response WHERE session_id = %s;", (session_id_1,))
            resp_row = cur.fetchone()
            self.assertIsNotNone(resp_row)
            self.assertEqual(resp_row[0], "EX_EE_CIRC_001")
            self.assertTrue(resp_row[1])
            self.assertEqual(float(resp_row[2]), 1.0)
            
            # 4. Partial unique index test: inserting 2nd active session for same student MUST fail
            with self.assertRaises((psycopg.errors.UniqueViolation, psycopg.IntegrityError)):
                cur.execute("""
                    INSERT INTO student.diagnostic_session 
                    (session_id, student_id, goal_id, persona_id, status)
                    VALUES (%s, %s, %s, %s, 'active');
                """, (session_id_2, student_id, "GOAL_EE_POWER_ELEC", "ee_power_core"))
            self.conn.rollback()

            # Clean up
            with self.conn.cursor() as cur2:
                cur2.execute("DELETE FROM student.diagnostic_session WHERE session_id IN (%s, %s);", (session_id_1, session_id_2))
                cur2.execute("DELETE FROM student.student WHERE student_id = %s;", (student_id,))
                self.conn.commit()

if __name__ == "__main__":
    unittest.main()
