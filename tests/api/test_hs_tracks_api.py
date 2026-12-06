"""Parametrised tests for Higher Studies tracks (EE & MME): roadmap, quizzes, adaptive routing, isolation, migration 008."""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone

import psycopg
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath("."))

from app.config import settings
from app.kb.track_repo import track_repo
from app.main import app
from app.services.adaptive_routing_service import adaptive_routing_service
from app.services.onboarding_service import onboarding_service
from app.services.video_test_service import video_test_service

HS_TRACKS = [
    ("hs_ee", "GOAL_EE_RES_HIGHER_STUDIES", "HS_EE"),
    ("hs_mme", "GOAL_MM_RES_HIGHER_STUDIES", "HS_MME"),
]


def _make_attempt(sid: str, tid: str, prefix: str, step: int, score: float, aid: str, conc_pct=None, app_pct=None, conc_tot=3, app_tot=3):
    type_bd = {}
    if conc_pct is not None:
        type_bd["conceptual"] = {"correct": round(conc_tot * conc_pct / 100.0), "total": conc_tot, "percentage": conc_pct}
    if app_pct is not None:
        type_bd["applied"] = {"correct": round(app_tot * app_pct / 100.0), "total": app_tot, "percentage": app_pct}
    return {
        "attempt_id": aid,
        "student_id": sid,
        "test_id": f"STEST_{prefix}_{step:02d}",
        "video_id": f"{prefix}-R{step:02d}A",
        "domain": tid,
        "step_number": step,
        "status": "submitted",
        "score_percentage": score,
        "conceptual_pct": conc_pct,
        "applied_pct": app_pct,
        "conceptual_n": conc_tot if conc_pct is not None else 0,
        "applied_n": app_tot if app_pct is not None else 0,
        "type_breakdown": type_bd,
        "submitted_at": (datetime.now(timezone.utc) + timedelta(seconds=step)).isoformat(),
    }


@pytest.fixture(autouse=True)
def _clean_state():
    adaptive_routing_service.reset()
    video_test_service.clear_all()
    yield
    adaptive_routing_service.reset()
    video_test_service.clear_all()


@pytest.mark.parametrize("tid,goal_id,prefix", HS_TRACKS)
def test_track_loads_plan_validates_and_tier_a_default(tid, goal_id, prefix):
    tr = track_repo.get(tid)
    assert tr is not None
    assert len(tr["phases"]) == 4
    client = TestClient(app)
    sid = f"TEST_{prefix}_PLAN_01"
    onboarding_service.onboard_student(
        student_id=sid, name="HS Test", programme_id="BTECH_EE", current_semester=5, cgpa=8.2, backlogs=0, goal_id=goal_id
    )
    r_plan = client.get(f"/api/v2/students/{sid}/plan")
    assert r_plan.status_code == 200
    assert r_plan.json()["validation"]["passed"] is True

    r_state = client.get(f"/api/v2/students/{sid}/adaptive-state?track_id={tid}")
    assert r_state.status_code == 200
    assert r_state.json()["is_tiered"] is True
    assert r_state.json()["tier"] == "A"
    assert set(r_state.json()["enabled_offer_kinds"]) == {"relearn", "switch", "return"}

    r_learn = client.get(f"/api/v2/students/{sid}/learn")
    assert r_learn.status_code == 200
    assert r_learn.json()["track"]["tier"] == "A"
    res_list = r_learn.json()["track"]["current_phase"]["resources"]
    assert res_list and all(r["tier"] == "A" for r in res_list)


@pytest.mark.parametrize("tid,goal_id,prefix", HS_TRACKS)
def test_small_pool_draw_and_ownership_checks(tid, goal_id, prefix):
    client = TestClient(app)
    s1 = f"TEST_{prefix}_OWN_1"
    s2 = f"TEST_{prefix}_OWN_2"
    onboarding_service.onboard_student(student_id=s1, name="S1", programme_id="BTECH_EE", current_semester=5, cgpa=8.0, backlogs=0, goal_id=goal_id)
    onboarding_service.onboard_student(student_id=s2, name="S2", programme_id="BTECH_EE", current_semester=5, cgpa=8.0, backlogs=0, goal_id=goal_id)

    # Small pool (< 10) draws all 8 available questions cleanly
    r_att = client.post(f"/api/v2/students/{s1}/videos/{prefix}-R01A/attempts")
    assert r_att.status_code == 200
    assert len(r_att.json()["questions"]) == 8

    # Relearn at 20% creates offer; at 30% none
    a_30 = _make_attempt(s2, tid, prefix, 1, 30.0, f"ATT_{prefix}_30")
    assert adaptive_routing_service.evaluate_submission(s2, a_30, [a_30]) is None
    a_20 = _make_attempt(s1, tid, prefix, 1, 20.0, f"ATT_{prefix}_20")
    off = adaptive_routing_service.evaluate_submission(s1, a_20, [a_20])
    assert off is not None and off["kind"] == "relearn"

    # Ownership check: s2 cannot accept s1's offer
    r_forb = client.post(f"/api/v2/students/{s2}/offers/{off['offer_id']}/accept")
    assert r_forb.status_code == 403


@pytest.mark.parametrize("tid,goal_id,prefix", HS_TRACKS)
def test_switch_tiers_return_no_test_and_isolation(tid, goal_id, prefix):
    # Conceptual weak -> B
    s_b = f"TEST_{prefix}_SWB"
    a1 = _make_attempt(s_b, tid, prefix, 1, 40.0, f"A1_{s_b}", conc_pct=20.0, app_pct=80.0)
    a2 = _make_attempt(s_b, tid, prefix, 2, 42.0, f"A2_{s_b}", conc_pct=25.0, app_pct=80.0)
    adaptive_routing_service.evaluate_submission(s_b, a1, [a1])
    off_b = adaptive_routing_service.evaluate_submission(s_b, a2, [a1, a2])
    assert off_b is not None and off_b["kind"] == "switch" and off_b["payload"]["target_tier"] == "B"

    # Applied weak only -> C
    s_c = f"TEST_{prefix}_SWC"
    b1 = _make_attempt(s_c, tid, prefix, 1, 40.0, f"B1_{s_c}", conc_pct=80.0, app_pct=20.0)
    b2 = _make_attempt(s_c, tid, prefix, 2, 42.0, f"B2_{s_c}", conc_pct=80.0, app_pct=25.0)
    adaptive_routing_service.evaluate_submission(s_c, b1, [b1])
    off_c = adaptive_routing_service.evaluate_submission(s_c, b2, [b1, b2])
    assert off_c is not None and off_c["kind"] == "switch" and off_c["payload"]["target_tier"] == "C"

    # No type data -> B
    s_n = f"TEST_{prefix}_SWN"
    n1 = _make_attempt(s_n, tid, prefix, 1, 40.0, f"N1_{s_n}")
    n2 = _make_attempt(s_n, tid, prefix, 2, 42.0, f"N2_{s_n}")
    adaptive_routing_service.evaluate_submission(s_n, n1, [n1])
    off_n = adaptive_routing_service.evaluate_submission(s_n, n2, [n1, n2])
    assert off_n is not None and off_n["kind"] == "switch" and off_n["payload"]["target_tier"] == "B"

    # Accept switch to B, then 2 attempts >= 60 -> return offer to A
    adaptive_routing_service.accept_offer(s_b, off_b["offer_id"], submitted_attempts=[a1, a2])
    assert adaptive_routing_service.get_tier(s_b, track_id=tid) == "B"
    # Per-track isolation: s_b's SDE tier remains A
    assert adaptive_routing_service.get_tier(s_b, track_id="sde") == "A"

    r1 = _make_attempt(s_b, tid, prefix, 3, 65.0, f"R1_{s_b}")
    r2 = _make_attempt(s_b, tid, prefix, 4, 70.0, f"R2_{s_b}")
    adaptive_routing_service.evaluate_submission(s_b, r1, [a1, a2, r1])
    off_ret = adaptive_routing_service.evaluate_submission(s_b, r2, [a1, a2, r1, r2])
    assert off_ret is not None and off_ret["kind"] == "return" and off_ret["payload"]["target_tier"] == "A"

    # Step without a test creates no offer
    fake_unpub = {
        "attempt_id": f"UNPUB_{s_b}",
        "student_id": s_b,
        "test_id": "STEST_SDE_35",
        "video_id": "SDE-R35A",
        "status": "submitted",
        "score_percentage": 0.0,
        "submitted_at": "2026-12-06T00:00:00+00:00",
    }
    assert adaptive_routing_service.evaluate_submission(s_b, fake_unpub, [fake_unpub]) is None


def test_migration_008_down_and_up_idempotent():
    db_url = settings.effective_db_url.replace("postgresql+psycopg://", "postgresql://")
    with open("migrations/008_hs_tracks_support_down.sql", "r", encoding="utf-8") as f:
        down_sql = f.read()
    with open("migrations/008_hs_tracks_support_up.sql", "r", encoding="utf-8") as f:
        up_sql = f.read()

    with psycopg.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(down_sql)
            cur.execute(
                "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'student_offer_track_id_check'"
            )
            cdef_down = cur.fetchone()[0]
            assert "hs_ee" not in cdef_down and "hs_mme" not in cdef_down

            cur.execute(up_sql)
            cur.execute(
                "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'student_offer_track_id_check'"
            )
            cdef_up = cur.fetchone()[0]
            assert "hs_ee" in cdef_up and "hs_mme" in cdef_up
        conn.commit()
