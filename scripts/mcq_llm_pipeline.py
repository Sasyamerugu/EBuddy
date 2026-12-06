"""
Cached, batched LLM relevance verification and verified original MCQ generation
through EBuddy's centralized app.llm.client gateway.

Strict verification guarantees:
  1. Sourced MCQ -> Concept tags must pass both deterministic word-boundary+exclusion
     rules AND an LLM relevance score >= 0.78.
  2. Generated code/trace/complexity MCQs must pass isolated Python execution checks.
  3. All generated MCQs must achieve independent blind-solver LLM consensus (a second
     pass without the answer key must choose the exact same option).
  4. All LLM prompts/responses are cached by SHA-256 under .cache/mcq_llm/ so
     pipeline re-runs are fast, idempotent, and cost zero extra LLM calls.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app.llm.client import llm_client  # noqa: E402
from scripts.mcq_cleaner import (  # noqa: E402
    is_self_contained_stem,
    is_shuffle_safe_options,
    normalize_code_blocks,
    normalize_option_text,
)
from scripts.sde_concepts import CONCEPT_BY_ID  # noqa: E402

logger = logging.getLogger("ebuddy.mcq_llm")
LLM_CACHE_DIR = os.path.join(BASE_DIR, ".cache", "mcq_llm")
_RATE_LOCK = threading.Lock()
_LAST_LLM_CALL_T = 0.0
MIN_LLM_INTERVAL_S = 4.3  # Respect ~15 RPM free-tier ceiling without tripping 429 burst


_LEGACY_CACHE_MODELS = (
    "gemini/gemini-3.5-flash-lite",
    "gemini/gemini-flash-lite-latest",
    "gemini/gemini-3.5-flash",
)


def _paced_llm_generate(prompt: str, *, purpose: str, timeout: float = 60.0) -> Dict[str, Any]:
    """Thread-safe paced wrapper calling the configured LLM_MODEL strictly with no silent fallback."""
    global _LAST_LLM_CALL_T
    llm_client.script_llm_config()  # Fail fast if LLM_MODEL is fake/empty or credentials missing
    with _RATE_LOCK:
        now = time.monotonic()
        wait = MIN_LLM_INTERVAL_S - (now - _LAST_LLM_CALL_T)
        if wait > 0:
            time.sleep(wait)
        _LAST_LLM_CALL_T = time.monotonic()
    return llm_client.generate_strict(prompt, schema={"type": "object"}, purpose=purpose, timeout=timeout)


def _cache_get(namespace: str, payload: str) -> Optional[Dict[str, Any]]:
    """Model-independent cache lookup, falling back read-only to legacy cache filenames so existing entries stay valid."""
    os.makedirs(LLM_CACHE_DIR, exist_ok=True)
    h_agnostic = hashlib.sha256(f"{namespace}:{payload}".encode("utf-8")).hexdigest()
    path = os.path.join(LLM_CACHE_DIR, f"{namespace}_{h_agnostic}.json")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    for legacy_model in _LEGACY_CACHE_MODELS:
        h_leg = hashlib.sha256(f"{namespace}:{legacy_model}:{payload}".encode("utf-8")).hexdigest()
        leg_path = os.path.join(LLM_CACHE_DIR, f"{namespace}_{h_leg}.json")
        if os.path.exists(leg_path):
            with open(leg_path, "r", encoding="utf-8") as f:
                return json.load(f)
    return None


def _cache_put(namespace: str, payload: str, data: Dict[str, Any]) -> None:
    """Persist LLM results using a model-independent SHA-256 key."""
    os.makedirs(LLM_CACHE_DIR, exist_ok=True)
    h = hashlib.sha256(f"{namespace}:{payload}".encode("utf-8")).hexdigest()
    path = os.path.join(LLM_CACHE_DIR, f"{namespace}_{h}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Step 3b: Two-Step Batched Question -> Concept Relevance Verification
# ---------------------------------------------------------------------------
def _verify_one_batch(batch_items: List[Dict[str, Any]]) -> Dict[Tuple[int, str], Tuple[bool, float]]:
    """
    Verify a batch of (idx, stem, correct_option, concept_id) candidates.
    Checks cache per item hash first, only sends uncached items to LLM.
    """
    results: Dict[Tuple[int, str], Tuple[bool, float]] = {}
    uncached: List[Dict[str, Any]] = []

    for it in batch_items:
        cid = it["concept_id"]
        c = CONCEPT_BY_ID.get(cid, {})
        key_payload = f"{it['stem']}||{it['correct_option']}||{cid}||{c.get('description', '')}"
        cached = _cache_get("rel", key_payload)
        if cached is not None:
            results[(it["item_idx"], cid)] = (bool(cached.get("relevant")), float(cached.get("score", 0.0)))
        else:
            uncached.append({**it, "_key_payload": key_payload})

    if not uncached:
        return results
    llm_client.script_llm_config()

    prompt_rows = []
    for pos, it in enumerate(uncached):
        c = CONCEPT_BY_ID.get(it["concept_id"], {})
        prompt_rows.append({
            "id": pos,
            "concept_id": it["concept_id"],
            "concept_name": c.get("name", it["concept_id"]),
            "concept_scope": c.get("description", ""),
            "question": it["stem"][:500],
            "answer": it["correct_option"][:160],
        })

    prompt = (
        "Strictly verify whether each MCQ DIRECTLY tests the named software-engineering concept.\n"
        "Reject false keyword overlaps:\n"
        "- TCP sliding window / congestion control is Computer Networks, NOT DSA Sliding Window.\n"
        "- CSMA/CD or CSMA/CA collision is Computer Networks, NOT Hashing.\n"
        "- SQL WINDOW() / MySQL clauses are SQL, NOT DSA Sliding Window or Programming Basics.\n"
        "- C void* / printf / malloc syntax puzzles are NOT DSA Two Pointers or Tries.\n"
        "- OS device drivers / page replacement / rotational latency are OS, NOT OOP/LLD.\n"
        "- Quicksort partition is Sorting, NOT Two Pointers.\n"
        "Return ONLY JSON: {\"results\": [{\"id\": 0, \"relevant\": true, \"score\": 0.92}]}.\n"
        "Items:\n<<<" + json.dumps(prompt_rows, ensure_ascii=False) + ">>>"
    )
    resp = _paced_llm_generate(prompt, purpose="mcq_verify", timeout=45.0)
    if (resp.get("_meta") or {}).get("fallback_used"):
        logger.warning("LLM relevance verification fell back for batch of %d items", len(uncached))
        for it in uncached:
            results[(it["item_idx"], it["concept_id"])] = (False, 0.0)
        return results

    parsed_by_pos: Dict[int, Dict[str, Any]] = {}
    for row in resp.get("results") or []:
        if isinstance(row, dict) and "id" in row:
            try:
                parsed_by_pos[int(row["id"])] = row
            except Exception:
                continue

    for pos, it in enumerate(uncached):
        r = parsed_by_pos.get(pos, {})
        rel = bool(r.get("relevant", False))
        score = max(0.0, min(1.0, float(r.get("score", 0.9 if rel else 0.1))))
        cid = it["concept_id"]
        _cache_put("rel", it["_key_payload"], {"relevant": rel, "score": score})
        results[(it["item_idx"], cid)] = (rel, score)

    return results


def verify_candidate_tags_concurrently(
    candidates: List[Dict[str, Any]],
    *,
    min_score: float = 0.78,
    batch_size: int = 20,
    max_workers: int = 4,
) -> Dict[int, Dict[str, float]]:
    """
    Runs batched two-step verification across all (candidate_idx, concept_id) pairs.
    Returns mapping: candidate_idx -> {verified_concept_id: score} (only tags >= min_score).
    """
    flat_pairs: List[Dict[str, Any]] = []
    for idx, cand in enumerate(candidates):
        opts = cand["norm_opts_preview"]
        corr_opt = opts[cand["cidx"]]
        for cid in cand["cids"]:
            flat_pairs.append({
                "item_idx": idx,
                "stem": cand["stem_preview"],
                "correct_option": corr_opt,
                "concept_id": cid,
            })

    batches = [flat_pairs[i : i + batch_size] for i in range(0, len(flat_pairs), batch_size)]
    verified_map: Dict[int, Dict[str, float]] = {}

    if not batches:
        return verified_map

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = [pool.submit(_verify_one_batch, b) for b in batches]
        for fut in as_completed(futs):
            batch_res = fut.result()
            for (item_idx, cid), (rel, sc) in batch_res.items():
                if rel and sc >= min_score:
                    verified_map.setdefault(item_idx, {})[cid] = round(sc, 3)

    return verified_map


# ---------------------------------------------------------------------------
# Step 2: Gap-Driven Verified LLM Generation (Code Exec + Blind Consensus)
# ---------------------------------------------------------------------------
_UNSAFE_CODE_TOKENS = ("import os", "import sys", "import subprocess", "import socket", "urllib", "open(", "eval(", "exec(", "__import__")


def _batch_verify_python_snippets(snippets: List[Tuple[int, str]]) -> Dict[int, bool]:
    """
    Verify generated code/algorithmic assertions inside ONE isolated Python subprocess.
    Returns idx -> True iff snippet passed all assertions cleanly without unsafe operations.
    """
    if not snippets:
        return {}

    outcomes: Dict[int, bool] = {}
    safe_snippets: List[Tuple[int, str]] = []
    for idx, code in snippets:
        low = (code or "").lower()
        if not code or any(tok in low for tok in _UNSAFE_CODE_TOKENS):
            outcomes[idx] = False
        else:
            safe_snippets.append((idx, code))

    if not safe_snippets:
        return outcomes

    runner = """
import builtins, json, math, heapq, bisect, collections, itertools, functools, re, statistics, sqlite3, sys

_SAFE_MODS = {
    "math": math, "heapq": heapq, "bisect": bisect, "collections": collections,
    "itertools": itertools, "functools": functools, "re": re,
    "statistics": statistics, "sqlite3": sqlite3,
}
try:
    import numpy as np
    _SAFE_MODS["numpy"] = np
except ImportError:
    pass
try:
    import pandas as pd
    _SAFE_MODS["pandas"] = pd
except ImportError:
    pass
try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as _plt  # noqa: F401
    _SAFE_MODS["matplotlib"] = matplotlib
except ImportError:
    pass
try:
    import seaborn as sns
    _SAFE_MODS["seaborn"] = sns
except ImportError:
    pass

def _safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    root = name.split(".")[0]
    if root in _SAFE_MODS:
        return _SAFE_MODS[root]
    raise ImportError(f"Disallowed import in MCQ verifier: {name}")

payload = json.loads(sys.stdin.read())
out = {}
safe_builtins = {
    "__build_class__": builtins.__build_class__, "__import__": _safe_import, "object": object,
    "abs": abs, "all": all, "any": any, "bin": bin, "bool": bool, "chr": chr,
    "dict": dict, "divmod": divmod, "enumerate": enumerate, "filter": filter,
    "float": float, "frozenset": frozenset, "hex": hex, "int": int,
    "isinstance": isinstance, "len": len, "list": list, "map": map, "max": max,
    "min": min, "oct": oct, "ord": ord, "pow": pow, "print": lambda *a, **k: None,
    "range": range, "repr": repr, "reversed": reversed, "round": round, "set": set,
    "slice": slice, "sorted": sorted, "str": str, "sum": sum, "tuple": tuple,
    "type": type, "zip": zip, "AssertionError": AssertionError, "ValueError": ValueError,
    "IndexError": IndexError, "KeyError": KeyError, "ZeroDivisionError": ZeroDivisionError,
}
for item in payload:
    idx = item["idx"]
    code = item["code"]
    ns = {
        "__builtins__": safe_builtins,
        "__name__": "__verify__",
        "math": math, "heapq": heapq, "bisect": bisect,
        "collections": collections, "Counter": collections.Counter,
        "defaultdict": collections.defaultdict, "deque": collections.deque,
        "itertools": itertools, "functools": functools, "re": re,
    }
    try:
        exec(compile(code, "<verify>", "exec"), ns, ns)
        out[str(idx)] = True
    except Exception:
        out[str(idx)] = False
print(json.dumps(out))
"""
    inp = json.dumps([{"idx": idx, "code": c} for idx, c in safe_snippets])
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-c", runner],
            input=inp,
            text=True,
            capture_output=True,
            timeout=12,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            parsed = json.loads(proc.stdout.strip().splitlines()[-1])
            for idx, _ in safe_snippets:
                outcomes[idx] = bool(parsed.get(str(idx), False))
            return outcomes
    except Exception as exc:
        logger.warning("Batched Python verification subprocess error: %s", exc)

    for idx, _ in safe_snippets:
        outcomes[idx] = False
    return outcomes


def _blind_solve_consensus(candidates: List[Dict[str, Any]]) -> Dict[int, bool]:
    """
    Independent second LLM pass: solves each generated MCQ from stem + 4 shuffled options
    WITHOUT seeing correct_index or explanation. Passes iff blind pass picks the exact same answer.
    """
    if not candidates:
        return {}

    outcomes: Dict[int, bool] = {}
    prepared: List[Dict[str, Any]] = []
    for idx, q in enumerate(candidates):
        opts = list(q["options"])
        corr_idx = q["correct_index"]
        corr_text = opts[corr_idx]
        rng = random.Random(hashlib.sha256(q["stem"].encode("utf-8")).hexdigest())
        shuffled = list(opts)
        rng.shuffle(shuffled)
        expected_shuffled_idx = shuffled.index(corr_text)
        cache_key = f"{q['stem']}||" + "||".join(shuffled)
        cached = _cache_get("blind", cache_key)
        if cached is not None:
            outcomes[idx] = int(cached.get("chosen_index", -1)) == expected_shuffled_idx
        else:
            prepared.append({
                "idx": idx,
                "stem": q["stem"],
                "options": shuffled,
                "expected": expected_shuffled_idx,
                "cache_key": cache_key,
            })

    for start in range(0, len(prepared), 12):
        chunk = prepared[start : start + 12]
        payload = [{"id": p["idx"], "question": p["stem"], "options": p["options"]} for p in chunk]
        prompt = (
            "Solve each computer science MCQ independently and carefully. "
            "Pick the SINGLE best option index (0, 1, 2, or 3).\n"
            "Return ONLY JSON: {\"answers\": [{\"id\": 0, \"chosen_index\": 2}]}.\n"
            "Questions:\n<<<" + json.dumps(payload, ensure_ascii=False) + ">>>"
        )
        resp = _paced_llm_generate(prompt, purpose="mcq_verify", timeout=45.0)
        by_id: Dict[int, int] = {}
        if not (resp.get("_meta") or {}).get("fallback_used"):
            for row in resp.get("answers") or []:
                if isinstance(row, dict) and "id" in row and "chosen_index" in row:
                    try:
                        by_id[int(row["id"])] = int(row["chosen_index"])
                    except Exception:
                        continue
        for p in chunk:
            chosen = by_id.get(p["idx"], -1)
            if chosen in (0, 1, 2, 3):
                _cache_put("blind", p["cache_key"], {"chosen_index": chosen})
            outcomes[p["idx"]] = (chosen == p["expected"])

    return outcomes


def _generate_raw_batch_for_concept(
    concept: Dict[str, Any],
    easy_n: int,
    med_n: int,
    hard_n: int,
    existing_stems_hint: List[str],
) -> List[Dict[str, Any]]:
    """One batched LLM call per deficient concept (cached by concept + counts)."""
    cid = concept["concept_id"]
    total = easy_n + med_n + hard_n
    if total <= 0:
        return []

    cache_key = f"{cid}:{easy_n}:{med_n}:{hard_n}:{len(existing_stems_hint)}"
    cached = _cache_get("gen", cache_key)
    if cached is not None:
        return cached.get("questions") or []
    llm_client.script_llm_config()

    avoid_note = ""
    if existing_stems_hint:
        avoid_note = "Avoid duplicating these existing stems:\n- " + "\n- ".join(s[:90] for s in existing_stems_hint[:8]) + "\n"

    prompt = (
        f"Generate {total} high-quality, 100% original 4-option single-correct MCQs specifically testing:\n"
        f"Concept: {concept['name']} ({cid})\n"
        f"Scope: {concept['description']}\n"
        f"Exact difficulty split: {easy_n} easy, {med_n} medium, {hard_n} hard.\n"
        f"{avoid_note}"
        "Strict rules:\n"
        "1. Every question MUST directly test this exact concept (no cross-domain confusion).\n"
        "2. Exactly 4 distinct, shuffle-safe options (NEVER 'All of the above', 'None of the above', 'Both A and B').\n"
        "3. Exactly 1 clearly correct option (correct_index 0..3) and 3 plausible distractors.\n"
        "4. Include a clear 2-3 sentence step-by-step 'explanation'.\n"
        "5. If the question involves Python/code output, tracing, array/window simulation, or exact numerical/complexity output, "
        "set 'is_code_or_trace': true and provide concise 1-5 line self-contained 'verification_code' using Python `assert` statements that verify options[correct_index]. "
        "Keep strings valid JSON (escape newlines cleanly). For purely conceptual questions, set 'is_code_or_trace': false and 'verification_code': \"\".\n"
        "Return ONLY valid JSON: {\"questions\": [{\"stem\": \"...\", \"options\": [\"...\",\"...\",\"...\",\"...\"], "
        "\"correct_index\": 0, \"difficulty\": \"easy|medium|hard\", \"explanation\": \"...\", "
        "\"is_code_or_trace\": false, \"verification_code\": \"\"}]}"
    )
    resp = _paced_llm_generate(prompt, purpose="mcq_batch_gen", timeout=60.0)
    if (resp.get("_meta") or {}).get("fallback_used"):
        logger.warning("LLM generation fell back for %s", cid)
        return []

    qs = resp.get("questions") or []
    if not isinstance(qs, list):
        qs = []
    _cache_put("gen", cache_key, {"questions": qs})
    return qs


def generate_verified_mcqs_for_concept(
    concept: Dict[str, Any],
    easy_n: int,
    med_n: int,
    hard_n: int,
    existing_stems_hint: List[str],
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """
    Generate and rigorously verify original MCQs for a deficient concept.
    Returns (verified_raw_dicts, verification_stats).
    """
    cid = concept["concept_id"]
    raw_items = _generate_raw_batch_for_concept(concept, easy_n, med_n, hard_n, existing_stems_hint)
    stats = {"generated_raw": len(raw_items), "rejected_shape": 0, "rejected_exec": 0, "rejected_blind": 0, "accepted": 0}

    cleaned_stage: List[Dict[str, Any]] = []
    exec_snippets: List[Tuple[int, str]] = []

    for item in raw_items:
        if not isinstance(item, dict):
            stats["rejected_shape"] += 1
            continue
        stem = normalize_code_blocks(str(item.get("stem") or ""))
        opts_raw = item.get("options") or []
        cidx = item.get("correct_index")
        exp = normalize_code_blocks(str(item.get("explanation") or ""))
        if not is_self_contained_stem(stem) or len(opts_raw) != 4 or not isinstance(cidx, int) or not (0 <= cidx <= 3):
            stats["rejected_shape"] += 1
            continue
        opts = [normalize_option_text(str(o)) for o in opts_raw]
        if not is_shuffle_safe_options(opts) or len(exp) < 15:
            stats["rejected_shape"] += 1
            continue

        is_code = bool(item.get("is_code_or_trace"))
        vcode = str(item.get("verification_code") or "").strip()
        if is_code and not vcode:
            # Must verify code/trace questions by execution; drop unverified code questions
            stats["rejected_exec"] += 1
            continue

        stage_idx = len(cleaned_stage)
        cleaned_stage.append({
            "stem": stem,
            "options": opts,
            "correct_index": cidx,
            "difficulty": str(item.get("difficulty") or "medium").lower(),
            "explanation": exp,
            "explanation_generated": False,
            "is_code": is_code,
            "vcode": vcode,
        })
        if vcode:
            exec_snippets.append((stage_idx, vcode))

    # Gate 1: Isolated batched Python execution verification
    exec_results = _batch_verify_python_snippets(exec_snippets)
    post_exec: List[Dict[str, Any]] = []
    for idx, q in enumerate(cleaned_stage):
        if q["vcode"]:
            if not exec_results.get(idx, False):
                stats["rejected_exec"] += 1
                continue
            q["exec_verified"] = True
        else:
            q["exec_verified"] = False
        post_exec.append(q)

    # Gate 2: Independent blind-solver LLM consensus verification
    blind_results = _blind_solve_consensus(post_exec)
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    verified_out: List[Dict[str, Any]] = []
    for idx, q in enumerate(post_exec):
        if not blind_results.get(idx, False):
            stats["rejected_blind"] += 1
            continue
        vmethod = "python_exec+dual_llm_consensus" if q["exec_verified"] else "dual_llm_consensus"
        verified_out.append({
            "stem": q["stem"],
            "options": q["options"],
            "correct_index": q["correct_index"],
            "difficulty": q["difficulty"],
            "explanation": q["explanation"],
            "explanation_generated": False,
            "generated": True,
            "generation_model": (llm_client.script_llm_config()[0] if llm_client.is_script_ready() else llm_client.model),
            "generated_at": now_iso,
            "verification_method": vmethod,
            "verified_by": vmethod,
            "source_name": "EBuddy Concept Assessment Bank",
            "source_url": f"ebuddy://generated/sde/{cid}",
            "licence": "CC BY 4.0 (Generated)",
            "concept_ids": [cid],
            "concept_scores": {cid: 1.0},
        })
        stats["accepted"] += 1

    return verified_out, stats


# ---------------------------------------------------------------------------
# Step-Pool Rebuild: Batched Sub-Topic & Language Tagging + Targeted Gap Fill
# ---------------------------------------------------------------------------
def _best_matching_subtopic(raw_sub: str, valid_subtopics: List[str]) -> Optional[str]:
    if not valid_subtopics:
        return None
    low = (raw_sub or "").strip().lower()
    for st in valid_subtopics:
        if st.lower() == low:
            return st
    for st in valid_subtopics:
        if low and (low in st.lower() or st.lower() in low):
            return st
    return valid_subtopics[0]


def tag_subtopics_batched(
    questions: List[Dict[str, Any]],
    step_subtopics: Dict[int, List[str]],
    batch_size: int = 24,
) -> Dict[str, Any]:
    """
    Assign `sub_topic` (exact string from step_subtopics[step]), `language_tag`
    (agnostic/python/cpp/java), and verify `is_on_topic` for each existing question.
    Cached per (question_id, primary_concept, subtopics_hash) under .cache/mcq_llm/.
    """
    from scripts.sde_concepts import CONCEPT_BY_ID as _CBYID

    stats = {"total": len(questions), "cached_hits": 0, "llm_calls": 0, "deactivated_off_topic": 0}
    pending: List[Dict[str, Any]] = []

    for idx, q in enumerate(questions):
        cids = q.get("concept_ids") or []
        if not cids:
            continue
        cid = cids[0]
        cmeta = _CBYID.get(cid, {})
        steps = cmeta.get("step_numbers") or []
        if not steps:
            continue
        step = int(steps[0])
        subs = step_subtopics.get(step) or []
        if not subs:
            continue

        ckey = f"subtag2:{q['question_id']}:{cid}:{'|'.join(subs)}"
        cached = _cache_get("subtag", ckey)
        if cached is not None:
            stats["cached_hits"] += 1
            st_val = _best_matching_subtopic(cached.get("sub_topic", ""), subs)
            q["sub_topic"] = st_val
            lang = str(cached.get("language_tag") or "agnostic").lower()
            if lang not in ("agnostic", "python", "cpp", "java"):
                lang = "agnostic"
            q["language_tag"] = lang
            if cached.get("is_on_topic") is False:
                q["is_active"] = False
                stats["deactivated_off_topic"] += 1
            continue
        if q.get("sub_topic") in subs and str(q.get("language_tag") or "").lower() in ("agnostic", "python", "cpp", "java"):
            continue

        corr_opt = next((o.get("text", "") for o in q.get("options", []) if o.get("is_correct")), "")
        pending.append({
            "idx": idx,
            "question_id": q["question_id"],
            "step": step,
            "concept_id": cid,
            "concept_name": cmeta.get("name", cid),
            "subtopics": subs,
            "stem": (q.get("stem") or "")[:360],
            "correct": corr_opt[:140],
            "ckey": ckey,
        })

    if not pending:
        return stats
    llm_client.script_llm_config()

    for start in range(0, len(pending), batch_size):
        chunk = pending[start : start + batch_size]
        payload = [
            {
                "id": p["idx"],
                "step": p["step"],
                "topic": p["concept_name"],
                "allowed_subtopics": p["subtopics"],
                "stem": p["stem"],
                "correct": p["correct"],
            }
            for p in chunk
        ]
        prompt = (
            "You are auditing CS curriculum MCQs.\n"
            "For EACH item:\n"
            "1. Pick the SINGLE best `sub_topic` copied verbatim from `allowed_subtopics`.\n"
            "2. Set `language_tag` to `python`, `cpp`, `java`, or `agnostic` (use `agnostic` unless syntax/behaviour specifically tests Python, C/C++, or Java).\n"
            "3. Set `is_on_topic`: false ONLY if the question is truncated/unreadable OR completely about a different CS domain (e.g. TCP/HTTP in Hashing, OS paging in OOP, SQL in Sliding Window); true otherwise.\n"
            "Return ONLY JSON: {\"items\": [{\"id\": 0, \"sub_topic\": \"...\", \"language_tag\": \"agnostic\", \"is_on_topic\": true}]}.\n"
            "Items:\n<<<" + json.dumps(payload, ensure_ascii=False) + ">>>"
        )
        stats["llm_calls"] += 1
        resp = _paced_llm_generate(prompt, purpose="mcq_verify", timeout=60.0)
        by_id: Dict[int, Dict[str, Any]] = {}
        if not (resp.get("_meta") or {}).get("fallback_used"):
            for row in resp.get("items") or []:
                if isinstance(row, dict) and "id" in row:
                    try:
                        by_id[int(row["id"])] = row
                    except Exception:
                        continue

        for p in chunk:
            row = by_id.get(p["idx"])
            q = questions[p["idx"]]
            if row is not None:
                st_val = _best_matching_subtopic(str(row.get("sub_topic") or ""), p["subtopics"])
                lang = str(row.get("language_tag") or "agnostic").lower()
                if lang not in ("agnostic", "python", "cpp", "java"):
                    lang = "agnostic"
                on_topic = bool(row.get("is_on_topic", True))
                res_obj = {"sub_topic": st_val, "language_tag": lang, "is_on_topic": on_topic}
                _cache_put("subtag", p["ckey"], res_obj)
            else:
                # Deterministic fallback only if LLM call failed transiently; don't cache error
                st_val = p["subtopics"][0]
                lang = "agnostic"
                on_topic = True
            q["sub_topic"] = st_val
            q["language_tag"] = lang
            if not on_topic:
                q["is_active"] = False
                stats["deactivated_off_topic"] += 1

    return stats


def generate_targeted_gap_mcqs(
    step_num: int,
    concept: Dict[str, Any],
    subtopic_plan: List[Dict[str, Any]],
    *,
    checkpoint_style: str = "",
    language_constraint: str = "",
    existing_stems_hint: Optional[List[str]] = None,
    round_tag: str = "r1",
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """
    Generate and rigorously verify original MCQs for exact deficient sub-topics
    of `step_num`. Each item in `subtopic_plan` has {"sub_topic", "count", "difficulty"}.
    """
    cid = concept["concept_id"]
    total = sum(int(x["count"]) for x in subtopic_plan)
    stats = {"generated_raw": 0, "rejected_shape": 0, "rejected_exec": 0, "rejected_blind": 0, "accepted": 0}
    if total <= 0:
        return [], stats

    plan_sig = ";".join(f"{x['sub_topic']}={x['count']}:{x.get('difficulty', 'medium')}" for x in subtopic_plan)
    cache_key = f"gap:{round_tag}:step{step_num}:{cid}:{language_constraint}:{plan_sig}"
    cached = _cache_get("gapgen", cache_key)
    raw_items: Optional[List[Dict[str, Any]]] = None
    if cached is not None:
        raw_items = cached.get("questions") or []
    else:
        llm_client.script_llm_config()
        avoid_note = ""
        if existing_stems_hint:
            avoid_note = "Do NOT duplicate these existing stems:\n- " + "\n- ".join(s[:85] for s in existing_stems_hint[:10]) + "\n"
        style_note = f"Special style requirement: {checkpoint_style}\n" if checkpoint_style else ""
        lang_note = f"Language requirement: {language_constraint}\n" if language_constraint else ""
        plan_lines = "\n".join(
            f"- {x['count']} question(s) specifically covering sub-topic \"{x['sub_topic']}\" (difficulty: {x.get('difficulty', 'medium')})"
            for x in subtopic_plan
        )
        prompt = (
            f"Generate EXACTLY {total} original, high-quality 4-option single-correct {'Data Analyst' if concept.get('domain') == 'da' else 'CS interview'} MCQs for Step {step_num}: {concept['name']}.\n"
            f"Overall scope: {concept['description']}\n"
            f"Exact sub-topic & difficulty distribution required:\n{plan_lines}\n"
            f"{style_note}{lang_note}{avoid_note}"
            "Strict rules:\n"
            "1. Every question MUST clearly test the assigned `sub_topic` (copy exact sub_topic string from above).\n"
            "2. Set `language_tag` to `python`, `sql`, `cpp`, `java`, or `agnostic`.\n"
            "3. Exactly 4 distinct, shuffle-safe options (NEVER 'All of the above', 'None of the above', 'Both A and B').\n"
            "4. Exactly 1 clearly indisputable correct option (`correct_index` 0..3) and 3 plausible distractors.\n"
            "5. Include a clear 2-3 sentence `explanation` (NO leading option letter references like 'Option A is correct' — explain why the answer is right and why others fall short so option shuffling stays valid).\n"
            "6. If SQL/Python/NumPy/Pandas/statistics/complexity output can be verified in Python (using `sqlite3` `:memory:`, `numpy`, `pandas`, `statistics`, or `math`), set `is_code_or_trace`: true and include concise self-contained Python `assert` statements in `verification_code` proving `options[correct_index]`. Else set `is_code_or_trace`: false and `verification_code`: \"\".\n"
            "Do NOT output markdown code fences; return ONLY raw valid single-line escaped JSON: {\"questions\": [{\"stem\": \"...\", \"sub_topic\": \"...\", \"language_tag\": \"agnostic\", "
            "\"options\": [\"...\",\"...\",\"...\",\"...\"], \"correct_index\": 0, \"difficulty\": \"easy|medium|hard\", "
            "\"explanation\": \"...\", \"is_code_or_trace\": false, \"verification_code\": \"\"}]}"
        )
        try:
            resp = _paced_llm_generate(prompt, purpose="mcq_batch_gen", timeout=75.0)
        except json.JSONDecodeError as exc:
            logger.warning("Retrying step %s (%s) after JSONDecodeError: %s", step_num, cid, exc)
            try:
                resp = _paced_llm_generate(
                    prompt + "\nCRITICAL: Ensure ALL backslashes inside JSON strings are double-escaped (\\\\).",
                    purpose="mcq_batch_gen",
                    timeout=75.0,
                )
            except Exception as exc2:
                logger.warning("Gap generation JSON error persisted for step %s (%s): %s", step_num, cid, exc2)
                return [], stats
        if (resp.get("_meta") or {}).get("fallback_used"):
            logger.warning("Gap generation fell back for step %s (%s): %s", step_num, cid, (resp.get("_meta") or {}).get("reason"))
            return [], stats
        raw_items = resp.get("questions") or []
        if not isinstance(raw_items, list):
            raw_items = []
        _cache_put("gapgen", cache_key, {"questions": raw_items})

    valid_subs = [x["sub_topic"] for x in subtopic_plan]
    stats["generated_raw"] = len(raw_items)
    cleaned_stage: List[Dict[str, Any]] = []
    exec_snippets: List[Tuple[int, str]] = []

    for item in raw_items:
        if not isinstance(item, dict):
            stats["rejected_shape"] += 1
            continue
        stem = normalize_code_blocks(str(item.get("stem") or ""))
        opts_raw = item.get("options") or []
        cidx = item.get("correct_index")
        exp = normalize_code_blocks(str(item.get("explanation") or ""))
        if not is_self_contained_stem(stem) or len(opts_raw) != 4 or not isinstance(cidx, int) or not (0 <= cidx <= 3):
            stats["rejected_shape"] += 1
            continue
        opts = [normalize_option_text(str(o)) for o in opts_raw]
        if not is_shuffle_safe_options(opts) or len(exp) < 15:
            stats["rejected_shape"] += 1
            continue
        is_code = bool(item.get("is_code_or_trace"))
        vcode = str(item.get("verification_code") or "").strip()
        if is_code and not vcode:
            stats["rejected_exec"] += 1
            continue

        st_val = _best_matching_subtopic(str(item.get("sub_topic") or ""), valid_subs)
        lang = str(item.get("language_tag") or "agnostic").lower()
        if lang not in ("agnostic", "python", "sql", "cpp", "java"):
            lang = "agnostic"

        stage_idx = len(cleaned_stage)
        cleaned_stage.append({
            "stem": stem,
            "options": opts,
            "correct_index": cidx,
            "difficulty": str(item.get("difficulty") or "medium").lower(),
            "explanation": exp,
            "explanation_generated": False,
            "sub_topic": st_val,
            "language_tag": lang,
            "is_code": is_code,
            "vcode": vcode,
        })
        if vcode:
            exec_snippets.append((stage_idx, vcode))

    exec_results = _batch_verify_python_snippets(exec_snippets)
    post_exec: List[Dict[str, Any]] = []
    for idx, q in enumerate(cleaned_stage):
        if q["vcode"]:
            if not exec_results.get(idx, False):
                stats["rejected_exec"] += 1
                continue
            q["exec_verified"] = True
        else:
            q["exec_verified"] = False
        post_exec.append(q)

    blind_results = _blind_solve_consensus(post_exec)
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    verified_out: List[Dict[str, Any]] = []
    domain_tag = concept.get("domain", "sde")
    gen_model = (llm_client.script_llm_config()[0] if llm_client.is_script_ready() else llm_client.model)
    vmethod_prefix = "sql_sqlite_exec" if (concept.get("concept_group") == "da_sql") else "python_exec"
    for idx, q in enumerate(post_exec):
        if not blind_results.get(idx, False):
            stats["rejected_blind"] += 1
            continue
        vmethod = f"{vmethod_prefix}+dual_llm_consensus" if q["exec_verified"] else "dual_llm_consensus"
        verified_out.append({
            "domain": domain_tag,
            "stem": q["stem"],
            "options": q["options"],
            "correct_index": q["correct_index"],
            "difficulty": q["difficulty"],
            "explanation": q["explanation"],
            "explanation_generated": False,
            "sub_topic": q["sub_topic"],
            "language_tag": q["language_tag"],
            "generated": True,
            "generation_model": gen_model,
            "generated_at": now_iso,
            "verification_method": vmethod,
            "verified_by": vmethod,
            "source_name": "EBuddy Concept Assessment Bank",
            "source_url": f"ebuddy://generated/{domain_tag}/{cid}",
            "licence": "CC BY 4.0 (Generated)",
            "concept_ids": [cid],
            "concept_scores": {cid: 1.0},
        })
        stats["accepted"] += 1

    return verified_out, stats
