"""Unit tests for deterministic SDE adaptive routing, balanced type draws, and offer priority."""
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
from app.kb.video_test_repo import VideoTestRepository
from app.services import video_test_service as vts_mod
from app.services.adaptive_routing_service import (
    OfferConflictError,
    OfferForbiddenError,
    adaptive_routing_service,
)
from app.services.video_test_service import VideoTestService
from scripts.audit_items import classify_question_type


def _make_q(qid: str, sub: str, qtype: str, concept_id: str, diff: str = "medium") -> dict:
    return {
        "question_id": qid,
        "stem": f"Question {qid} ({qtype}) on {sub}",
        "difficulty": diff,
        "sub_topic": sub,
        "question_type": qtype,
        "explanation": f"Explanation for {qid}.",
        "explanation_generated": False,
        "source_name": "Unit Adaptive Fixture",
        "source_url": "https://example.org/u",
        "licence": "MIT",
        "concept_ids": [concept_id],
        "options": [
            {"option_id": f"{qid}__OPT_1", "text": "Correct", "is_correct": True},
            {"option_id": f"{qid}__OPT_2", "text": "Wrong A", "is_correct": False},
            {"option_id": f"{qid}__OPT_3", "text": "Wrong B", "is_correct": False},
            {"option_id": f"{qid}__OPT_4", "text": "Wrong C", "is_correct": False},
        ],
    }


def _write_adaptive_seed(seed_dir: str, csv_path: str) -> None:
    os.makedirs(seed_dir, exist_ok=True)
    concepts = [
        {"concept_id": "CON_S1", "name": "Step 1 Concept", "domain": "sde", "kb_skill_id": "SKILL_DATA_STRUCTURES_ALGO"},
        {"concept_id": "CON_S2", "name": "Step 2 Concept", "domain": "sde", "kb_skill_id": "SKILL_DATA_STRUCTURES_ALGO"},
        {"concept_id": "CON_S3", "name": "Step 3 Concept", "domain": "sde", "kb_skill_id": "SKILL_DATA_STRUCTURES_ALGO"},
        {"concept_id": "CON_S4", "name": "Step 4 Concept", "domain": "sde", "kb_skill_id": "SKILL_DATA_STRUCTURES_ALGO"},
        {"concept_id": "CON_S27", "name": "Step 27 Mixed", "domain": "sde", "kb_skill_id": "SKILL_DATA_STRUCTURES_ALGO"},
    ]
    questions = []
    # Step 1: 6 conceptual + 6 applied = 12 (tests 4+4 draw)
    for i in range(1, 7):
        questions.append(_make_q(f"S1_C{i}", f"SubA{(i % 2) + 1}", "conceptual", "CON_S1", diff="easy" if i <= 3 else "medium"))
        questions.append(_make_q(f"S1_A{i}", f"SubA{(i % 2) + 1}", "applied", "CON_S1", diff="medium" if i <= 4 else "hard"))
    # Step 2: 8 conceptual + 2 applied = 10 (< MIN_TYPE_QUESTIONS applied)
    for i in range(1, 9):
        questions.append(_make_q(f"S2_C{i}", "SubSparseC", "conceptual", "CON_S2"))
    for i in range(1, 3):
        questions.append(_make_q(f"S2_A{i}", "SubSparseA", "applied", "CON_S2"))
    # Steps 3, 4, 27: 5 conceptual + 5 applied = 10 each
    for step, cid in ((3, "CON_S3"), (4, "CON_S4"), (27, "CON_S27")):
        for i in range(1, 6):
            questions.append(_make_q(f"S{step}_C{i}", f"Sub{step}C", "conceptual", cid))
            questions.append(_make_q(f"S{step}_A{i}", f"Sub{step}A", "applied", cid))

    mappings = [
        {"video_id": "SDE-R01A", "concept_id": "CON_S1", "confidence": 0.95, "verified": False},
        {"video_id": "SDE-R02A", "concept_id": "CON_S2", "confidence": 0.95, "verified": False},
        {"video_id": "SDE-R03A", "concept_id": "CON_S3", "confidence": 0.95, "verified": False},
        {"video_id": "SDE-R04A", "concept_id": "CON_S4", "confidence": 0.95, "verified": False},
        {"video_id": "SDE-R27A", "concept_id": "CON_S27", "confidence": 0.95, "verified": False},
    ]
    tests = [
        {
            "test_id": "STEST_1", "video_id": "SDE-R01A", "step_number": 1,
            "playlist_video_ids": ["SDE-R01A", "SDE-R01B", "SDE-R01C"],
            "domain": "sde", "title": "Step 1 Test", "draw_count": 10,
            "subtopics": ["SubA1", "SubA2"], "time_limit_seconds": 600, "pass_percentage": 60.0,
            "is_published": True, "question_ids": [q["question_id"] for q in questions if q["question_id"].startswith("S1_")],
        },
        {
            "test_id": "STEST_2", "video_id": "SDE-R02A", "step_number": 2,
            "playlist_video_ids": ["SDE-R02A", "SDE-R02B", "SDE-R02C"],
            "domain": "sde", "title": "Step 2 Test", "draw_count": 10,
            "subtopics": ["SubSparseC", "SubSparseA"], "time_limit_seconds": 600, "pass_percentage": 60.0,
            "is_published": True, "question_ids": [q["question_id"] for q in questions if q["question_id"].startswith("S2_")],
        },
        {
            "test_id": "STEST_3", "video_id": "SDE-R03A", "step_number": 3,
            "playlist_video_ids": ["SDE-R03A", "SDE-R03B", "SDE-R03C"],
            "domain": "sde", "title": "Step 3 Test", "draw_count": 10,
            "subtopics": ["Sub3C", "Sub3A"], "time_limit_seconds": 600, "pass_percentage": 60.0,
            "is_published": True, "question_ids": [q["question_id"] for q in questions if q["question_id"].startswith("S3_")],
        },
        {
            "test_id": "STEST_4", "video_id": "SDE-R04A", "step_number": 4,
            "playlist_video_ids": ["SDE-R04A", "SDE-R04B", "SDE-R04C"],
            "domain": "sde", "title": "Step 4 Test", "draw_count": 10,
            "subtopics": ["Sub4C", "Sub4A"], "time_limit_seconds": 600, "pass_percentage": 60.0,
            "is_published": True, "question_ids": [q["question_id"] for q in questions if q["question_id"].startswith("S4_")],
        },
        {
            "test_id": "STEST_27", "video_id": "SDE-R27A", "step_number": 27,
            "playlist_video_ids": ["SDE-R27A", "SDE-R27B", "SDE-R27C"],
            "domain": "sde", "title": "Step 27 Mixed", "draw_count": 10,
            "subtopics": ["Sub27C", "Sub27A"], "time_limit_seconds": 600, "pass_percentage": 60.0,
            "is_published": True, "question_ids": [q["question_id"] for q in questions if q["question_id"].startswith("S27_")],
        },
    ]
    for name, data in (
        ("concepts.json", concepts), ("questions.json", questions),
        ("video_concept_map.json", mappings), ("video_tests.json", tests),
    ):
        with open(os.path.join(seed_dir, name), "w", encoding="utf-8") as f:
            json.dump(data, f)

    with open(csv_path, "w", encoding="utf-8") as f:
        f.write("step_number,phase_id,topic_skill,what_to_learn,tier,tier_meaning,resource_title,creator,url,link_type,link_verified,notes\n")
        for sn in (1, 2, 3, 4, 27):
            for tier in ("A", "B", "C"):
                f.write(f"{sn},PHASE_1,Topic {sn},Learn,{tier},Tier {tier},Title {sn}{tier},Creator,https://example.org/{sn}{tier},playlist,TRUE,\n")


@pytest.fixture
def adaptive_svc(tmp_path, monkeypatch):
    seed_dir = str(tmp_path / "seed")
    csv_path = str(tmp_path / "sde.csv")
    _write_adaptive_seed(seed_dir, csv_path)
    repo = VideoTestRepository(seed_dir=seed_dir, sde_csv=csv_path)
    monkeypatch.setattr(vts_mod, "video_test_repo", repo)
    adaptive_routing_service.reset()
    svc = VideoTestService()
    yield svc, repo


def _answer_and_submit(svc: VideoTestService, repo: VideoTestRepository, sid: str, vid: str, *, c_right: bool, a_right: bool, force_new: bool = True):
    att = svc.start_or_resume_attempt(sid, vid, force_new=force_new, seed_override=123)
    snap = {}
    for q in att["questions"]:
        qid = q["question_id"]
        qt = (repo.get_question(qid) or {}).get("question_type")
        corr_oid = repo.correct_option_by_question[qid]
        wrong_oid = next(o["option_id"] for o in q["options"] if o["option_id"] != corr_oid)
        want_right = c_right if qt == "conceptual" else a_right
        snap[qid] = corr_oid if want_right else wrong_oid
    return svc.submit_attempt(sid, att["attempt_id"], time_taken_seconds=60, answers_snapshot=snap)


def test_constants_and_seed_question_types_present():
    assert RELEARN_BELOW == 30
    assert SWITCH_BELOW == 50
    assert STREAK_LEN == 2
    assert RETURN_AT_OR_ABOVE == 60
    assert MIN_TYPE_QUESTIONS == 3
    assert classify_question_type({"stem": "What is the time complexity of binary search?", "options": []}) == "conceptual"
    assert classify_question_type({"stem": "```python\nx = [1, 2]\nprint(x[-1])\n```\nWhat is printed?", "options": []}) == "applied"
    with open("data/seed/video_tests/questions.json", "r", encoding="utf-8") as f:
        seed_qs = json.load(f)
    assert len(seed_qs) >= 500
    assert all(q.get("question_type") in ("conceptual", "applied", "unknown") for q in seed_qs)


def test_draw_balanced_respects_type_balance_and_sparse_fallback(adaptive_svc):
    svc, repo = adaptive_svc
    att = svc.start_or_resume_attempt("STU_DRAW", "SDE-R01A", seed_override=77)
    types = [(repo.get_question(q["question_id"]) or {}).get("question_type") for q in att["questions"]]
    assert types.count("conceptual") >= 4
    assert types.count("applied") >= 4

    # Sparse pool (<4 applied) never fails and takes available applied
    sparse_att = svc.start_or_resume_attempt("STU_DRAW", "SDE-R02A", seed_override=77)
    sparse_types = [(repo.get_question(q["question_id"]) or {}).get("question_type") for q in sparse_att["questions"]]
    assert sparse_types.count("applied") == 2
    assert len(sparse_att["questions"]) == 10


def test_min_type_questions_sets_none_when_below_threshold(adaptive_svc):
    svc, repo = adaptive_svc
    # Step 2 has only 2 applied (< MIN_TYPE_QUESTIONS=3) -> applied_pct is None
    res = _answer_and_submit(svc, repo, "STU_MIN", "SDE-R02A", c_right=True, a_right=False)
    assert res["conceptual_n"] == 8
    assert res["applied_n"] == 2
    assert res["conceptual_pct"] == 100.0
    assert res["applied_pct"] is None
    assert res["offer"] is None  # overall 80% -> no offer even with 0/2 applied


def test_single_attempt_rules_exact_30_20_and_reset_boundary(adaptive_svc):
    svc, repo = adaptive_svc
    # Helper to construct a submitted attempt at exact conceptual/applied/overall scores
    def _exact_submit(sid: str, vid: str, c_correct: int, a_correct: int):
        att = svc.start_or_resume_attempt(sid, vid, force_new=True, seed_override=7)
        c_done = a_done = 0
        snap = {}
        for q in att["questions"]:
            qid = q["question_id"]
            qt = (repo.get_question(qid) or {}).get("question_type")
            corr_oid = repo.correct_option_by_question[qid]
            wrong_oid = next(o["option_id"] for o in q["options"] if o["option_id"] != corr_oid)
            if qt == "conceptual":
                snap[qid] = corr_oid if c_done < c_correct else wrong_oid
                c_done += 1
            else:
                snap[qid] = corr_oid if a_done < a_correct else wrong_oid
                a_done += 1
        return svc.submit_attempt(sid, att["attempt_id"], time_taken_seconds=30, answers_snapshot=snap)

    # 1 attempt at exactly 30% (3/10: 1/5 conceptual=20%, 2/5 applied=40%) -> NO offer (not < 30, and < STREAK_LEN=2)
    r30 = _exact_submit("STU_30", "SDE-R01A", c_correct=1, a_correct=2)
    assert r30["score_percentage"] == 30.0
    assert r30["offer"] is None

    # 1 attempt at 20% (2/10: < 30%) -> RELEARN only (never SWITCH from 1 attempt)
    r20 = _exact_submit("STU_20", "SDE-R01A", c_correct=1, a_correct=1)
    assert r20["score_percentage"] == 20.0
    assert r20["offer"] is not None
    assert r20["offer"]["kind"] == "relearn"

    # Resolve RELEARN offer (declined -> resets streak window), then 1 attempt below 50% -> NO SWITCH
    adaptive_routing_service.decline_offer(
        "STU_20",
        r20["offer"]["offer_id"],
        submitted_attempts=svc.get_student_attempts_snapshot("STU_20"),
    )
    r_after_reset = _exact_submit("STU_20", "SDE-R03A", c_correct=1, a_correct=3)  # 40%, only 1 post-reset
    assert r_after_reset["score_percentage"] == 40.0
    assert r_after_reset["offer"] is None

    # Second consecutive attempt below 50% post-reset (conceptual weak across both) -> SWITCH to B
    r_second = _exact_submit("STU_20", "SDE-R04A", c_correct=1, a_correct=3)  # 40%
    assert r_second["offer"] is not None
    assert r_second["offer"]["kind"] == "switch"
    assert r_second["offer"]["payload"]["target_tier"] == "B"


def test_switch_offer_tiers_never_repeat_active_tier_and_relearn_priority(adaptive_svc):
    svc, repo = adaptive_svc
    # 1st conceptual fail (<50%), applied strong (100%) -> only 1 attempt (< STREAK_LEN=2), no offer
    r0 = _answer_and_submit(svc, repo, "STU_SW", "SDE-R01A", c_right=False, a_right=True)
    assert r0["conceptual_pct"] == 0.0
    assert r0["applied_pct"] == 100.0
    assert r0["offer"] is None

    # 2nd consecutive conceptual fail -> SWITCH to B
    r1 = _answer_and_submit(svc, repo, "STU_SW", "SDE-R03A", c_right=False, a_right=True)
    off_b = r1["offer"]
    assert off_b is not None and off_b["kind"] == "switch"
    assert off_b["payload"]["target_tier"] == "B"

    # Duplicate pending switch suppressed on another conceptual fail
    r_dup = _answer_and_submit(svc, repo, "STU_SW", "SDE-R04A", c_right=False, a_right=True)
    assert r_dup["offer"] is None

    # Accept B -> tier becomes B and streak resets
    acc = adaptive_routing_service.accept_offer("STU_SW", off_b["offer_id"], submitted_attempts=svc.get_student_attempts_snapshot("STU_SW"))
    assert acc["tier"] == "B"

    # 1 attempt at 0% on Step 3 (only 1 post-reset attempt -> RELEARN fires first; conceptual & applied both 0%)
    r_rel = _answer_and_submit(svc, repo, "STU_SW", "SDE-R03B", c_right=False, a_right=False)
    assert r_rel["score_percentage"] == 0.0
    assert r_rel["offer"] is not None
    assert r_rel["offer"]["kind"] == "relearn"
    assert len(r_rel["offer"]["payload"]["weak_subtopics"]) >= 1

    # 2nd consecutive applied fail (0% on S3 + 0% on S4) -> SWITCH to C (higher priority expires older pending RELEARN offer)
    r_exp = _answer_and_submit(svc, repo, "STU_SW", "SDE-R04B", c_right=True, a_right=False)
    assert r_exp["offer"] is not None and r_exp["offer"]["kind"] == "switch"
    assert r_exp["offer"]["payload"]["target_tier"] == "C"
    all_offers = adaptive_routing_service.list_offers("STU_SW")
    rel_stored = next(o for o in all_offers if o["offer_id"] == r_rel["offer"]["offer_id"])
    assert rel_stored["status"] == "expired"


def test_step27_excluded_return_streak_and_reset_on_decline(adaptive_svc):
    svc, repo = adaptive_svc
    # Switch student to C first (2 consecutive applied weak tests)
    assert _answer_and_submit(svc, repo, "STU_RET", "SDE-R01A", c_right=True, a_right=False)["offer"] is None
    r0 = _answer_and_submit(svc, repo, "STU_RET", "SDE-R03A", c_right=True, a_right=False)
    off = r0["offer"]
    assert off["kind"] == "switch" and off["payload"]["target_tier"] == "C"
    adaptive_routing_service.accept_offer("STU_RET", off["offer_id"], submitted_attempts=svc.get_student_attempts_snapshot("STU_RET"))

    # Step 27 excluded from offers AND streak
    r27_bad = _answer_and_submit(svc, repo, "STU_RET", "SDE-R27C", c_right=False, a_right=False)
    assert r27_bad["offer"] is None
    _answer_and_submit(svc, repo, "STU_RET", "SDE-R27C", c_right=True, a_right=True)
    assert adaptive_routing_service.get_adaptive_state("STU_RET", svc.get_student_attempts_snapshot("STU_RET"))["streak_count"] == 0

    # 1 passing step (< STREAK_LEN=2) -> no offer yet
    r1 = _answer_and_submit(svc, repo, "STU_RET", "SDE-R02C", c_right=True, a_right=True)
    assert r1["offer"] is None
    assert adaptive_routing_service.get_adaptive_state("STU_RET", svc.get_student_attempts_snapshot("STU_RET"))["streak_count"] == 1

    # 2nd qualifying step >= 60% triggers RETURN to Tier A
    r2 = _answer_and_submit(svc, repo, "STU_RET", "SDE-R04C", c_right=True, a_right=True)
    ret_off = r2["offer"]
    assert ret_off is not None and ret_off["kind"] == "return"
    assert ret_off["payload"]["target_tier"] == "A"

    # Declining RETURN keeps Tier C and resets streak to 0
    dec = adaptive_routing_service.decline_offer("STU_RET", ret_off["offer_id"], submitted_attempts=svc.get_student_attempts_snapshot("STU_RET"))
    assert dec["tier"] == "C"
    assert dec["streak_count"] == 0

    # Double resolution raises 409 conflict; wrong student raises 403
    with pytest.raises(OfferForbiddenError):
        adaptive_routing_service.decline_offer("OTHER_STU", ret_off["offer_id"])
    with pytest.raises(OfferConflictError):
        adaptive_routing_service.accept_offer("STU_RET", ret_off["offer_id"])


def test_relearn_revision_state_lifted_by_retake_or_manual_complete(adaptive_svc):
    svc, repo = adaptive_svc
    # Switch to Tier B via 2 qualifying conceptual fails, then accept B
    _answer_and_submit(svc, repo, "STU_REV", "SDE-R01A", c_right=False, a_right=True)
    r0 = _answer_and_submit(svc, repo, "STU_REV", "SDE-R03A", c_right=False, a_right=True)
    adaptive_routing_service.accept_offer("STU_REV", r0["offer"]["offer_id"], svc.get_student_attempts_snapshot("STU_REV"))

    r_rel = _answer_and_submit(svc, repo, "STU_REV", "SDE-R02B", c_right=False, a_right=False)
    assert r_rel["offer"]["kind"] == "relearn"
    adaptive_routing_service.accept_offer("STU_REV", r_rel["offer"]["offer_id"], svc.get_student_attempts_snapshot("STU_REV"))

    tests = svc.list_tests_for_student("STU_REV")
    s2 = next(t for t in tests if t["step_number"] == 2)
    s3 = next(t for t in tests if t["step_number"] == 3)
    assert s2["revision_active"] is True
    assert s3["on_hold"] is True

    # Retaking & submitting Step 2 automatically completes revision and lifts on_hold
    _answer_and_submit(svc, repo, "STU_REV", "SDE-R02B", c_right=True, a_right=True, force_new=True)
    st_after = adaptive_routing_service.get_adaptive_state("STU_REV", svc.get_student_attempts_snapshot("STU_REV"))
    assert st_after["active_revision"] is None
