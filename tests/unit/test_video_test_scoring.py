"""Unit tests for deterministic video test shuffling, server-side scoring, ownership, and idempotency."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.abspath("."))

from app.kb.video_test_repo import VideoTestRepository
from app.services import video_test_service as vts_mod
from app.services.video_test_service import (
    AttemptConflictError,
    AttemptForbiddenError,
    InvalidQuestionOrOptionError,
    VideoTestService,
)


def _write_fixture_seed(seed_dir: str, sde_csv: str) -> None:
    os.makedirs(seed_dir, exist_ok=True)
    concepts = [
        {"concept_id": "CONCEPT_A", "name": "Binary Trees", "domain": "sde", "kb_skill_id": "SKILL_DATA_STRUCTURES_ALGO"},
        {"concept_id": "CONCEPT_B", "name": "Hashing", "domain": "sde", "kb_skill_id": "SKILL_DATA_STRUCTURES_ALGO"},
    ]
    questions = []
    for i in range(1, 5):
        cid = "CONCEPT_A" if i <= 2 else "CONCEPT_B"
        qid = f"Q_{i}"
        questions.append({
            "question_id": qid,
            "stem": f"Sample question {i} stem",
            "difficulty": "easy" if i == 1 else "medium",
            "explanation": f"Step-by-step explanation for {qid}.",
            "explanation_generated": False,
            "source_name": "Unit Fixture",
            "source_url": "https://example.org/q",
            "licence": "MIT",
            "concept_ids": [cid],
            "options": [
                {"option_id": f"{qid}__OPT_1", "text": "Right choice", "is_correct": True},
                {"option_id": f"{qid}__OPT_2", "text": "Wrong 1", "is_correct": False},
                {"option_id": f"{qid}__OPT_3", "text": "Wrong 2", "is_correct": False},
                {"option_id": f"{qid}__OPT_4", "text": "Wrong 3", "is_correct": False},
            ],
        })
    mappings = [
        {"video_id": "SDE-R99A", "concept_id": "CONCEPT_A", "confidence": 0.95, "verified": False},
        {"video_id": "SDE-R99A", "concept_id": "CONCEPT_B", "confidence": 0.80, "verified": False},
    ]
    tests = [
        {
            "test_id": "VTEST_SDE-R99A",
            "video_id": "SDE-R99A",
            "domain": "sde",
            "title": "Fixture Video Test",
            "description": "Test fixture",
            "time_limit_seconds": 300,
            "pass_percentage": 50.0,
            "is_published": True,
            "question_ids": ["Q_1", "Q_2", "Q_3", "Q_4"],
            "difficulty_breakdown": {"easy": 1, "medium": 3, "hard": 0},
        }
    ]
    for name, data in (
        ("concepts.json", concepts),
        ("questions.json", questions),
        ("video_concept_map.json", mappings),
        ("video_tests.json", tests),
    ):
        with open(os.path.join(seed_dir, name), "w", encoding="utf-8") as f:
            json.dump(data, f)

    with open(sde_csv, "w", encoding="utf-8") as f:
        f.write("step_number,phase_id,topic_skill,what_to_learn,tier,tier_meaning,resource_title,creator,url,link_type,link_verified,notes\n")
        f.write("99,PHASE_1,Trees & Hashing,Learn trees,A,Foundation,Trees Playlist,Prof X,https://example.org/vid,playlist,TRUE,\n")


@pytest.fixture
def isolated_service(tmp_path, monkeypatch):
    seed_dir = str(tmp_path / "seed")
    csv_path = str(tmp_path / "sde.csv")
    _write_fixture_seed(seed_dir, csv_path)
    repo = VideoTestRepository(seed_dir=seed_dir, sde_csv=csv_path)
    monkeypatch.setattr(vts_mod, "video_test_repo", repo)
    svc = VideoTestService()
    return svc


def test_no_answer_leakage_before_submission(isolated_service):
    overview = isolated_service.get_test_for_video("STU_1", "SDE-R99A")
    assert overview["question_count"] == 4
    assert "explanation" not in json.dumps(overview)
    assert "is_correct" not in json.dumps(overview)

    attempt = isolated_service.start_or_resume_attempt("STU_1", "SDE-R99A", seed_override=42)
    raw = json.dumps(attempt)
    assert "is_correct" not in raw
    assert "correct_option_id" not in raw
    assert "Step-by-step explanation" not in raw


def test_reproducible_shuffle_and_resume_preserves_order_and_answers(isolated_service):
    a1 = isolated_service.start_or_resume_attempt("STU_1", "SDE-R99A", seed_override=12345)
    q_order_1 = [q["question_id"] for q in a1["questions"]]
    o_order_1 = {q["question_id"]: [o["option_id"] for o in q["options"]] for q in a1["questions"]}

    # Saving an answer & marking another for review persists on resume
    isolated_service.save_answer(
        "STU_1",
        a1["attempt_id"],
        question_id="Q_1",
        selected_option_id="Q_1__OPT_1",
        marked_for_review=False,
    )
    isolated_service.save_answer(
        "STU_1",
        a1["attempt_id"],
        question_id="Q_2",
        selected_option_id=None,
        marked_for_review=True,
    )

    resumed = isolated_service.start_or_resume_attempt("STU_1", "SDE-R99A", force_new=False)
    assert resumed["attempt_id"] == a1["attempt_id"]
    assert [q["question_id"] for q in resumed["questions"]] == q_order_1
    assert {q["question_id"]: [o["option_id"] for o in q["options"]] for q in resumed["questions"]} == o_order_1
    by_q = {q["question_id"]: q for q in resumed["questions"]}
    assert by_q["Q_1"]["selected_option_id"] == "Q_1__OPT_1"
    assert by_q["Q_2"]["selected_option_id"] is None
    assert by_q["Q_2"]["marked_for_review"] is True


def test_server_side_scoring_concept_breakdown_and_idempotent_resubmit(isolated_service):
    att = isolated_service.start_or_resume_attempt("STU_1", "SDE-R99A", seed_override=7)
    aid = att["attempt_id"]
    # Q_1 (CONCEPT_A) correct, Q_2 (CONCEPT_A) correct, Q_3 (CONCEPT_B) wrong, Q_4 (CONCEPT_B) unattempted
    isolated_service.save_answer("STU_1", aid, question_id="Q_1", selected_option_id="Q_1__OPT_1")
    isolated_service.save_answer("STU_1", aid, question_id="Q_2", selected_option_id="Q_2__OPT_1")
    isolated_service.save_answer("STU_1", aid, question_id="Q_3", selected_option_id="Q_3__OPT_2")

    # Review blocked before submit
    with pytest.raises(AttemptConflictError):
        isolated_service.get_attempt_review("STU_1", aid)

    res1 = isolated_service.submit_attempt("STU_1", aid, time_taken_seconds=95)
    assert res1["idempotent_replay"] is False
    assert res1["correct_count"] == 2
    assert res1["incorrect_count"] == 1
    assert res1["unattempted_count"] == 1
    assert res1["score_percentage"] == 50.0
    assert res1["passed"] is True
    assert len(res1["strong_concepts"]) == 1 and res1["strong_concepts"][0]["concept_id"] == "CONCEPT_A"
    assert len(res1["weak_concepts"]) == 1 and res1["weak_concepts"][0]["concept_id"] == "CONCEPT_B"

    # Modifying after submission rejected
    with pytest.raises(AttemptConflictError):
        isolated_service.save_answer("STU_1", aid, question_id="Q_4", selected_option_id="Q_4__OPT_1")

    # Re-submitting is idempotent
    res2 = isolated_service.submit_attempt("STU_1", aid, time_taken_seconds=999)
    assert res2["idempotent_replay"] is True
    assert res2["score_percentage"] == 50.0
    assert res2["time_taken_seconds"] == 95


def test_ownership_and_option_validation(isolated_service):
    att = isolated_service.start_or_resume_attempt("STU_1", "SDE-R99A", seed_override=9)
    aid = att["attempt_id"]

    with pytest.raises(AttemptForbiddenError):
        isolated_service.save_answer("STU_OTHER", aid, question_id="Q_1", selected_option_id="Q_1__OPT_1")
    with pytest.raises(AttemptForbiddenError):
        isolated_service.submit_attempt("STU_OTHER", aid)
    with pytest.raises(InvalidQuestionOrOptionError):
        isolated_service.save_answer("STU_1", aid, question_id="Q_1", selected_option_id="Q_2__OPT_1")


def test_explanation_option_letters_remap_to_shuffled_positions_and_strip_unreliable(tmp_path, monkeypatch):
    from app.services.video_test_service import remap_explanation_letters

    seed_dir = str(tmp_path / "seed_remap")
    csv_path = str(tmp_path / "sde_remap.csv")
    os.makedirs(seed_dir, exist_ok=True)
    concepts = [{"concept_id": "CONCEPT_A", "name": "OOP", "domain": "sde", "kb_skill_id": "SKILL_DATA_STRUCTURES_ALGO"}]
    questions = [
        {
            "question_id": "Q_REMAP",
            "stem": "Which option is right?",
            "difficulty": "easy",
            "explanation": "Option D correctly calls str(). Options A, B, and C fail. Availability (A) is unaffected. D is correct.",
            "explanation_generated": False,
            "source_name": "Unit",
            "source_url": "https://example.org",
            "licence": "MIT",
            "concept_ids": ["CONCEPT_A"],
            "options": [
                {"option_id": "Q_REMAP__OPT_1", "text": "Wrong 1", "is_correct": False},
                {"option_id": "Q_REMAP__OPT_2", "text": "Wrong 2", "is_correct": False},
                {"option_id": "Q_REMAP__OPT_3", "text": "Wrong 3", "is_correct": False},
                {"option_id": "Q_REMAP__OPT_4", "text": "Right D", "is_correct": True},
            ],
        },
        {
            "question_id": "Q_MISMATCH",
            "stem": "Mismatched explanation claim",
            "difficulty": "easy",
            "explanation": "Option D is correct here while option A fails.",
            "explanation_generated": False,
            "source_name": "Unit",
            "source_url": "https://example.org",
            "licence": "MIT",
            "concept_ids": ["CONCEPT_A"],
            "options": [
                {"option_id": "Q_MISMATCH__OPT_1", "text": "Wrong 1", "is_correct": False},
                {"option_id": "Q_MISMATCH__OPT_2", "text": "Actually B", "is_correct": True},
                {"option_id": "Q_MISMATCH__OPT_3", "text": "Wrong 3", "is_correct": False},
                {"option_id": "Q_MISMATCH__OPT_4", "text": "Wrong 4", "is_correct": False},
            ],
        },
    ]
    with open(os.path.join(seed_dir, "concepts.json"), "w", encoding="utf-8") as f:
        json.dump(concepts, f)
    with open(os.path.join(seed_dir, "questions.json"), "w", encoding="utf-8") as f:
        json.dump(questions, f)
    with open(os.path.join(seed_dir, "video_concept_map.json"), "w", encoding="utf-8") as f:
        json.dump([{"video_id": "SDE-R98A", "concept_id": "CONCEPT_A", "confidence": 1.0, "verified": True}], f)
    with open(os.path.join(seed_dir, "video_tests.json"), "w", encoding="utf-8") as f:
        json.dump([{
            "test_id": "VTEST_R98", "video_id": "SDE-R98A", "domain": "sde", "title": "Remap Test",
            "pass_percentage": 50.0, "is_published": True, "question_ids": ["Q_REMAP", "Q_MISMATCH"],
        }], f)
    with open(csv_path, "w", encoding="utf-8") as f:
        f.write("step_number,phase_id,topic_skill,what_to_learn,tier,tier_meaning,resource_title,creator,url,link_type,link_verified,notes\n")
        f.write("98,PHASE_1,OOP,OOP,A,Intro,Res,C,https://example.org,playlist,TRUE,\n")

    repo = VideoTestRepository(seed_dir=seed_dir, sde_csv=csv_path)
    monkeypatch.setattr(vts_mod, "video_test_repo", repo)
    svc = VideoTestService()
    att = svc.start_or_resume_attempt("STU_1", "SDE-R98A", seed_override=123)
    rev = svc.submit_attempt("STU_1", att["attempt_id"], time_taken_seconds=10)
    by_q = {q["question_id"]: q for q in rev["questions"]}

    qr = by_q["Q_REMAP"]
    corr_letter = "ABCD"[next(i for i, o in enumerate(qr["options"]) if o["is_correct"])]
    assert f"Option {corr_letter} correctly calls str()." in qr["explanation"]
    assert f"{corr_letter} is correct." in qr["explanation"]
    assert "Availability (A) is unaffected." in qr["explanation"]

    qm = by_q["Q_MISMATCH"]
    assert "Option D" not in qm["explanation"]
    assert "This option is correct" in qm["explanation"]

    # Direct permutation guard: simultaneously swap A->B, B->C, C->D, D->A
    swapped = remap_explanation_letters(
        "Option D is right; Options A, B, and C fail.",
        questions[0]["options"],
        ["Q_REMAP__OPT_4", "Q_REMAP__OPT_1", "Q_REMAP__OPT_2", "Q_REMAP__OPT_3"],
    )
    assert swapped == "Option A is right; Options B, C, and D fail."
