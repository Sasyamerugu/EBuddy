"""Unit tests for MCQ cleaning, shuffle-safety, deduplication, and concept classification."""
import os
import sys

sys.path.insert(0, os.path.abspath("."))

from scripts.mcq_cleaner import (
    classify_concepts,
    compute_content_hash,
    is_near_duplicate,
    is_shuffle_safe_options,
    normalize_code_blocks,
    normalize_option_text,
    stem_tokens,
    strip_html_preserve_code,
    validate_and_normalize_mcq,
)
from scripts.sde_concepts import SDE_CONCEPTS


def test_strip_html_preserves_code_blocks():
    raw = "<p>What is the output of <code>x = [1, 2]</code>?</p><pre><code>print(len(x))</code></pre>"
    cleaned = strip_html_preserve_code(raw)
    assert "<p>" not in cleaned
    assert "`x = [1, 2]`" in cleaned
    assert "```" in cleaned
    assert "print(len(x))" in cleaned


def test_normalize_option_text_strips_letters():
    assert normalize_option_text("A) O(n log n)") == "O(n log n)"
    assert normalize_option_text("b. Hash table") == "Hash table"
    assert normalize_option_text("[x] git commit -m 'msg'") == "git commit -m 'msg'"


def test_shuffle_safe_options_rejects_positional_and_duplicates():
    assert is_shuffle_safe_options(["Merge Sort", "Quick Sort", "Heap Sort", "Insertion Sort"]) is True
    assert is_shuffle_safe_options(["Merge Sort", "Quick Sort", "All of the above", "Insertion Sort"]) is False
    assert is_shuffle_safe_options(["A", "B", "Both A and B", "None"]) is False
    assert is_shuffle_safe_options(["O(1)", "O(n)", "O(n)", "O(log n)"]) is False
    assert is_shuffle_safe_options(["Only 1", "Only 2", "Only 3"]) is False


def test_content_hash_is_order_independent_for_options():
    h1 = compute_content_hash("What is BFS time complexity?", ["O(V + E)", "O(V^2)", "O(E log V)", "O(1)"])
    h2 = compute_content_hash("What is BFS  time complexity?", ["O(1)", "O(E log V)", "O(V + E)", "O(V^2)"])
    assert h1 == h2


def test_near_duplicate_detection():
    existing = [stem_tokens("Which data structure uses LIFO ordering for push and pop operations?")]
    assert is_near_duplicate("Which data structure uses LIFO ordering for push and pop operations!", existing) is True
    assert is_near_duplicate("What is the worst case time complexity of Dijkstra with a binary heap?", existing) is False


def test_validate_and_normalize_mcq_enforces_invariants():
    good = {
        "stem": "Question: What is the average time complexity of hash table lookup?",
        "options": ["A) O(1)", "B) O(log n)", "C) O(n)", "D) O(n log n)"],
        "correct_index": 0,
        "difficulty": "easy",
        "explanation": "With a good hash function and load factor, average lookup is O(1).",
        "source_name": "Test OER",
        "source_url": "https://example.org/oer",
        "licence": "MIT",
        "concept_ids": ["CONCEPT_SDE_HASHING"],
    }
    cleaned, err = validate_and_normalize_mcq(good)
    assert err is None
    assert cleaned is not None
    assert not cleaned["stem"].startswith("Question:")
    assert cleaned["options"][0]["text"] == "O(1)"
    assert cleaned["options"][0]["is_correct"] is True
    assert sum(1 for o in cleaned["options"] if o["is_correct"]) == 1

    # Image-dependent stem rejected
    bad_img = dict(good, stem="Which traversal is shown in the following figure?")
    cleaned_img, err_img = validate_and_normalize_mcq(bad_img)
    assert cleaned_img is None and err_img == "invalid_or_image_dependent_stem"

    # Unverified correct index rejected
    bad_ans = dict(good, correct_index=None)
    cleaned_ans, err_ans = validate_and_normalize_mcq(bad_ans)
    assert cleaned_ans is None and err_ans == "unverified_or_invalid_correct_index"


def test_classify_concepts_matches_sde_topics():
    tags = classify_concepts(
        "Which algorithm finds the shortest path in a graph with non-negative edge weights?",
        "Dijkstra's algorithm uses a priority queue to relax edges greedily.",
        "Data Structure and Algorithm | Graph",
        SDE_CONCEPTS,
    )
    assert "CONCEPT_SDE_GRAPHS_SHORTEST_MST" in tags


def test_generated_sde_seed_files_are_valid_and_complete():
    import json
    from scripts.mcq_cleaner import has_cross_domain_marker
    from scripts.sde_concepts import CONCEPT_BY_ID, DSA_EXCLUSIONS
    from scripts.seed_video_tests import validate_video_test_seed

    seed_dir = os.path.join("data", "seed", "video_tests")
    summary = validate_video_test_seed(seed_dir)
    assert summary["valid"] is True, summary["errors"]
    counts = summary["counts"]
    assert counts["concepts"] == 35
    assert counts["questions"] >= 450
    assert counts["mappings"] == 102  # Steps 1..34 x 3 playlists (Step 35 unmapped)
    assert counts["tests"] == 35  # STEST_SDE_01 .. STEST_SDE_35

    with open(os.path.join(seed_dir, "questions.json"), "r", encoding="utf-8") as f:
        qs = json.load(f)
    hashes = [q["content_hash"] for q in qs]
    assert len(hashes) == len(set(hashes)), "Duplicate content_hash found in questions.json"
    for q in qs:
        assert len(q["options"]) == 4
        assert sum(1 for o in q["options"] if o["is_correct"]) == 1
        assert is_shuffle_safe_options([o["text"] for o in q["options"]])
        assert q.get("explanation", "").strip()
        assert q.get("source_url", "").startswith(("http", "ebuddy://"))
        assert "linkedin" not in (q.get("source_name") or "").lower()
        assert q.get("concept_ids")
        if q.get("generated"):
            assert q.get("generation_model") and q.get("generated_at") and q.get("verification_method")
        if all(CONCEPT_BY_ID.get(c, {}).get("concept_group") == "dsa" for c in q["concept_ids"]):
            assert has_cross_domain_marker(f"{q['stem']}\n{q['explanation']}", DSA_EXCLUSIONS) is None

    with open(os.path.join(seed_dir, "video_tests.json"), "r", encoding="utf-8") as f:
        tests = json.load(f)
    published = [t for t in tests if t.get("is_published")]
    assert len(published) == 34  # All 34 technical/mixed steps published; Step 35 unpublished
    all_pvids = {v for t in tests for v in (t.get("playlist_video_ids") or [t["video_id"]])}
    assert len(all_pvids) == 105
    step35 = next(t for t in tests if t.get("step_number") == 35)
    assert step35["is_published"] is False
    step27 = next(t for t in tests if t.get("step_number") == 27)
    assert step27["test_mode"] == "mixed" and len(step27["question_ids"]) >= 12
    for t in published:
        assert 12 <= len(t["question_ids"]) <= 22
        assert t.get("draw_count") == 10
        if t.get("test_mode") == "step":
            cov = t.get("subtopic_coverage") or {}
            assert cov and all(cnt >= 1 for cnt in cov.values()), f"Uncovered sub-topic in {t['test_id']}: {cov}"
            from scripts.sde_concepts import STEP_SUBTOPICS
            q_by_id = {q["question_id"]: q for q in qs}
            for qid in t["question_ids"]:
                assert q_by_id[qid].get("sub_topic") in STEP_SUBTOPICS[t["step_number"]]


def test_mapper_uses_excel_without_title_keyword_heuristics():
    import ast
    with open(os.path.join("scripts", "map_videos_to_concepts.py"), "r", encoding="utf-8") as f:
        src = f.read()
    tree = ast.parse(src)
    fn_names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    assert "_keyword_score" not in fn_names
    assert "map_single_video" not in fn_names
    assert "load_excel_roadmap" in fn_names
