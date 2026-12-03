"""API tests for video-wise MCQ tests: lifecycle, zero leakage, ownership, idempotency & progress hook."""
import json
import os
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath("."))

from app.kb.video_test_repo import VideoTestRepository
from app.main import app
from app.services import video_test_service as vts_mod
from app.services.video_test_service import video_test_service


def _seed_tmp_repo(tmp_path) -> VideoTestRepository:
    seed_dir = str(tmp_path / "seed")
    csv_path = str(tmp_path / "sde.csv")
    os.makedirs(seed_dir, exist_ok=True)
    concepts = [
        {"concept_id": "CONCEPT_API_1", "name": "Graphs BFS", "domain": "sde", "kb_skill_id": "SKILL_DATA_STRUCTURES_ALGO"},
    ]
    questions = []
    for i in range(1, 5):
        qid = f"Q_API_{i}"
        questions.append({
            "question_id": qid,
            "stem": f"Graph BFS API test question {i}",
            "difficulty": "medium",
            "explanation": f"BFS uses a FIFO queue ({qid}).",
            "explanation_generated": False,
            "source_name": "API Fixture",
            "source_url": "https://example.org/api",
            "licence": "MIT",
            "concept_ids": ["CONCEPT_API_1"],
            "options": [
                {"option_id": f"{qid}__OPT_1", "text": "FIFO Queue", "is_correct": True},
                {"option_id": f"{qid}__OPT_2", "text": "Stack", "is_correct": False},
                {"option_id": f"{qid}__OPT_3", "text": "Min-Heap", "is_correct": False},
                {"option_id": f"{qid}__OPT_4", "text": "Union-Find", "is_correct": False},
            ],
        })
    with open(os.path.join(seed_dir, "concepts.json"), "w", encoding="utf-8") as f:
        json.dump(concepts, f)
    with open(os.path.join(seed_dir, "questions.json"), "w", encoding="utf-8") as f:
        json.dump(questions, f)
    with open(os.path.join(seed_dir, "video_concept_map.json"), "w", encoding="utf-8") as f:
        json.dump([{"video_id": "SDE-R22A", "concept_id": "CONCEPT_API_1", "confidence": 0.94, "verified": False}], f)
    with open(os.path.join(seed_dir, "video_tests.json"), "w", encoding="utf-8") as f:
        json.dump([{
            "test_id": "VTEST_SDE-R22A",
            "video_id": "SDE-R22A",
            "domain": "sde",
            "title": "Graphs BFS Practice",
            "description": "Test BFS understanding",
            "time_limit_seconds": 300,
            "pass_percentage": 70.0,
            "is_published": True,
            "question_ids": [f"Q_API_{i}" for i in range(1, 5)],
            "difficulty_breakdown": {"easy": 0, "medium": 4, "hard": 0},
        }], f)
    with open(csv_path, "w", encoding="utf-8") as f:
        f.write("step_number,phase_id,topic_skill,what_to_learn,tier,tier_meaning,resource_title,creator,url,link_type,link_verified,notes\n")
        f.write("22,PHASE_3,Graphs BFS/DFS,Learn BFS,A,Foundation,Graph Series,Striver,https://example.org/v,playlist,TRUE,\n")
    return VideoTestRepository(seed_dir=seed_dir, sde_csv=csv_path)


@pytest.fixture
def api_setup(tmp_path, monkeypatch):
    repo = _seed_tmp_repo(tmp_path)
    monkeypatch.setattr(vts_mod, "video_test_repo", repo)
    video_test_service.clear_all()
    client = TestClient(app)
    students = client.get("/api/v2/students").json()["students"]
    s1 = students[0]["student_id"]
    s2 = students[1]["student_id"]
    client.post(f"/api/v2/students/{s1}/select", json={})
    client.post(f"/api/v2/students/{s2}/select", json={})
    yield client, s1, s2
    video_test_service.clear_all()


def test_video_test_api_end_to_end_and_ownership(api_setup):
    client, s1, s2 = api_setup

    # Unknown student -> 404
    assert client.get("/api/v2/students/STU_DOES_NOT_EXIST/videos/tests").status_code == 404

    # List tests
    r_list = client.get(f"/api/v2/students/{s1}/videos/tests")
    assert r_list.status_code == 200
    assert len(r_list.json()["tests"]) == 1
    assert r_list.json()["tests"][0]["video_id"] == "SDE-R22A"

    # Overview hides answers/explanations
    r_ov = client.get(f"/api/v2/students/{s1}/videos/SDE-R22A/test")
    assert r_ov.status_code == 200
    assert "BFS uses a FIFO queue" not in r_ov.text
    assert "is_correct" not in r_ov.text

    # Unknown video -> 404
    assert client.get(f"/api/v2/students/{s1}/videos/SDE-UNKNOWN/test").status_code == 404

    # Start attempt -> no leakage
    r_start = client.post(f"/api/v2/students/{s1}/videos/SDE-R22A/attempts", json={})
    assert r_start.status_code == 200
    att = r_start.json()
    aid = att["attempt_id"]
    assert len(att["questions"]) == 4
    assert "is_correct" not in r_start.text
    assert "BFS uses a FIFO queue" not in r_start.text

    # Ownership check: s2 cannot save/submit/review s1's attempt
    assert client.put(
        f"/api/v2/students/{s2}/video-test-attempts/{aid}/answer",
        json={"question_id": "Q_API_1", "selected_option_id": "Q_API_1__OPT_1"},
    ).status_code == 403
    assert client.post(f"/api/v2/students/{s2}/video-test-attempts/{aid}/submit", json={}).status_code == 403
    assert client.get(f"/api/v2/students/{s2}/video-test-attempts/{aid}/review").status_code == 403

    # Review before submit -> 409
    assert client.get(f"/api/v2/students/{s1}/video-test-attempts/{aid}/review").status_code == 409

    # Invalid option for question -> 422
    assert client.put(
        f"/api/v2/students/{s1}/video-test-attempts/{aid}/answer",
        json={"question_id": "Q_API_1", "selected_option_id": "Q_API_2__OPT_1"},
    ).status_code == 422

    # Save 3 correct answers + 1 wrong answer
    for i in (1, 2, 3):
        r_sv = client.put(
            f"/api/v2/students/{s1}/video-test-attempts/{aid}/answer",
            json={"question_id": f"Q_API_{i}", "selected_option_id": f"Q_API_{i}__OPT_1", "marked_for_review": i == 2},
        )
        assert r_sv.status_code == 200
    r_sv4 = client.put(
        f"/api/v2/students/{s1}/video-test-attempts/{aid}/answer",
        json={"question_id": "Q_API_4", "selected_option_id": "Q_API_4__OPT_2"},
    )
    assert r_sv4.status_code == 200
    assert r_sv4.json()["answered_count"] == 4
    assert r_sv4.json()["marked_count"] == 1

    # Resume keeps same attempt_id and saved choices
    r_resume = client.post(f"/api/v2/students/{s1}/videos/SDE-R22A/attempts", json={"force_new": False})
    assert r_resume.status_code == 200
    assert r_resume.json()["attempt_id"] == aid

    # Submit -> grades 3/4 = 75%
    r_sub = client.post(
        f"/api/v2/students/{s1}/video-test-attempts/{aid}/submit",
        json={"time_taken_seconds": 120},
    )
    assert r_sub.status_code == 200
    rev = r_sub.json()
    assert rev["score_percentage"] == 75.0
    assert rev["passed"] is True
    assert rev["correct_count"] == 3
    assert rev["incorrect_count"] == 1
    assert rev["unattempted_count"] == 0
    assert rev["idempotent_replay"] is False
    assert all("explanation" in q and q["explanation"] for q in rev["questions"])

    # Idempotent resubmit
    r_sub2 = client.post(
        f"/api/v2/students/{s1}/video-test-attempts/{aid}/submit",
        json={"time_taken_seconds": 999},
    )
    assert r_sub2.status_code == 200
    assert r_sub2.json()["idempotent_replay"] is True
    assert r_sub2.json()["score_percentage"] == 75.0

    # History shows best & latest score
    r_hist = client.get(f"/api/v2/students/{s1}/videos/SDE-R22A/attempts")
    assert r_hist.status_code == 200
    assert r_hist.json()["attempt_count"] == 1
    assert r_hist.json()["best_score"] == 75.0
    assert r_hist.json()["latest_score"] == 75.0

    # Progress ledger received topic_test evidence on 0-100 scale
    r_prog = client.get(f"/api/v2/students/{s1}/progress")
    assert r_prog.status_code == 200
    evs = r_prog.json()["evidence"]
    matching = [e for e in evs if e["source_type"] == "topic_test" and "SDE-R22A" in (e.get("notes") or "")]
    assert matching and matching[0]["score"] == 75.0
