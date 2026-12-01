import os
import unittest
import psycopg
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://ebuddy_user:ebuddy_password@127.0.0.1:5432/ebuddy")
if "@db:" in DATABASE_URL and not os.path.exists("/.dockerenv"):
    DATABASE_URL = os.getenv("LOCAL_DATABASE_URL", "postgresql://ebuddy_user:ebuddy_password@127.0.0.1:5432/ebuddy")

DATABASE_URL = DATABASE_URL.replace("@localhost:", "@127.0.0.1:")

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

    def test_diagnostic_session_status_check_constraint(self):
        """Verify student.diagnostic_session status CHECK constraint rejects invalid statuses."""
        student_id = "TEST_STU_STATUS_CHK"
        with self.conn.cursor() as cur:
            cur.execute("""
                INSERT INTO student.student (student_id, programme_id, year, current_semester, cgpa, is_synthetic)
                VALUES (%s, 'BTECH_EE', 3, 5, 8.5, TRUE)
                ON CONFLICT (student_id) DO NOTHING;
            """, (student_id,))
            with self.assertRaises((psycopg.errors.CheckViolation, psycopg.IntegrityError)):
                cur.execute("""
                    INSERT INTO student.diagnostic_session (session_id, student_id, status)
                    VALUES ('DIAG_INVALID_STATUS_01', %s, 'invalid_status');
                """, (student_id,))
            self.conn.rollback()

            with self.conn.cursor() as cur2:
                cur2.execute("DELETE FROM student.diagnostic_session WHERE session_id = 'DIAG_INVALID_STATUS_01';")
                cur2.execute("DELETE FROM student.student WHERE student_id = %s;", (student_id,))
                self.conn.commit()


# Parametrized DiagnosticRepository Contract Tests (InMemory & Postgres)
import pytest
from app.services.diagnostic_repository import PostgresDiagnosticRepository, DuplicateResponseError
from tests.fake_diagnostic_repo import InMemoryDiagnosticRepository
from app.services.evidence_repository import PostgresEvidenceRepository
from tests.fake_evidence_repo import InMemoryEvidenceRepository
from app.services.student_repository import (
    PostgresStudentRepository,
    StudentNotFoundError,
    GoalNotFoundError,
    InvalidProgrammeError,
)
from tests.fake_student_repo import InMemoryStudentRepository
from app.services.plan_repository import PostgresPlanRepository
from tests.fake_plan_repo import InMemoryPlanRepository


@pytest.fixture(params=["in_memory", "postgres"])
def repo_context(request):
    """Fixture providing repository instance and test setup/teardown for contract tests."""
    repo_type = request.param
    student_id = f"TEST_CONTRACT_{repo_type.upper()}"
    ex1 = "EX_EE_CIRC_001"
    ex2 = "EX_EE_CIRC_002"

    if repo_type == "in_memory":
        repo = InMemoryDiagnosticRepository()
        yield repo, student_id, ex1, ex2
    else:
        repo = PostgresDiagnosticRepository(PG_CONN_STRING)
        # Ensure student exists for FK constraint
        with psycopg.connect(PG_CONN_STRING) as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO student.student (student_id, programme_id, year, current_semester, cgpa, is_synthetic)
                    VALUES (%s, 'BTECH_EE', 3, 5, 8.5, TRUE)
                    ON CONFLICT (student_id) DO NOTHING;
                """, (student_id,))
                # Clean up any leftover sessions from previous failed runs
                cur.execute("DELETE FROM student.diagnostic_session WHERE student_id = %s;", (student_id,))
                conn.commit()

        try:
            yield repo, student_id, ex1, ex2
        finally:
            with psycopg.connect(PG_CONN_STRING) as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM student.diagnostic_session WHERE student_id = %s;", (student_id,))
                    cur.execute("DELETE FROM student.student WHERE student_id = %s;", (student_id,))
                    conn.commit()


def test_repo_contract_single_active_session(repo_context):
    """Contract: single active session rule per student."""
    repo, student_id, _, _ = repo_context
    s1 = repo.create_session(student_id, goal_id="GOAL_EE_CORE_POWER")
    assert s1["status"] == "active"

    # Attempting to create a second active session for the same student must fail with ValueError
    with pytest.raises(ValueError) as exc:
        repo.create_session(student_id, goal_id="GOAL_EE_POWER_ELEC")
    assert "already has an active session" in str(exc.value)

    active = repo.get_active_session(student_id)
    assert active is not None
    assert active["session_id"] == s1["session_id"]


def test_repo_contract_duplicate_response_rejection(repo_context):
    """Contract: recording duplicate response for same session + exercise raises DuplicateResponseError."""
    repo, student_id, ex1, _ = repo_context
    s1 = repo.create_session(student_id, goal_id="GOAL_EE_CORE_POWER")
    sid = s1["session_id"]

    resp1 = repo.record_response(sid, ex1, "SKILL_CIRCUIT_ANALYSIS", "A", True, 1.0)
    assert resp1["is_correct"] is True

    with pytest.raises(DuplicateResponseError):
        repo.record_response(sid, ex1, "SKILL_CIRCUIT_ANALYSIS", "B", False, 0.0)


def test_repo_contract_complete_and_abandon(repo_context):
    """Contract: complete_session and abandon_session update status and free active slot."""
    repo, student_id, _, _ = repo_context
    s1 = repo.create_session(student_id, goal_id="GOAL_EE_CORE_POWER")
    sid1 = s1["session_id"]

    repo.complete_session(sid1, reason="converged")
    fetched1 = repo.get_session(sid1)
    assert fetched1["status"] == "completed"
    assert fetched1["completion_reason"] == "converged"
    assert fetched1["completed_at"] is not None
    assert repo.get_active_session(student_id) is None

    # New active session can now be created
    s2 = repo.create_session(student_id, goal_id="GOAL_EE_CORE_POWER")
    sid2 = s2["session_id"]
    assert s2["status"] == "active"
    assert repo.get_active_session(student_id)["session_id"] == sid2

    # Abandon session
    repo.abandon_session(sid2)
    fetched2 = repo.get_session(sid2)
    assert fetched2["status"] == "abandoned"
    assert fetched2["completed_at"] is not None
    assert repo.get_active_session(student_id) is None

    # Can create third session
    s3 = repo.create_session(student_id, goal_id="GOAL_EE_CORE_POWER")
    assert s3["status"] == "active"


def test_repo_contract_list_order(repo_context):
    """Contract: list_responses returns responses in the order recorded."""
    repo, student_id, ex1, ex2 = repo_context
    s1 = repo.create_session(student_id, goal_id="GOAL_EE_CORE_POWER")
    sid = s1["session_id"]

    repo.record_response(sid, ex1, "SKILL_CIRCUIT_ANALYSIS", "A", True, 1.0)
    repo.record_response(sid, ex2, "SKILL_CIRCUIT_ANALYSIS", "B", False, 0.0)

    responses = repo.list_responses(sid)
    assert len(responses) == 2
    assert responses[0]["exercise_id"] == ex1
    assert responses[1]["exercise_id"] == ex2


# Parametrized EvidenceRepository Contract Tests (InMemory & Postgres)
@pytest.fixture(params=["in_memory", "postgres"])
def evidence_repo_context(request):
    """Fixture providing evidence repository instance and test setup/teardown."""
    repo_type = request.param
    student_id = f"TEST_EV_CONTRACT_{repo_type.upper()}"

    if repo_type == "in_memory":
        repo = InMemoryEvidenceRepository()
        yield repo, student_id
    else:
        repo = PostgresEvidenceRepository(PG_CONN_STRING)
        # Ensure student exists for FK constraint
        with psycopg.connect(PG_CONN_STRING) as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO student.student (student_id, programme_id, year, current_semester, cgpa, is_synthetic)
                    VALUES (%s, 'BTECH_EE', 3, 5, 8.5, TRUE)
                    ON CONFLICT (student_id) DO NOTHING;
                """, (student_id,))
                cur.execute("DELETE FROM student.evidence WHERE student_id = %s;", (student_id,))
                conn.commit()

        try:
            yield repo, student_id
        finally:
            with psycopg.connect(PG_CONN_STRING) as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM student.evidence WHERE student_id = %s;", (student_id,))
                    cur.execute("DELETE FROM student.student WHERE student_id = %s;", (student_id,))
                    conn.commit()


def test_evidence_repo_contract_record_and_list(evidence_repo_context):
    """Contract: records evidence and lists in chronological order."""
    repo, student_id = evidence_repo_context
    ev1 = repo.record_evidence(student_id, "SKILL_POWER_SYSTEMS", "diagnostic", f"{student_id}_D1", 85.0, 1.0)
    assert ev1["student_id"] == student_id
    assert float(ev1["score"]) == 85.0
    assert ev1["source_type"] == "diagnostic"

    ev2 = repo.record_evidence(student_id, "SKILL_POWER_SYSTEMS", "exercise", f"{student_id}_E1", 90.0, 0.6)
    assert float(ev2["score"]) == 90.0

    all_ev = repo.list_evidence(student_id)
    assert len(all_ev) == 2
    assert all_ev[0]["evidence_id"] == ev1["evidence_id"]
    assert all_ev[1]["evidence_id"] == ev2["evidence_id"]


def test_evidence_repo_contract_duplicate_idempotency(evidence_repo_context):
    """Contract: inserting identical (source_type, source_ref) is idempotent without duplication."""
    repo, student_id = evidence_repo_context
    ref = f"{student_id}_DUP_TEST"
    ev1 = repo.record_evidence(student_id, "SKILL_CIRCUIT_ANALYSIS", "diagnostic", ref, 75.0, 1.0)
    ev2 = repo.record_evidence(student_id, "SKILL_CIRCUIT_ANALYSIS", "diagnostic", ref, 100.0, 1.0)

    assert ev2["evidence_id"] == ev1["evidence_id"]
    assert float(ev2["score"]) == 75.0

    all_ev = repo.list_evidence(student_id)
    assert len(all_ev) == 1


def test_evidence_repo_contract_clear_for_student(evidence_repo_context):
    """Contract: clear_for_student deletes evidence only for targeted student."""
    repo, student_id = evidence_repo_context
    other_student = f"{student_id}_OTHER"
    if isinstance(repo, PostgresEvidenceRepository):
        with psycopg.connect(PG_CONN_STRING) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO student.student (student_id, programme_id, year, current_semester, cgpa, is_synthetic)
                    VALUES (%s, 'BTECH_EE', 3, 5, 8.5, TRUE)
                    ON CONFLICT (student_id) DO NOTHING;
                    """,
                    (other_student,),
                )
                conn.commit()
    try:
        repo.record_evidence(student_id, "SKILL_POWER_ELECTRONICS", "quiz", f"{student_id}_Q1", 80.0)
        repo.record_evidence(other_student, "SKILL_POWER_ELECTRONICS", "quiz", f"{other_student}_Q2", 90.0)

        repo.clear_for_student(student_id)
        assert len(repo.list_evidence(student_id)) == 0
        assert len(repo.list_evidence(other_student)) >= 1
    finally:
        repo.clear_for_student(other_student)
        if isinstance(repo, PostgresEvidenceRepository):
            with psycopg.connect(PG_CONN_STRING) as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM student.student WHERE student_id = %s;", (other_student,))
                    conn.commit()


# Parametrized StudentRepository Contract Tests (InMemory & Postgres)
@pytest.fixture(params=["in_memory", "postgres"])
def student_repo_context(request):
    """Fixture providing StudentRepository instance and cleanup."""
    repo_type = request.param
    sid = f"TEST_STU_CONTRACT_{repo_type.upper()}"
    if repo_type == "in_memory":
        repo = InMemoryStudentRepository()
        yield repo, sid
    else:
        repo = PostgresStudentRepository(PG_CONN_STRING)
        repo.delete_student(sid)
        try:
            yield repo, sid
        finally:
            repo.delete_student(sid)


def test_student_repo_contract_crud_and_collections(student_repo_context):
    """Contract: create, get, list, completed courses, constraints, preferences."""
    repo, sid = student_repo_context

    created = repo.create_student(
        student_id=sid,
        display_name="Contract Test Student",
        programme_id="BTECH_EE",
        current_semester=5,
        cgpa=8.4,
        backlogs=0,
        completed_courses=["MA1L001", "EE1L001"],
        constraints=[{"type": "MAX_CREDITS", "value": 24}],
        preferences=[{"type": "learning_style", "value": "visual"}, {"type": "pace", "value": "accelerated"}],
    )
    assert created["student_id"] == sid
    assert created["display_name"] == "Contract Test Student"
    assert created["programme_id"] == "BTECH_EE"
    assert created["current_semester"] == 5
    assert created["active_goal_id"] is None

    fetched = repo.get_student(sid)
    assert fetched is not None
    assert fetched["student_id"] == sid

    all_students = repo.list_students()
    assert any(s["student_id"] == sid for s in all_students)

    assert repo.get_completed_courses(sid) == ["MA1L001", "EE1L001"]
    repo.set_completed_courses(sid, ["MA1L001", "EE2L001"])
    assert repo.get_completed_courses(sid) == ["MA1L001", "EE2L001"]

    cons = repo.get_constraints(sid)
    assert len(cons) == 1
    assert cons[0]["constraint_type"] == "MAX_CREDITS"

    prefs = repo.get_preferences(sid)
    assert any(p["value"] == "visual" for p in prefs)
    assert any(p["value"] == "accelerated" for p in prefs)


def test_student_repo_contract_active_goal_and_errors(student_repo_context):
    """Contract: set_active_goal enforces single active goal, deactivates previous, rejects unknown goal/student."""
    repo, sid = student_repo_context
    repo.create_student(sid, "Goal Tester", "BTECH_EE", 5)

    assert repo.get_active_goal(sid) is None

    # Set first active goal
    g1 = repo.set_active_goal(sid, "GOAL_EE_CORE_POWER")
    assert g1["goal_id"] == "GOAL_EE_CORE_POWER"
    assert g1["is_active"] is True
    assert repo.get_active_goal(sid)["goal_id"] == "GOAL_EE_CORE_POWER"

    # Switch to second goal -> first is deactivated, second is active
    g2 = repo.set_active_goal(sid, "GOAL_EE_CORE_VLSI")
    assert g2["goal_id"] == "GOAL_EE_CORE_VLSI"
    assert repo.get_active_goal(sid)["goal_id"] == "GOAL_EE_CORE_VLSI"

    goals = repo.list_goals(sid)
    active_goals = [g for g in goals if g["is_active"]]
    assert len(active_goals) == 1
    assert active_goals[0]["goal_id"] == "GOAL_EE_CORE_VLSI"
    assert len(goals) == 2

    # Unknown goal raises ValueError / GoalNotFoundError -> 404 goal_not_found
    with pytest.raises(ValueError) as exc_g:
        repo.set_active_goal(sid, "GOAL_NONEXISTENT_999")
    assert "goal_not_found" in str(exc_g.value)

    # Unknown student raises StudentNotFoundError
    with pytest.raises(StudentNotFoundError):
        repo.set_active_goal("UNKNOWN_STU_999", "GOAL_EE_CORE_POWER")

    # Unknown programme raises InvalidProgrammeError / ValueError
    with pytest.raises(ValueError):
        repo.create_student(f"{sid}_BAD_PROG", "Bad", "UNKNOWN_PROG", 3)


def test_persona_students_seeded_with_correct_programme_and_single_active_goal():
    """B1/B8: MME persona student is BTECH_MM in DB, and seeded students have single active goal."""
    repo = PostgresStudentRepository(PG_CONN_STRING)
    mme_stu = repo.get_student("CONF_STU_MME_PROCESS_01")
    assert mme_stu is not None
    assert mme_stu["programme_id"] == "BTECH_MM"
    assert mme_stu["persona_tag"] == "mme_materials_core"
    assert mme_stu["active_goal_id"] == "GOAL_MM_ADVANCED_MATERIALS"

    # Also verify DB partial unique index rejects inserting a 2nd active goal directly in Postgres
    with psycopg.connect(PG_CONN_STRING) as conn:
        with conn.cursor() as cur:
            with pytest.raises((psycopg.errors.UniqueViolation, psycopg.IntegrityError)):
                cur.execute(
                    "INSERT INTO student.goal (student_id, goal_id, priority, is_active) VALUES (%s, %s, 2, TRUE);",
                    ("CONF_STU_MME_PROCESS_01", "GOAL_EE_CORE_POWER"),
                )
            conn.rollback()


def test_unknown_student_404_no_row_created():
    """B4: Unknown student_id returns HTTP 404 'student_not_found' and inserts no row in student.student."""
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    unknown_id = "UNKNOWN_NO_AUTOCREATE_999"

    with psycopg.connect(PG_CONN_STRING) as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM student.student WHERE student_id = %s;", (unknown_id,))
            conn.commit()

    endpoints = [
        ("GET", f"/api/students/{unknown_id}", None),
        ("POST", "/api/diagnostic/start", {"student_id": unknown_id}),
        ("POST", "/api/diagnostic/answer", {
            "student_id": unknown_id,
            "session_id": "DIAG_NONE",
            "exercise_id": "EX_EE_CIRC_001",
            "answer": "A",
        }),
        ("POST", "/api/roadmap/generate", {"student_id": unknown_id}),
        ("POST", "/api/chat", {"student_id": unknown_id, "message": "hello"}),
        ("GET", f"/api/student/{unknown_id}/mastery", None),
    ]

    for method, url, payload in endpoints:
        resp = client.request(method, url, json=payload)
        assert resp.status_code == 404, f"{method} {url} returned {resp.status_code}: {resp.text}"
        assert "student_not_found" in resp.text, f"{method} {url} missing student_not_found: {resp.text}"

    with psycopg.connect(PG_CONN_STRING) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM student.student WHERE student_id = %s;", (unknown_id,))
            assert cur.fetchone()[0] == 0


def test_active_goal_persists_across_restart():
    """B8: PUT /api/students/{id}/active-goal persists across fresh service/repo instances."""
    from fastapi.testclient import TestClient
    from app.main import app
    from app.services.onboarding_service import OnboardingService

    client = TestClient(app)
    sid = "TEST_B8_PERSIST_GOAL"
    repo = PostgresStudentRepository(PG_CONN_STRING)
    repo.delete_student(sid)
    repo.create_student(
        student_id=sid,
        display_name="Goal Persist Student",
        programme_id="BTECH_EE",
        current_semester=5,
        cgpa=8.5,
        active_goal_id="GOAL_EE_CORE_POWER",
    )
    try:
        r_put = client.put(f"/api/students/{sid}/active-goal", json={"goal_id": "GOAL_EE_CORE_VLSI"})
        assert r_put.status_code == 200
        assert r_put.json()["goal_id"] == "GOAL_EE_CORE_VLSI"

        # Simulate restart with fresh repository + service instances
        fresh_repo = PostgresStudentRepository(PG_CONN_STRING)
        fresh_onboarding = OnboardingService(repository=fresh_repo)
        details = fresh_onboarding.get_student_details(sid)
        assert details["active_goal_id"] == "GOAL_EE_CORE_VLSI"

        r_get = client.get(f"/api/students/{sid}")
        assert r_get.status_code == 200
        assert r_get.json()["active_goal_id"] == "GOAL_EE_CORE_VLSI"
    finally:
        repo.delete_student(sid)


def test_single_active_goal_enforced():
    """B8: Setting goal A then goal B leaves only goal B with is_active=TRUE in student.goal."""
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    sid = "TEST_B8_SINGLE_ACTIVE"
    repo = PostgresStudentRepository(PG_CONN_STRING)
    repo.delete_student(sid)
    repo.create_student(sid, "Single Active", "BTECH_EE", 5, 8.2, active_goal_id="GOAL_EE_CORE_POWER")
    try:
        r1 = client.put(f"/api/students/{sid}/active-goal", json={"goal_id": "GOAL_EE_CORE_POWER"})
        assert r1.status_code == 200
        r2 = client.put(f"/api/students/{sid}/active-goal", json={"goal_id": "GOAL_EE_CORE_VLSI"})
        assert r2.status_code == 200

        with psycopg.connect(PG_CONN_STRING) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT goal_id, is_active FROM student.goal WHERE student_id = %s ORDER BY goal_id;",
                    (sid,),
                )
                rows = cur.fetchall()
        active_rows = [r for r in rows if r[1] is True]
        assert len(active_rows) == 1
        assert active_rows[0][0] == "GOAL_EE_CORE_VLSI"
        assert len(rows) == 2
    finally:
        repo.delete_student(sid)


def test_set_active_goal_unknown_goal_404():
    """B8: PUT /api/students/{id}/active-goal with unknown goal returns 404 goal_not_found."""
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    r = client.put("/api/students/CONF_STU_EE_POWER_01/active-goal", json={"goal_id": "GOAL_DOES_NOT_EXIST_999"})
    assert r.status_code == 404
    assert "goal_not_found" in r.text


def test_no_default_goal_returns_409():
    """B8: Student without active goal receives 409 no_active_goal on diagnostic, plan, chat; mastery still returns skills."""
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    sid = "TEST_B8_NO_GOAL_409"
    repo = PostgresStudentRepository(PG_CONN_STRING)
    repo.delete_student(sid)
    try:
        r_onb = client.post("/api/student/onboard", json={
            "student_id": sid,
            "name": "No Active Goal Student",
            "programme_id": "BTECH_EE",
            "current_semester": 5,
            "cgpa": 8.0,
        })
        assert r_onb.status_code == 200

        r_diag = client.post("/api/diagnostic/start", json={"student_id": sid})
        assert r_diag.status_code == 409
        assert "no_active_goal" in r_diag.text

        r_plan = client.post("/api/roadmap/generate", json={"student_id": sid})
        assert r_plan.status_code == 409
        assert "no_active_goal" in r_plan.text

        r_chat = client.post("/api/chat", json={"student_id": sid, "message": "What should I study?"})
        assert r_chat.status_code == 409
        assert "no_active_goal" in r_chat.text

        r_mast = client.get(f"/api/student/{sid}/mastery")
        assert r_mast.status_code == 200
        m_data = r_mast.json()
        assert m_data["goal_id"] is None
        assert m_data["status"] is None
        assert isinstance(m_data["skills"], list)
    finally:
        repo.delete_student(sid)


def test_persona_students_seeded_with_correct_programme():
    """B8: All 16 persona students are seeded in student.student with exact programme_id and 1 active goal."""
    repo = PostgresStudentRepository(PG_CONN_STRING)
    students = repo.list_students()
    assert len(students) >= 16

    mme_students = [s for s in students if "MME" in s["student_id"]]
    assert len(mme_students) >= 3
    for s in mme_students:
        assert s["programme_id"] == "BTECH_MM"
        assert s["active_goal_id"] is not None

    ee_students = [s for s in students if "_EE_" in s["student_id"]]
    assert len(ee_students) >= 7
    for s in ee_students:
        assert s["programme_id"] == "BTECH_EE"
        assert s["active_goal_id"] is not None

    # Also verify /api/goals returns DB kb.goal rows with status field
    from fastapi.testclient import TestClient
    from app.main import app
    client = TestClient(app)
    r_goals = client.get("/api/goals")
    assert r_goals.status_code == 200
    g_data = r_goals.json()["goals"]
    assert len(g_data) >= 10
    assert all("status" in g and g["status"] for g in g_data)


@pytest.fixture(params=["in_memory", "postgres"])
def plan_repo_context(request):
    """Contract test fixture across InMemoryPlanRepository and PostgresPlanRepository."""
    repo_type = request.param
    sid = f"TEST_PLAN_CONTRACT_{repo_type.upper()}"
    if repo_type == "in_memory":
        yield InMemoryPlanRepository(), sid
    else:
        srepo = PostgresStudentRepository(PG_CONN_STRING)
        prepo = PostgresPlanRepository(PG_CONN_STRING)
        srepo.delete_student(sid)
        srepo.create_student(sid, "Plan Contract Student", "BTECH_EE", 5, 8.4, active_goal_id="GOAL_EE_CORE_POWER")
        try:
            yield prepo, sid
        finally:
            srepo.delete_student(sid)


def _sample_plan(plan_id: str, student_id: str, goal_id: str, course_ids: list) -> "Plan":
    from datetime import datetime, timezone
    from app.contracts.plan import Plan, PlanItem, StructuredReason
    return Plan(
        plan_id=plan_id,
        student_id=student_id,
        goal_id=goal_id,
        version=1,
        items=[
            PlanItem(
                item_id=f"IT_{cid}",
                item_type="course",
                course_id=cid,
                semester_number=5,
                estimated_hours=4.0,
                reason=StructuredReason(
                    intent="Core degree completion",
                    target_skills=["SKILL_POWER_SYSTEMS"],
                    why_this="Required core course",
                ),
            )
            for cid in course_ids
        ],
        created_at=datetime.now(timezone.utc),
    )


def test_plan_repo_contract_save_get_versions_and_diff(plan_repo_context):
    """C2: Contract tests over get_active, save_new_version, archiving + plan_diff, get_by_id, list_versions."""
    repo, sid = plan_repo_context
    assert repo.get_active(sid, "GOAL_EE_CORE_POWER") is None

    # Save v1 for GOAL_EE_CORE_POWER
    p1 = _sample_plan(f"PLAN_{sid}_P1", sid, "GOAL_EE_CORE_POWER", ["EE3L001"])
    r1 = repo.save_new_version(p1, trigger="initial_diagnostic", engine="agent_1", inputs_fingerprint="fp1")
    assert r1["version"] == 1
    assert r1["status"] == "active"

    active1 = repo.get_active(sid, "GOAL_EE_CORE_POWER")
    assert active1 is not None
    assert active1["plan_id"] == p1.plan_id
    assert active1["version"] == 1

    # Save v2 for same goal -> v1 archived, v2 active, plan_diff written with added/removed items
    p2 = _sample_plan(f"PLAN_{sid}_P2", sid, "GOAL_EE_CORE_POWER", ["EE3L002"])
    r2 = repo.save_new_version(p2, trigger="manual_regen", engine="agent_1", inputs_fingerprint="fp2")
    assert r2["version"] == 2
    assert r2["status"] == "active"

    old_rec = repo.get_by_id(p1.plan_id)
    assert old_rec["status"] == "archived"

    versions = repo.list_versions(sid, "GOAL_EE_CORE_POWER")
    assert [v["version"] for v in versions] == [1, 2]
    assert [v["status"] for v in versions] == ["archived", "active"]

    diffs = repo.list_diffs(sid)
    assert len(diffs) == 2
    d2 = diffs[-1]
    assert d2["old_plan_id"] == p1.plan_id
    assert d2["new_plan_id"] == p2.plan_id
    assert any(it.get("course_id") == "EE3L002" for it in d2["changes"]["added_items"])
    assert any(it.get("course_id") == "EE3L001" for it in d2["changes"]["removed_items"])

    # Independent goal starts at version 1
    p_vlsi = _sample_plan(f"PLAN_{sid}_VLSI1", sid, "GOAL_EE_CORE_VLSI", ["EC2L001"])
    r_vlsi = repo.save_new_version(p_vlsi, trigger="initial_diagnostic", engine="agent_1", inputs_fingerprint="fp3")
    assert r_vlsi["version"] == 1
    assert repo.get_active(sid, "GOAL_EE_CORE_POWER")["plan_id"] == p2.plan_id
    assert repo.get_active(sid, "GOAL_EE_CORE_VLSI")["plan_id"] == p_vlsi.plan_id


if __name__ == "__main__":
    unittest.main()
