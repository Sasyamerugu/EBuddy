"""API and PostgreSQL Migration 005 tests for the rebuilt Data Analyst (DA) track & track-partitioned adaptive routing."""
import os
import sys

import psycopg
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath("."))

from app.config import MIN_TYPE_QUESTIONS, STREAK_LEN, settings
from app.main import app
from app.services import video_test_service as vts_mod
from app.services.video_test_service import video_test_service


def _da_student_pair(client: TestClient):
    res = client.get("/api/v2/students").json()["students"]
    da_stus = [s["student_id"] for s in res if s.get("goal_id") == "GOAL_TRACK_DA" or s.get("goal_family") == "Data Analyst"]
    s1, s2 = (da_stus[0], da_stus[1]) if len(da_stus) >= 2 else (res[0]["student_id"], res[1]["student_id"])
    client.post(f"/api/v2/students/{s1}/select", json={"goal_id": "GOAL_TRACK_DA"})
    client.post(f"/api/v2/students/{s2}/select", json={"goal_id": "GOAL_TRACK_DA"})
    return s1, s2


@pytest.fixture
def da_live_client():
    video_test_service.clear_all()
    client = TestClient(app)
    s1, s2 = _da_student_pair(client)
    yield client, s1, s2
    video_test_service.clear_all()


def _submit_step(client: TestClient, sid: str, vid: str, *, c_right: bool, a_right: bool):
    att = client.post(f"/api/v2/students/{sid}/videos/{vid}/attempts", json={"force_new": True})
    assert att.status_code == 200, att.text
    payload = att.json()
    repo = vts_mod.video_test_repo
    snap = {}
    for q in payload["questions"]:
        qid = q["question_id"]
        qt = (repo.get_question(qid) or {}).get("question_type") or "unknown"
        corr_oid = repo.correct_option_by_question[qid]
        wrong_oid = next(o["option_id"] for o in q["options"] if o["option_id"] != corr_oid)
        want_right = c_right if qt == "conceptual" else (a_right if qt == "applied" else c_right)
        snap[qid] = corr_oid if want_right else wrong_oid
    sub = client.post(
        f"/api/v2/students/{sid}/video-test-attempts/{payload['attempt_id']}/submit",
        json={"time_taken_seconds": 35, "answers_snapshot": snap},
    )
    assert sub.status_code == 200, sub.text
    return sub.json()


def test_da_api_20_steps_shared_step_tests_and_unpublished_19_20(da_live_client):
    client, s1, s2 = da_live_client

    # List DA tests -> 60 playlist entries across 20 steps; 18 steps published, 19 & 20 unpublished
    tests_res = client.get(f"/api/v2/students/{s1}/videos/tests?domain=da")
    assert tests_res.status_code == 200
    tests = tests_res.json()["tests"]
    assert len(tests) == 60
    by_step = {}
    for t in tests:
        by_step.setdefault(t["step_number"], []).append(t)
    assert set(by_step.keys()) == set(range(1, 21))
    assert all(not t["is_published"] for sn in (19, 20) for t in by_step[sn])
    assert all(t["is_published"] for sn in range(1, 19) for t in by_step[sn])

    # Steps 19 & 20 reject attempt creation
    assert client.get(f"/api/v2/students/{s1}/videos/DA-R19A/test").json()["is_published"] is False
    assert client.post(f"/api/v2/students/{s1}/videos/DA-R19A/attempts", json={}).status_code == 404
    assert client.post(f"/api/v2/students/{s1}/videos/DA-R20A/attempts", json={}).status_code == 404

    # A/B/C of Step 4 (SQL basics) share STEST_DA_04 & attempt state
    a_start = client.post(f"/api/v2/students/{s1}/videos/DA-R04A/attempts", json={}).json()
    assert a_start["test_id"] == "STEST_DA_04"
    assert len(a_start["questions"]) == 10
    b_resume = client.post(f"/api/v2/students/{s1}/videos/DA-R04B/attempts", json={"force_new": False}).json()
    assert b_resume["attempt_id"] == a_start["attempt_id"]

    # Ownership check on attempt
    assert client.get(f"/api/v2/students/{s2}/video-test-attempts/{a_start['attempt_id']}/review").status_code == 403


def test_da_api_switch_return_relearn_and_cross_track_independence(da_live_client):
    client, s1, s2 = da_live_client

    # Verify Learn returns 1 card per step in the active DA phase, all starting at Tier A
    learn0 = client.get(f"/api/v2/students/{s1}/learn").json()
    assert learn0["track"]["track_id"] == "da"
    res0 = learn0["track"]["current_phase"]["resources"]
    cur_steps = [r["step_number"] for r in res0]
    assert len(cur_steps) >= 3 and len(cur_steps) == len(set(cur_steps))
    assert all(r["tier"] == "A" for r in res0)

    # 1st low DA attempt (Step 4: SQL basics has >= MIN_TYPE_QUESTIONS conceptual and applied) -> no switch
    sub1 = _submit_step(client, s1, "DA-R04A", c_right=False, a_right=True)
    assert sub1["conceptual_n"] >= MIN_TYPE_QUESTIONS and sub1["applied_n"] >= MIN_TYPE_QUESTIONS
    assert sub1["offer"] is None

    # 2nd consecutive conceptual-weak attempt (Step 2: Excel fundamentals has >= 3 conceptual & >= 3 applied) -> SWITCH to B
    sub2 = _submit_step(client, s1, "DA-R02A", c_right=False, a_right=True)
    off = sub2["offer"]
    assert off is not None and off["kind"] == "switch" and off["payload"]["target_tier"] == "B"

    # Ownership guard on DA offer
    assert client.post(f"/api/v2/students/{s2}/offers/{off['offer_id']}/accept").status_code == 403

    # Accept DA SWITCH to B -> upcoming DA steps in current phase switch to Tier B while completed Steps 2 & 4 stay A
    acc = client.post(f"/api/v2/students/{s1}/offers/{off['offer_id']}/accept").json()
    assert acc["tier"] == "B" and acc["track_id"] == "da"
    learn_b = client.get(f"/api/v2/students/{s1}/learn").json()
    res_b = {r["step_number"]: r for r in learn_b["track"]["current_phase"]["resources"]}
    for sn in cur_steps:
        if sn not in (2, 4):
            assert res_b[sn]["tier"] == "B"
    tests_b = {t["step_number"]: t for t in client.get(f"/api/v2/students/{s1}/videos/tests?domain=da").json()["tests"]}
    assert tests_b[2]["effective_tier"] == "A" and tests_b[4]["effective_tier"] == "A"
    assert tests_b[1]["effective_tier"] == "B" and tests_b[3]["effective_tier"] == "B"

    # Cross-track independence: switch s1 temporarily to SDE and confirm SDE tier is still A
    client.post(f"/api/v2/students/{s1}/select", json={"goal_id": "GOAL_TRACK_SDE"})
    assert client.get(f"/api/v2/students/{s1}/adaptive-state?track_id=sde").json()["tier"] == "A"
    assert client.get(f"/api/v2/students/{s1}/adaptive-state?track_id=da").json()["tier"] == "B"
    client.post(f"/api/v2/students/{s1}/select", json={"goal_id": "GOAL_TRACK_DA"})

    # Score < 30% on Step 1 -> RELEARN offer -> accept -> Revision / On hold -> Done revising
    rev_step = 1
    next_step = 2
    sub_low = _submit_step(client, s1, f"DA-R{rev_step:02d}B", c_right=False, a_right=False)
    rel = sub_low["offer"]
    assert rel is not None and rel["kind"] == "relearn" and rel["step_number"] == rev_step
    client.post(f"/api/v2/students/{s1}/offers/{rel['offer_id']}/accept")

    tests_rev = {t["step_number"]: t for t in client.get(f"/api/v2/students/{s1}/videos/tests?domain=da").json()["tests"] if t.get("step_number") is not None}
    assert tests_rev[rev_step]["revision_active"] is True
    assert tests_rev[next_step]["on_hold"] is True
    learn_rev = client.get(f"/api/v2/students/{s1}/learn").json()
    res_rev = {r["step_number"]: r for r in learn_rev["track"]["current_phase"]["resources"]}
    assert res_rev[rev_step]["revision_active"] is True
    assert res_rev[next_step]["on_hold"] is True

    done = client.post(
        f"/api/v2/students/{s1}/revision/complete",
        json={"step_number": rev_step, "action": "done_revising", "track_id": "da"},
    )
    assert done.status_code == 200
    assert done.json()["active_revision"] is None

    # STREAK_LEN consecutive good DA attempts (>= 60%) -> RETURN to Tier A
    assert STREAK_LEN >= 1
    for step_idx in range(STREAK_LEN - 1):
        assert _submit_step(client, s1, f"DA-R{3 + step_idx:02d}B", c_right=True, a_right=True)["offer"] is None
    ret_sub = _submit_step(client, s1, "DA-R05B", c_right=True, a_right=True)
    ret_off = ret_sub["offer"]
    assert ret_off is not None and ret_off["kind"] == "return" and ret_off["payload"]["target_tier"] == "A"
    acc_ret = client.post(f"/api/v2/students/{s1}/offers/{ret_off['offer_id']}/accept").json()
    assert acc_ret["tier"] == "A"


def test_migration_005_down_and_up_idempotent():
    db_url = settings.effective_db_url.replace("postgresql+psycopg://", "postgresql://")
    with open("migrations/005_track_adaptive_routing_down.sql", "r", encoding="utf-8") as f:
        down_sql = f.read()
    with open("migrations/005_track_adaptive_routing_up.sql", "r", encoding="utf-8") as f:
        up_sql = f.read()

    with psycopg.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(down_sql)
            cur.execute(
                """
                SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = 'student'
                  AND table_name IN ('student_tier', 'student_offer', 'student_revision')
                  AND column_name = 'track_id'
                """
            )
            assert cur.fetchone()[0] == 0

            cur.execute(up_sql)
            cur.execute(
                """
                SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = 'student'
                  AND table_name IN ('student_tier', 'student_offer', 'student_revision')
                  AND column_name = 'track_id'
                """
            )
            assert cur.fetchone()[0] == 3
        conn.commit()


def test_video_test_submission_persists_evidence_and_updates_progress(da_live_client, monkeypatch):
    from app.db import persistence as db_persistence

    monkeypatch.setenv("EBUDDY_DB_SYNC", "auto")
    db_persistence._state["ok"] = None
    client, s1, s2 = da_live_client
    db_url = settings.effective_db_url.replace("postgresql+psycopg://", "postgresql://")

    # 1. Submit a DA step attempt (DA-R04A) and verify DB skill_evidence + /progress
    sub_da = _submit_step(client, s1, "DA-R04A", c_right=True, a_right=True)
    da_aid = sub_da["attempt_id"]
    with psycopg.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT source_type, reliability_tier, score, notes
                FROM student.skill_evidence
                WHERE student_id = %s AND source_type = 'topic_test' AND notes LIKE %s
                """,
                (s1, f"%{da_aid}%"),
            )
            da_rows = cur.fetchall()
    assert len(da_rows) >= 1
    assert all(r[0] == "topic_test" and r[1] == "strong" for r in da_rows)

    prog_da = client.get(f"/api/v2/students/{s1}/progress").json()
    assert any(da_aid in (e.get("notes") or "") and e.get("source_type") == "topic_test" for e in prog_da["evidence"])

    # 2. Submit an SDE step attempt (SDE-R01A) on s2 and verify DB skill_evidence + /progress
    client.post(f"/api/v2/students/{s2}/select", json={"goal_id": "GOAL_TRACK_SDE"})
    sub_sde = _submit_step(client, s2, "SDE-R01A", c_right=True, a_right=True)
    sde_aid = sub_sde["attempt_id"]
    with psycopg.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT source_type, reliability_tier, score, notes
                FROM student.skill_evidence
                WHERE student_id = %s AND source_type = 'topic_test' AND notes LIKE %s
                """,
                (s2, f"%{sde_aid}%"),
            )
            sde_rows = cur.fetchall()
    assert len(sde_rows) >= 1
    assert all(r[0] == "topic_test" and r[1] == "strong" for r in sde_rows)

    prog_sde = client.get(f"/api/v2/students/{s2}/progress").json()
    assert any(sde_aid in (e.get("notes") or "") and e.get("source_type") == "topic_test" for e in prog_sde["evidence"])


def test_learn_video_quizzes_one_card_per_step_and_states(da_live_client):
    client, s1, s2 = da_live_client
    with open("web/src/screens/learn.js", "r", encoding="utf-8") as f:
        learn_js = f.read()
    assert "seenPhaseTestIds" in learn_js and "ph.resources" in learn_js

    # For both DA and SDE, /learn current_phase.resources has 1 card per step at the active tier,
    # and /videos/tests exposes Open (none), Resume (in_progress), and Completed (submitted) states on those resource_ids.
    for sid, goal_id, domain, vid_open, vid_prog, vid_done in (
        (s1, "GOAL_TRACK_DA", "da", "DA-R01A", "DA-R02A", "DA-R04A"),
        (s2, "GOAL_TRACK_SDE", "sde", "SDE-R01A", "SDE-R02A", "SDE-R03A"),
    ):
        client.post(f"/api/v2/students/{sid}/select", json={"goal_id": goal_id})
        learn = client.get(f"/api/v2/students/{sid}/learn").json()
        rids = [r["resource_id"] for r in learn["track"]["current_phase"]["resources"]]
        assert len(rids) == len(set(rids))

        # Leave vid_open untouched (Open), start vid_prog (Resume), submit vid_done (Completed)
        client.post(f"/api/v2/students/{sid}/videos/{vid_prog}/attempts", json={"force_new": True})
        _submit_step(client, sid, vid_done, c_right=True, a_right=True)

        by_vid = {t["video_id"]: t for t in client.get(f"/api/v2/students/{sid}/videos/tests?domain={domain}").json()["tests"]}
        assert by_vid[vid_open]["in_progress_attempt_id"] is None
        assert by_vid[vid_open]["latest_submitted_attempt_id"] is None
        assert by_vid[vid_open]["attempt_count"] == 0
        assert by_vid[vid_prog]["in_progress_attempt_id"] is not None
        assert by_vid[vid_done]["attempt_count"] > 0
        assert by_vid[vid_done]["latest_submitted_attempt_id"] is not None