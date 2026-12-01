import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_api_health_endpoints():
    """Verify /health and /api/health return 200 and report system status."""
    r1 = client.get("/health")
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["status"] in ["healthy", "degraded"]
    assert "llm_configured" in d1

    r2 = client.get("/api/health")
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["status"] in ["healthy", "degraded"]
    assert "database" in d2

def test_api_students():
    """Verify /api/students returns synthetic profiles from both EE and MME."""
    res = client.get("/api/students")
    assert res.status_code == 200
    data = res.json()
    assert data["count"] > 0
    student_ids = [s["student_id"] for s in data["students"]]
    # Must have both EE and MME profiles
    assert "CONF_STU_EE_POWER_01" in student_ids
    assert "CONF_STU_MME_PROCESS_01" in student_ids

def test_api_student_details():
    """Verify /api/students/{id} returns profile."""
    res = client.get("/api/students/CONF_STU_EE_POWER_01")
    assert res.status_code == 200
    data = res.json()
    assert data["student_id"] == "CONF_STU_EE_POWER_01"
    assert data["programme_id"] == "BTECH_EE"
    assert len(data["completed_courses"]) > 0

def test_api_goals_filtering():
    """Verify /api/goals filters by branch plus cross-branch goals."""
    # EE goals
    r_ee = client.get("/api/goals?programme_id=BTECH_EE")
    assert r_ee.status_code == 200
    d_ee = r_ee.json()
    ee_ids = [g["goal_id"] for g in d_ee["goals"]]
    assert "GOAL_EE_CORE_POWER" in ee_ids
    assert "GOAL_CROSS_SDE_DATA" in ee_ids # Cross-branch
    assert "GOAL_MM_PROCESS_ENGINEER" not in ee_ids

    # MME goals
    r_mm = client.get("/api/goals?programme_id=BTECH_MM")
    assert r_mm.status_code == 200
    d_mm = r_mm.json()
    mm_ids = [g["goal_id"] for g in d_mm["goals"]]
    assert "GOAL_MM_PROCESS_ENGINEER" in mm_ids
    assert "GOAL_CROSS_SDE_DATA" in mm_ids # Cross-branch
    assert "GOAL_EE_CORE_POWER" not in mm_ids

def test_api_skills():
    res = client.get("/api/skills")
    assert res.status_code == 200
    data = res.json()
    assert isinstance(data, dict)
    assert "SKILL_ELECTRIC_MACHINES" in data
    assert data["SKILL_ELECTRIC_MACHINES"] == "Electrical Machines & Electromechanics"


def test_api_skills_db_unavailable_returns_503():
    """X6: /api/skills must NOT fall back to CSV; returns 503 when DB unavailable."""
    from app.db.session import get_db
    from app.main import app

    def failing_db():
        class BrokenSession:
            def execute(self, *args, **kwargs):
                raise RuntimeError("Database connection failed")
        yield BrokenSession()

    app.dependency_overrides[get_db] = failing_db
    try:
        res = client.get("/api/skills")
        assert res.status_code == 503
        assert "Database unavailable" in res.json()["detail"]
    finally:
        app.dependency_overrides.pop(get_db, None)

def test_api_roadmap_generate_ee_and_mme():
    """Verify deterministic roadmap generation for both EE and MME profiles."""
    # EE roadmap
    r_ee = client.post("/api/roadmap/generate", json={
        "student_id": "CONF_STU_EE_POWER_01",
        "goal_id": "GOAL_EE_CORE_POWER"
    })
    assert r_ee.status_code == 200
    d_ee = r_ee.json()
    assert d_ee["student_id"] == "CONF_STU_EE_POWER_01"
    assert d_ee["version"] >= 1
    assert len(d_ee["items"]) > 0
    # Every item must have KB code, title, credits, status
    assert "kb_code" in d_ee["items"][0]
    assert "status" in d_ee["items"][0]
    assert "credits" in d_ee["items"][0]

    # MME roadmap (restore seeded active goal afterward so seed assertions stay intact)
    from app.services.onboarding_service import onboarding_service
    try:
        r_mm = client.post("/api/roadmap/generate", json={
            "student_id": "CONF_STU_MME_PROCESS_01",
            "goal_id": "GOAL_MM_PROCESS_ENGINEER"
        })
        assert r_mm.status_code == 200
        d_mm = r_mm.json()
        assert d_mm["student_id"] == "CONF_STU_MME_PROCESS_01"
        assert len(d_mm["items"]) > 0
    finally:
        onboarding_service.set_active_goal("CONF_STU_MME_PROCESS_01", "GOAL_MM_ADVANCED_MATERIALS")

def test_api_diagnostic_flow():
    """Verify adaptive diagnostic session initialization, question retrieval, and answer submission."""
    sid = "CONF_STU_EE_POWER_01"
    r_start = client.post("/api/diagnostic/start", json={"student_id": sid, "goal_id": "GOAL_EE_CORE_POWER"})
    assert r_start.status_code == 200
    start_data = r_start.json()
    assert "session_id" in start_data
    session_id = start_data["session_id"]
    assert start_data["status"] in ("active", "completed")

    r_next = client.get(f"/api/diagnostic/next?session_id={session_id}&student_id={sid}")
    assert r_next.status_code == 200
    d_next = r_next.json()
    assert d_next["status"] in ("active", "completed")
    if d_next["status"] == "active" and d_next.get("question"):
        ex = d_next["question"]
        assert "exercise_id" in ex
        assert "options" in ex
        
        # Submit an answer
        r_ans = client.post("/api/diagnostic/answer", json={
            "student_id": sid,
            "session_id": session_id,
            "exercise_id": ex["exercise_id"],
            "answer": "A"
        })
        assert r_ans.status_code == 200
        d_ans = r_ans.json()
        assert "score" in d_ans
        assert "is_correct" in d_ans
        assert "feedback" in d_ans

def test_api_chat_flow():
    """Verify tutor chat routing through IntentRouter -> Explainer with cited KB codes."""
    res = client.post("/api/chat", json={
        "student_id": "CONF_STU_EE_POWER_01",
        "message": "Why is EE3L004 on my roadmap?"
    })
    assert res.status_code == 200
    data = res.json()
    assert "response" in data
    assert "inferred_intent" in data
    assert "cited_kb_codes" in data
    assert len(data["cited_kb_codes"]) > 0

def test_api_proposals():
    """Verify pending proposals retrieval."""
    res = client.get("/api/proposals/CONF_STU_EE_POWER_01")
    assert res.status_code == 200
    data = res.json()
    assert "proposals" in data

def test_api_student_mastery_breakdown():
    """Verify GET /api/student/{student_id}/mastery returns per-skill breakdown (P4)."""
    sid = "CONF_STU_EE_POWER_01"
    res = client.get(f"/api/student/{sid}/mastery")
    assert res.status_code == 200
    data = res.json()
    assert "status" in data
    assert "demonstrated_proficiency" in data
    assert "skills" in data
    assert isinstance(data["skills"], list)
    for sk in data["skills"]:
        assert "skill_id" in sk
        assert "skill_name" in sk
        assert "estimated_level" in sk
        assert "confidence" in sk
        assert "evidence_count" in sk
        assert "last_updated" in sk

def test_api_admin_endpoints():
    """Verify admin status, table listing, and table preview."""
    r_stat = client.get("/api/admin/status")
    assert r_stat.status_code == 200
    assert "db_healthy" in r_stat.json()

    r_tbls = client.get("/api/admin/tables")
    assert r_tbls.status_code == 200
    assert "kb.course" in r_tbls.json()["tables"]

    r_prev = client.get("/api/admin/tables/kb.course")
    assert r_prev.status_code == 200
    d_prev = r_prev.json()
    assert d_prev["count"] > 0
    assert "columns" in d_prev

def test_html_pages_render_successfully():
    """Verify all 7 UI Shell pages render valid HTML with 200 status."""
    routes = ["/", "/goals", "/roadmap", "/diagnostic", "/chat", "/approvals", "/admin"]
    for path in routes:
        res = client.get(path)
        assert res.status_code == 200, f"Page {path} returned status {res.status_code}"
        assert "SYNTHETIC PROFILE" in res.text
        assert "Personalised Learning Buddy" in res.text
