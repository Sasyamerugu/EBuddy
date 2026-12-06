"""API, adaptive routing (RELEARN-only), and Migration 007 tests for the UPSC track."""
import os
import sys

import psycopg
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath("."))

from app.config import RELEARN_BELOW, settings
from app.kb.track_repo import TrackRepo
from app.main import app
from app.services import video_test_service as vts_mod
from app.services.adaptive_routing_service import adaptive_routing_service
from app.services.video_test_service import VideoTestService, video_test_service


@pytest.fixture
def upsc_client():
    video_test_service.clear_all()
    client = TestClient(app)
    students = client.get("/api/v2/students").json()["students"]
    s1, s2 = students[0]["student_id"], students[1]["student_id"]
    orig_g1, orig_g2 = students[0]["goal_id"], students[1]["goal_id"]
    client.post(f"/api/v2/students/{s1}/select", json={"goal_id": "GOAL_UPSC_CSE"})
    client.post(f"/api/v2/students/{s2}/select", json={"goal_id": "GOAL_UPSC_CSE"})
    yield client, s1, s2
    client.post(f"/api/v2/students/{s1}/select", json={"goal_id": orig_g1})
    client.post(f"/api/v2/students/{s2}/select", json={"goal_id": orig_g2})
    video_test_service.clear_all()


def _submit_n_correct(client: TestClient, sid: str, vid: str, n_correct: int):
    att = client.post(f"/api/v2/students/{sid}/videos/{vid}/attempts", json={"force_new": True})
    assert att.status_code == 200, att.text
    payload = att.json()
    repo = vts_mod.video_test_repo
    snap = {}
    for idx, q in enumerate(payload["questions"]):
        qid = q["question_id"]
        corr_oid = repo.correct_option_by_question[qid]
        wrong_oid = next(o["option_id"] for o in q["options"] if o["option_id"] != corr_oid)
        snap[qid] = corr_oid if idx < n_correct else wrong_oid
    sub = client.post(
        f"/api/v2/students/{sid}/video-test-attempts/{payload['attempt_id']}/submit",
        json={"time_taken_seconds": 30, "answers_snapshot": snap},
    )
    assert sub.status_code == 200, sub.text
    return sub.json()


def test_upsc_track_loads_tier_a_only_and_norm_track_fails_loudly():
    tr = TrackRepo()
    upsc = tr.get("upsc")
    assert upsc is not None and len(upsc["phases"]) == 5
    res = [r for ph in upsc["phases"] for r in ph["resources"]]
    assert len(res) == 20
    assert all(r["tier"] == "A" and bool(r["url"]) for r in res)

    with pytest.raises(ValueError, match="Unsupported track_id"):
        adaptive_routing_service.get_tier("ANY_STU", track_id="unknown_track")


def test_upsc_relearn_only_thresholds_never_switch_and_isolation(upsc_client):
    client, s1, s2 = upsc_client
    assert RELEARN_BELOW == 30

    # Learn exposes UPSC track with 1 card per step, tier=None (no tier switching)
    learn0 = client.get(f"/api/v2/students/{s1}/learn").json()
    assert learn0["track"]["track_id"] == "upsc"
    assert learn0["track"]["tier"] is None
    assert learn0["track"]["adaptive_state"]["is_tiered"] is False

    # 3 consecutive attempts at 40% (>= 30, < 50) -> NEVER switch or return for UPSC
    for step_idx in (1, 2, 3):
        sub40 = _submit_n_correct(client, s1, f"UPSC-R{step_idx:02d}A", 4)
        assert sub40["score_percentage"] == 40.0
        assert sub40["conceptual_pct"] is None and sub40["applied_pct"] is None
        assert sub40["offer"] is None

    # Exactly 30% -> NO relearn offer
    sub30 = _submit_n_correct(client, s1, "UPSC-R04A", 3)
    assert sub30["score_percentage"] == 30.0
    assert sub30["offer"] is None

    # 20% (< 30%) -> RELEARN offer created
    sub20 = _submit_n_correct(client, s1, "UPSC-R01A", 2)
    assert sub20["score_percentage"] == 20.0
    off = sub20["offer"]
    assert off is not None and off["kind"] == "relearn" and off["track_id"] == "upsc"

    # Ownership check on offer endpoint
    assert client.post(f"/api/v2/students/{s2}/offers/{off['offer_id']}/accept").status_code == 403

    # Accept RELEARN -> Step 1 in Revision, Step 2 On hold; SDE/DA unaffected
    client.post(f"/api/v2/students/{s1}/offers/{off['offer_id']}/accept")
    tests_rev = {t["step_number"]: t for t in client.get(f"/api/v2/students/{s1}/videos/tests?domain=upsc").json()["tests"]}
    assert tests_rev[1]["revision_active"] is True
    assert tests_rev[2]["on_hold"] is True

    # Cross-track isolation: s1's SDE adaptive state has no active revision
    assert client.get(f"/api/v2/students/{s1}/adaptive-state?track_id=sde").json()["active_revision"] is None

    # Done revising lifts hold
    done = client.post(f"/api/v2/students/{s1}/revision/complete", json={"step_number": 1, "action": "done_revising", "track_id": "upsc"})
    assert done.status_code == 200
    assert done.json()["active_revision"] is None

    # Decline ("Move ahead") also resolves cleanly without holding
    sub20_b = _submit_n_correct(client, s2, "UPSC-R01A", 2)
    off2 = sub20_b["offer"]
    dec = client.post(f"/api/v2/students/{s2}/offers/{off2['offer_id']}/decline")
    assert dec.status_code == 200
    assert client.get(f"/api/v2/students/{s2}/adaptive-state?track_id=upsc").json()["active_revision"] is None


def test_upsc_small_pool_draw_and_no_test_step_safe():
    svc = VideoTestService()
    # Small pool (4 questions < draw_count=10) draws what exists without failing
    pool4 = ["MCQ_UPSC_01_01", "MCQ_UPSC_01_02", "MCQ_UPSC_01_03", "MCQ_UPSC_01_04"]
    drawn = VideoTestService._draw_balanced_from_pool(
        pool4,
        seed=7,
        draw_count=10,
        subtopics=["Exam pattern, syllabus & strategy"],
        step_number=1,
        video_id="UPSC-R01A",
    )
    assert len(drawn) == 4

    # Unpublished/no-test step never creates an offer
    fake_unpub = {
        "attempt_id": "ATT_UPSC_NOTEST",
        "student_id": "STU_UPSC_NOTEST",
        "test_id": "STEST_SDE_35",
        "video_id": "SDE-R35A",
        "status": "submitted",
        "score_percentage": 0.0,
        "submitted_at": "2026-12-06T00:00:00+00:00",
    }
    assert adaptive_routing_service.evaluate_submission("STU_UPSC_NOTEST", fake_unpub, [fake_unpub]) is None


def test_migration_007_down_and_up_idempotent():
    db_url = settings.effective_db_url.replace("postgresql+psycopg://", "postgresql://")
    with open("migrations/007_upsc_track_support_down.sql", "r", encoding="utf-8") as f:
        down_sql = f.read()
    with open("migrations/007_upsc_track_support_up.sql", "r", encoding="utf-8") as f:
        up_sql = f.read()

    with psycopg.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(down_sql)
            cur.execute(
                """
                SELECT pg_get_constraintdef(oid) FROM pg_constraint
                WHERE conname = 'student_offer_track_id_check'
                """
            )
            cdef_down = cur.fetchone()[0]
            assert "upsc" not in cdef_down

            cur.execute(up_sql)
            cur.execute(
                """
                SELECT pg_get_constraintdef(oid) FROM pg_constraint
                WHERE conname = 'student_offer_track_id_check'
                """
            )
            cdef_up = cur.fetchone()[0]
            assert "upsc" in cdef_up
        conn.commit()
