"""What if: strong vs weak mid-semester quiz for the same student and skill, previewed side by side, nothing stored."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.diagnostic_service import diagnostic_service
from app.services.plan_service import plan_service

client = TestClient(app)


@pytest.mark.parametrize("sid", ["CONF_STU_EE_POWER_01", "CONF_STU_MME_PROCESS_01"])
def test_strong_and_weak_branches_differ_and_both_validate(sid):
    client.post(f"/api/v2/students/{sid}/select", json={})
    d = client.post(f"/api/sim/{sid}/compare/quiz", json={}).json()
    s, w = d["strong"], d["weak"]
    assert s["score"] >= 85 and w["score"] < 40
    assert s["level_after"] > d["level_before"] > w["level_after"]
    assert s["removed"] and w["needs_remediation"] and any("Remedial" in a["item"] for a in w["added"])
    assert w["this_semester"]["extra_study_hours"] > s["this_semester"]["extra_study_hours"]
    assert s["this_semester"]["credits"] == w["this_semester"]["credits"]      # degree courses do not move for one quiz
    assert s["validation_passed"] and w["validation_passed"]
    assert d["only_in_strong"] != d["only_in_weak"] and all(x["why"] for x in s["removed"] + w["added"] + w["removed"])


def test_preview_stores_nothing():
    sid = "CONF_STU_EE_POWER_01"
    client.post(f"/api/v2/students/{sid}/select", json={})
    before = plan_service.get_or_create(sid)
    n_ev, n_hist = len(diagnostic_service.evidence_ledger.get(sid, [])), len(plan_service.plan_history.get(sid, []))
    states = [(x.skill_id, x.estimated_level) for x in diagnostic_service.skill_states.get(sid, [])]
    d = client.post(f"/api/sim/{sid}/compare/quiz", json={}).json()
    assert d["stored"] is False
    after = plan_service.get_plan(sid)
    assert after.version == before.version and after.plan_id == before.plan_id
    assert len(diagnostic_service.evidence_ledger.get(sid, [])) == n_ev
    assert len(plan_service.plan_history.get(sid, [])) == n_hist
    assert [(x.skill_id, x.estimated_level) for x in diagnostic_service.skill_states.get(sid, [])] == states


def test_comparison_matches_applying_the_preset_for_real():
    sid = "CONF_STU_EE_POWER_01"
    client.post("/api/admin/reset")
    client.post(f"/api/v2/students/{sid}/select", json={})
    d = client.post(f"/api/sim/{sid}/compare/quiz", json={}).json()
    real = client.post(f"/api/sim/{sid}/preset/weak_quiz", json={"skill_id": d["skill_id"], "score": d["weak"]["score"]}).json()
    assert sorted(x["item"] for x in d["weak"]["added"]) == sorted(x["item"] for x in real["why_items"] if x["change"] == "added")
    client.post("/api/admin/reset")


@pytest.mark.parametrize("body", [{"strong_score": 70}, {"weak_score": 55}, {"skill_id": "SKILL_NOPE"}])
def test_bad_inputs_are_refused(body):
    sid = "CONF_STU_EE_POWER_01"
    client.post(f"/api/v2/students/{sid}/select", json={})
    assert client.post(f"/api/sim/{sid}/compare/quiz", json=body).status_code == 400
