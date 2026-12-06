"""API and PostgreSQL migration 004 tests for deterministic SDE adaptive routing."""
import os
import sys

import psycopg
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath("."))

from app.config import settings
from app.main import app
from app.services import video_test_service as vts_mod
from app.services.video_test_service import video_test_service


def _sde_student_pair(client: TestClient):
    res = client.get("/api/v2/students").json()["students"]
    sde = [s["student_id"] for s in res if "SDE" in (s.get("goal_id") or "") or "SDE" in (s.get("goal_name") or "").upper()]
    if len(sde) < 2:
        # Select SDE goal on the first two students
        s1, s2 = res[0]["student_id"], res[1]["student_id"]
    else:
        s1, s2 = sde[0], sde[1]
    client.post(f"/api/v2/students/{s1}/select", json={"goal_id": "GOAL_TRACK_SDE"})
    client.post(f"/api/v2/students/{s2}/select", json={"goal_id": "GOAL_TRACK_SDE"})
    return s1, s2


@pytest.fixture
def live_adaptive_client():
    video_test_service.clear_all()
    client = TestClient(app)
    s1, s2 = _sde_student_pair(client)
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
        json={"time_taken_seconds": 45, "answers_snapshot": snap},
    )
    assert sub.status_code == 200, sub.text
    return sub.json()


def test_api_switch_tier_updates_learn_and_plan_preserving_completed(live_adaptive_client):
    client, s1, s2 = live_adaptive_client

    st0 = client.get(f"/api/v2/students/{s1}/adaptive-state")
    assert st0.status_code == 200
    assert st0.json()["tier"] == "A"

    # Step 1 has >= 4 conceptual and >= 4 applied in live seed; single conceptual fail -> no SWITCH yet (needs STREAK_LEN=2)
    sub_first = _submit_step(client, s1, "SDE-R01A", c_right=False, a_right=True)
    assert sub_first["conceptual_n"] >= 3 and sub_first["applied_n"] >= 3
    assert sub_first["conceptual_pct"] == 0.0
    assert sub_first["applied_pct"] == 100.0
    assert sub_first["offer"] is None

    # Second consecutive conceptual fail (< 50%) on Step 3 triggers SWITCH to B
    sub = _submit_step(client, s1, "SDE-R03A", c_right=False, a_right=True)
    offer = sub["offer"]
    assert offer is not None
    assert offer["kind"] == "switch"
    assert offer["payload"]["target_tier"] == "B"

    # Ownership guard: another student gets 403
    forb = client.post(f"/api/v2/students/{s2}/offers/{offer['offer_id']}/accept")
    assert forb.status_code == 403

    # Unknown offer returns 404
    assert client.post(f"/api/v2/students/{s1}/offers/OFR_MISSING/accept").status_code == 404

    # Accept switch -> upcoming steps switch to Tier B, completed Step 1 stays Tier A Completed
    acc = client.post(f"/api/v2/students/{s1}/offers/{offer['offer_id']}/accept")
    assert acc.status_code == 200
    assert acc.json()["tier"] == "B"

    # Re-accepting gives 409
    assert client.post(f"/api/v2/students/{s1}/offers/{offer['offer_id']}/accept").status_code == 409

    tests_after = client.get(f"/api/v2/students/{s1}/videos/tests?domain=sde").json()["tests"]
    t_by_step = {t["step_number"]: t for t in tests_after if t.get("step_number") is not None}
    assert t_by_step[1]["latest_submitted_tier"] == "A"  # already submitted on SDE-R01A
    assert t_by_step[1]["effective_tier"] == "A"
    assert t_by_step[2]["effective_tier"] == "B"         # upcoming steps switched to Tier B
    assert t_by_step[4]["effective_tier"] == "B"

    learn = client.get(f"/api/v2/students/{s1}/learn").json()
    res = learn["track"]["current_phase"]["resources"]
    assert all(r["tier"] == "B" for r in res if r.get("step_number") not in (1, 3))

    plan = client.get(f"/api/v2/students/{s1}/plan").json()
    assert plan["adaptive_state"]["tier"] == "B"
    assert plan["horizon"]["track"]["tier"] == "B"

    # Step 2 (only 1 applied in live seed) -> applied_pct is None (< MIN_TYPE_QUESTIONS), score >= 60% -> streak 1
    sub2 = _submit_step(client, s1, "SDE-R02B", c_right=True, a_right=False)
    assert sub2["applied_n"] < 3
    assert sub2["applied_pct"] is None
    assert sub2["offer"] is None

    # Step 27 excluded from streak & offers
    sub27 = _submit_step(client, s1, "SDE-R27B", c_right=False, a_right=False)
    assert sub27["offer"] is None

    # 2nd qualifying step >= 60% -> streak hits 2 -> RETURN offer to Tier A
    sub4 = _submit_step(client, s1, "SDE-R04B", c_right=True, a_right=True)
    ret = sub4["offer"]
    assert ret is not None and ret["kind"] == "return" and ret["payload"]["target_tier"] == "A"

    acc_ret = client.post(f"/api/v2/students/{s1}/offers/{ret['offer_id']}/accept")
    assert acc_ret.status_code == 200
    assert acc_ret.json()["tier"] == "A"


def test_api_relearn_revision_and_manual_completion(live_adaptive_client):
    client, s1, _ = live_adaptive_client
    # Switch to B via 2 conceptual fails, then score 0% on Step 2 (single attempt < 30% -> RELEARN!)
    assert _submit_step(client, s1, "SDE-R01A", c_right=False, a_right=True)["offer"] is None
    sub1 = _submit_step(client, s1, "SDE-R03A", c_right=False, a_right=True)
    client.post(f"/api/v2/students/{s1}/offers/{sub1['offer']['offer_id']}/accept")

    sub2 = _submit_step(client, s1, "SDE-R02B", c_right=False, a_right=False)
    rel = sub2["offer"]
    assert rel is not None and rel["kind"] == "relearn"
    assert rel["step_number"] == 2

    client.post(f"/api/v2/students/{s1}/offers/{rel['offer_id']}/accept")

    learn_rev = client.get(f"/api/v2/students/{s1}/learn").json()
    res_by_step = {r["step_number"]: r for r in learn_rev["track"]["current_phase"]["resources"]}
    assert res_by_step[2]["revision_active"] is True

    tests_rev = {t["step_number"]: t for t in client.get(f"/api/v2/students/{s1}/videos/tests?domain=sde").json()["tests"] if t.get("step_number") is not None}
    assert tests_rev[2]["revision_active"] is True
    assert tests_rev[3]["on_hold"] is True

    plan_rev = client.get(f"/api/v2/students/{s1}/plan").json()
    ph_statuses = plan_rev["horizon"]["track"]["phase_status"]
    assert ph_statuses[0]["adaptive_status"] == "revision"
    assert ph_statuses[1]["adaptive_status"] == "on_hold"

    # Manual completion via Done revising / Move ahead unlocks later steps
    done = client.post(f"/api/v2/students/{s1}/revision/complete", json={"step_number": 2, "action": "done_revising"})
    assert done.status_code == 200
    assert done.json()["active_revision"] is None

    learn_after = client.get(f"/api/v2/students/{s1}/learn").json()
    res_after = {r["step_number"]: r for r in learn_after["track"]["current_phase"]["resources"]}
    assert res_after[2]["revision_active"] is False
    tests_after = {t["step_number"]: t for t in client.get(f"/api/v2/students/{s1}/videos/tests?domain=sde").json()["tests"] if t.get("step_number") is not None}
    assert tests_after[3]["on_hold"] is False


def test_api_retake_after_submission_creates_fresh_attempt_with_full_questions(live_adaptive_client):
    client, s1, _ = live_adaptive_client
    att1 = client.post(f"/api/v2/students/{s1}/videos/SDE-R01A/attempts", json={"force_new": False}).json()
    aid1 = att1["attempt_id"]
    assert len(att1["questions"]) == 10

    sub = client.post(
        f"/api/v2/students/{s1}/video-test-attempts/{aid1}/submit",
        json={"time_taken_seconds": 30, "answers_snapshot": {}},
    )
    assert sub.status_code == 200
    assert sub.json()["score_percentage"] == 0.0

    # Retake on same step (force_new=True as used by Review's Retake Test button)
    retake = client.post(f"/api/v2/students/{s1}/videos/SDE-R01A/attempts", json={"force_new": True})
    assert retake.status_code == 200
    att2 = retake.json()
    assert att2["attempt_id"] != aid1
    assert att2["status"] == "in_progress"
    assert len(att2["questions"]) == 10


def test_migration_004_down_and_up_idempotent():
    db_url = settings.effective_db_url.replace("postgresql+psycopg://", "postgresql://")
    with open("migrations/004_adaptive_routing_down.sql", "r", encoding="utf-8") as f:
        down_sql = f.read()
    with open("migrations/004_adaptive_routing_up.sql", "r", encoding="utf-8") as f:
        up_sql = f.read()
    with open("migrations/005_track_adaptive_routing_up.sql", "r", encoding="utf-8") as f:
        up005_sql = f.read()

    with psycopg.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(down_sql)
            cur.execute(
                """
                SELECT COUNT(*) FROM information_schema.tables
                WHERE table_schema = 'student'
                  AND table_name IN ('student_tier', 'student_offer', 'student_revision')
                """
            )
            assert cur.fetchone()[0] == 0

            cur.execute(up_sql)
            cur.execute(
                """
                SELECT COUNT(*) FROM information_schema.tables
                WHERE table_schema = 'student'
                  AND table_name IN ('student_tier', 'student_offer', 'student_revision')
                """
            )
            assert cur.fetchone()[0] == 3
            cur.execute(
                """
                SELECT column_name FROM information_schema.columns
                WHERE table_schema = 'kb' AND table_name = 'mcq_question' AND column_name = 'question_type'
                """
            )
            assert cur.fetchone()[0] == "question_type"
            cur.execute(up005_sql)
        conn.commit()
        from scripts.seed_video_tests import load_video_tests
        load_video_tests(conn)
        conn.commit()


@pytest.mark.parametrize(
    "track_id,goal_id,vid",
    [("sde", "GOAL_TRACK_SDE", "SDE-R01A"), ("hs_ee", "GOAL_EE_RES_HIGHER_STUDIES", "HS_EE-R01A")],
)
def test_marking_revision_step_resource_done_lifts_hold_and_preserves_other_paths(track_id, goal_id, vid):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.kb.video_test_repo import video_test_repo
    from app.services.onboarding_service import onboarding_service
    from app.services.resource_done_service import resource_done_service

    client = TestClient(app)
    sid = f"TEST_REV_DONE_{track_id.upper()}"
    s_other = f"TEST_REV_OTHER_{track_id.upper()}"
    prog = "BTECH_EE" if track_id == "hs_ee" else "BTECH_CS"
    for s in (sid, s_other):
        onboarding_service.onboard_student(
            student_id=s, name="Rev Test", programme_id=prog, current_semester=5, cgpa=8.0, backlogs=0, goal_id=goal_id
        )
        resource_done_service.set_done(s, vid, track_id, done=False)

    # Trigger active revision on step 1 for both students
    for s in (sid, s_other):
        att = client.post(f"/api/v2/students/{s}/videos/{vid}/attempts", json={"force_new": True}).json()
        sub = client.post(
            f"/api/v2/students/{s}/video-test-attempts/{att['attempt_id']}/submit",
            json={"time_taken_seconds": 10, "answers_snapshot": {}},
        ).json()
        assert sub["offer"]["kind"] == "relearn"
        client.post(f"/api/v2/students/{s}/offers/{sub['offer']['offer_id']}/accept")

    learn_before = client.get(f"/api/v2/students/{sid}/learn").json()
    res_before = learn_before["track"]["current_phase"]["resources"]
    assert res_before[0]["revision_active"] is True
    assert res_before[1]["on_hold"] is True

    # Mark step 1 resource done -> lifts hold for sid, leaves s_other untouched
    r_done = client.post(
        f"/api/v2/students/{sid}/resources/{vid}/done",
        json={"done": True, "track_id": track_id},
    )
    assert r_done.status_code == 200
    assert r_done.json()["revision_completed"] is True

    ad_after = client.get(f"/api/v2/students/{sid}/adaptive-state?track_id={track_id}").json()
    assert ad_after["active_revision"] is None
    plan_after = client.get(f"/api/v2/students/{sid}/plan").json()
    assert plan_after["horizon"]["track"]["weekly_plan"]["pull_forward"]["blocked_by_revision"] is False
    learn_after = client.get(f"/api/v2/students/{sid}/learn").json()
    assert learn_after["track"]["current_phase"]["resources"][1]["on_hold"] is False

    # Other student still has active revision
    assert client.get(f"/api/v2/students/{s_other}/adaptive-state?track_id={track_id}").json()["active_revision"] is not None

    # Path 2: "Done revising, continue" button still releases s_other
    r_comp = client.post(f"/api/v2/students/{s_other}/revision/complete", json={"step_number": 1, "track_id": track_id})
    assert r_comp.status_code == 200
    assert r_comp.json()["active_revision"] is None

    # Path 3: New passing attempt on step 1 still releases active revision
    att_fail = client.post(f"/api/v2/students/{s_other}/videos/{vid}/attempts", json={"force_new": True}).json()
    sub_fail = client.post(
        f"/api/v2/students/{s_other}/video-test-attempts/{att_fail['attempt_id']}/submit",
        json={"time_taken_seconds": 10, "answers_snapshot": {}},
    ).json()
    client.post(f"/api/v2/students/{s_other}/offers/{sub_fail['offer']['offer_id']}/accept")
    att_pass = client.post(f"/api/v2/students/{s_other}/videos/{vid}/attempts", json={"force_new": True}).json()
    ans_pass = {q["question_id"]: video_test_repo.correct_option_by_question[q["question_id"]] for q in att_pass["questions"]}
    client.post(
        f"/api/v2/students/{s_other}/video-test-attempts/{att_pass['attempt_id']}/submit",
        json={"time_taken_seconds": 10, "answers_snapshot": ans_pass},
    )
    assert client.get(f"/api/v2/students/{s_other}/adaptive-state?track_id={track_id}").json()["active_revision"] is None
