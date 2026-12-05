"""
Sub-Topic Tagging & Gap-Only Question Generation for SDE Step Pools (1..34).

1. Runs cached batched LLM tagging on data/seed/video_tests/questions.json to
   assign `sub_topic`, `language_tag` (agnostic/python/cpp/java), and filter out
   any off-topic/cross-domain items.
2. Computes exact Step x Sub-Topic coverage across Steps 1..26 and 28..34
   (Step 27 = mixed across Steps 4..26; Step 35 = intentionally unpublished).
3. Generates & verifies (Python execution + blind second-pass LLM consensus)
   ONLY the missing sub-topic / count / language-tag gaps so every technical
   step has >= 15 verified MCQs (target ~40% easy / ~40% medium / ~20% hard)
   and >= 2 verified MCQs per Excel sub-topic.
4. Rebuilds video_concept_map.json, video_tests.json, and docs/video_concept_mapping_report.md.

Usage:
    python scripts/fill_step_pools.py [--target-per-step 16] [--min-per-subtopic 2]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from typing import Any, Dict, List, Set, Tuple

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app.llm.client import llm_client  # noqa: E402
from scripts.map_videos_to_concepts import (  # noqa: E402
    _is_question_valid_for_step,
    build_mappings_and_tests,
)
from scripts.mcq_cleaner import (  # noqa: E402
    is_near_duplicate,
    stem_tokens,
    validate_and_normalize_mcq,
)
from scripts.mcq_llm_pipeline import (  # noqa: E402
    generate_targeted_gap_mcqs,
    tag_subtopics_batched,
)
from scripts.sde_concepts import (  # noqa: E402
    CONCEPT_BY_ID,
    STEP_CHECKPOINT_STYLES,
    STEP_SUBTOPICS,
    STEP_TO_CONCEPTS,
)

SEED_DIR = os.path.join(BASE_DIR, "data", "seed", "video_tests")
QUESTIONS_PATH = os.path.join(SEED_DIR, "questions.json")


def _next_diff_choice(curr_diff_counts: Counter, total_target: int) -> str:
    """Pick difficulty that best nudges step pool toward ~40% easy / ~40% medium / ~20% hard."""
    targets = {
        "easy": max(1, round(total_target * 0.40)),
        "medium": max(1, round(total_target * 0.40)),
        "hard": max(1, total_target - 2 * max(1, round(total_target * 0.40))),
    }
    deficits = [(targets[d] - curr_diff_counts.get(d, 0), d) for d in ("easy", "medium", "hard")]
    deficits.sort(reverse=True)
    return deficits[0][1]


def _compute_step_valid_qs(questions: List[Dict[str, Any]], step_num: int) -> List[Dict[str, Any]]:
    cids = STEP_TO_CONCEPTS.get(step_num, [])
    if not cids:
        return []
    cid = cids[0]
    return [
        q for q in questions
        if cid in (q.get("concept_ids") or []) and _is_question_valid_for_step(q, step_num, cid)
    ]


def _append_verified_items(
    verified_raw: List[Dict[str, Any]],
    questions: List[Dict[str, Any]],
    seen_hashes: Set[str],
    existing_tok_by_cid: Dict[str, List[Set[str]]],
    used_qids: Set[str],
    *,
    id_prefix: str = "MCQ_SDE_G_",
) -> int:
    added = 0
    for raw in verified_raw:
        norm, reason = validate_and_normalize_mcq(raw)
        if not norm:
            continue
        chash = norm["content_hash"]
        if chash in seen_hashes:
            continue
        cid = norm["concept_ids"][0]
        if is_near_duplicate(norm["stem"], existing_tok_by_cid[cid], threshold=0.78):
            continue

        qid = f"{id_prefix}{chash[:8].upper()}"
        suffix = 1
        while qid in used_qids:
            suffix += 1
            qid = f"{id_prefix}{chash[:7].upper()}{suffix}"

        norm["question_id"] = qid
        norm["sub_topic"] = raw.get("sub_topic")
        norm["language_tag"] = raw.get("language_tag") or "agnostic"
        if raw.get("question_type") in ("conceptual", "applied", "unknown"):
            norm["question_type"] = raw["question_type"]
        norm["is_active"] = True
        for idx, opt in enumerate(norm["options"], start=1):
            opt["option_id"] = f"{qid}__OPT_{idx}"

        seen_hashes.add(chash)
        existing_tok_by_cid[cid].append(stem_tokens(norm["stem"]))
        used_qids.add(qid)
        questions.append(norm)
        added += 1
    return added


def fill_gaps_for_step(
    step_num: int,
    questions: List[Dict[str, Any]],
    seen_hashes: Set[str],
    existing_tok_by_cid: Dict[str, List[Set[str]]],
    used_qids: Set[str],
    *,
    target_per_step: int,
    min_per_subtopic: int,
    round_tag: str,
) -> Dict[str, Any]:
    cid = STEP_TO_CONCEPTS[step_num][0]
    concept = CONCEPT_BY_ID[cid]
    subs = STEP_SUBTOPICS[step_num]
    valid_qs = _compute_step_valid_qs(questions, step_num)

    sub_counts = Counter(q.get("sub_topic") or "" for q in valid_qs)
    diff_counts = Counter(q.get("difficulty") or "medium" for q in valid_qs)

    # Special case Step 1: ensure both Python+agnostic (>=12) and Java/C+++agnostic (>=12)
    step_target = max(target_per_step, len(subs) * min_per_subtopic)
    if step_num == 1:
        step_target = max(step_target, 24)

    plan: List[Dict[str, Any]] = []
    projected_total = len(valid_qs)
    # Copy counters so our plan balances difficulty across added slots
    proj_diff = Counter(diff_counts)

    for st in subs:
        need = max(0, min_per_subtopic - sub_counts.get(st, 0))
        for _ in range(need):
            d = _next_diff_choice(proj_diff, max(step_target, projected_total + 1))
            plan.append({"sub_topic": st, "count": 1, "difficulty": d})
            proj_diff[d] += 1
            projected_total += 1

    # Top up total to step_target across sub-topics with fewest items
    if projected_total < step_target:
        proj_sub = Counter(sub_counts)
        for p in plan:
            proj_sub[p["sub_topic"]] += 1
        while projected_total < step_target:
            # Pick sub-topic with smallest current count
            st_least = min(subs, key=lambda s: (proj_sub.get(s, 0), s))
            d = _next_diff_choice(proj_diff, step_target)
            plan.append({"sub_topic": st_least, "count": 1, "difficulty": d})
            proj_sub[st_least] += 1
            proj_diff[d] += 1
            projected_total += 1

    if not plan:
        return {"step": step_num, "planned": 0, "added": 0}

    # Merge identical (sub_topic, difficulty) items cleanly
    merged_map: Dict[Tuple[str, str], int] = Counter()
    for p in plan:
        merged_map[(p["sub_topic"], p["difficulty"])] += int(p["count"])
    merged_plan = [
        {"sub_topic": st, "difficulty": d, "count": cnt}
        for (st, d), cnt in sorted(merged_map.items())
    ]

    lang_hint = ""
    if step_num == 1:
        # Check language split deficit
        py_cnt = sum(1 for q in valid_qs if (q.get("language_tag") or "agnostic") == "python")
        java_cnt = sum(1 for q in valid_qs if (q.get("language_tag") or "agnostic") in ("java", "cpp"))
        if py_cnt < java_cnt:
            lang_hint = "Generate primarily Python or language-agnostic questions (set language_tag='python' or 'agnostic')."
        else:
            lang_hint = "Generate a mix covering Java, Python, and language-agnostic fundamentals (tag language_tag accurately)."
    elif step_num == 28:
        lang_hint = "Keep OOP & LLD questions language-agnostic or Java/Python pseudocode with accurate language_tag."

    # Split into chunks of <= 10 questions so each prompt stays accurate & fast
    chunks: List[List[Dict[str, Any]]] = []
    cur_chunk: List[Dict[str, Any]] = []
    cur_cnt = 0
    for item in merged_plan:
        rem = item["count"]
        while rem > 0:
            take = min(rem, max(1, 10 - cur_cnt))
            cur_chunk.append({"sub_topic": item["sub_topic"], "difficulty": item["difficulty"], "count": take})
            cur_cnt += take
            rem -= take
            if cur_cnt >= 10:
                chunks.append(cur_chunk)
                cur_chunk = []
                cur_cnt = 0
    if cur_chunk:
        chunks.append(cur_chunk)

    existing_hints = [q["stem"] for q in valid_qs[:10]]
    total_added = 0
    for idx, ch in enumerate(chunks):
        rtag = f"{round_tag}c{idx}"
        verified_raw, stats = generate_targeted_gap_mcqs(
            step_num=step_num,
            concept=concept,
            subtopic_plan=ch,
            checkpoint_style=STEP_CHECKPOINT_STYLES.get(step_num, ""),
            language_constraint=lang_hint,
            existing_stems_hint=existing_hints,
            round_tag=rtag,
        )
        added = _append_verified_items(verified_raw, questions, seen_hashes, existing_tok_by_cid, used_qids)
        total_added += added
        existing_hints.extend(x["stem"] for x in verified_raw[:4])
        print(f"  [GEN] Step {step_num:2d} ({rtag}): planned={sum(x['count'] for x in ch)}, raw={stats['generated_raw']}, accepted={stats['accepted']}, merged={added}")

    return {"step": step_num, "planned": sum(x["count"] for x in merged_plan), "added": total_added}


def write_ingestion_report(questions: List[Dict[str, Any]], out_path: Optional[str] = None) -> None:
    """Regenerate docs/video_mcq_ingestion_report.md reflecting current bank & provenances."""
    from datetime import datetime, timezone

    target = out_path or os.path.join(BASE_DIR, "docs", "video_mcq_ingestion_report.md")
    src_lic = Counter(f"{q['source_name']} ({q['licence']})" for q in questions)
    by_c: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for q in questions:
        for cid in q.get("concept_ids", []):
            by_c[cid].append(q)
    gen_n = sum(1 for q in questions if q.get("generated"))
    exp_gen = sum(1 for q in questions if q.get("explanation_generated"))
    from scripts.da_concepts import DA_CONCEPTS
    from scripts.sde_concepts import SDE_CONCEPTS

    lines = [
        "# Video MCQ Ingestion & Verification Report (SDE & Data Analyst)",
        "",
        f"*Updated at {datetime.now(timezone.utc).isoformat(timespec='seconds')} by `scripts/fill_step_pools.py`.*",
        "",
        "## 1. Question Bank Summary",
        f"- **Total active MCQs stored:** {len(questions)} (sourced: {len(questions) - gen_n}, verified generated: {gen_n}, `explanation_generated=true`: {exp_gen})",
        "",
        "## 2. Counts by Source & Licence",
        "| Source (Licence) | Count |",
        "|---|---|",
    ]
    for k, v in src_lic.most_common():
        lines.append(f"| {k} | {v} |")

    for title, clist in (("3. SDE Counts per Concept", SDE_CONCEPTS), ("4. Data Analyst (DA) Counts per Concept", DA_CONCEPTS)):
        has_any = any(by_c.get(c["concept_id"]) for c in clist)
        if not has_any and clist is DA_CONCEPTS:
            continue
        lines.extend([
            "",
            f"## {title}",
            "| Concept ID | Concept Name | Easy | Medium | Hard | Sourced | Generated | Total |",
            "|---|---|---|---|---|---|---|---|",
        ])
        for c in clist:
            qs_c = by_c.get(c["concept_id"], [])
            e_n = sum(1 for x in qs_c if x["difficulty"] == "easy")
            m_n = sum(1 for x in qs_c if x["difficulty"] == "medium")
            h_n = sum(1 for x in qs_c if x["difficulty"] == "hard")
            s_n = sum(1 for x in qs_c if not x.get("generated"))
            g_n = sum(1 for x in qs_c if x.get("generated"))
            lines.append(f"| `{c['concept_id']}` | {c['name']} | {e_n} | {m_n} | {h_n} | {s_n} | {g_n} | **{len(qs_c)}** |")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Tag sub-topics and fill gap pools for SDE steps.")
    parser.add_argument("--target-per-step", type=int, default=16, help="Target pool size per step (15-20).")
    parser.add_argument("--min-per-subtopic", type=int, default=2, help="Minimum questions per sub-topic.")
    parser.add_argument("--tag-only", action="store_true", help="Run sub-topic tagging only without generating gaps.")
    parser.add_argument("--skip-tag", action="store_true", help="Skip sub-topic re-tagging on already-tagged questions.")
    parser.add_argument("--report-only", action="store_true", help="Only regenerate ingestion & mapping reports.")
    parser.add_argument("--steps", default="", help="Optional comma-separated step numbers to fill (e.g. 1,11,14).")
    args = parser.parse_args()

    with open(QUESTIONS_PATH, "r", encoding="utf-8-sig") as f:
        questions: List[Dict[str, Any]] = json.load(f)

    if args.report_only:
        write_ingestion_report(questions)
        res = build_mappings_and_tests(min_pool=12, target_pool=20, draw_count=10)
        print("[REPORT] Regenerated reports:", res)
        return 0

    print(f"Loaded {len(questions)} questions from {QUESTIONS_PATH}")
    haiku_ready = llm_client.is_haiku_ready()
    allow_non_haiku = os.getenv("MCQ_ALLOW_NON_HAIKU", "false").lower() in ("1", "true", "yes", "on")
    print(
        f"MCQ script LLM guard ready: {haiku_ready} "
        f"(MCQ_ALLOW_NON_HAIKU={allow_non_haiku}, "
        f"configured MCQ_LLM_MODEL={os.getenv('MCQ_LLM_MODEL', 'anthropic/claude-haiku-4-5-20251001')})"
    )

    # 1. Batched cached sub-topic + language tagging + off-topic filter
    if not args.skip_tag:
        tag_stats = tag_subtopics_batched(questions, STEP_SUBTOPICS, batch_size=24)
        print(f"[TAG] Sub-topic tagging complete: {tag_stats}")

    # Filter out deactivated off-topic items cleanly
    active_questions = [q for q in questions if q.get("is_active", True)]
    if len(active_questions) != len(questions):
        print(f"[FILTER] Removed {len(questions) - len(active_questions)} off-topic/malformed items -> {len(active_questions)} remain.")
        questions = active_questions

    if not args.tag_only:
        llm_client.script_haiku_config()
        seen_hashes: Set[str] = {q["content_hash"] for q in questions if q.get("content_hash")}
        used_qids: Set[str] = {q["question_id"] for q in questions}
        existing_tok_by_cid: Dict[str, List[Set[str]]] = defaultdict(list)
        for q in questions:
            toks = stem_tokens(q.get("stem") or "")
            for cid in q.get("concept_ids", []):
                existing_tok_by_cid[cid].append(toks)

        if args.steps.strip():
            tech_steps = [int(s.strip()) for s in args.steps.split(",") if s.strip().isdigit()]
        else:
            tech_steps = [s for s in sorted(STEP_SUBTOPICS) if s not in (27, 35)]

        # Round 1: Fill all count and sub-topic deficits
        for step_num in tech_steps:
            res_s = fill_gaps_for_step(
                step_num, questions, seen_hashes, existing_tok_by_cid, used_qids,
                target_per_step=args.target_per_step,
                min_per_subtopic=args.min_per_subtopic,
                round_tag="r1",
            )
            if res_s.get("added"):
                with open(QUESTIONS_PATH, "w", encoding="utf-8") as f:
                    json.dump(questions, f, indent=2, ensure_ascii=False)

        # Round 2: Targeted top-up if any step < 15 or any sub-topic still < min_per_subtopic (2)
        for step_num in tech_steps:
            valid_qs = _compute_step_valid_qs(questions, step_num)
            sub_counts = Counter(q.get("sub_topic") or "" for q in valid_qs)
            low_subs = [st for st in STEP_SUBTOPICS[step_num] if sub_counts.get(st, 0) < args.min_per_subtopic]
            if len(valid_qs) < 15 or low_subs:
                res_s2 = fill_gaps_for_step(
                    step_num, questions, seen_hashes, existing_tok_by_cid, used_qids,
                    target_per_step=max(args.target_per_step, 15),
                    min_per_subtopic=args.min_per_subtopic,
                    round_tag="r2",
                )
                if res_s2.get("added"):
                    with open(QUESTIONS_PATH, "w", encoding="utf-8") as f:
                        json.dump(questions, f, indent=2, ensure_ascii=False)

    with open(QUESTIONS_PATH, "w", encoding="utf-8") as f:
        json.dump(questions, f, indent=2, ensure_ascii=False)
    print(f"[SAVE] Saved {len(questions)} verified questions to {QUESTIONS_PATH}")
    write_ingestion_report(questions)

    # Rebuild step mappings, pools, and coverage report
    res = build_mappings_and_tests(min_pool=12, target_pool=20, draw_count=10)
    print("[MAP] Step pool build result:", res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
