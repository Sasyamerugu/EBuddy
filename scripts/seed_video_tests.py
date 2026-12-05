"""
Idempotent seed loader for video-wise MCQ tests (concepts, questions, options,
video-concept mappings, and per-video tests).

Reads JSON artifacts from data/seed/video_tests/ and loads them into PostgreSQL
in topological foreign-key order inside the caller's transaction (or its own).

Usage:
    python scripts/seed_video_tests.py [--validate-only]
"""
import argparse
import json
import os
import sys
from typing import Any, Dict, List, Optional

try:
    import psycopg
except ImportError:
    psycopg = None

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

DEFAULT_SEED_DIR = os.path.join(BASE_DIR, "data", "seed", "video_tests")


def _load_json(path: str) -> Any:
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def validate_video_test_seed(seed_dir: str = DEFAULT_SEED_DIR) -> Dict[str, Any]:
    """Validates referential integrity & MCQ invariants on the seed JSON files without requiring DB."""
    concepts = _load_json(os.path.join(seed_dir, "concepts.json"))
    questions = _load_json(os.path.join(seed_dir, "questions.json"))
    mappings = _load_json(os.path.join(seed_dir, "video_concept_map.json"))
    tests = _load_json(os.path.join(seed_dir, "video_tests.json"))

    errors: List[str] = []
    concept_ids = {c["concept_id"] for c in concepts}
    question_ids = set()
    hashes = set()

    for q in questions:
        qid = q["question_id"]
        if qid in question_ids:
            errors.append(f"Duplicate question_id: {qid}")
        question_ids.add(qid)
        ch = q.get("content_hash", "")
        if ch in hashes:
            errors.append(f"Duplicate content_hash on {qid}: {ch}")
        hashes.add(ch)
        if q.get("difficulty") not in ("easy", "medium", "hard"):
            errors.append(f"Invalid difficulty on {qid}: {q.get('difficulty')}")
        if q.get("question_type") not in ("conceptual", "applied", "unknown"):
            errors.append(f"Invalid or missing question_type on {qid}: {q.get('question_type')}")
        opts = q.get("options", [])
        if len(opts) != 4:
            errors.append(f"Question {qid} has {len(opts)} options (expected 4)")
        correct_count = sum(1 for o in opts if o.get("is_correct"))
        if correct_count != 1:
            errors.append(f"Question {qid} has {correct_count} correct options (expected 1)")
        for cid in q.get("concept_ids", []):
            if cid not in concept_ids:
                errors.append(f"Question {qid} references unknown concept_id: {cid}")
        if not q.get("source_name") or not q.get("licence"):
            errors.append(f"Question {qid} missing source attribution or licence")
        if q.get("generated"):
            if not q.get("generation_model") or not q.get("generated_at") or not q.get("verification_method"):
                errors.append(f"Generated question {qid} missing generation_model / generated_at / verification_method")

    for m in mappings:
        if m.get("concept_id") not in concept_ids:
            errors.append(f"Mapping for {m.get('video_id')} references unknown concept_id: {m.get('concept_id')}")

    for t in tests:
        for qid in t.get("question_ids", []):
            if qid not in question_ids:
                errors.append(f"Test {t.get('test_id')} references unknown question_id: {qid}")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "counts": {
            "concepts": len(concepts),
            "questions": len(questions),
            "mappings": len(mappings),
            "tests": len(tests),
        },
    }


def load_video_tests(conn, base_dir: str = BASE_DIR, seed_dir: Optional[str] = None) -> int:
    """
    Idempotently loads data/seed/video_tests/*.json into PostgreSQL.
    Safe to run standalone or inside scripts/seed_loader.py's transaction.
    """
    sdir = seed_dir or os.path.join(base_dir, "data", "seed", "video_tests")
    if not os.path.exists(sdir):
        return 0

    concepts = _load_json(os.path.join(sdir, "concepts.json"))
    questions = _load_json(os.path.join(sdir, "questions.json"))
    mappings = _load_json(os.path.join(sdir, "video_concept_map.json"))
    tests = _load_json(os.path.join(sdir, "video_tests.json"))

    if not (concepts or questions or mappings or tests):
        return 0

    report = validate_video_test_seed(sdir)
    if not report["valid"]:
        raise ValueError(f"Video test seed validation failed: {report['errors'][:5]}")

    loaded = 0
    with conn.cursor() as cur:
        # 1. Concepts
        for c in concepts:
            cur.execute(
                """
                INSERT INTO kb.concept (concept_id, name, domain, category, description, kb_skill_id, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (concept_id) DO UPDATE SET
                    name = EXCLUDED.name,
                    domain = EXCLUDED.domain,
                    category = EXCLUDED.category,
                    description = EXCLUDED.description,
                    kb_skill_id = EXCLUDED.kb_skill_id,
                    status = EXCLUDED.status
                """,
                (
                    c["concept_id"],
                    c["name"],
                    c.get("domain", "sde"),
                    c.get("category", "General"),
                    c.get("description"),
                    c.get("kb_skill_id"),
                    c.get("status", "draft_for_review"),
                ),
            )
            loaded += 1

        # 2. Questions, options, and question-concept tags
        for q in questions:
            cur.execute(
                """
                INSERT INTO kb.mcq_question (
                    question_id, domain, stem, code_snippet, difficulty,
                    explanation, explanation_generated, source_name, source_url,
                    licence, content_hash, generated, generation_model, generated_at,
                    verification_method, sub_topic, language_tag, question_type, is_active
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (question_id) DO UPDATE SET
                    domain = EXCLUDED.domain,
                    stem = EXCLUDED.stem,
                    code_snippet = EXCLUDED.code_snippet,
                    difficulty = EXCLUDED.difficulty,
                    explanation = EXCLUDED.explanation,
                    explanation_generated = EXCLUDED.explanation_generated,
                    source_name = EXCLUDED.source_name,
                    source_url = EXCLUDED.source_url,
                    licence = EXCLUDED.licence,
                    content_hash = EXCLUDED.content_hash,
                    generated = EXCLUDED.generated,
                    generation_model = EXCLUDED.generation_model,
                    generated_at = EXCLUDED.generated_at,
                    verification_method = EXCLUDED.verification_method,
                    sub_topic = EXCLUDED.sub_topic,
                    language_tag = EXCLUDED.language_tag,
                    question_type = EXCLUDED.question_type,
                    is_active = EXCLUDED.is_active
                """,
                (
                    q["question_id"],
                    q.get("domain", "sde"),
                    q["stem"],
                    q.get("code_snippet"),
                    q["difficulty"],
                    q["explanation"],
                    bool(q.get("explanation_generated", False)),
                    q["source_name"],
                    q["source_url"],
                    q.get("licence", "MIT"),
                    q["content_hash"],
                    bool(q.get("generated", False)),
                    q.get("generation_model"),
                    q.get("generated_at"),
                    q.get("verification_method"),
                    q.get("sub_topic"),
                    q.get("language_tag") or "agnostic",
                    q.get("question_type") or "unknown",
                    bool(q.get("is_active", True)),
                ),
            )
            loaded += 1

            # Replace options cleanly while preserving option_id stability
            cur.execute("DELETE FROM kb.mcq_option WHERE question_id = %s", (q["question_id"],))
            for idx, opt in enumerate(q["options"], start=1):
                opt_id = opt.get("option_id") or f"{q['question_id']}__OPT_{idx}"
                cur.execute(
                    """
                    INSERT INTO kb.mcq_option (option_id, question_id, option_order, option_text, is_correct)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (opt_id, q["question_id"], idx, opt["text"], bool(opt["is_correct"])),
                )
                loaded += 1

            cur.execute("DELETE FROM kb.mcq_question_concept WHERE question_id = %s", (q["question_id"],))
            cscores = q.get("concept_scores") or {}
            vby = q.get("verified_by") or "rule_and_llm"
            for idx, cid in enumerate(q.get("concept_ids", [])):
                cur.execute(
                    """
                    INSERT INTO kb.mcq_question_concept (
                        question_id, concept_id, is_primary, relevance_score, verified_by
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (question_id, concept_id) DO NOTHING
                    """,
                    (q["question_id"], cid, idx == 0, float(cscores.get(cid, 1.0)), vby),
                )
                loaded += 1

        # 3. Video <-> Concept mappings (replace cleanly so deleted/unpublished steps stay absent)
        cur.execute("DELETE FROM kb.video_concept_map WHERE video_source = 'track_resource'")
        for m in mappings:
            vsrc = m.get("video_source", "track_resource")
            vid = m["video_id"]
            tr_id = vid if vsrc == "track_resource" else None
            kb_id = vid if vsrc == "kb_resource" else None
            cur.execute(
                """
                INSERT INTO kb.video_concept_map (
                    video_id, video_source, track_resource_id, kb_resource_id,
                    concept_id, confidence, verified, mapping_method, notes
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (video_id, concept_id) DO UPDATE SET
                    video_source = EXCLUDED.video_source,
                    track_resource_id = EXCLUDED.track_resource_id,
                    kb_resource_id = EXCLUDED.kb_resource_id,
                    confidence = EXCLUDED.confidence,
                    verified = EXCLUDED.verified,
                    mapping_method = EXCLUDED.mapping_method,
                    notes = EXCLUDED.notes
                """,
                (
                    vid,
                    vsrc,
                    tr_id,
                    kb_id,
                    m["concept_id"],
                    float(m["confidence"]),
                    bool(m.get("verified", False)),
                    m.get("mapping_method", "keyword_metadata"),
                    m.get("notes"),
                ),
            )
            loaded += 1

        # 4. Per-step / per-video tests & test-question pools
        cur.execute("DELETE FROM kb.video_test WHERE domain = 'sde'")
        for t in tests:
            vsrc = t.get("video_source", "track_resource")
            vid = t["video_id"]
            tr_id = vid if vsrc == "track_resource" else None
            kb_id = vid if vsrc == "kb_resource" else None
            cur.execute(
                """
                INSERT INTO kb.video_test (
                    test_id, video_id, video_source, track_resource_id, kb_resource_id,
                    domain, title, description, time_limit_seconds, pass_percentage,
                    is_published, unpublished_reason, step_number, subtopics, draw_count, test_mode
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)
                ON CONFLICT (test_id) DO UPDATE SET
                    video_id = EXCLUDED.video_id,
                    video_source = EXCLUDED.video_source,
                    track_resource_id = EXCLUDED.track_resource_id,
                    kb_resource_id = EXCLUDED.kb_resource_id,
                    domain = EXCLUDED.domain,
                    title = EXCLUDED.title,
                    description = EXCLUDED.description,
                    time_limit_seconds = EXCLUDED.time_limit_seconds,
                    pass_percentage = EXCLUDED.pass_percentage,
                    is_published = EXCLUDED.is_published,
                    unpublished_reason = EXCLUDED.unpublished_reason,
                    step_number = EXCLUDED.step_number,
                    subtopics = EXCLUDED.subtopics,
                    draw_count = EXCLUDED.draw_count,
                    test_mode = EXCLUDED.test_mode
                """,
                (
                    t["test_id"],
                    vid,
                    vsrc,
                    tr_id,
                    kb_id,
                    t.get("domain", "sde"),
                    t["title"],
                    t.get("description"),
                    int(t.get("time_limit_seconds", 600)),
                    float(t.get("pass_percentage", 70.0)),
                    bool(t.get("is_published", True)),
                    t.get("unpublished_reason"),
                    t.get("step_number"),
                    json.dumps(t.get("subtopics") or []),
                    int(t.get("draw_count", 10)),
                    t.get("test_mode", "step"),
                ),
            )
            loaded += 1

            cur.execute("DELETE FROM kb.video_test_question WHERE test_id = %s", (t["test_id"],))
            for pos, qid in enumerate(t.get("question_ids", []), start=1):
                cur.execute(
                    """
                    INSERT INTO kb.video_test_question (test_id, question_id, position)
                    VALUES (%s, %s, %s)
                    """,
                    (t["test_id"], qid, pos),
                )
                loaded += 1

    print(
        f"  video_tests                        : {len(concepts)} concepts, {len(questions)} questions, "
        f"{len(mappings)} mappings, {len(tests)} tests loaded"
    )
    return loaded


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed video-wise MCQ test data into PostgreSQL.")
    parser.add_argument("--validate-only", action="store_true", help="Validate seed files without connecting to DB.")
    parser.add_argument("--seed-dir", default=DEFAULT_SEED_DIR, help="Path to video_tests seed directory.")
    args = parser.parse_args()

    rep = validate_video_test_seed(args.seed_dir)
    if not rep["valid"]:
        print("[FAILED] Seed validation errors:")
        for e in rep["errors"]:
            print(f"  - {e}")
        return 1
    print(f"[OK] Seed files validated: {rep['counts']}")
    if args.validate_only:
        return 0

    if psycopg is None:
        print("[ERROR] psycopg is not installed.")
        return 1
    from app.config import settings

    dsn = settings.effective_db_url.replace("postgresql+psycopg://", "postgresql://")
    try:
        conn = psycopg.connect(dsn, connect_timeout=3)
    except Exception as exc:
        print(f"[ERROR] Could not connect to PostgreSQL ({dsn}): {exc}")
        return 1

    try:
        with conn.transaction():
            total = load_video_tests(conn, BASE_DIR, args.seed_dir)
        print(f"[OK] Seeded {total} video test records idempotently.")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
