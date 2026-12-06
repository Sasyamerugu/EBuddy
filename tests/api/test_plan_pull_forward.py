"""Parametrised API, planner, and Migration 006 tests for weekly plan pull-forward across all tracks."""
import os
import sys

import psycopg
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath("."))

from app import config as app_config
from app.config import settings
from app.main import app
from app.services.adaptive_routing_service import adaptive_routing_service
from app.services.diagnostic_service import diagnostic_service
from app.services.plan_service import plan_service
from app.services.resource_done_service import resource_done_service
from app.services.video_test_service import video_test_service


@pytest.fixture
def pf_client():
    resource_done_service.reset()
    video_test_service.clear_all()
    client = TestClient(app)
    students = client.get("/api/v2/students").json()["students"]
    s1, s2 = students[0]["student_id"], students[1]["student_id"]
    orig_g1, orig_g2 = students[0]["goal_id"], students[1]["goal_id"]
    yield client, s1, s2
    client.post(f"/api/v2/students/{s1}/select", json={"goal_id": orig_g1})
    client.post(f"/api/v2/students/{s2}/select", json={"goal_id": orig_g2})
    resource_done_service.reset()
    video_test_service.clear_all()


@pytest.mark.parametrize(
    "track_id,goal_id",
    [
        ("sde", "GOAL_TRACK_SDE"),
        ("da", "GOAL_TRACK_DA"),
        ("aiml", "GOAL_TRACK_AIML"),
        ("upsc", "GOAL_UPSC_CSE"),
        ("startup", "GOAL_STARTUP_FOUNDER"),
        ("hs_ee", "GOAL_EE_RES_HIGHER_STUDIES"),
        ("hs_mme", "GOAL_MM_RES_HIGHER_STUDIES"),
    ],
)
def test_pull_forward_lifecycle_all_tracks(pf_client, monkeypatch, track_id, goal_id):
    client, s1, s2 = pf_client
    client.post(f"/api/v2/students/{s1}/select", json={"goal_id": goal_id})
    client.post(f"/api/v2/students/{s2}/select", json={"goal_id": goal_id})
    # Ensure enough weekly hours for >= 2 items per week
    client.post(f"/api/v2/students/{s1}/weekly-hours", json={"weekly_hours": 24})
    client.post(f"/api/v2/students/{s2}/weekly-hours", json={"weekly_hours": 24})

    plan0 = client.get(f"/api/v2/students/{s1}/plan").json()
    assert plan0["validation"]["passed"] is True
    wp0 = plan0["horizon"]["track"]["weekly_plan"]
    this_week0 = wp0["this_week"]
    next_week0 = wp0["next_week"]
    assert len(this_week0) >= 1 and len(next_week0) >= 1
    assert wp0["pull_forward"]["active"] is False

    ev_before = len(diagnostic_service.evidence_ledger.get(s1, []))
    ad_before = client.get(f"/api/v2/students/{s1}/adaptive-state?track_id={track_id}").json() if track_id in ("sde", "da", "upsc") else None

    # 1. Partial completion (if >1 item): not all done -> no pull-forward
    if len(this_week0) > 1:
        r_part = client.post(
            f"/api/v2/students/{s1}/resources/{this_week0[0]['resource_id']}/done",
            json={"done": True, "track_id": track_id},
        )
        assert r_part.status_code == 200
        wp_part = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
        assert wp_part["pull_forward"]["active"] is False

    # 2. Mark ALL of this week's videos done -> pulls next week's items within cap, preserves order
    for item in this_week0:
        res = client.post(
            f"/api/v2/students/{s1}/resources/{item['resource_id']}/done",
            json={"done": True, "track_id": track_id},
        )
        assert res.status_code == 200

    # No strong/medium evidence created and no adaptation state changed
    assert len(diagnostic_service.evidence_ledger.get(s1, [])) == ev_before
    if track_id in ("sde", "da", "upsc"):
        ad_after = client.get(f"/api/v2/students/{s1}/adaptive-state?track_id={track_id}").json()
        assert ad_after["tier"] == ad_before["tier"]
        assert ad_after["streak_count"] == ad_before["streak_count"]

    plan1 = client.get(f"/api/v2/students/{s1}/plan").json()
    assert plan1["validation"]["passed"] is True
    wp1 = plan1["horizon"]["track"]["weekly_plan"]
    pf1 = wp1["pull_forward"]
    assert pf1["active"] is True
    assert pf1["pulled_count"] >= 1
    assert pf1["pulled_hours"] <= wp1["week_cap_hours"] + 1e-9
    expected_prefix = [x["resource_id"] for x in next_week0[: pf1["pulled_count"]]]
    assert pf1["pulled_resource_ids"] == expected_prefix
    assert any("finished this week's videos early" in (v.get("reasons") or [""])[-1].lower() or any("finished this week's videos early" in r.lower() for r in (v.get("reasons") or [])) for v in plan1["versions"])

    # Another student's plan is unaffected
    wp_s2 = client.get(f"/api/v2/students/{s2}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert wp_s2["pull_forward"]["active"] is False

    # 3. Idempotent on recompute
    plan_service.create_or_update_plan(s1, trigger="manual_regen")
    wp_idem = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert wp_idem["pull_forward"]["pulled_resource_ids"] == pf1["pulled_resource_ids"]

    # 4. Per-track override turns pull-forward off
    monkeypatch.setitem(app_config.PULL_FORWARD_TRACK_OVERRIDES, track_id, False)
    plan_service.create_or_update_plan(s1, trigger="manual_regen")
    wp_off = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert wp_off["pull_forward"]["enabled"] is False
    assert wp_off["pull_forward"]["active"] is False
    assert wp_off["pull_forward"]["pulled_count"] == 0
    monkeypatch.delitem(app_config.PULL_FORWARD_TRACK_OVERRIDES, track_id)

    # 5. Reversibility: if a pulled item is marked done, then a week-1 item is unmarked,
    #    unmarked pulled items return to next_week while the done pulled item stays.
    if pf1["pulled_count"] >= 2:
        pulled_first = pf1["pulled_resource_ids"][0]
        pulled_second = pf1["pulled_resource_ids"][1]
        client.post(f"/api/v2/students/{s1}/resources/{pulled_first}/done", json={"done": True, "track_id": track_id})
        client.post(f"/api/v2/students/{s1}/resources/{this_week0[0]['resource_id']}/done", json={"done": False, "track_id": track_id})
        wp_rev = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
        tw_ids = [x["resource_id"] for x in wp_rev["this_week"]]
        nw_ids = [x["resource_id"] for x in wp_rev["next_week"]]
        assert pulled_first in tw_ids
        assert pulled_second in nw_ids


@pytest.mark.parametrize(
    "track_id,goal_id",
    [("sde", "GOAL_TRACK_SDE"), ("da", "GOAL_TRACK_DA"), ("upsc", "GOAL_UPSC_CSE"), ("hs_ee", "GOAL_EE_RES_HIGHER_STUDIES"), ("hs_mme", "GOAL_MM_RES_HIGHER_STUDIES")],)
def test_pull_forward_ignores_failed_tests_and_pending_offers_but_respects_active_revision(pf_client, track_id, goal_id):
    client, s1, s2 = pf_client
    client.post(f"/api/v2/students/{s1}/select", json={"goal_id": goal_id})
    client.post(f"/api/v2/students/{s1}/weekly-hours", json={"weekly_hours": 24})

    # Trigger pending offer (SWITCH for SDE/DA; RELEARN for UPSC/HS) -> must NOT block pull-forward
    vids = {
        "sde": ("SDE-R01A", "SDE-R03A"),
        "da": ("DA-R04A", "DA-R02A"),
        "hs_ee": ("HS_EE-R01A",),
        "hs_mme": ("HS_MME-R01A",),
    }.get(track_id, ("UPSC-R01A",))
    for vid in vids:
        att = client.post(f"/api/v2/students/{s1}/videos/{vid}/attempts", json={"force_new": True}).json()
        client.post(
            f"/api/v2/students/{s1}/video-test-attempts/{att['attempt_id']}/submit",
            json={"time_taken_seconds": 20, "answers_snapshot": {}},
        )
    ad_state = client.get(f"/api/v2/students/{s1}/adaptive-state?track_id={track_id}").json()
    assert ad_state["pending_offer"] is not None

    wp0 = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    for item in wp0["this_week"]:
        client.post(f"/api/v2/students/{s1}/resources/{item['resource_id']}/done", json={"done": True, "track_id": track_id})

    wp_with_offer = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert wp_with_offer["pull_forward"]["active"] is True

    # Active relearn revision on s2 DOES block pull-forward (pick a step in next_week, outside this_week)
    client.post(f"/api/v2/students/{s2}/select", json={"goal_id": goal_id})
    client.post(f"/api/v2/students/{s2}/weekly-hours", json={"weekly_hours": 24})
    wp2_init = client.get(f"/api/v2/students/{s2}/plan").json()["horizon"]["track"]["weekly_plan"]
    rel_vid = wp2_init["next_week"][0]["resource_id"]
    att_rel = client.post(f"/api/v2/students/{s2}/videos/{rel_vid}/attempts", json={"force_new": True}).json()
    sub_rel = client.post(
        f"/api/v2/students/{s2}/video-test-attempts/{att_rel['attempt_id']}/submit",
        json={"time_taken_seconds": 20, "answers_snapshot": {}},
    ).json()
    assert sub_rel["offer"]["kind"] == "relearn"
    client.post(f"/api/v2/students/{s2}/offers/{sub_rel['offer']['offer_id']}/accept")

    wp2_0 = client.get(f"/api/v2/students/{s2}/plan").json()["horizon"]["track"]["weekly_plan"]
    for item in wp2_0["this_week"]:
        client.post(f"/api/v2/students/{s2}/resources/{item['resource_id']}/done", json={"done": True, "track_id": track_id})
    wp_rev = client.get(f"/api/v2/students/{s2}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert wp_rev["pull_forward"]["blocked_by_revision"] is True
    assert wp_rev["pull_forward"]["active"] is False
    assert wp_rev["pull_forward"]["pulled_count"] == 0


def test_non_track_goal_has_no_weekly_pull_forward(pf_client):
    client, s1, _ = pf_client
    client.post(f"/api/v2/students/{s1}/select", json={"goal_id": "GOAL_MBA_CAT"})
    plan = client.get(f"/api/v2/students/{s1}/plan").json()
    assert plan["horizon"].get("track") is None
    assert plan["validation"]["passed"] is True


def test_learn_done_resource_ids_match_pull_forward_and_survive_reload(pf_client, monkeypatch):
    from app.services.resource_done_service import resource_done_service

    monkeypatch.setenv("EBUDDY_DB_SYNC", "auto")
    client, s1, _ = pf_client
    client.post(f"/api/v2/students/{s1}/select", json={"goal_id": "GOAL_TRACK_SDE"})
    wp0 = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    rid = wp0["this_week"][0]["resource_id"]

    client.post(f"/api/v2/students/{s1}/resources/{rid}/done", json={"done": True, "track_id": "sde"})
    done_before = client.get(f"/api/v2/students/{s1}/resources/done").json()
    learn_before = client.get(f"/api/v2/students/{s1}/learn").json()
    wp_before = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert rid in done_before["done_resource_ids"]
    assert rid in learn_before["track"]["done_resource_ids"]
    assert next(x for x in wp_before["this_week"] if x["resource_id"] == rid)["done"] is True

    # Simulate reload by clearing in-memory cache
    resource_done_service.reset()
    done_reload = client.get(f"/api/v2/students/{s1}/resources/done").json()
    learn_reload = client.get(f"/api/v2/students/{s1}/learn").json()
    wp_reload = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert rid in done_reload["done_resource_ids"]
    assert rid in learn_reload["track"]["done_resource_ids"]
    assert next(x for x in wp_reload["this_week"] if x["resource_id"] == rid)["done"] is True

    client.post(f"/api/v2/students/{s1}/resources/{rid}/done", json={"done": False, "track_id": "sde"})
    done_unmarked = client.get(f"/api/v2/students/{s1}/resources/done").json()
    learn_unmarked = client.get(f"/api/v2/students/{s1}/learn").json()
    wp_unmarked = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert rid not in done_unmarked["done_resource_ids"]
    assert rid not in learn_unmarked["track"]["done_resource_ids"]
    assert next(x for x in wp_unmarked["this_week"] if x["resource_id"] == rid)["done"] is False


def test_learn_js_track_cards_use_server_done_without_local_data_done():
    with open("web/src/screens/learn.js", "r", encoding="utf-8") as f:
        learn_js = f.read()
    btn_line = next(ln for ln in learn_js.splitlines() if "data-res-done=" in ln)
    assert "data-res-state=" in btn_line
    assert "data-done=" not in btn_line
    assert "b.dataset.resState !== '1'" in learn_js
    assert "api.setResourceDone(state.studentId, rid, nextDone, trackDomain)" in learn_js
    assert "res-done-err" in learn_js and "errorBox(err)" in learn_js
    assert "doneResSet.has(r.resource_id)" in learn_js
    assert "badge('Done', 'success')" in learn_js
    assert "'Done ✓'" in learn_js and "'Mark as done'" in learn_js


def test_migration_006_down_and_up_idempotent():
    db_url = settings.effective_db_url.replace("postgresql+psycopg://", "postgresql://")
    with open("migrations/006_student_resource_done_down.sql", "r", encoding="utf-8") as f:
        down_sql = f.read()
    with open("migrations/006_student_resource_done_up.sql", "r", encoding="utf-8") as f:
        up_sql = f.read()

    with psycopg.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(down_sql)
            cur.execute(
                """
                SELECT COUNT(*) FROM information_schema.tables
                WHERE table_schema = 'student' AND table_name = 'student_resource_done'
                """
            )
            assert cur.fetchone()[0] == 0

            cur.execute(up_sql)
            cur.execute(
                """
                SELECT COUNT(*) FROM information_schema.tables
                WHERE table_schema = 'student' AND table_name = 'student_resource_done'
                """
            )
            assert cur.fetchone()[0] == 1
        conn.commit()
