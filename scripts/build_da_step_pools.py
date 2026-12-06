"""
Build Verified Step MCQ Pools for the Data Analyst (DA) Track (Steps 1..18; Steps 19..20 unpublished).

Strategy (zero duplicate pipelines; preserves all SDE items & counts cleanly):
1. Upserts the 20 DA concepts (`CONCEPT_DA_*`) into data/seed/video_tests/concepts.json alongside SDE's 35.
2. Reuses verified matching SDE items (SQL, Python basics, Git & GitHub) by cross-tagging `concept_ids`,
   `concept_scores`, and `sub_topics_by_concept` without mutating any SDE fields or content_hash.
3. Imports valid MCQs from the archived legacy DA bank (da/archive/legacy_roadmap/output/quiz/01_question_bank.csv),
   blind-pass verifying each with Gemini before admitting.
4. Generates remaining gaps for DA Steps 1..18 (`--target-per-step 16`, `--min-per-subtopic 2`) with
   Python/SQLite execution verification + blind second-pass LLM consensus, retries once on any step still
   failing the publish gate, classifies `question_type` deterministically, rebuilds shared step tests
   (`STEST_DA_01`..`STEST_DA_20`) & reports, and syncs da/output/quiz/01_question_bank.csv (47 items).

Usage:
    MCQ_ALLOW_NON_HAIKU=true python scripts/build_da_step_pools.py [--target-per-step 16] [--min-per-subtopic 2]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import Counter, defaultdict
from typing import Any, Dict, List, Set, Tuple

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app.llm.client import llm_client  # noqa: E402
from scripts.audit_items import classify_question_type  # noqa: E402
from scripts.da_concepts import (  # noqa: E402
    DA_CONCEPT_BY_ID,
    DA_CONCEPTS,
    DA_STEP_CHECKPOINT_STYLES,
    DA_STEP_SUBTOPICS,
    DA_STEP_TO_CONCEPTS,
)
from scripts.fill_step_pools import (  # noqa: E402
    _append_verified_items,
    _next_diff_choice,
    write_ingestion_report,
)
from scripts.map_videos_to_concepts import (  # noqa: E402
    _is_question_valid_for_step,
    _resolve_q_subtopic,
    build_mappings_and_tests,
)
from scripts.mcq_cleaner import (  # noqa: E402
    is_near_duplicate,
    stem_tokens,
    validate_and_normalize_mcq,
)
from scripts.mcq_llm_pipeline import (  # noqa: E402
    _blind_solve_consensus,
    generate_targeted_gap_mcqs,
)

SEED_DIR = os.path.join(BASE_DIR, "data", "seed", "video_tests")
CONCEPTS_PATH = os.path.join(SEED_DIR, "concepts.json")
QUESTIONS_PATH = os.path.join(SEED_DIR, "questions.json")
LEGACY_DA_BANK = os.path.join(BASE_DIR, "da", "archive", "legacy_roadmap", "output", "quiz", "01_question_bank.csv")
LIVE_DA_BANK = os.path.join(BASE_DIR, "da", "output", "quiz", "01_question_bank.csv")
DA_CUR_SKILLS = os.path.join(BASE_DIR, "da", "output", "curriculum", "03_skills_catalog.csv")

# Verified SDE items genuinely relevant to DA Steps 4 (SQL Basics), 5 (Advanced SQL), 8 (Python), 18 (Git)
SDE_REUSE_MAP: Dict[str, Tuple[str, str]] = {
    # Step 4: SQL basics
    "MCQ_SDE_0106": ("CONCEPT_DA_SQL_BASICS", "Creating tables & inserting data"),
    "MCQ_SDE_0116": ("CONCEPT_DA_SQL_BASICS", "Creating tables & inserting data"),
    "MCQ_SDE_0112": ("CONCEPT_DA_SQL_BASICS", "SELECT, WHERE & ORDER BY"),
    "MCQ_SDE_0140": ("CONCEPT_DA_SQL_BASICS", "SELECT, WHERE & ORDER BY"),
    "MCQ_SDE_0272": ("CONCEPT_DA_SQL_BASICS", "SELECT, WHERE & ORDER BY"),
    "MCQ_SDE_0274": ("CONCEPT_DA_SQL_BASICS", "SELECT, WHERE & ORDER BY"),
    "MCQ_SDE_0123": ("CONCEPT_DA_SQL_BASICS", "SELECT, WHERE & ORDER BY"),
    "MCQ_SDE_0136": ("CONCEPT_DA_SQL_BASICS", "SELECT, WHERE & ORDER BY"),
    "MCQ_SDE_0150": ("CONCEPT_DA_SQL_BASICS", "SELECT, WHERE & ORDER BY"),
    # Step 5: SQL advanced
    "MCQ_SDE_0146": ("CONCEPT_DA_SQL_ADVANCED", "SQL joins & set operations"),
    "MCQ_SDE_0273": ("CONCEPT_DA_SQL_ADVANCED", "Subqueries & CTEs"),
    "MCQ_SDE_G_DDD5418D": ("CONCEPT_DA_SQL_ADVANCED", "Window functions"),
    "MCQ_SDE_G_42FFC9FD": ("CONCEPT_DA_SQL_ADVANCED", "Window functions"),
    "MCQ_SDE_S_ACB03AA6": ("CONCEPT_DA_SQL_ADVANCED", "Subqueries & CTEs"),
    # Step 8: Python basics (excluding OOP-only items)
    "MCQ_SDE_0018": ("CONCEPT_DA_PYTHON_BASICS", "Lists, dicts & tuples"),
    "MCQ_SDE_0019": ("CONCEPT_DA_PYTHON_BASICS", "Lists, dicts & tuples"),
    "MCQ_SDE_0097": ("CONCEPT_DA_PYTHON_BASICS", "Lists, dicts & tuples"),
    "MCQ_SDE_0098": ("CONCEPT_DA_PYTHON_BASICS", "Lists, dicts & tuples"),
    "MCQ_SDE_0100": ("CONCEPT_DA_PYTHON_BASICS", "Lists, dicts & tuples"),
    "MCQ_SDE_G_2CB84B6F": ("CONCEPT_DA_PYTHON_BASICS", "File handling & reading CSVs"),
    "MCQ_SDE_S_77626834": ("CONCEPT_DA_PYTHON_BASICS", "File handling & reading CSVs"),
    "MCQ_SDE_S_E2C2F000": ("CONCEPT_DA_PYTHON_BASICS", "Functions & scope"),
    "MCQ_SDE_S_7794D821": ("CONCEPT_DA_PYTHON_BASICS", "Functions & scope"),
    "MCQ_SDE_S_8146FD8C": ("CONCEPT_DA_PYTHON_BASICS", "Variables, loops & control flow"),
    "MCQ_SDE_S_F21FCFE2": ("CONCEPT_DA_PYTHON_BASICS", "Variables, loops & control flow"),
    "MCQ_SDE_S_2236E4BE": ("CONCEPT_DA_PYTHON_BASICS", "Variables, loops & control flow"),
    # Step 18: Git & GitHub
    "MCQ_SDE_0207": ("CONCEPT_DA_GIT_GITHUB", "Repos & commits"),
    "MCQ_SDE_0228": ("CONCEPT_DA_GIT_GITHUB", "Repos & commits"),
    "MCQ_SDE_0232": ("CONCEPT_DA_GIT_GITHUB", "Repos & commits"),
    "MCQ_SDE_0240": ("CONCEPT_DA_GIT_GITHUB", "Repos & commits"),
    "MCQ_SDE_0249": ("CONCEPT_DA_GIT_GITHUB", "Repos & commits"),
    "MCQ_SDE_0324": ("CONCEPT_DA_GIT_GITHUB", "Repos & commits"),
    "MCQ_SDE_0137": ("CONCEPT_DA_GIT_GITHUB", "Branches, PRs & collaboration"),
    "MCQ_SDE_0151": ("CONCEPT_DA_GIT_GITHUB", "Branches, PRs & collaboration"),
    "MCQ_SDE_0233": ("CONCEPT_DA_GIT_GITHUB", "Branches, PRs & collaboration"),
    "MCQ_SDE_0242": ("CONCEPT_DA_GIT_GITHUB", "Branches, PRs & collaboration"),
    "MCQ_SDE_0319": ("CONCEPT_DA_GIT_GITHUB", "Branches, PRs & collaboration"),
    "MCQ_SDE_G_5C890E4E": ("CONCEPT_DA_GIT_GITHUB", "Branches, PRs & collaboration"),
    "MCQ_SDE_G_748113B4": ("CONCEPT_DA_GIT_GITHUB", "Branches, PRs & collaboration"),
    "MCQ_SDE_G_003C5974": ("CONCEPT_DA_GIT_GITHUB", "Branches, PRs & collaboration"),
}

# Clean mapping from legacy DA 01_question_bank.csv MCQs to rebuilt DA steps & subtopics
LEGACY_TO_DA: Dict[str, Tuple[int, str, str]] = {
    "DA-Q045": (2, "Formulas & cell referencing", "agnostic"),
    "DA-Q043": (2, "Formulas & cell referencing", "agnostic"),
    "DA-Q044": (2, "Pivot tables", "agnostic"),
    "DA-Q008": (4, "SELECT, WHERE & ORDER BY", "sql"),
    "DA-Q009": (4, "SELECT, WHERE & ORDER BY", "sql"),
    "DA-Q010": (5, "SQL joins & set operations", "sql"),
    "DA-Q012": (4, "GROUP BY & aggregates", "sql"),
    "DA-Q014": (6, "Nth/second highest & ranking", "sql"),
    "DA-Q003": (7, "Mean, median, mode & variance", "agnostic"),
    "DA-Q034": (7, "Confidence intervals & hypothesis tests", "agnostic"),
    "DA-Q018": (8, "Lists, dicts & tuples", "python"),
    "DA-Q020": (10, "GroupBy aggregations", "python"),
    "DA-Q021": (10, "DataFrames & filtering", "python"),
    "DA-Q022": (10, "Merge, join & concat", "python"),
    "DA-Q023": (11, "Missing values & duplicates", "python"),
    "DA-Q024": (11, "Missing values & duplicates", "python"),
    "DA-Q025": (11, "Outliers & data types", "python"),
    "DA-Q026": (7, "Distributions & sampling", "agnostic"),
    "DA-Q027": (7, "Correlation vs causation", "agnostic"),
    "DA-Q028": (16, "Choosing the right chart", "agnostic"),
    "DA-Q029": (16, "Choosing the right chart", "agnostic"),
    "DA-Q030": (16, "Colour & clutter reduction", "agnostic"),
    "DA-Q031": (12, "Scatter plots & regression fit", "python"),
    "DA-Q032": (14, "Measures vs calculated columns", "agnostic"),
    "DA-Q033": (13, "Visuals & chart selection", "agnostic"),
    "DA-Q036": (17, "Statistical significance & peeking", "agnostic"),
    "DA-Q041": (17, "KPIs & north-star metrics", "agnostic"),
    "DA-Q042": (16, "Narrative & presenting insights", "agnostic"),
}


def upsert_da_concepts() -> None:
    existing = []
    if os.path.exists(CONCEPTS_PATH):
        with open(CONCEPTS_PATH, "r", encoding="utf-8-sig") as f:
            existing = json.load(f)
    by_id = {c["concept_id"]: c for c in existing if isinstance(c, dict) and c.get("concept_id")}
    sde_list = [c for c in existing if c.get("domain", "sde") != "da"]
    da_clean = []
    for c in DA_CONCEPTS:
        prev_st = (by_id.get(c["concept_id"]) or {}).get("status", "draft_for_review")
        da_clean.append({
            "concept_id": c["concept_id"],
            "name": c["name"],
            "domain": "da",
            "category": c["category"],
            "description": c["description"],
            "kb_skill_id": c["kb_skill_id"],
            "status": prev_st,
        })
    with open(CONCEPTS_PATH, "w", encoding="utf-8") as f:
        json.dump(sde_list + da_clean, f, indent=2, ensure_ascii=False)
    print(f"[CONCEPTS] Stored {len(sde_list)} SDE + {len(da_clean)} DA = {len(sde_list) + len(da_clean)} concepts")


def apply_sde_reuse(questions: List[Dict[str, Any]]) -> Tuple[int, Dict[str, int]]:
    tagged = 0
    reused_by_cid: Dict[str, int] = Counter()
    for q in questions:
        qid = q.get("question_id")
        if qid not in SDE_REUSE_MAP:
            continue
        da_cid, da_sub = SDE_REUSE_MAP[qid]
        cids = list(q.get("concept_ids") or [])
        if da_cid not in cids:
            cids.append(da_cid)
            q["concept_ids"] = cids
            tagged += 1
        scores = dict(q.get("concept_scores") or {})
        scores[da_cid] = 1.0
        q["concept_scores"] = scores
        st_map = dict(q.get("sub_topics_by_concept") or {})
        st_map[da_cid] = da_sub
        q["sub_topics_by_concept"] = st_map
        reused_by_cid[da_cid] += 1
    return tagged, dict(reused_by_cid)


def ingest_legacy_da_mcqs(
    questions: List[Dict[str, Any]],
    seen_hashes: Set[str],
    used_qids: Set[str],
    tok_by_cid: Dict[str, List[Set[str]]],
) -> int:
    if not os.path.exists(LEGACY_DA_BANK):
        return 0
    with open(LEGACY_DA_BANK, "r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    candidates: List[Dict[str, Any]] = []
    letter_idx = {"a": 0, "b": 1, "c": 2, "d": 3}
    diff_map = {"1": "easy", "2": "medium", "3": "hard"}
    for row in rows:
        old_id = row.get("question_id", "")
        if row.get("question_type") != "mcq" or old_id not in LEGACY_TO_DA:
            continue
        step_num, sub_topic, lang = LEGACY_TO_DA[old_id]
        cid = DA_STEP_TO_CONCEPTS[step_num][0]
        opts = [row.get(f"option_{k}", "").strip() for k in "abcd"]
        cidx = letter_idx.get((row.get("correct_answer") or "").strip().lower(), -1)
        if any(not o for o in opts) or cidx not in (0, 1, 2, 3):
            continue
        raw = {
            "domain": "da",
            "stem": row.get("stem", "").strip(),
            "options": opts,
            "correct_index": cidx,
            "difficulty": diff_map.get(str(row.get("difficulty_num", "2")).strip(), "medium"),
            "explanation": (row.get("explanation") or "").strip(),
            "explanation_generated": False,
            "sub_topic": sub_topic,
            "language_tag": lang,
            "generated": False,
            "verified_by": "legacy_da_bank+dual_llm_consensus",
            "verification_method": "dual_llm_consensus",
            "source_name": "legacy project data (origin not recorded)",
            "source_url": "ebuddy://da/legacy_quiz_bank",
            "licence": "origin not recorded",
            "concept_ids": [cid],
            "concept_scores": {cid: 1.0},
        }
        norm, _ = validate_and_normalize_mcq(raw)
        if not norm:
            continue
        ch = norm["content_hash"]
        if ch in seen_hashes or is_near_duplicate(norm["stem"], tok_by_cid[cid], threshold=0.80):
            continue
        raw["question_type"] = classify_question_type(norm)
        candidates.append(raw)

    if not candidates:
        return 0
    blind_ok = _blind_solve_consensus(candidates)
    verified = [c for idx, c in enumerate(candidates) if blind_ok.get(idx, False)]
    added = _append_verified_items(verified, questions, seen_hashes, tok_by_cid, used_qids, id_prefix="MCQ_DA_L_")
    print(f"[LEGACY_DA] Checked {len(candidates)} legacy MCQs -> blind-verified {len(verified)}, added {added}")
    return added


def _da_step_valid_qs(questions: List[Dict[str, Any]], step_num: int) -> List[Dict[str, Any]]:
    cid = DA_STEP_TO_CONCEPTS[step_num][0]
    return [
        q
        for q in questions
        if cid in (q.get("concept_ids") or [])
        and _is_question_valid_for_step(
            q,
            step_num,
            cid,
            step_subtopics=DA_STEP_SUBTOPICS,
            concept_by_id=DA_CONCEPT_BY_ID,
            bypass_subtopic_steps=(19, 20),
        )
    ]


def fill_da_step(
    step_num: int,
    questions: List[Dict[str, Any]],
    seen_hashes: Set[str],
    tok_by_cid: Dict[str, List[Set[str]]],
    used_qids: Set[str],
    *,
    target_per_step: int,
    min_per_subtopic: int,
    round_tag: str,
) -> int:
    cid = DA_STEP_TO_CONCEPTS[step_num][0]
    concept = DA_CONCEPT_BY_ID[cid]
    subs = DA_STEP_SUBTOPICS[step_num]
    valid_qs = _da_step_valid_qs(questions, step_num)

    sub_counts = Counter(_resolve_q_subtopic(q, subs) for q in valid_qs)
    diff_counts = Counter(q.get("difficulty") or "medium" for q in valid_qs)
    step_target = max(target_per_step, len(subs) * min_per_subtopic)

    plan: List[Dict[str, Any]] = []
    projected_total = len(valid_qs)
    proj_diff = Counter(diff_counts)

    for st in subs:
        need = max(0, min_per_subtopic - sub_counts.get(st, 0))
        for _ in range(need):
            d = _next_diff_choice(proj_diff, max(step_target, projected_total + 1))
            plan.append({"sub_topic": st, "count": 1, "difficulty": d})
            proj_diff[d] += 1
            projected_total += 1

    if projected_total < step_target:
        proj_sub = Counter(sub_counts)
        for p in plan:
            proj_sub[p["sub_topic"]] += 1
        while projected_total < step_target:
            st_least = min(subs, key=lambda s: (proj_sub.get(s, 0), s))
            d = _next_diff_choice(proj_diff, step_target)
            plan.append({"sub_topic": st_least, "count": 1, "difficulty": d})
            proj_sub[st_least] += 1
            proj_diff[d] += 1
            projected_total += 1

    if not plan:
        return 0

    merged_map: Dict[Tuple[str, str], int] = Counter()
    for p in plan:
        merged_map[(p["sub_topic"], p["difficulty"])] += int(p["count"])
    merged_plan = [
        {"sub_topic": st, "difficulty": d, "count": cnt}
        for (st, d), cnt in sorted(merged_map.items())
    ]

    # Balance conceptual + applied items for adaptive A/B/C routing
    app_n = sum(1 for q in valid_qs if classify_question_type(q) == "applied")
    con_n = sum(1 for q in valid_qs if classify_question_type(q) == "conceptual")
    if app_n < 5 and step_num not in (1, 16, 18):
        balance_hint = "Include mostly scenario/query/code/calculation questions (concrete inputs, tables, formulas, or snippets) so applied practice is rich."
    elif con_n < 5:
        balance_hint = "Include a balanced mix of conceptual/trade-off questions AND applied scenario/syntax questions."
    else:
        balance_hint = "Keep a balanced mix of conceptual and applied scenario questions."

    chunks: List[List[Dict[str, Any]]] = []
    cur_chunk: List[Dict[str, Any]] = []
    cur_cnt = 0
    for item in merged_plan:
        rem = item["count"]
        while rem > 0:
            take = min(rem, max(1, 9 - cur_cnt))
            cur_chunk.append({"sub_topic": item["sub_topic"], "difficulty": item["difficulty"], "count": take})
            cur_cnt += take
            rem -= take
            if cur_cnt >= 9:
                chunks.append(cur_chunk)
                cur_chunk = []
                cur_cnt = 0
    if cur_chunk:
        chunks.append(cur_chunk)

    existing_hints = [q["stem"] for q in valid_qs[:10]]
    total_added = 0
    for idx, ch in enumerate(chunks):
        rtag = f"da_{round_tag}c{idx}"
        verified_raw, stats = generate_targeted_gap_mcqs(
            step_num=step_num,
            concept=concept,
            subtopic_plan=ch,
            checkpoint_style=DA_STEP_CHECKPOINT_STYLES.get(step_num, ""),
            language_constraint=balance_hint,
            existing_stems_hint=existing_hints,
            round_tag=rtag,
        )
        for vq in verified_raw:
            vq["question_type"] = classify_question_type(vq)
        added = _append_verified_items(
            verified_raw,
            questions,
            seen_hashes,
            tok_by_cid,
            used_qids,
            id_prefix="MCQ_DA_G_",
        )
        total_added += added
        existing_hints.extend(x["stem"] for x in verified_raw[:4])
        print(
            f"  [GEN_DA] Step {step_num:2d} ({rtag}): planned={sum(x['count'] for x in ch)}, "
            f"raw={stats['generated_raw']}, exec_rej={stats['rejected_exec']}, "
            f"blind_rej={stats['rejected_blind']}, accepted={stats['accepted']}, merged={added}"
        )

    return total_added


def sync_live_da_question_bank(questions: List[Dict[str, Any]], tests: List[Dict[str, Any]]) -> int:
    """
    Sync da/output/quiz/01_question_bank.csv to 47 verified DA MCQs across rebuilt DA-PH1..DA-PH5 & DA-S01..DA-S18
    so TrackRepo diagnostic / practice bank matches the new curriculum without stale pre-rebuild topics.
    """
    if not os.path.exists(DA_CUR_SKILLS) or not os.path.exists(LIVE_DA_BANK):
        return 0
    with open(DA_CUR_SKILLS, "r", encoding="utf-8-sig", newline="") as f:
        skill_rows = {int(r["skill_id"].split("DA-S")[1]): r for r in csv.DictReader(f) if r["skill_id"].startswith("DA-S")}
    with open(LIVE_DA_BANK, "r", encoding="utf-8-sig", newline="") as f:
        header = list(csv.DictReader(f).fieldnames or [])
    q_by_id = {q["question_id"]: q for q in questions}
    da_tests = {t["step_number"]: t for t in tests if t.get("domain") == "da" and t.get("is_published")}

    selected_rows: List[Dict[str, str]] = []
    seen_qids: Set[str] = set()
    # Pick 3 questions per step across Steps 1..18 (54 candidates) -> take balanced 47 keeping phase spread
    order_picks: List[Tuple[int, Dict[str, Any]]] = []
    for round_i in range(3):
        for snum in range(1, 19):
            t = da_tests.get(snum)
            if not t:
                continue
            qids = [qid for qid in t.get("question_ids", []) if qid not in seen_qids and qid in q_by_id]
            if not qids:
                continue
            qid = qids[0]
            seen_qids.add(qid)
            order_picks.append((snum, q_by_id[qid]))
            if len(order_picks) >= 47:
                break
        if len(order_picks) >= 47:
            break

    diff_num_map = {"easy": ("1", "Easy"), "medium": ("2", "Medium"), "hard": ("3", "Hard")}
    for idx, (snum, q) in enumerate(sorted(order_picks, key=lambda x: (x[0], x[1]["question_id"])), start=1):
        sk = skill_rows[snum]
        dnum, dlabel = diff_num_map.get(q.get("difficulty", "medium"), ("2", "Medium"))
        opts = q.get("options", [])
        letters = "abcd"
        corr_idx = next((i for i, o in enumerate(opts) if o.get("is_correct")), 0)
        corr_letter = letters[corr_idx]
        corr_text = opts[corr_idx]["text"]
        corr_len = len(corr_text) == max(len(o["text"]) for o in opts)
        selected_rows.append({
            "question_id": f"DA-Q{idx:03d}",
            "skill_id": sk["skill_id"],
            "skill_name": sk["skill_name"],
            "skill_category": sk["category"],
            "skill_level": sk["level"],
            "phase_id": sk["phase_id"],
            "phase_order": sk["phase_order"],
            "difficulty_num": dnum,
            "difficulty_label_derived": dlabel,
            "question_type": "mcq",
            "stem": q["stem"],
            "option_a": opts[0]["text"],
            "option_b": opts[1]["text"],
            "option_c": opts[2]["text"],
            "option_d": opts[3]["text"],
            "correct_answer": corr_letter,
            "correct_option_text": corr_text,
            "explanation": q["explanation"],
            "grading_method_derived": "MCQ_EXACT_OPTION_TEXT",
            "numeric_answer_value": "",
            "numeric_unit_hint_derived": "",
            "sql_tables_in_stem_derived": "",
            "correct_option_is_longest": "TRUE" if corr_len else "FALSE",
            "data_quality_note": f"Synced from verified {q['question_id']} ({q.get('licence', '')})",
        })

    with open(LIVE_DA_BANK, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header, lineterminator="\n")
        w.writeheader()
        w.writerows(selected_rows)
    print(f"[SYNC_DA_BANK] Wrote {len(selected_rows)} verified DA MCQs to {LIVE_DA_BANK}")
    return len(selected_rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build DA step MCQ pools (Steps 1..18; 19..20 unpublished).")
    parser.add_argument("--target-per-step", type=int, default=16, help="Target pool size per step (15-20).")
    parser.add_argument("--min-per-subtopic", type=int, default=2, help="Minimum verified MCQs per sub-topic.")
    parser.add_argument("--steps", default="", help="Optional comma-separated DA steps (default 1..18).")
    args = parser.parse_args()

    llm_client.script_haiku_config()
    upsert_da_concepts()

    with open(QUESTIONS_PATH, "r", encoding="utf-8-sig") as f:
        questions: List[Dict[str, Any]] = json.load(f)

    # Ensure every existing item also keeps valid question_type
    for q in questions:
        if q.get("question_type") not in ("conceptual", "applied", "unknown"):
            q["question_type"] = classify_question_type(q)

    sde_tagged, reused_counts = apply_sde_reuse(questions)
    print(f"[REUSE] Tagged {sde_tagged} SDE items with DA concepts -> {reused_counts}")

    seen_hashes: Set[str] = {q["content_hash"] for q in questions if q.get("content_hash")}
    used_qids: Set[str] = {q["question_id"] for q in questions}
    tok_by_cid: Dict[str, List[Set[str]]] = defaultdict(list)
    for q in questions:
        toks = stem_tokens(q.get("stem") or "")
        for cid in q.get("concept_ids", []):
            tok_by_cid[cid].append(toks)

    ingest_legacy_da_mcqs(questions, seen_hashes, used_qids, tok_by_cid)
    with open(QUESTIONS_PATH, "w", encoding="utf-8") as f:
        json.dump(questions, f, indent=2, ensure_ascii=False)

    steps = (
        [int(s.strip()) for s in args.steps.split(",") if s.strip().isdigit()]
        if args.steps.strip()
        else list(range(1, 19))
    )

    # Round 1
    for snum in steps:
        added = fill_da_step(
            snum, questions, seen_hashes, tok_by_cid, used_qids,
            target_per_step=args.target_per_step,
            min_per_subtopic=args.min_per_subtopic,
            round_tag="r1",
        )
        if added:
            with open(QUESTIONS_PATH, "w", encoding="utf-8") as f:
                json.dump(questions, f, indent=2, ensure_ascii=False)

    # Round 2: Retry ONLY steps still failing the publish gate (<12 or any subtopic < min_per_subtopic, or <15)
    for snum in steps:
        valid_qs = _da_step_valid_qs(questions, snum)
        subs = DA_STEP_SUBTOPICS[snum]
        sub_counts = Counter(_resolve_q_subtopic(q, subs) for q in valid_qs)
        low_subs = [st for st in subs if sub_counts.get(st, 0) < args.min_per_subtopic]
        if len(valid_qs) < 15 or low_subs:
            added2 = fill_da_step(
                snum, questions, seen_hashes, tok_by_cid, used_qids,
                target_per_step=max(args.target_per_step, 15),
                min_per_subtopic=args.min_per_subtopic,
                round_tag="r2",
            )
            if added2:
                with open(QUESTIONS_PATH, "w", encoding="utf-8") as f:
                    json.dump(questions, f, indent=2, ensure_ascii=False)

    # Re-run deterministic question_type pass across newly added DA items
    for q in questions:
        if q.get("domain") == "da":
            q["question_type"] = classify_question_type(q)

    with open(QUESTIONS_PATH, "w", encoding="utf-8") as f:
        json.dump(questions, f, indent=2, ensure_ascii=False)

    write_ingestion_report(questions)
    res = build_mappings_and_tests(min_pool=12, target_pool=20, draw_count=10, min_per_subtopic=args.min_per_subtopic, track="all")
    print("[MAP] Combined SDE + DA mapping build:", res)

    with open(os.path.join(SEED_DIR, "video_tests.json"), "r", encoding="utf-8") as f:
        tests = json.load(f)
    sync_live_da_question_bank(questions, tests)

    da_tests = sorted([t for t in tests if t.get("domain") == "da"], key=lambda t: t["step_number"])
    print("\n=== DA 20-STEP SUMMARY ===")
    for t in da_tests:
        pub = "PUBLISHED" if t["is_published"] else f"UNPUBLISHED ({t.get('unpublished_reason', '')})"
        print(
            f"Step {t['step_number']:2d} | {t['test_id']} | pool={len(t['question_ids']):2d} | "
            f"draw={t['draw_count']:2d} | {pub} | subs={t['subtopic_coverage']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
