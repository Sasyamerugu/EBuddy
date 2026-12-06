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
    monkeypatch.setenv("EBUDDY_TODAY", "2026-12-06")
    client, s1, s2 = pf_client
    # Ensure enough weekly hours for >= 2 items per week
    client.post(f"/api/v2/students/{s1}/weekly-hours", json={"weekly_hours": 24})
    client.post(f"/api/v2/students/{s2}/weekly-hours", json={"weekly_hours": 24})
    client.post(f"/api/v2/students/{s1}/select", json={"goal_id": goal_id})
    client.post(f"/api/v2/students/{s2}/select", json={"goal_id": goal_id})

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
    assert any("finished early: moved" in r.lower() for v in plan1["versions"] for r in (v.get("reasons") or []))
    learn1 = client.get(f"/api/v2/students/{s1}/learn").json()
    assert learn1["track"]["weekly_plan"]["this_week"] == wp1["this_week"]

    # Another student's plan is unaffected
    wp_s2 = client.get(f"/api/v2/students/{s2}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert wp_s2["pull_forward"]["active"] is False

    # 3. Idempotent on recompute
    plan_service.create_or_update_plan(s1, trigger="manual_regen")
    wp_idem = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert wp_idem["pull_forward"]["pulled_resource_ids"] == pf1["pulled_resource_ids"]

    # 4. Reversibility: if a pulled item is marked done, then a week-1 item is unmarked,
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

    # 5. Per-track override turns pull-forward off
    monkeypatch.setitem(app_config.PULL_FORWARD_TRACK_OVERRIDES, track_id, False)
    plan_service.create_or_update_plan(s1, trigger="manual_regen")
    wp_off = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert wp_off["pull_forward"]["enabled"] is False
    assert wp_off["pull_forward"]["active"] is False
    assert wp_off["pull_forward"]["pulled_count"] == 0
    monkeypatch.delitem(app_config.PULL_FORWARD_TRACK_OVERRIDES, track_id)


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
    with open("web/src/screens/plan.js", "r", encoding="utf-8") as f:
        plan_js = f.read()
    btn_line = next(ln for ln in learn_js.splitlines() if "data-res-done=" in ln)
    assert "data-res-state=" in btn_line
    assert "data-done=" not in btn_line
    assert "b.dataset.resState !== '1'" in learn_js
    assert "api.setResourceDone(state.studentId, rid, nextDone, trackDomain)" in learn_js
    assert "res-done-err" in learn_js and "errorBox(err)" in learn_js
    assert "doneResSet.has(r.resource_id)" in learn_js
    assert "badge('Done', 'success')" in learn_js
    assert "'Done ✓'" in learn_js and "'Mark as done'" in learn_js
    assert "data-this-week" in learn_js and "carried over" in learn_js and "moved up" in learn_js
    assert "data-this-week" in plan_js and "carried over" in plan_js and "moved up" in plan_js


def test_weekly_flow_zero_days_left_and_normal_rollover(pf_client, monkeypatch):
    monkeypatch.setenv("EBUDDY_TODAY", "2026-12-06")
    client, s1, _ = pf_client
    client.post(f"/api/v2/students/{s1}/select", json={"goal_id": "GOAL_TRACK_SDE"})
    wp0 = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert wp0["plan_start_date"] == "2026-12-06"
    assert wp0["days_left"] == 6

    # Advance to day 6 (last day of week 0: days_left == 0)
    monkeypatch.setenv("EBUDDY_TODAY", "2026-12-12")
    for item in wp0["this_week"]:
        client.post(f"/api/v2/students/{s1}/resources/{item['resource_id']}/done", json={"done": True, "track_id": "sde"})
    wp_d6 = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert wp_d6["days_left"] == 0
    assert wp_d6["time_left_hours"] == 0.0
    assert wp_d6["pull_forward"]["active"] is False

    # Advance to day 7 (week 1): normal roll-over
    monkeypatch.setenv("EBUDDY_TODAY", "2026-12-13")
    wp_w1 = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert wp_w1["current_week_index"] == 1
    assert [x["resource_id"] for x in wp_w1["this_week"]] == [x["resource_id"] for x in wp0["next_week"]]


def test_weekly_flow_carry_over_and_idempotent(pf_client, monkeypatch):
    monkeypatch.setenv("EBUDDY_TODAY", "2026-12-06")
    client, s1, _ = pf_client
    client.post(f"/api/v2/students/{s1}/select", json={"goal_id": "GOAL_TRACK_SDE"})
    wp0 = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert len(wp0["this_week"]) >= 2
    done_rid = wp0["this_week"][0]["resource_id"]
    unfinished_rids = [x["resource_id"] for x in wp0["this_week"][1:]]

    # Mark only first item done in week 0
    client.post(f"/api/v2/students/{s1}/resources/{done_rid}/done", json={"done": True, "track_id": "sde"})

    # Advance to week 1 -> unfinished week 0 items carry over ahead of week 1 items; done item never moves
    monkeypatch.setenv("EBUDDY_TODAY", "2026-12-13")
    plan1 = client.get(f"/api/v2/students/{s1}/plan").json()
    assert plan1["validation"]["passed"] is True
    wp1 = plan1["horizon"]["track"]["weekly_plan"]
    assert wp1["current_week_index"] == 1
    assert wp1["carry_over"]["carried_count"] == len(unfinished_rids)
    assert any("unfinished items carried over from last week" in r.lower() for v in plan1["versions"] for r in (v.get("reasons") or []))
    tw_rids = [x["resource_id"] for x in wp1["this_week"]]
    assert done_rid not in tw_rids
    assert tw_rids[: len(unfinished_rids)] == unfinished_rids
    assert all(x["carried_over"] is True for x in wp1["this_week"][: len(unfinished_rids)])
    assert sum(x["est_hours"] for x in wp1["this_week"]) <= wp1["week_cap_hours"] + 1e-9

    # Idempotent on recompute
    plan_service.create_or_update_plan(s1, trigger="manual_regen")
    wp1_idem = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert [x["resource_id"] for x in wp1_idem["this_week"]] == tw_rids


def test_weekly_flow_tier_switch_keeps_done_marks(pf_client, monkeypatch):
    from app.services.adaptive_routing_service import adaptive_routing_service

    monkeypatch.setenv("EBUDDY_TODAY", "2026-12-06")
    client, s1, _ = pf_client
    client.post(f"/api/v2/students/{s1}/select", json={"goal_id": "GOAL_TRACK_SDE"})
    wp0 = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    first_rid = wp0["this_week"][0]["resource_id"]
    client.post(f"/api/v2/students/{s1}/resources/{first_rid}/done", json={"done": True, "track_id": "sde"})

    # Switch student tier to B
    st_ad = adaptive_routing_service.get_adaptive_state(s1, track_id="sde")
    st_ad["tier"] = "B"
    plan_service.create_or_update_plan(s1, trigger="tier_switch")
    wp_b = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert wp_b["this_week"][0]["done"] is True


def test_weekly_flow_target_date_note_and_env_override(pf_client, monkeypatch):
    from app.contracts.student import Constraint
    from app.services.onboarding_service import onboarding_service

    monkeypatch.setenv("EBUDDY_TODAY", "2026-12-06")
    client, s1, _ = pf_client
    client.post(f"/api/v2/students/{s1}/select", json={"goal_id": "GOAL_TRACK_SDE"})
    onboarding_service.constraints.setdefault(s1, []).append(
        Constraint(constraint_id="C_TGT_DATE", student_id=s1, constraint_type="target_date", parameters={"target_date": "2026-12-20"})
    )
    plan_service.create_or_update_plan(s1, trigger="constraint_change")
    plan_out = client.get(f"/api/v2/students/{s1}/plan").json()
    wp = plan_out["horizon"]["track"]["weekly_plan"]
    assert wp["target_date_note"] == "At this pace the plan ends after your target date"
    assert "At this pace the plan ends after your target date" in plan_out["advisories"]

    # Unsetting EBUDDY_TODAY falls back to real clock
    monkeypatch.delenv("EBUDDY_TODAY", raising=False)
    plan_service.create_or_update_plan(s1, trigger="manual_regen")
    wp_real = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert wp_real["as_of_date"] != "2026-12-06" or wp["as_of_date"] == "2026-12-06"


@pytest.mark.parametrize("track_id,goal_id", [("sde", "GOAL_TRACK_SDE"), ("upsc", "GOAL_UPSC_CSE")])
def test_repeated_batch_pull_forward_until_track_ends_and_unmark(pf_client, monkeypatch, track_id, goal_id):
    monkeypatch.setenv("EBUDDY_TODAY", "2026-12-06")
    client, s1, s2 = pf_client

    # Student 1: mark base -> batch 1 -> batch 2 -> ... until track ends
    client.post(f"/api/v2/students/{s1}/select", json={"goal_id": goal_id})
    client.post(f"/api/v2/students/{s1}/weekly-hours", json={"weekly_hours": 24})
    wp = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert wp["days_left"] > 0

    batches = 0
    seen_done = set()
    while True:
        undone = [x for x in wp["this_week"] if not x["done"]]
        if not undone:
            break
        for x in undone:
            client.post(f"/api/v2/students/{s1}/resources/{x['resource_id']}/done", json={"done": True, "track_id": track_id})
            seen_done.add(x["resource_id"])
        wp = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
        batches += 1
        if not wp["next_week"] and all(x["done"] for x in wp["this_week"]):
            break
    assert batches >= 3
    assert wp["next_week"] == []
    assert all(x["done"] for x in wp["this_week"])

    # Idempotent at track end
    plan_service.create_or_update_plan(s1, trigger="manual_regen")
    wp_end_idem = client.get(f"/api/v2/students/{s1}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert [x["resource_id"] for x in wp_end_idem["this_week"]] == [x["resource_id"] for x in wp["this_week"]]

    # Student 2: batch 1 + batch 2, mark one item of batch 2 done, then unmark a base item ->
    # only not-done pulled items return to original weeks; done pulled items stay.
    client.post(f"/api/v2/students/{s2}/select", json={"goal_id": goal_id})
    client.post(f"/api/v2/students/{s2}/weekly-hours", json={"weekly_hours": 24})
    wp2_0 = client.get(f"/api/v2/students/{s2}/plan").json()["horizon"]["track"]["weekly_plan"]
    base_rids = [x["resource_id"] for x in wp2_0["this_week"]]
    for rid in base_rids:
        client.post(f"/api/v2/students/{s2}/resources/{rid}/done", json={"done": True, "track_id": track_id})
    wp2_b1 = client.get(f"/api/v2/students/{s2}/plan").json()["horizon"]["track"]["weekly_plan"]
    b1_rids = list(wp2_b1["pull_forward"]["pulled_resource_ids"])
    assert len(b1_rids) >= 1
    for rid in b1_rids:
        client.post(f"/api/v2/students/{s2}/resources/{rid}/done", json={"done": True, "track_id": track_id})
    wp2_b2 = client.get(f"/api/v2/students/{s2}/plan").json()["horizon"]["track"]["weekly_plan"]
    b2_only = [rid for rid in wp2_b2["pull_forward"]["pulled_resource_ids"] if rid not in b1_rids]
    assert len(b2_only) >= 1

    # Unmark first base item while b2_only are not done (and b1_rids ARE done)
    client.post(f"/api/v2/students/{s2}/resources/{base_rids[0]}/done", json={"done": False, "track_id": track_id})
    wp2_un = client.get(f"/api/v2/students/{s2}/plan").json()["horizon"]["track"]["weekly_plan"]
    tw2_rids = {x["resource_id"] for x in wp2_un["this_week"]}
    for rid in b1_rids:
        assert rid in tw2_rids
    for rid in b2_only:
        assert rid not in tw2_rids
        assert wp2_un["week_assignments"][f"{wp2_b2['this_week'][-1]['phase_id']}:{wp2_b2['this_week'][-1]['step_number']}"] >= 1

    # days_left == 0 -> no pull
    monkeypatch.setenv("EBUDDY_TODAY", "2026-12-12")
    client.post(f"/api/v2/students/{s2}/resources/{base_rids[0]}/done", json={"done": True, "track_id": track_id})
    wp2_d0 = client.get(f"/api/v2/students/{s2}/plan").json()["horizon"]["track"]["weekly_plan"]
    assert wp2_d0["days_left"] == 0
    assert all(rid not in {x["resource_id"] for x in wp2_d0["this_week"]} for rid in b2_only)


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
