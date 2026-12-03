"""
Deterministic Relevance Audit, License Cleanup & Permissive Open-Source Backfill.

Zero unguarded LLM calls:
1. Removes all CC BY-NC (CS-Bench) and CC BY-SA (OpenTDB) items where pools/subtopics remain safe.
2. Drops/fixes flagged mis-tagged & low-quality items (MCQ_SDE_0282, MCQ_SDE_0203, MCQ_SDE_0230,
   MCQ_SDE_0079, MCQ_SDE_0178, Step 1 palindrome/anti_shuffle/Codeforces Java blobs).
3. Ingests verified MIT-licensed MCQs from already-cached coding-mcq-reasoning & anu1436/Python_MCQ_Quiz
   for Step 1 (Syntax, Functions, OOP basics, File I/O), Step 11 (Linked Lists reversal/merge/LRU),
   Step 18 (LCA & construction), Step 22 (Topological sort), Step 29 (B+ tree & database indexing),
   and Step 30 (SQL medium/hard queries).
4. Rebuilds video_concept_map.json, video_tests.json, and reports enforcing min_per_subtopic=2.
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter, defaultdict
from typing import Any, Dict, List, Set

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import scripts.scrape_sde_mcqs as scraper  # noqa: E402
from scripts.fill_step_pools import write_ingestion_report  # noqa: E402
from scripts.map_videos_to_concepts import build_mappings_and_tests  # noqa: E402
from scripts.mcq_cleaner import (  # noqa: E402
    is_near_duplicate,
    is_shuffle_safe_options,
    stem_tokens,
    validate_and_normalize_mcq,
)
from scripts.sde_concepts import STEP_SUBTOPICS  # noqa: E402

SEED_DIR = os.path.join(BASE_DIR, "data", "seed", "video_tests")
QUESTIONS_PATH = os.path.join(SEED_DIR, "questions.json")

# Explicit removals from Relevance Audit + License Cleanup
REMOVE_COMPLETELY: Set[str] = {
    # License cleanup: CC BY-NC (CS-Bench) & CC BY-SA (OpenTDB)
    "MCQ_SDE_0255", "MCQ_SDE_0256", "MCQ_SDE_0259", "MCQ_SDE_0326",
    "MCQ_SDE_0257", "MCQ_SDE_0258", "MCQ_SDE_0327",
    # Relevance / quality audit drops
    "MCQ_SDE_0282",  # Step 29: Adj(X,Y) relational algebra (not B+ tree/indexing)
    "MCQ_SDE_0203",  # Step 33: SDK role in microservices (not scaling/load balancing)
    "MCQ_SDE_0230",  # Step 33: CPU hardware L1 write-through cache (not HLD caching/CDN)
    "MCQ_SDE_0079",  # Missing code snippet ("Consider the following code:")
    "MCQ_SDE_0178",  # Trivia ("Who coined the term Backtracking?")
    "MCQ_SDE_0124",  # Numeric palindrome problem removed from Step 1 intro
    "MCQ_SDE_0101", "MCQ_SDE_0102", "MCQ_SDE_0139", "MCQ_SDE_0245",  # Competitive Codeforces Java blobs in Step 1
    # Positional "none of the mentioned" options caught by tightened shuffle-safe check
    "MCQ_SDE_0095", "MCQ_SDE_0130", "MCQ_SDE_0197", "MCQ_SDE_0224",
    # C-syntax (#include/printf) DSA items excluded by DSA_EXCLUSIONS
    "MCQ_SDE_S_BD82DAF1", "MCQ_SDE_S_B31E2F3C", "MCQ_SDE_S_42E86E71",
}

# Clean up secondary cross-step bleed on Step 1 & keep anti_shuffle strictly on Step 5 Strings
DETACH_STEP1_ONLY: Set[str] = {
    "MCQ_SDE_0099",  # anti_shuffle belongs to Strings (Step 5), not Step 1 intro
    "MCQ_SDE_0127",  # Step 5 Strings
    "MCQ_SDE_0129",  # Step 5 Strings
    "MCQ_SDE_0075",  # Step 14 Recursion
    "MCQ_SDE_0142",  # Step 31 OS threads
    "MCQ_SDE_0312", "MCQ_SDE_0315", "MCQ_SDE_0182",  # Tagged under Step 28 OOP & SOLID
}


def _add_sourced_item(
    raw: Dict[str, Any],
    *,
    concept_id: str,
    sub_topic: str,
    language_tag: str,
    difficulty: str,
    questions: List[Dict[str, Any]],
    seen_hashes: Set[str],
    seen_toks: Dict[str, List[Set[str]]],
    used_qids: Set[str],
) -> bool:
    cand = {
        **raw,
        "concept_ids": [concept_id],
        "concept_scores": {concept_id: 1.0},
        "difficulty": difficulty,
    }
    norm, err = validate_and_normalize_mcq(cand)
    if not norm:
        return False
    ch = norm["content_hash"]
    if ch in seen_hashes:
        return False
    if is_near_duplicate(norm["stem"], seen_toks[concept_id], threshold=0.80):
        return False

    qid = f"MCQ_SDE_S_{ch[:8].upper()}"
    n = 1
    while qid in used_qids:
        n += 1
        qid = f"MCQ_SDE_S_{ch[:7].upper()}{n}"
    norm["question_id"] = qid
    norm["sub_topic"] = sub_topic
    norm["language_tag"] = language_tag
    norm["is_active"] = True
    norm["generated"] = False
    norm["verified_by"] = "open_source_curated"
    norm["verification_method"] = "source_key"
    for idx, opt in enumerate(norm["options"], start=1):
        opt["option_id"] = f"{qid}__OPT_{idx}"

    seen_hashes.add(ch)
    seen_toks[concept_id].append(stem_tokens(norm["stem"]))
    used_qids.add(qid)
    questions.append(norm)
    return True


def main() -> int:
    with open(QUESTIONS_PATH, "r", encoding="utf-8-sig") as f:
        questions: List[Dict[str, Any]] = json.load(f)

    before_n = len(questions)
    cleaned_qs: List[Dict[str, Any]] = []
    for q in questions:
        qid = q["question_id"]
        if qid in REMOVE_COMPLETELY:
            continue
        if qid in DETACH_STEP1_ONLY:
            cids = [c for c in q.get("concept_ids", []) if c != "CONCEPT_SDE_PROGRAMMING_BASICS"]
            if not cids:
                continue
            q["concept_ids"] = cids
            if isinstance(q.get("concept_scores"), dict):
                q["concept_scores"].pop("CONCEPT_SDE_PROGRAMMING_BASICS", None)
            if qid == "MCQ_SDE_0099":
                q["sub_topic"] = "String manipulation & builders"
        if qid == "MCQ_SDE_0184" or qid == "MCQ_SDE_0120":
            q["sub_topic"] = "Lowest common ancestor (LCA) & construction"
        elif qid == "MCQ_SDE_0198":
            q["concept_ids"] = ["CONCEPT_SDE_BST"]
            q["concept_scores"] = {"CONCEPT_SDE_BST": 1.0}
            q["sub_topic"] = "Balanced trees (AVL/Red-Black)"
        elif qid in ("MCQ_SDE_0201", "MCQ_SDE_0208"):
            cids = [c for c in q.get("concept_ids", []) if c != "CONCEPT_SDE_BINARY_TREES"]
            if not cids:
                continue
            q["concept_ids"] = cids
            if isinstance(q.get("concept_scores"), dict):
                q["concept_scores"].pop("CONCEPT_SDE_BINARY_TREES", None)
        cleaned_qs.append(q)

    print(f"[CLEAN] Questions {before_n} -> {len(cleaned_qs)} after license & relevance cleanup")
    questions = cleaned_qs

    seen_hashes: Set[str] = {q["content_hash"] for q in questions if q.get("content_hash")}
    used_qids: Set[str] = {q["question_id"] for q in questions}
    seen_toks: Dict[str, List[Set[str]]] = defaultdict(list)
    for q in questions:
        toks = stem_tokens(q.get("stem") or "")
        for cid in q.get("concept_ids", []):
            seen_toks[cid].append(toks)

    client = scraper.PoliteHttpClient(delay_s=0.35)
    cmr_raw = scraper.fetch_coding_mcq_reasoning(client)
    added_by_sub: Counter = Counter()

    # Helper to match & ingest specific verified items from cached coding-mcq-reasoning (MIT)
    def ingest_cmr(substr: str, concept_id: str, sub_topic: str, lang: str, diff: str, max_n: int = 1) -> int:
        cnt = 0
        sl = substr.lower()
        for it in cmr_raw:
            if sl in (it.get("stem") or "").lower():
                if not is_shuffle_safe_options(it.get("options") or []):
                    continue
                if _add_sourced_item(
                    it,
                    concept_id=concept_id,
                    sub_topic=sub_topic,
                    language_tag=lang,
                    difficulty=diff,
                    questions=questions,
                    seen_hashes=seen_hashes,
                    seen_toks=seen_toks,
                    used_qids=used_qids,
                ):
                    added_by_sub[(concept_id, sub_topic)] += 1
                    cnt += 1
                    if cnt >= max_n:
                        break
        return cnt

    # 1. Step 1 (CONCEPT_SDE_PROGRAMMING_BASICS): Python OOP basics, File I/O, Syntax, Functions
    ingest_cmr("role of the __init__ method in a subclass", "CONCEPT_SDE_PROGRAMMING_BASICS", "OOP basics", "python", "easy")
    ingest_cmr("significance of the single leading underscore", "CONCEPT_SDE_PROGRAMMING_BASICS", "OOP basics", "python", "medium")
    ingest_cmr("class Book:", "CONCEPT_SDE_PROGRAMMING_BASICS", "OOP basics", "python", "easy")
    ingest_cmr("class fruits:", "CONCEPT_SDE_PROGRAMMING_BASICS", "OOP basics", "python", "medium")
    ingest_cmr('with open("file.txt", "a")', "CONCEPT_SDE_PROGRAMMING_BASICS", "File I/O", "python", "easy")

    # Also add clean MIT anu1436/Python_MCQ_Quiz Python basics
    anu_url = "https://raw.githubusercontent.com/anu1436/Python_MCQ_Quiz/main/Python-Quiz/python_questions.json"
    anu_data = json.loads(client.get_text(anu_url) or "[]")
    anu_pick = {
        2: ("Functions & scope", "easy", "In Python, `def` introduces a function header with its parameter list and suite."),
        3: ("Syntax & control flow", "easy", "The `==` operator checks value equality, whereas `=` performs assignment."),
        5: ("Syntax & control flow", "easy", "`int` represents whole numbers without fractional parts; `float` represents real numbers with a decimal point."),
        13: ("Syntax & control flow", "easy", "`input()` reads a line of text from standard input (`sys.stdin`) and returns it as a string."),
        22: ("Functions & scope", "easy", "`import` loads external or standard library modules into the current namespace."),
        23: ("OOP basics", "easy", "`isinstance(obj, cls)` returns True when `obj` is an instance of `cls` or one of its subclasses."),
    }
    for idx, (st_name, diff, exp_txt) in anu_pick.items():
        if idx < len(anu_data):
            d = anu_data[idx]
            opts = d.get("options") or []
            ans = d.get("answer")
            if len(opts) == 4 and ans in opts and is_shuffle_safe_options(opts):
                raw_anu = {
                    "stem": d["question"],
                    "options": opts,
                    "correct_index": opts.index(ans),
                    "explanation": exp_txt,
                    "explanation_generated": True,
                    "source_name": "anu1436/Python_MCQ_Quiz (GitHub)",
                    "source_url": "https://github.com/anu1436/Python_MCQ_Quiz/blob/main/Python-Quiz/python_questions.json",
                    "licence": "MIT",
                }
                if _add_sourced_item(
                    raw_anu,
                    concept_id="CONCEPT_SDE_PROGRAMMING_BASICS",
                    sub_topic=st_name,
                    language_tag="python",
                    difficulty=diff,
                    questions=questions,
                    seen_hashes=seen_hashes,
                    seen_toks=seen_toks,
                    used_qids=used_qids,
                ):
                    added_by_sub[("CONCEPT_SDE_PROGRAMMING_BASICS", st_name)] += 1

    # 2. Step 18 (Binary Trees): LCA & construction (MIT)
    ingest_cmr("inorder and postorder of the binary tree with the given preorder", "CONCEPT_SDE_BINARY_TREES", "Lowest common ancestor (LCA) & construction", "agnostic", "medium")
    ingest_cmr("root.left = build(inStart, rootInIndex - 1", "CONCEPT_SDE_BINARY_TREES", "Lowest common ancestor (LCA) & construction", "python", "hard")
    # Also scan missing-part build(inStart...) in options
    for it in cmr_raw:
        if any("build(inStart, rootInIndex" in o for o in it.get("options", [])):
            if _add_sourced_item(
                it,
                concept_id="CONCEPT_SDE_BINARY_TREES",
                sub_topic="Lowest common ancestor (LCA) & construction",
                language_tag="python",
                difficulty="hard",
                questions=questions,
                seen_hashes=seen_hashes,
                seen_toks=seen_toks,
                used_qids=used_qids,
            ):
                added_by_sub[("CONCEPT_SDE_BINARY_TREES", "Lowest common ancestor (LCA) & construction")] += 1
                break

    # 3. Step 22 (Graphs basics & traversal): Topological sort (MIT, medium/hard -> also balances Step 22 difficulty!)
    for it in cmr_raw:
        st_l = (it.get("stem") or "").lower()
        opts_s = " ".join(it.get("options") or [])
        if "topological" in st_l and ("orderedNodes" in opts_s or "incoming_nodes" in opts_s):
            lang = "java" if "orderedNodes" in opts_s else "python"
            if _add_sourced_item(
                it,
                concept_id="CONCEPT_SDE_GRAPHS_TRAVERSAL",
                sub_topic="Topological sort",
                language_tag=lang,
                difficulty="medium" if lang == "python" else "hard",
                questions=questions,
                seen_hashes=seen_hashes,
                seen_toks=seen_toks,
                used_qids=used_qids,
            ):
                added_by_sub[("CONCEPT_SDE_GRAPHS_TRAVERSAL", "Topological sort")] += 1

    # 4. Step 29 (DBMS): B+ tree & database indexing (MIT, replaces MCQ_SDE_0282)
    bplus_specs = [
        ("Which type of index does not alter the physical order", "medium"),
        ("Which of the following is dense index?", "medium"),
        ("The order of a leaf node in a B+ tree is the maximum number", "hard"),
        ("Calculate the order of leaf(pleaf) and non leaf(p) nodes of a B+ tree", "hard"),
        ("Which of the following is FALSE about B/B+ tree", "medium"),
    ]
    for pat, diff in bplus_specs:
        ingest_cmr(pat, "CONCEPT_SDE_DBMS", "B+ tree & database indexing", "agnostic", diff)

    # 5. Step 11 (Linked Lists): Reversal / merge / LRU skew fixes (MIT)
    ll_added = 0
    for it in cmr_raw:
        if ll_added >= 3:
            break
        st_l = (it.get("stem") or "").lower()
        if "given a code snippet below" in st_l:
            continue
        if "linked list" in st_l and any(w in st_l for w in ("reverse", "merge two sorted", "cycle", "middle")):
            sub = "Merging lists & LRU cache" if "merge" in st_l else "Reversal & fast-slow pointers"
            if _add_sourced_item(
                it,
                concept_id="CONCEPT_SDE_LINKED_LISTS",
                sub_topic=sub,
                language_tag="python",
                difficulty="medium",
                questions=questions,
                seen_hashes=seen_hashes,
                seen_toks=seen_toks,
                used_qids=used_qids,
            ):
                added_by_sub[("CONCEPT_SDE_LINKED_LISTS", sub)] += 1
                ll_added += 1

    # 6. Step 30 (SQL): Subqueries / HAVING medium-hard SQL queries (MIT)
    sql_specs = [
        ("Write an SQL query to retrieve the names of employees who joined in the year 2021", "SQL joins & GROUP BY", "medium"),
        ("An SQL query can contain a HAVING clause even if it does not have a GROUP BY", "Subqueries, CTEs & query optimisation", "hard"),
        ("Which SQL JOIN type returns only the rows that have matching values", "SQL joins & GROUP BY", "medium"),
    ]
    for pat, st_name, diff in sql_specs:
        ingest_cmr(pat, "CONCEPT_SDE_SQL", st_name, "agnostic", diff)

    # 7. Step 32 (DNS & sockets): MIT dns.resolve4() question from coding-mcq-reasoning
    ingest_cmr("Which DNS protocol is used to resolve the IPv4 address", "CONCEPT_SDE_NETWORKS", "DNS & sockets", "agnostic", "medium")

    # 8. Cheap difficulty-skew fixes from cached MIT coding-mcq-reasoning:
    # Step 6 Hashing (reduce >60% easy skew by adding medium/hard collision/hashing math)
    ingest_cmr("hash table of size seven, with starting index zero", "CONCEPT_SDE_HASHING", "Collision handling (chaining/probing)", "agnostic", "medium")
    ingest_cmr("keys 12, 18, 13, 2, 3, 23, 5 and 15 are inserted", "CONCEPT_SDE_HASHING", "Collision handling (chaining/probing)", "agnostic", "hard")
    ingest_cmr("hash function that distributes keys uniformly. The hash table size is 20", "CONCEPT_SDE_HASHING", "Hash functions & load factor", "agnostic", "hard")

    # Step 3 Complexity analysis (reduce >60% hard skew by adding medium loop Big-O without C_SYNTAX_MARKERS)
    ingest_cmr("void fun(int n, int arr[])", "CONCEPT_SDE_COMPLEXITY_ANALYSIS", "Analysing loops & code snippets", "cpp", "medium")
    ingest_cmr("two Balanced binary search trees, B1 having n elements", "CONCEPT_SDE_COMPLEXITY_ANALYSIS", "Analysing loops & code snippets", "agnostic", "easy")

    # Step 16 Bit manipulation (reduce >60% hard skew by adding medium XOR item without C_SYNTAX_MARKERS)
    ingest_cmr("list of 5 integers and these integers are in the range from 1 to 6", "CONCEPT_SDE_BIT_MANIPULATION", "XOR tricks", "agnostic", "medium")

    with open(QUESTIONS_PATH, "w", encoding="utf-8") as f:
        # Stamp explicit MIT copyright holders on every MIT-sourced item
        _HOLDERS = {
            "OpenDSA (Virginia Tech)": "Copyright (c) 2011-2025 - Ville Karavirta and Cliff Shaffer",
            "coding-mcq-reasoning (HuggingFace)": "tuandunghcmut (HuggingFace dataset coding-mcq-reasoning contributors)",
            "anu1436/Python_MCQ_Quiz (GitHub)": "Copyright (c) 2023 anu1436",
        }
        for q in questions:
            if q.get("licence") == "MIT" and not q.get("copyright_holder"):
                q["copyright_holder"] = _HOLDERS.get(q.get("source_name", ""), q.get("source_name", ""))
        json.dump(questions, f, indent=2, ensure_ascii=False)
    print("[ADD] Open-source additions:", dict(added_by_sub))

    write_ingestion_report(questions)
    res = build_mappings_and_tests(min_pool=12, target_pool=20, draw_count=10, min_per_subtopic=2)
    print("[MAP] Strict min-2 publish gate result:", res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
