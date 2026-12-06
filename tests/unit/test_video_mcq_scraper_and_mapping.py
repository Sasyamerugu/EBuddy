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
    from scripts.da_concepts import DA_STEP_SUBTOPICS
    from scripts.map_videos_to_concepts import _resolve_q_subtopic
    from scripts.sde_concepts import CONCEPT_BY_ID, DSA_EXCLUSIONS, STEP_SUBTOPICS
    from scripts.seed_video_tests import validate_video_test_seed

    seed_dir = os.path.join("data", "seed", "video_tests")
    summary = validate_video_test_seed(seed_dir)
    assert summary["valid"] is True, summary["errors"]
    counts = summary["counts"]
    assert counts["concepts"] == 102  # 35 SDE + 20 DA + 20 UPSC + 14 HS_EE + 13 HS_MME
    assert counts["questions"] >= 700
    assert counts["mappings"] == 257  # (SDE 34 + DA 18 + HS_EE 14 + HS_MME 13) x 3 playlists + UPSC 20
    assert counts["tests"] == 102  # 35 SDE + 20 DA + 20 UPSC + 14 HS_EE + 13 HS_MME

    with open(os.path.join(seed_dir, "concepts.json"), "r", encoding="utf-8") as f:
        concepts = json.load(f)
    assert sum(1 for c in concepts if c.get("domain") == "sde") == 35
    assert sum(1 for c in concepts if c.get("domain") == "da") == 20

    with open(os.path.join(seed_dir, "video_concept_map.json"), "r", encoding="utf-8") as f:
        mappings = json.load(f)
    assert sum(1 for m in mappings if str(m.get("video_id", "")).startswith("SDE-")) == 102
    assert sum(1 for m in mappings if str(m.get("video_id", "")).startswith("DA-")) == 54

    with open(os.path.join(seed_dir, "questions.json"), "r", encoding="utf-8") as f:
        qs = json.load(f)
    hashes = [q["content_hash"] for q in qs]
    assert len(hashes) == len(set(hashes)), "Duplicate content_hash found in questions.json"
    for q in qs:
        assert len(q["options"]) == 4
        assert sum(1 for o in q["options"] if o["is_correct"]) == 1
        assert is_shuffle_safe_options([o["text"] for o in q["options"]])
        assert q.get("explanation", "").strip()
        assert q.get("source_name", "").strip()
        assert q.get("source_url", "").startswith(("http", "ebuddy://"))
        if q.get("source_name") == "legacy project data (origin not recorded)":
            assert q.get("licence") == "origin not recorded"
        elif q.get("source_name") == "user-provided":
            assert q.get("licence") == "user-provided"
        else:
            assert q.get("licence") in {"MIT", "Apache-2.0", "CC0", "CC BY 4.0", "CC BY 4.0 (Generated)"}
        if q.get("licence") == "MIT":
            assert q.get("copyright_holder", "").strip(), f"Missing copyright_holder on MIT item {q['question_id']}"
        assert os.path.exists(os.path.join(seed_dir, "NOTICE.md"))
        assert "linkedin" not in (q.get("source_name") or "").lower()
        assert q.get("concept_ids")
        if q.get("generated"):
            assert q.get("generation_model") and q.get("generated_at") and q.get("verification_method")
        if all(CONCEPT_BY_ID.get(c, {}).get("concept_group") == "dsa" for c in q["concept_ids"]):
            assert has_cross_domain_marker(f"{q['stem']}\n{q['explanation']}", DSA_EXCLUSIONS) is None

    # Flagged mis-tagged items removed cleanly
    by_id = {q["question_id"]: q for q in qs}
    for dropped in ("MCQ_SDE_0282", "MCQ_SDE_0203", "MCQ_SDE_0230", "MCQ_SDE_0079", "MCQ_SDE_0124"):
        assert dropped not in by_id
    if "MCQ_SDE_0099" in by_id:
        assert "CONCEPT_SDE_PROGRAMMING_BASICS" not in by_id["MCQ_SDE_0099"]["concept_ids"]

    with open(os.path.join(seed_dir, "video_tests.json"), "r", encoding="utf-8") as f:
        tests = json.load(f)
    sde_tests = [t for t in tests if t.get("domain", "sde") == "sde"]
    da_tests = [t for t in tests if t.get("domain") == "da"]
    assert len(sde_tests) == 35 and len(da_tests) == 20

    sde_published = [t for t in sde_tests if t.get("is_published")]
    assert len(sde_published) >= 30  # Strictly min_per_subtopic=2 & pool>=12
    assert len({v for t in sde_tests for v in (t.get("playlist_video_ids") or [t["video_id"]])}) == 105
    step35 = next(t for t in sde_tests if t.get("step_number") == 35)
    assert step35["is_published"] is False
    step27 = next(t for t in sde_tests if t.get("step_number") == 27)
    assert step27["test_mode"] == "mixed" and len(step27["question_ids"]) >= 12
    for t in sde_published:
        assert 12 <= len(t["question_ids"]) <= 22
        assert t.get("draw_count") == 10
        if t.get("test_mode") == "step":
            cov = t.get("subtopic_coverage") or {}
            assert cov and all(cnt >= 2 for cnt in cov.values()), f"Sub-topic < 2 Qs in {t['test_id']}: {cov}"
            for qid in t["question_ids"]:
                assert _resolve_q_subtopic(by_id[qid], STEP_SUBTOPICS[t["step_number"]]) in STEP_SUBTOPICS[t["step_number"]]

    da_published = [t for t in da_tests if t.get("is_published")]
    assert len(da_published) == 18
    assert len({v for t in da_tests for v in (t.get("playlist_video_ids") or [t["video_id"]])}) == 60
    assert all(not t["is_published"] for t in da_tests if t["step_number"] in (19, 20))
    for t in da_published:
        assert 12 <= len(t["question_ids"]) <= 22
        assert t.get("draw_count") == 10
        cov = t.get("subtopic_coverage") or {}
        assert cov and all(cnt >= 2 for cnt in cov.values()), f"Sub-topic < 2 Qs in {t['test_id']}: {cov}"
        for qid in t["question_ids"]:
            assert _resolve_q_subtopic(by_id[qid], DA_STEP_SUBTOPICS[t["step_number"]]) in DA_STEP_SUBTOPICS[t["step_number"]]


def test_publish_gate_rejects_single_question_subtopic(tmp_path):
    import json
    from scripts.map_videos_to_concepts import build_mappings_and_tests
    from scripts.sde_concepts import STEP_SUBTOPICS

    sdir = str(tmp_path / "seed_gate")
    os.makedirs(sdir, exist_ok=True)
    subs = STEP_SUBTOPICS[2]  # 3 sub-topics
    qs = []
    # Build 13 questions: 6 on sub[0], 6 on sub[1], ONLY 1 on sub[2] -> must unpublish (< 2)
    for i in range(13):
        st = subs[2] if i == 12 else subs[i % 2]
        qid = f"Q_GATE_{i}"
        qs.append({
            "question_id": qid,
            "stem": f"Git publish gate question {i}",
            "difficulty": "medium",
            "sub_topic": st,
            "language_tag": "agnostic",
            "explanation": "Explains git behavior clearly.",
            "source_name": "Fixture",
            "source_url": "https://example.org",
            "licence": "MIT",
            "content_hash": f"h_{i}",
            "concept_ids": ["CONCEPT_SDE_GIT_GITHUB"],
            "concept_scores": {"CONCEPT_SDE_GIT_GITHUB": 1.0},
            "is_active": True,
            "options": [
                {"option_id": f"{qid}__OPT_1", "text": "A1", "is_correct": True},
                {"option_id": f"{qid}__OPT_2", "text": "B1", "is_correct": False},
                {"option_id": f"{qid}__OPT_3", "text": "C1", "is_correct": False},
                {"option_id": f"{qid}__OPT_4", "text": "D1", "is_correct": False},
            ],
        })
    with open(os.path.join(sdir, "questions.json"), "w", encoding="utf-8") as f:
        json.dump(qs, f)
    build_mappings_and_tests(
        min_pool=12,
        min_per_subtopic=2,
        seed_dir=sdir,
        report_path=str(tmp_path / "report.md"),
    )
    tests = json.load(open(os.path.join(sdir, "video_tests.json"), encoding="utf-8"))
    step2 = next(t for t in tests if t["step_number"] == 2)
    assert step2["is_published"] is False
    assert "< 2" in (step2.get("unpublished_reason") or "")


def test_haiku_model_guard_and_model_agnostic_cache(tmp_path, monkeypatch):
    import hashlib
    import json
    import pytest
    from app.llm.client import llm_client, validate_haiku_model
    import scripts.mcq_llm_pipeline as mlp

    assert validate_haiku_model("anthropic/claude-haiku-4-5-20251001") == "anthropic/claude-haiku-4-5-20251001"
    for bad in ("", "fake", "claude-opus-4-1", "anthropic/claude-3-5-sonnet-latest", "gemini/gemini-3.5-flash-lite", "openai/gpt-4o"):
        with pytest.raises(RuntimeError):
            validate_haiku_model(bad)

    monkeypatch.delenv("MCQ_ALLOW_NON_HAIKU", raising=False)
    monkeypatch.setenv("MCQ_LLM_MODEL", "anthropic/claude-haiku-4-5-20251001")
    monkeypatch.setenv("MCQ_LLM_API_KEY", "AQ.Ab8NonAnthropicKey")
    with pytest.raises(RuntimeError):
        llm_client.script_haiku_config()

    monkeypatch.delenv("MCQ_LLM_API_KEY", raising=False)
    monkeypatch.setenv("LLM_MODEL", "gemini/gemini-3.5-flash-lite")
    monkeypatch.setenv("LLM_API_KEY", "AQ.Ab8GeminiKey")
    with pytest.raises(RuntimeError):
        llm_client.script_haiku_config()

    monkeypatch.setenv("MCQ_LLM_API_KEY", "sk-ant-test-valid-placeholder")
    assert llm_client.script_haiku_config()[0] == "anthropic/claude-haiku-4-5-20251001"

    # When MCQ_ALLOW_NON_HAIKU=true, allow configured LLM_MODEL / LLM_API_KEY, still reject fake/missing key
    monkeypatch.delenv("MCQ_LLM_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("MCQ_ALLOW_NON_HAIKU", "true")
    model_cfg, key_cfg = llm_client.script_haiku_config()
    assert model_cfg == "gemini/gemini-3.5-flash-lite" and key_cfg == "AQ.Ab8GeminiKey"

    monkeypatch.setenv("LLM_MODEL", "fake")
    with pytest.raises(RuntimeError):
        llm_client.script_haiku_config()

    monkeypatch.setenv("LLM_MODEL", "gemini/gemini-3.5-flash-lite")
    monkeypatch.setenv("LLM_API_KEY", "")
    with pytest.raises(RuntimeError):
        llm_client.script_haiku_config()

    monkeypatch.setattr(mlp, "LLM_CACHE_DIR", str(tmp_path))
    mlp._cache_put("rel", "sample_payload", {"relevant": True, "score": 0.95})
    expected_agnostic = tmp_path / f"rel_{hashlib.sha256(b'rel:sample_payload').hexdigest()}.json"
    assert expected_agnostic.exists()
    assert mlp._cache_get("rel", "sample_payload")["score"] == 0.95

    # Legacy cache entry keyed with gemini/gemini-3.5-flash-lite stays readable after switching to Haiku
    leg_hash = hashlib.sha256(b"rel:gemini/gemini-3.5-flash-lite:legacy_payload").hexdigest()
    (tmp_path / f"rel_{leg_hash}.json").write_text(json.dumps({"relevant": True, "score": 0.91}), encoding="utf-8")
    assert mlp._cache_get("rel", "legacy_payload")["score"] == 0.91


def test_mapper_uses_excel_without_title_keyword_heuristics():
    import ast
    with open(os.path.join("scripts", "map_videos_to_concepts.py"), "r", encoding="utf-8") as f:
        src = f.read()
    tree = ast.parse(src)
    fn_names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    assert "_keyword_score" not in fn_names
    assert "map_single_video" not in fn_names
    assert "load_excel_roadmap" in fn_names
