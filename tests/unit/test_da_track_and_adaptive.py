"""Unit tests for the rebuilt Data Analyst (DA) track, step pools, and track-partitioned adaptive routing."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.abspath("."))

from app.config import (
    MIN_TYPE_QUESTIONS,
    RELEARN_BELOW,
    RETURN_AT_OR_ABOVE,
    STREAK_LEN,
    SWITCH_BELOW,
)
from app.kb.track_repo import TrackRepo
from app.kb.video_test_repo import VideoTestRepository
from app.services import video_test_service as vts_mod
from app.services.adaptive_routing_service import adaptive_routing_service
from app.services.video_test_service import VideoTestService
from scripts.da_concepts import DA_CONCEPTS, DA_STEP_SUBTOPICS, DA_STEP_TO_CONCEPTS
from scripts.map_videos_to_concepts import load_excel_roadmap


def _make_q(qid: str, sub: str, qtype: str, cid: str, domain: str, diff: str = "medium") -> dict:
    return {
        "question_id": qid,
        "domain": domain,
        "stem": f"{domain.upper()} question {qid} ({qtype}) on {sub}",
        "difficulty": diff,
        "sub_topic": sub,
        "question_type": qtype,
        "explanation": f"Explanation for {qid}.",
        "explanation_generated": False,
        "source_name": "Unit Fixture",
        "source_url": "https://example.org/u",
        "licence": "MIT",
        "concept_ids": [cid],
        "options": [
            {"option_id": f"{qid}__OPT_1", "text": "Correct", "is_correct": True},
            {"option_id": f"{qid}__OPT_2", "text": "Wrong A", "is_correct": False},
            {"option_id": f"{qid}__OPT_3", "text": "Wrong B", "is_correct": False},
            {"option_id": f"{qid}__OPT_4", "text": "Wrong C", "is_correct": False},
        ],
    }


def _write_dual_track_seed(seed_dir: str, sde_csv: str, da_csv: str) -> None:
    os.makedirs(seed_dir, exist_ok=True)
    concepts = [
        {"concept_id": "CON_DA_1", "name": "DA Step 1", "domain": "da", "kb_skill_id": "SKILL_DATA_ANALYTICS"},
        {"concept_id": "CON_DA_2", "name": "DA Step 2", "domain": "da", "kb_skill_id": "SKILL_DATA_ANALYTICS"},
        {"concept_id": "CON_DA_4", "name": "DA Step 4", "domain": "da", "kb_skill_id": "SKILL_DATABASES_SQL"},
        {"concept_id": "CON_DA_9", "name": "DA Step 9 Sparse", "domain": "da", "kb_skill_id": "SKILL_PROGRAMMING_DS"},
        {"concept_id": "CON_DA_19", "name": "DA Step 19", "domain": "da", "kb_skill_id": "SKILL_DATA_ANALYTICS"},
        {"concept_id": "CON_SDE_1", "name": "SDE Step 1", "domain": "sde", "kb_skill_id": "SKILL_PROGRAMMING_DS"},
        {"concept_id": "CON_SDE_2", "name": "SDE Step 2", "domain": "sde", "kb_skill_id": "SKILL_DATA_STRUCTURES_ALGO"},
    ]
    questions = []
    # DA Steps 1, 2, 4: 5 conceptual + 5 applied = 10 each
    for sn, cid in ((1, "CON_DA_1"), (2, "CON_DA_2"), (4, "CON_DA_4")):
        for i in range(1, 6):
            questions.append(_make_q(f"DA{sn}_C{i}", f"Sub{sn}C", "conceptual", cid, "da"))
            questions.append(_make_q(f"DA{sn}_A{i}", f"Sub{sn}A", "applied", cid, "da"))
    # DA Step 9: 10 unknown/sparse (< MIN_TYPE_QUESTIONS) -> tests no-type-data fallback
    for i in range(1, 11):
        questions.append(_make_q(f"DA9_U{i}", "Sub9U", "unknown", "CON_DA_9", "da"))
    # SDE Steps 1, 2: 5 conceptual + 5 applied = 10 each
    for sn, cid in ((1, "CON_SDE_1"), (2, "CON_SDE_2")):
        for i in range(1, 6):
            questions.append(_make_q(f"SDE{sn}_C{i}", f"SdeSub{sn}C", "conceptual", cid, "sde"))
            questions.append(_make_q(f"SDE{sn}_A{i}", f"SdeSub{sn}A", "applied", cid, "sde"))

    mappings = [
        {"video_id": "DA-R01A", "concept_id": "CON_DA_1", "confidence": 1.0, "verified": True},
        {"video_id": "DA-R02A", "concept_id": "CON_DA_2", "confidence": 1.0, "verified": True},
        {"video_id": "DA-R04A", "concept_id": "CON_DA_4", "confidence": 1.0, "verified": True},
        {"video_id": "DA-R09A", "concept_id": "CON_DA_9", "confidence": 1.0, "verified": True},
        {"video_id": "SDE-R01A", "concept_id": "CON_SDE_1", "confidence": 1.0, "verified": True},
        {"video_id": "SDE-R02A", "concept_id": "CON_SDE_2", "confidence": 1.0, "verified": True},
    ]
    tests = [
        {
            "test_id": f"STEST_DA_{sn:02d}",
            "video_id": f"DA-R{sn:02d}A",
            "step_number": sn,
            "playlist_video_ids": [f"DA-R{sn:02d}A", f"DA-R{sn:02d}B", f"DA-R{sn:02d}C"],
            "domain": "da",
            "title": f"DA Step {sn}",
            "draw_count": 10,
            "subtopics": [f"Sub{sn}C", f"Sub{sn}A"] if sn != 9 else ["Sub9U"],
            "time_limit_seconds": 600,
            "pass_percentage": 70.0,
            "is_published": True,
            "question_ids": [q["question_id"] for q in questions if q["question_id"].startswith(f"DA{sn}_")],
        }
        for sn in (1, 2, 4, 9)
    ] + [
        {
            "test_id": "STEST_DA_19",
            "video_id": "DA-R19A",
            "step_number": 19,
            "playlist_video_ids": ["DA-R19A", "DA-R19B", "DA-R19C"],
            "domain": "da",
            "title": "DA Step 19 Portfolio",
            "draw_count": 0,
            "subtopics": [],
            "time_limit_seconds": 600,
            "pass_percentage": 70.0,
            "is_published": False,
            "unpublished_reason": "No test for this step",
            "question_ids": [],
        },
    ] + [
        {
            "test_id": f"STEST_SDE_{sn:02d}",
            "video_id": f"SDE-R{sn:02d}A",
            "step_number": sn,
            "playlist_video_ids": [f"SDE-R{sn:02d}A", f"SDE-R{sn:02d}B", f"SDE-R{sn:02d}C"],
            "domain": "sde",
            "title": f"SDE Step {sn}",
            "draw_count": 10,
            "subtopics": [f"SdeSub{sn}C", f"SdeSub{sn}A"],
            "time_limit_seconds": 600,
            "pass_percentage": 70.0,
            "is_published": True,
            "question_ids": [q["question_id"] for q in questions if q["question_id"].startswith(f"SDE{sn}_")],
        }
        for sn in (1, 2)
    ]
    for name, data in (
        ("concepts.json", concepts),
        ("questions.json", questions),
        ("video_concept_map.json", mappings),
        ("video_tests.json", tests),
    ):
        with open(os.path.join(seed_dir, name), "w", encoding="utf-8") as f:
            json.dump(data, f)

    hdr = "step_number,phase_id,topic_skill,what_to_learn,tier,tier_meaning,resource_title,creator,url,link_type,link_verified,notes\n"
    with open(sde_csv, "w", encoding="utf-8") as f:
        f.write(hdr)
        for sn in (1, 2):
            for tier in ("A", "B", "C"):
                f.write(f"{sn},PHASE_1,SDE Topic {sn},Learn,{tier},Tier {tier},SDE {sn}{tier},Creator,https://example.org/sde/{sn}{tier},playlist,TRUE,\n")
    with open(da_csv, "w", encoding="utf-8") as f:
        f.write(hdr)
        for sn in (1, 2, 4, 9, 19):
            for tier in ("A", "B", "C"):
                f.write(f"{sn},DA-PH1,DA Topic {sn},Learn,{tier},Tier {tier},DA {sn}{tier},Creator,https://example.org/da/{sn}{tier},playlist,TRUE,\n")


@pytest.fixture
def dual_track_svc(tmp_path, monkeypatch):
    seed_dir = str(tmp_path / "seed")
    sde_csv = str(tmp_path / "sde.csv")
    da_csv = str(tmp_path / "da.csv")
    _write_dual_track_seed(seed_dir, sde_csv, da_csv)
    repo = VideoTestRepository(seed_dir=seed_dir, sde_csv=sde_csv, da_csv=da_csv)
    monkeypatch.setattr(vts_mod, "video_test_repo", repo)
    adaptive_routing_service.reset()
    svc = VideoTestService()
    yield svc, repo
    adaptive_routing_service.reset()


def _submit_da_or_sde(svc: VideoTestService, repo: VideoTestRepository, sid: str, vid: str, *, c_right: bool, a_right: bool, u_right: bool = False):
    att = svc.start_or_resume_attempt(sid, vid, force_new=True, seed_override=42)
    snap = {}
    for q in att["questions"]:
        qid = q["question_id"]
        qt = (repo.get_question(qid) or {}).get("question_type") or "unknown"
        corr_oid = repo.correct_option_by_question[qid]
        wrong_oid = next(o["option_id"] for o in q["options"] if o["option_id"] != corr_oid)
        if qt == "conceptual":
            want = c_right
        elif qt == "applied":
            want = a_right
        else:
            want = u_right
        snap[qid] = corr_oid if want else wrong_oid
    return svc.submit_attempt(sid, att["attempt_id"], time_taken_seconds=40, answers_snapshot=snap)


def test_da_excel_roadmap_60_playlists_and_18_published_tests():
    xlsx_path = os.path.join("data", "source", "Data_Analyst_Roadmap_with_Playlists.xlsx")
    steps_by_num, playlists = load_excel_roadmap(xlsx_path, prefix="DA", step_subtopics=DA_STEP_SUBTOPICS)
    assert len(steps_by_num) == 20
    assert len(playlists) == 60
    assert len(DA_CONCEPTS) == 20

    # TrackRepo exposes all 60 resources across the 5 DA phases
    tr = TrackRepo()
    da = tr.get("da")
    assert len(da["phases"]) == 5
    da_rids = [r["resource_id"] for ph in da["phases"] for r in ph["resources"]]
    assert len(da_rids) == 60
    assert set(da_rids) == {f"DA-R{s:02d}{t}" for s in range(1, 21) for t in ("A", "B", "C")}

    # VideoTestRepository maps every one of the 60 playlist rows to its step's shared test
    vt_repo = VideoTestRepository()
    for s in range(1, 21):
        shared_tids = set()
        for tier in ("A", "B", "C"):
            vid = f"DA-R{s:02d}{tier}"
            assert vt_repo.get_video(vid) is not None, f"Missing video metadata for {vid}"
            t = vt_repo.get_test_by_video(vid)
            assert t is not None, f"Playlist {vid} did not resolve to a step test"
            assert t["step_number"] == s
            shared_tids.add(t["test_id"])
        assert len(shared_tids) == 1, f"Playlists A/B/C for DA Step {s} must share one test"
        test_obj = vt_repo.get_test_by_step(s, domain="da")
        assert test_obj is not None and test_obj["test_id"] == f"STEST_DA_{s:02d}"
        if s in (19, 20):
            assert test_obj["is_published"] is False
            assert len(test_obj["question_ids"]) == 0
        else:
            assert test_obj["is_published"] is True
            assert 12 <= len(test_obj["question_ids"]) <= 20
            assert test_obj["draw_count"] == 10


def test_da_no_cross_track_leakage_and_question_field_invariants():
    qs = json.load(open("data/seed/video_tests/questions.json", encoding="utf-8"))
    by_id = {q["question_id"]: q for q in qs}
    vt = json.load(open("data/seed/video_tests/video_tests.json", encoding="utf-8"))
    da_tests = [t for t in vt if t.get("domain") == "da"]
    assert sum(1 for t in da_tests if t.get("is_published")) == 18

    # BI-tool DA steps (Excel, Power Query, Power BI, DAX, Tableau, Storytelling) must never be padded with SQL/Python items;
    # No DA step may contain SDE-only concepts (DSA/OS/Networks/HLD/OOP/Java/C++).
    bi_tool_steps = {2, 3, 13, 14, 15, 16}
    for t in da_tests:
        s = t["step_number"]
        if not t.get("is_published"):
            continue
        expected_cid = DA_STEP_TO_CONCEPTS[s][0]
        assert len(t["question_ids"]) >= 12
        sub_counts = {sub: 0 for sub in (t.get("subtopics") or [])}
        for qid in t["question_ids"]:
            q = by_id[qid]
            if q.get("sub_topic") in sub_counts:
                sub_counts[q["sub_topic"]] += 1
            opts = q.get("options") or []
            assert len(opts) == 4
            assert sum(1 for o in opts if o.get("is_correct")) == 1
            assert (q.get("explanation") or "").strip()
            assert (q.get("source_name") or "").strip()
            assert (q.get("licence") or "").strip()
            cids = q.get("concept_ids") or []
            assert expected_cid in cids
            assert not any(c.startswith("CONCEPT_SDE_") and s not in (4, 5, 8, 18) for c in cids)
            assert q.get("question_type") in ("conceptual", "applied", "unknown")
            assert q.get("licence") != "CC BY-NC"
            assert "linkedin" not in (q.get("source_name") or "").lower()
            assert q.get("language_tag") not in ("cpp", "java")
            if s in bi_tool_steps:
                assert q.get("language_tag") not in ("python", "sql", "cpp", "java")
            if q.get("generated"):
                assert q.get("generation_model") and q.get("generated_at") and q.get("verification_method")
        assert all(cnt >= 2 for cnt in sub_counts.values()), f"Step {s} subtopic counts < 2: {sub_counts}"


def test_da_adaptive_transitions_streak_2_and_track_independence(dual_track_svc):
    svc, repo = dual_track_svc
    sid = "STU_DA_UNIT"

    # 1 low attempt (< SWITCH_BELOW) -> NO switch yet (requires STREAK_LEN consecutive)
    r1 = _submit_da_or_sde(svc, repo, sid, "DA-R01A", c_right=False, a_right=True)
    assert r1["offer"] is None  # 50% overall, 0% conceptual -> only 1 attempt

    # 2nd consecutive conceptual fail -> SWITCH to B on DA
    r2 = _submit_da_or_sde(svc, repo, sid, "DA-R02A", c_right=False, a_right=True)
    off_b = r2["offer"]
    assert off_b is not None and off_b["kind"] == "switch"
    assert off_b["track_id"] == "da"
    assert off_b["payload"]["target_tier"] == "B"

    # Duplicate pending SWITCH suppressed
    r_dup = _submit_da_or_sde(svc, repo, sid, "DA-R04A", c_right=False, a_right=True)
    assert r_dup["offer"] is None

    # Accept DA SWITCH -> DA becomes Tier B, SDE remains Tier A
    acc_b = adaptive_routing_service.accept_offer(sid, off_b["offer_id"], submitted_attempts=svc.get_student_attempts_snapshot(sid))
    assert acc_b["tier"] == "B"
    assert adaptive_routing_service.get_tier(sid, track_id="da") == "B"
    assert adaptive_routing_service.get_tier(sid, track_id="sde") == "A"

    # Streak reset after resolved offer: 1 good DA attempt gives streak=1, no RETURN yet
    g1 = _submit_da_or_sde(svc, repo, sid, "DA-R01B", c_right=True, a_right=True)
    assert g1["offer"] is None
    assert adaptive_routing_service.get_adaptive_state(sid, svc.get_student_attempts_snapshot(sid), track_id="da")["streak_count"] == 1

    # 2nd consecutive passing DA attempt (>= RETURN_AT_OR_ABOVE) -> RETURN to A
    g2 = _submit_da_or_sde(svc, repo, sid, "DA-R02B", c_right=True, a_right=True)
    assert g2["offer"] is not None and g2["offer"]["kind"] == "return"
    assert g2["offer"]["payload"]["target_tier"] == "A"
    adaptive_routing_service.accept_offer(sid, g2["offer"]["offer_id"], submitted_attempts=svc.get_student_attempts_snapshot(sid))
    assert adaptive_routing_service.get_tier(sid, track_id="da") == "A"

    # Both weak -> Tier B (when on A)
    _submit_da_or_sde(svc, repo, sid, "DA-R01A", c_right=False, a_right=False)
    r_both = _submit_da_or_sde(svc, repo, sid, "DA-R02A", c_right=False, a_right=False)
    assert r_both["offer"]["kind"] == "switch"
    assert r_both["offer"]["payload"]["target_tier"] == "B"
    adaptive_routing_service.decline_offer(sid, r_both["offer"]["offer_id"], submitted_attempts=svc.get_student_attempts_snapshot(sid))

    # Applied weak -> Tier C
    _submit_da_or_sde(svc, repo, sid, "DA-R01A", c_right=True, a_right=False)
    r_c = _submit_da_or_sde(svc, repo, sid, "DA-R02A", c_right=True, a_right=False)
    assert r_c["offer"]["kind"] == "switch"
    assert r_c["offer"]["payload"]["target_tier"] == "C"
    adaptive_routing_service.accept_offer(sid, r_c["offer"]["offer_id"], submitted_attempts=svc.get_student_attempts_snapshot(sid))
    assert adaptive_routing_service.get_tier(sid, track_id="da") == "C"
    assert adaptive_routing_service.get_tier(sid, track_id="sde") == "A"

    # SDE student can simultaneously hold Tier B while DA stays Tier C
    _submit_da_or_sde(svc, repo, sid, "SDE-R01A", c_right=False, a_right=True)
    sde_sw = _submit_da_or_sde(svc, repo, sid, "SDE-R02A", c_right=False, a_right=True)
    assert sde_sw["offer"]["kind"] == "switch" and sde_sw["offer"]["track_id"] == "sde"
    adaptive_routing_service.accept_offer(sid, sde_sw["offer"]["offer_id"], submitted_attempts=svc.get_student_attempts_snapshot(sid))
    assert adaptive_routing_service.get_tier(sid, track_id="sde") == "B"
    assert adaptive_routing_service.get_tier(sid, track_id="da") == "C"


def test_da_no_type_data_fallback_and_excluded_steps(dual_track_svc):
    svc, repo = dual_track_svc
    sid = "STU_DA_FALLBACK"

    # Step 9 has only unknown items (< MIN_TYPE_QUESTIONS) -> overall < SWITCH_BELOW fallback -> Tier B
    _submit_da_or_sde(svc, repo, sid, "DA-R09A", c_right=False, a_right=False, u_right=False)
    r2 = _submit_da_or_sde(svc, repo, sid, "DA-R09B", c_right=False, a_right=False, u_right=False)
    assert r2["conceptual_pct"] is None and r2["applied_pct"] is None
    assert r2["offer"] is not None and r2["offer"]["kind"] == "switch"
    assert r2["offer"]["payload"]["target_tier"] == "B"
    adaptive_routing_service.decline_offer(sid, r2["offer"]["offer_id"], submitted_attempts=svc.get_student_attempts_snapshot(sid))

    # Direct evaluate_submission on DA Steps 19 and 20 never creates offers or counts toward streaks
    for excl_step in (19, 20):
        fake_att = {
            "attempt_id": f"ATT_EXCL_{excl_step}",
            "student_id": sid,
            "test_id": f"STEST_DA_{excl_step:02d}",
            "video_id": f"DA-R{excl_step:02d}A",
            "status": "submitted",
            "score_percentage": 0.0,
            "submitted_at": "2026-12-06T00:00:00+00:00",
        }
        assert adaptive_routing_service.evaluate_submission(sid, fake_att, [fake_att]) is None
        good_att = {**fake_att, "attempt_id": f"ATT_EXCL_GOOD_{excl_step}", "score_percentage": 100.0}
        assert adaptive_routing_service.compute_streak(sid, [good_att], track_id="da") == 0
    assert STREAK_LEN >= 1 and RELEARN_BELOW < SWITCH_BELOW < RETURN_AT_OR_ABOVE and MIN_TYPE_QUESTIONS >= 1


def test_da_relearn_priority_attempt_unlock_and_never_current_tier(dual_track_svc):
    svc, repo = dual_track_svc
    sid = "STU_DA_PRIO"

    # 1st attempt at 50% (>= RELEARN_BELOW=30) -> NO RELEARN, NO SWITCH yet
    r1 = _submit_da_or_sde(svc, repo, sid, "DA-R01A", c_right=False, a_right=True)
    assert r1["score_percentage"] == 50.0 and r1["offer"] is None

    # 2nd consecutive low attempt at 0% -> SWITCH takes priority over RELEARN (SWITCH -> RETURN -> RELEARN)
    r2 = _submit_da_or_sde(svc, repo, sid, "DA-R02A", c_right=False, a_right=False)
    assert r2["offer"] is not None and r2["offer"]["kind"] == "switch"
    assert r2["offer"]["payload"]["target_tier"] == "B"

    # Accept SWITCH to B, then 2 more conceptual-weak attempts on Tier B -> never offers switch to B (current tier)
    adaptive_routing_service.accept_offer(sid, r2["offer"]["offer_id"], submitted_attempts=svc.get_student_attempts_snapshot(sid))
    _submit_da_or_sde(svc, repo, sid, "DA-R01B", c_right=False, a_right=True)
    r_same = _submit_da_or_sde(svc, repo, sid, "DA-R04B", c_right=False, a_right=True)
    assert r_same["offer"] is None

    # Single attempt < 30% on fresh student -> RELEARN; accept -> Revision / On hold; new attempt unlocks
    sid_rel = "STU_DA_REL"
    r_rel = _submit_da_or_sde(svc, repo, sid_rel, "DA-R02A", c_right=False, a_right=False)
    assert r_rel["offer"] is not None and r_rel["offer"]["kind"] == "relearn"
    assert r_rel["offer"]["step_number"] == 2
    adaptive_routing_service.accept_offer(sid_rel, r_rel["offer"]["offer_id"], submitted_attempts=svc.get_student_attempts_snapshot(sid_rel))
    tests_rev = {t["step_number"]: t for t in svc.list_tests_for_student(sid_rel, domain="da") if t.get("step_number") is not None}
    assert tests_rev[2]["revision_active"] is True
    assert tests_rev[4]["on_hold"] is True

    _submit_da_or_sde(svc, repo, sid_rel, "DA-R02A", c_right=True, a_right=True)
    tests_after = {t["step_number"]: t for t in svc.list_tests_for_student(sid_rel, domain="da") if t.get("step_number") is not None}
    assert tests_after[2]["revision_active"] is False
    assert tests_after[4]["on_hold"] is False
