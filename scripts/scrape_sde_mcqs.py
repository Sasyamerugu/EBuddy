"""
Ethical, re-runnable, idempotent MCQ scraper & cleaning pipeline for SDE concepts.

Driven by scripts/sde_concepts.py (the 35 SDE roadmap concepts).
Sources (all permissive / clearly licensed open datasets & verified LLM gap generation):
  1. OpenDSA/OpenDSA Exercises (GitHub raw HTML, MIT)
  2. tuandunghcmut/coding-mcq-reasoning (HuggingFace Datasets Server, MIT)
  3. cais/mmlu (college_computer_science, high_school_computer_science, computer_security; MIT)
  4. gabrieljimenez/epfl-computer-science-mcqa (HuggingFace Datasets Server, CC BY 4.0)
  5. Open Trivia Database Category 18: Science: Computers (CC BY-SA 4.0)
  6. lmms-lab-encoder/CSBench_MCQ (HuggingFace Datasets Server, CC BY-NC 4.0)
  7. EBuddy Concept Assessment Bank (generated=True for thin concepts, verified via Python execution + dual-LLM blind consensus)

Removed:
  - Ebazhanov/linkedin-skill-assessments-quizzes (AGPL-3.0 / unclear upstream LinkedIn copyright)

Politeness & safety:
  - Checks robots.txt per host before requesting.
  - Rate-limits HTTP requests per host (--delay seconds).
  - Sends an explicit educational User-Agent.
  - Caches HTTP responses under .cache/mcq_scraper/ (git-ignored).
  - Never invents answers; drops unverified or non-4-option or non-shuffle-safe items.
  - Uses app.llm.client.llm_client only for missing explanations when a live LLM is configured,
    and otherwise generates a factual fallback explanation flagged explanation_generated=True.

Usage:
    python scripts/scrape_sde_mcqs.py [--refresh] [--delay 0.4] [--max-per-concept 20]
"""
import argparse
import hashlib
import json
import logging
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

import yaml

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from scripts.mcq_cleaner import (  # noqa: E402
    classify_concepts,
    compute_content_hash,
    is_near_duplicate,
    is_self_contained_stem,
    is_shuffle_safe_options,
    normalize_code_blocks,
    normalize_option_text,
    stem_tokens,
    strip_html_preserve_code,
    validate_and_normalize_mcq,
)
from scripts.sde_concepts import CONCEPT_BY_ID, SDE_CONCEPTS  # noqa: E402

logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
logger = logging.getLogger("ebuddy.mcq_scraper")

USER_AGENT = "EBuddy-OER-Scraper/1.0 (+https://github.com/Sasyamerugu/EBuddy; educational-noncommercial)"
CACHE_DIR = os.path.join(BASE_DIR, ".cache", "mcq_scraper")
OUT_DIR = os.path.join(BASE_DIR, "data", "seed", "video_tests")
REPORT_PATH = os.path.join(BASE_DIR, "docs", "video_mcq_ingestion_report.md")


class PoliteHttpClient:
    """HTTP client with robots.txt checking, per-host rate limiting, User-Agent, and disk cache."""

    def __init__(self, delay_s: float = 0.4, cache_dir: str = CACHE_DIR, refresh: bool = False):
        self.delay_s = max(0.0, delay_s)
        self.cache_dir = cache_dir
        self.refresh = refresh
        self._last_host_call: Dict[str, float] = {}
        self._robots: Dict[str, Optional[urllib.robotparser.RobotFileParser]] = {}
        os.makedirs(self.cache_dir, exist_ok=True)

    def _cache_path(self, url: str) -> str:
        key = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return os.path.join(self.cache_dir, f"{key}.cache")

    def _allowed_by_robots(self, url: str) -> bool:
        parsed = urllib.parse.urlparse(url)
        host_base = f"{parsed.scheme}://{parsed.netloc}"
        if host_base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            robots_url = f"{host_base}/robots.txt"
            try:
                req = urllib.request.Request(robots_url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=6) as resp:
                    lines = resp.read().decode("utf-8", errors="ignore").splitlines()
                rp.parse(lines)
                self._robots[host_base] = rp
            except urllib.error.HTTPError as e:
                if e.code in (404, 410):
                    self._robots[host_base] = None  # no robots.txt -> allowed
                else:
                    logger.warning("robots.txt returned HTTP %s for %s; proceeding cautiously", e.code, host_base)
                    self._robots[host_base] = None
            except Exception as e:
                logger.warning("Could not fetch robots.txt for %s (%s); skipping disallow", host_base, e)
                self._robots[host_base] = None
        rp = self._robots[host_base]
        if rp is None:
            return True
        return rp.can_fetch(USER_AGENT, url)

    def get_text(self, url: str, timeout: int = 12) -> Optional[str]:
        cpath = self._cache_path(url)
        if not self.refresh and os.path.exists(cpath):
            with open(cpath, "r", encoding="utf-8") as f:
                return f.read()

        if not self._allowed_by_robots(url):
            logger.warning("Blocked by robots.txt, skipping: %s", url)
            return None

        host = urllib.parse.urlparse(url).netloc
        last = self._last_host_call.get(host, 0.0)
        wait = self.delay_s - (time.time() - last)
        if wait > 0:
            time.sleep(wait)

        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                self._last_host_call[host] = time.time()
                text = resp.read().decode("utf-8", errors="replace")
            with open(cpath, "w", encoding="utf-8") as f:
                f.write(text)
            return text
        except Exception as e:
            self._last_host_call[host] = time.time()
            logger.warning("Fetch failed for %s: %s", url, e)
            return None

    def get_json(self, url: str, timeout: int = 12) -> Optional[Dict[str, Any]]:
        txt = self.get_text(url, timeout=timeout)
        if not txt:
            return None
        try:
            return json.loads(txt)
        except json.JSONDecodeError as e:
            logger.warning("Invalid JSON from %s: %s", url, e)
            return None


def _generate_explanation(stem: str, options: List[str], correct_idx: int, source_name: str, concept_ids: List[str]) -> Tuple[str, bool]:
    """
    Generate a concise step-by-step explanation when a verified upstream item lacks one.
    Uses app/llm/client.py when a live model is configured; otherwise writes a deterministic
    factual explanation grounded strictly in the verified answer and concept context.
    """
    correct_text = options[correct_idx]
    cname = CONCEPT_BY_ID.get(concept_ids[0], {}).get("name", "Computer Science") if concept_ids else "Computer Science"
    try:
        from app.llm.client import llm_client

        if llm_client.is_live():
            prompt = (
                f"Provide a clear, concise 2-3 sentence step-by-step explanation for this verified {cname} MCQ.\n"
                f"Question: {stem}\n"
                f"Verified Correct Answer: {correct_text}\n"
                f"Return JSON with key 'explanation'."
            )
            res = llm_client.generate(prompt, schema={"type": "object"}, purpose="explainer")
            if not (res.get("_meta") or {}).get("fallback_used"):
                exp = str(res.get("explanation") or res.get("detailed_rationale") or "").strip()
                if len(exp) >= 15:
                    return exp, True
    except Exception:
        pass

    return (
        f"Verified answer: \"{correct_text}\". This question tests {cname} fundamentals "
        f"(sourced from {source_name}). Review why the other choices do not satisfy the stated condition."
    ), True


# ---------------------------------------------------------------------------
# Source Adapters
# ---------------------------------------------------------------------------
def fetch_csbench_mcq(client: PoliteHttpClient) -> List[Dict[str, Any]]:
    """Fetch English CS MCQs from lmms-lab-encoder/CSBench_MCQ (CC BY-NC 4.0)."""
    items: List[Dict[str, Any]] = []
    base = "https://datasets-server.huggingface.co/rows?dataset=lmms-lab-encoder/CSBench_MCQ&config=default&split=mcq"
    # 1336 total rows across DSA, OS, Computer Network, Computer Organization
    for offset in range(0, 1400, 100):
        url = f"{base}&offset={offset}&length=100"
        data = client.get_json(url)
        if not data or not data.get("rows"):
            break
        for entry in data["rows"]:
            rw = entry.get("row", {})
            if rw.get("Language") != "English" or rw.get("Format") != "Multiple-choice":
                continue
            ans_letter = str(rw.get("Answer") or "").strip().upper()
            if ans_letter not in ("A", "B", "C", "D"):
                continue
            c_idx = ord(ans_letter) - ord("A")
            opts = [rw.get("A"), rw.get("B"), rw.get("C"), rw.get("D")]
            if any(not o for o in opts):
                continue
            dom = str(rw.get("Domain") or "")
            sub = str(rw.get("SubDomain") or "")
            # Filter Computer Organization to concepts relevant to SDE (bit representation, CPU/cache/memory/OS)
            hint = f"{dom} | {sub}"
            raw_exp = str(rw.get("Explanation") or "").strip()
            exp_gen = False
            if not raw_exp or raw_exp.lower() == "null":
                raw_exp = ""
                exp_gen = True
            items.append({
                "stem": str(rw.get("Question") or ""),
                "options": [str(o) for o in opts],
                "correct_index": c_idx,
                "difficulty": "easy" if rw.get("Tag") == "Knowledge" else "",
                "explanation": raw_exp,
                "explanation_generated": exp_gen,
                "source_name": "CS-Bench (PRIS-NLP)",
                "source_url": "https://huggingface.co/datasets/lmms-lab-encoder/CSBench_MCQ",
                "licence": "CC BY-NC 4.0",
                "source_hint": hint,
            })
        if len(data["rows"]) < 100:
            break
    logger.info("CSBench_MCQ fetched %d raw English MCQs", len(items))
    return items


def fetch_coding_mcq_reasoning(client: PoliteHttpClient, max_rows: int = 3600) -> List[Dict[str, Any]]:
    """Fetch 4-choice coding/CS MCQs with YAML reasoning from tuandunghcmut/coding-mcq-reasoning (MIT)."""
    items: List[Dict[str, Any]] = []
    base = "https://datasets-server.huggingface.co/rows?dataset=tuandunghcmut/coding-mcq-reasoning&config=default&split=train"
    for offset in range(0, max_rows, 100):
        url = f"{base}&offset={offset}&length=100"
        data = client.get_json(url)
        if not data or not data.get("rows"):
            break
        for entry in data["rows"]:
            rw = entry.get("row", {})
            choices = rw.get("list_choices") or []
            if len(choices) != 4:
                continue
            ans_letter = str(rw.get("answer") or "").strip().upper()
            if ans_letter not in ("A", "B", "C", "D"):
                continue
            c_idx = ord(ans_letter) - ord("A")
            # Parse YAML reasoning for step-by-step explanation
            exp_parts: List[str] = []
            yml_str = rw.get("yml_str") or ""
            if yml_str:
                try:
                    parsed = yaml.safe_load(yml_str)
                    if isinstance(parsed, dict):
                        for k in ("understanding", "reasoning", "conclusion"):
                            v = str(parsed.get(k) or "").strip()
                            if v:
                                exp_parts.append(v)
                except Exception:
                    pass
            exp = " ".join(exp_parts).strip()
            items.append({
                "stem": str(rw.get("question") or ""),
                "options": [str(o) for o in choices],
                "correct_index": c_idx,
                "difficulty": "",
                "explanation": exp,
                "explanation_generated": not bool(exp),
                "source_name": "coding-mcq-reasoning (HuggingFace)",
                "source_url": "https://huggingface.co/datasets/tuandunghcmut/coding-mcq-reasoning",
                "licence": "MIT",
                "source_hint": "",
            })
        if len(data["rows"]) < 100:
            break
    logger.info("coding-mcq-reasoning fetched %d raw 4-choice MCQs", len(items))
    return items


def fetch_mmlu_cs(client: PoliteHttpClient) -> List[Dict[str, Any]]:
    """Fetch CS subsets from cais/mmlu (MIT)."""
    items: List[Dict[str, Any]] = []
    configs = [
        ("college_computer_science", "medium", "algorithms data structures operating systems networks"),
        ("high_school_computer_science", "easy", "programming binary recursion sorting"),
        ("computer_security", "medium", "security cryptography networks authentication"),
    ]
    for cfg, default_diff, hint in configs:
        for split in ("test", "validation"):
            url = f"https://datasets-server.huggingface.co/rows?dataset=cais/mmlu&config={cfg}&split={split}&offset=0&length=100"
            data = client.get_json(url)
            if not data or not data.get("rows"):
                continue
            for entry in data["rows"]:
                rw = entry.get("row", {})
                choices = rw.get("choices") or []
                ans = rw.get("answer")
                if len(choices) != 4 or not isinstance(ans, int) or not (0 <= ans <= 3):
                    continue
                items.append({
                    "stem": str(rw.get("question") or ""),
                    "options": [str(o) for o in choices],
                    "correct_index": ans,
                    "difficulty": default_diff,
                    "explanation": "",
                    "explanation_generated": True,
                    "source_name": f"MMLU ({cfg})",
                    "source_url": f"https://huggingface.co/datasets/cais/mmlu/viewer/{cfg}",
                    "licence": "MIT",
                    "source_hint": hint,
                })
    logger.info("MMLU CS fetched %d raw MCQs", len(items))
    return items


def fetch_opentdb_cs(client: PoliteHttpClient) -> List[Dict[str, Any]]:
    """Fetch CC BY-SA 4.0 Computer Science MCQs from Open Trivia Database."""
    items: List[Dict[str, Any]] = []
    url = "https://opentdb.com/api.php?amount=50&category=18&type=multiple"
    data = client.get_json(url)
    if not data or data.get("response_code") != 0:
        return items
    for r in data.get("results", []):
        corr = str(r.get("correct_answer") or "")
        inc = [str(x) for x in (r.get("incorrect_answers") or [])]
        if not corr or len(inc) != 3:
            continue
        # Deterministic initial order based on text hash (runtime shuffles per attempt)
        all_opts = [corr] + inc
        all_opts.sort(key=lambda x: hashlib.md5(x.encode("utf-8")).hexdigest())
        c_idx = all_opts.index(corr)
        items.append({
            "stem": str(r.get("question") or ""),
            "options": all_opts,
            "correct_index": c_idx,
            "difficulty": str(r.get("difficulty") or "medium").lower(),
            "explanation": "",
            "explanation_generated": True,
            "source_name": "Open Trivia Database (Category 18: Computers)",
            "source_url": "https://opentdb.com/api.php?amount=50&category=18&type=multiple",
            "licence": "CC BY-SA 4.0",
            "source_hint": "computer science programming networks",
        })
    logger.info("OpenTDB fetched %d raw MCQs", len(items))
    return items


_OPENDSA_FOLDER_HINTS = {
    "Binary": "binary tree binary search tree bst heap priority queue huffman",
    "Sorting": "sorting quicksort mergesort heapsort insertion sort selection sort",
    "List": "linked list stack queue deque circular array",
    "Hashing": "hashing hash table collision linear probing chaining",
    "Graph": "graph bfs dfs dijkstra kruskal prim topological sort shortest path",
    "AlgAnal": "time complexity big-o asymptotic recurrence",
    "RecurTutor": "recursion recursive base case call stack",
    "Design": "algorithm data structure tree complexity design",
    "CMP": "c++ pointers memory array syntax",
    "IntroToSoftwareDesign": "object-oriented oop encapsulation inheritance polymorphism java",
    "Background": "binary recursion asymptotic logarithm",
    "Abo": "algorithm complexity data structure",
}


def _clean_opendsa_fragment(frag: str) -> str:
    s = re.sub(r"<(/?)tt\b[^>]*>", r"<\1code>", frag or "", flags=re.IGNORECASE)
    return strip_html_preserve_code(s).strip()


def fetch_opendsa_mcqs(client: PoliteHttpClient) -> List[Dict[str, Any]]:
    """Fetch MIT-licensed static Khan-format MCQs from OpenDSA/OpenDSA."""
    items: List[Dict[str, Any]] = []
    tree_url = "https://api.github.com/repos/OpenDSA/OpenDSA/git/trees/master?recursive=1"
    tree = client.get_json(tree_url)
    if not tree or not tree.get("tree"):
        return items

    mcq_paths = [
        x["path"]
        for x in tree["tree"]
        if str(x.get("path", "")).startswith("Exercises/")
        and str(x.get("path", "")).endswith(".html")
        and "MCQ" in str(x.get("path", ""))
    ]

    for rel_path in mcq_paths:
        parts = rel_path.split("/")
        folder = parts[1] if len(parts) > 2 else ""
        if folder not in _OPENDSA_FOLDER_HINTS:
            continue
        raw_url = f"https://raw.githubusercontent.com/OpenDSA/OpenDSA/master/{rel_path}"
        html_doc = client.get_text(raw_url)
        if not html_doc:
            continue

        # Skip JS/dynamic variable exercises where <var> renders at runtime
        if re.search(r"<var\b", html_doc, re.IGNORECASE) or "data-type=\"custom\"" in html_doc:
            continue

        q_m = re.search(r"<p[^>]*class=[\"'][^\"']*question[^\"']*[\"'][^>]*>(.*?)</p>", html_doc, re.DOTALL | re.IGNORECASE)
        sol_m = re.search(r"<div[^>]*class=[\"'][^\"']*solution[^\"']*[\"'][^>]*>(.*?)</div>", html_doc, re.DOTALL | re.IGNORECASE)
        ch_m = re.search(r"<ul[^>]*class=[\"'][^\"']*choices[^\"']*[\"'][^>]*>(.*?)</ul>", html_doc, re.DOTALL | re.IGNORECASE)
        if not (q_m and sol_m and ch_m):
            continue

        stem = _clean_opendsa_fragment(q_m.group(1))
        sol = normalize_option_text(_clean_opendsa_fragment(sol_m.group(1)))
        raw_distractors = re.findall(r"<li[^>]*>(.*?)</li>", ch_m.group(1), re.DOTALL | re.IGNORECASE)
        distractors: List[str] = []
        seen_o = {sol.lower()}
        for d_html in raw_distractors:
            d_txt = normalize_option_text(_clean_opendsa_fragment(d_html))
            if not d_txt or d_txt.lower() in seen_o:
                continue
            if not is_shuffle_safe_options(["placeholder1", "placeholder2", "placeholder3", d_txt]):
                continue
            seen_o.add(d_txt.lower())
            distractors.append(d_txt)
        if not sol or len(distractors) < 3:
            continue

        all_opts = [sol] + distractors[:3]
        all_opts.sort(key=lambda x: hashlib.md5(x.encode("utf-8")).hexdigest())
        c_idx = all_opts.index(sol)

        exp = ""
        hints_m = re.search(r"<div[^>]*class=[\"'][^\"']*hints[^\"']*[\"'][^>]*>(.*?)</div>", html_doc, re.DOTALL | re.IGNORECASE)
        if hints_m:
            hint_ps = re.findall(r"<p[^>]*>(.*?)</p>", hints_m.group(1), re.DOTALL | re.IGNORECASE)
            cleaned_hints = [_clean_opendsa_fragment(h) for h in hint_ps if _clean_opendsa_fragment(h)]
            exp = " ".join(cleaned_hints).strip()

        items.append({
            "stem": stem,
            "options": all_opts,
            "correct_index": c_idx,
            "difficulty": "",
            "explanation": exp,
            "explanation_generated": not bool(exp),
            "source_name": "OpenDSA (Virginia Tech)",
            "source_url": f"https://github.com/OpenDSA/OpenDSA/blob/master/{rel_path}",
            "licence": "MIT",
            "source_hint": _OPENDSA_FOLDER_HINTS[folder],
        })
    logger.info("OpenDSA fetched %d static 4-choice MCQs", len(items))
    return items


def fetch_epfl_cs_mcqa(client: PoliteHttpClient) -> List[Dict[str, Any]]:
    """Fetch university CS MCQs from gabrieljimenez/epfl-computer-science-mcqa."""
    items: List[Dict[str, Any]] = []
    base = "https://datasets-server.huggingface.co/rows?dataset=gabrieljimenez/epfl-computer-science-mcqa&config=default&split=train"
    for offset in range(0, 400, 100):
        url = f"{base}&offset={offset}&length=100"
        data = client.get_json(url)
        if not data or not data.get("rows"):
            break
        for entry in data["rows"]:
            rw = entry.get("row", {})
            choices = rw.get("choices") or []
            ans_letter = str(rw.get("answer") or "").strip().upper()
            if len(choices) != 4 or ans_letter not in ("A", "B", "C", "D"):
                continue
            stem = str(rw.get("question") or "")
            # Skip heavily LaTeX-encoded proof fragments that don't render cleanly in plain text
            if any(tok in stem for tok in ("\\mathbb", "\\begin{", "\\mathcal", "\\dots")):
                continue
            c_idx = ord(ans_letter) - ord("A")
            items.append({
                "stem": stem,
                "options": [str(o) for o in choices],
                "correct_index": c_idx,
                "difficulty": "",
                "explanation": "",
                "explanation_generated": True,
                "source_name": "EPFL CS MCQA (HuggingFace)",
                "source_url": "https://huggingface.co/datasets/gabrieljimenez/epfl-computer-science-mcqa",
                "licence": "CC BY 4.0",
                "source_hint": "computer science algorithms networks operating systems databases",
            })
        if len(data["rows"]) < 100:
            break
    logger.info("EPFL CS MCQA fetched %d raw 4-choice MCQs", len(items))
    return items


# ---------------------------------------------------------------------------
# Pipeline Orchestration (Idempotent Merge + Concept Balancing + Report)
# ---------------------------------------------------------------------------
def _load_existing_questions(path: str) -> List[Dict[str, Any]]:
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def run_ingestion(
    refresh: bool = False,
    delay_s: float = 0.4,
    max_per_concept: int = 15,
    reset: bool = False,
    use_llm: bool = True,
) -> Dict[str, Any]:
    os.makedirs(OUT_DIR, exist_ok=True)
    questions_path = os.path.join(OUT_DIR, "questions.json")
    concepts_path = os.path.join(OUT_DIR, "concepts.json")

    # Write canonical concepts.json
    concepts_out = [
        {
            "concept_id": c["concept_id"],
            "name": c["name"],
            "domain": c["domain"],
            "category": c["category"],
            "description": c["description"],
            "kb_skill_id": c["kb_skill_id"],
            "status": "draft_for_review",
        }
        for c in SDE_CONCEPTS
    ]
    with open(concepts_path, "w", encoding="utf-8") as f:
        json.dump(concepts_out, f, indent=2, ensure_ascii=False)

    existing = [] if reset else _load_existing_questions(questions_path)
    seen_hashes: Set[str] = {q["content_hash"] for q in existing}
    seen_token_sets: List[Set[str]] = [stem_tokens(q["stem"]) for q in existing]
    concept_counts: Counter = Counter()
    for q in existing:
        for cid in q.get("concept_ids", []):
            concept_counts[cid] += 1

    client = PoliteHttpClient(delay_s=delay_s, refresh=refresh)
    raw_pool: List[Dict[str, Any]] = []
    raw_pool.extend(fetch_opendsa_mcqs(client))
    raw_pool.extend(fetch_coding_mcq_reasoning(client))
    raw_pool.extend(fetch_mmlu_cs(client))
    raw_pool.extend(fetch_epfl_cs_mcqa(client))
    raw_pool.extend(fetch_opentdb_cs(client))
    raw_pool.extend(fetch_csbench_mcq(client))

    # Prefer permissive MIT/CC-BY sources with native explanations before CC BY-NC / generated explanations
    def _source_rank(r: Dict[str, Any]) -> Tuple[int, int, str]:
        lic = str(r.get("licence") or "")
        lic_rank = 0 if lic in ("MIT", "CC BY 4.0", "CC BY-SA 4.0") else 1
        exp_rank = 1 if not (r.get("explanation") or "").strip() else 0
        return (exp_rank, lic_rank, r.get("source_name", ""))

    raw_pool.sort(key=_source_rank)

    stats: Dict[str, Any] = {
        "fetched_total": len(raw_pool),
        "existing_before": len(existing),
        "inserted": 0,
        "skipped_duplicate": 0,
        "skipped_concept_cap": 0,
        "rejected": Counter(),
        "gen_stats": {},
    }

    next_seq = len(existing) + 1
    accepted: List[Dict[str, Any]] = list(existing)
    llm_calls_used = 0
    max_llm_calls = 30 if use_llm else 0

    seen_tokens_by_concept: Dict[str, List[Set[str]]] = defaultdict(list)
    for eq in existing:
        toks = stem_tokens(eq["stem"])
        for cid in eq.get("concept_ids", []):
            seen_tokens_by_concept[cid].append(toks)

    # Step 3a: Pre-filter, validate static structure, and run strict word-boundary + exclusion rules
    pre_candidates: List[Dict[str, Any]] = []
    per_concept_queued: Counter = Counter()
    for raw in raw_pool:
        stem_preview = normalize_code_blocks(raw.get("stem") or "")
        if not is_self_contained_stem(stem_preview):
            stats["rejected"]["invalid_or_image_dependent_stem"] += 1
            continue

        opts_raw = raw.get("options") or []
        cidx = raw.get("correct_index")
        if len(opts_raw) != 4 or not isinstance(cidx, int) or not (0 <= cidx <= 3):
            stats["rejected"]["not_4_options_or_invalid_answer"] += 1
            continue

        norm_opts_preview = [normalize_option_text(str(o)) for o in opts_raw]
        if not is_shuffle_safe_options(norm_opts_preview):
            stats["rejected"]["unsafe_or_duplicate_options"] += 1
            continue

        chash_preview = compute_content_hash(stem_preview, norm_opts_preview)
        if chash_preview in seen_hashes:
            stats["skipped_duplicate"] += 1
            continue

        raw_exp = normalize_code_blocks(raw.get("explanation") or "")
        cids = classify_concepts(stem_preview, raw_exp, raw.get("source_hint", ""), SDE_CONCEPTS, max_tags=2, min_score=3.0)
        if not cids:
            stats["rejected"]["no_concept_tag"] += 1
            continue

        # Queue up to 24 candidates per concept so LLM verification stays fast & well within budget
        if not any(per_concept_queued[cid] < 24 for cid in cids):
            continue
        for cid in cids:
            per_concept_queued[cid] += 1

        pre_candidates.append({
            "raw": raw,
            "stem_preview": stem_preview,
            "norm_opts_preview": norm_opts_preview,
            "cidx": cidx,
            "chash": chash_preview,
            "raw_exp": raw_exp,
            "cids": cids,
            "tokens": stem_tokens(stem_preview),
        })

    # Step 3b: Two-step batched LLM relevance verification (cached by content hash)
    from scripts.mcq_llm_pipeline import generate_verified_mcqs_for_concept, verify_candidate_tags_concurrently

    verified_scores = (
        verify_candidate_tags_concurrently(pre_candidates, min_score=0.78, batch_size=30, max_workers=2)
        if use_llm
        else {i: {cid: 0.85 for cid in it["cids"]} for i, it in enumerate(pre_candidates)}
    )

    candidates: List[Dict[str, Any]] = []
    for idx, item in enumerate(pre_candidates):
        vdict = verified_scores.get(idx) or {}
        verified_cids = [cid for cid in item["cids"] if cid in vdict]
        if not verified_cids:
            stats["rejected"]["llm_relevance_rejected"] += 1
            continue
        item["cids"] = verified_cids
        item["concept_scores"] = vdict
        candidates.append(item)

    # Multi-pass selection: pass 1 fills concepts up to 10, pass 2 fills up to max_per_concept.
    for cap in (min(10, max_per_concept), max_per_concept):
        for item in candidates:
            chash_preview = item["chash"]
            if chash_preview in seen_hashes:
                continue
            cids = item["cids"]
            if not any(concept_counts[cid] < cap for cid in cids):
                continue

            stem_preview = item["stem_preview"]
            bucket_sets: List[Set[str]] = []
            for cid in cids:
                bucket_sets.extend(seen_tokens_by_concept[cid])
            if is_near_duplicate(stem_preview, bucket_sets, threshold=0.85):
                if cap == max_per_concept:
                    stats["skipped_duplicate"] += 1
                continue

            cand = dict(item["raw"])
            cand["concept_ids"] = cids
            cand["concept_scores"] = item["concept_scores"]
            cand["verified_by"] = "rule_and_llm" if use_llm else "rule_only"
            raw_exp = item["raw_exp"]
            norm_opts_preview = item["norm_opts_preview"]
            cidx = item["cidx"]

            if not raw_exp or len(raw_exp) < 10:
                if llm_calls_used < max_llm_calls:
                    gen_exp, gen_flag = _generate_explanation(
                        stem_preview, norm_opts_preview, cidx, cand["source_name"], cids
                    )
                    llm_calls_used += 1
                else:
                    cname = CONCEPT_BY_ID.get(cids[0], {}).get("name", "Computer Science")
                    gen_exp = (
                        f"Verified answer: \"{norm_opts_preview[cidx]}\". This question tests {cname} "
                        f"(sourced from {cand['source_name']}). Review why the other choices do not satisfy the stated condition."
                    )
                    gen_flag = True
                cand["explanation"] = gen_exp
                cand["explanation_generated"] = gen_flag

            cleaned, err = validate_and_normalize_mcq(cand)
            if err:
                stats["rejected"][err] += 1
                seen_hashes.add(chash_preview)
                continue

            qid = f"MCQ_SDE_{next_seq:04d}"
            next_seq += 1
            cleaned["question_id"] = qid
            for oidx, opt in enumerate(cleaned["options"], start=1):
                opt["option_id"] = f"{qid}__OPT_{oidx}"

            accepted.append(cleaned)
            seen_hashes.add(cleaned["content_hash"])
            toks = item["tokens"]
            seen_token_sets.append(toks)
            for cid in cleaned["concept_ids"]:
                concept_counts[cid] += 1
                seen_tokens_by_concept[cid].append(toks)
            stats["inserted"] += 1

    # Step 2: Gap-driven verified LLM generation (targets 12 per teachable concept, 40/40/20 E/M/H)
    skip_gen_concepts = {"CONCEPT_SDE_INTERVIEW_PATTERNS", "CONCEPT_SDE_INTERVIEW_READINESS"}
    target_per_concept = min(12, max_per_concept)
    if use_llm:
        from concurrent.futures import ThreadPoolExecutor

        def _fill_one(c: Dict[str, Any]) -> Tuple[str, List[Dict[str, Any]], Dict[str, int]]:
            cid = c["concept_id"]
            existing_for_c = [q for q in accepted if cid in q.get("concept_ids", [])]
            cur_n = len(existing_for_c)
            if cur_n >= target_per_concept:
                return cid, [], {"generated_raw": 0, "accepted": 0}
            gap = target_per_concept - cur_n
            # Request a bounded buffer (<= 11 items per call) so output JSON never truncates
            want = min(11, gap + 3)
            have_e = sum(1 for q in existing_for_c if q["difficulty"] == "easy")
            have_m = sum(1 for q in existing_for_c if q["difficulty"] == "medium")
            have_h = sum(1 for q in existing_for_c if q["difficulty"] == "hard")
            need_e = max(1, round(target_per_concept * 0.40) - have_e)
            need_m = max(1, round(target_per_concept * 0.40) - have_m)
            need_h = max(1, round(target_per_concept * 0.20) - have_h)
            scale = want / max(1, need_e + need_m + need_h)
            e_n = max(1, round(need_e * scale))
            m_n = max(1, round(need_m * scale))
            h_n = max(1, want - e_n - m_n)
            gen_raws, gstats = generate_verified_mcqs_for_concept(
                c, e_n, m_n, h_n, [q["stem"] for q in existing_for_c]
            )
            return cid, gen_raws, gstats

        deficient = [
            c for c in SDE_CONCEPTS
            if c["concept_id"] not in skip_gen_concepts and concept_counts[c["concept_id"]] < target_per_concept
        ]
        if deficient:
            logger.info("Generating & verifying original MCQs for %d short concepts...", len(deficient))
            with ThreadPoolExecutor(max_workers=2) as pool:
                for cid, gen_raws, gstats in pool.map(_fill_one, deficient):
                    stats["gen_stats"][cid] = gstats
                    for cand in gen_raws:
                        if concept_counts[cid] >= max_per_concept:
                            break
                        cleaned, err = validate_and_normalize_mcq(cand)
                        if err:
                            stats["rejected"][err] += 1
                            continue
                        if cleaned["content_hash"] in seen_hashes or is_near_duplicate(
                            cleaned["stem"], seen_tokens_by_concept[cid], threshold=0.82
                        ):
                            stats["skipped_duplicate"] += 1
                            continue
                        qid = f"MCQ_SDE_{next_seq:04d}"
                        next_seq += 1
                        cleaned["question_id"] = qid
                        for oidx, opt in enumerate(cleaned["options"], start=1):
                            opt["option_id"] = f"{qid}__OPT_{oidx}"
                        accepted.append(cleaned)
                        seen_hashes.add(cleaned["content_hash"])
                        toks = stem_tokens(cleaned["stem"])
                        seen_token_sets.append(toks)
                        seen_tokens_by_concept[cid].append(toks)
                        concept_counts[cid] += 1
                        stats["inserted"] += 1

    with open(questions_path, "w", encoding="utf-8") as f:
        json.dump(accepted, f, indent=2, ensure_ascii=False)

    _write_ingestion_report(accepted, stats, REPORT_PATH)
    logger.info(
        "Ingestion complete: fetched=%d, inserted=%d, total_saved=%d, skipped_dup=%d, rejected=%d",
        stats["fetched_total"],
        stats["inserted"],
        len(accepted),
        stats["skipped_duplicate"],
        sum(stats["rejected"].values()),
    )
    return {"stats": stats, "total_questions": len(accepted), "concept_counts": dict(concept_counts)}


def _write_ingestion_report(questions: List[Dict[str, Any]], stats: Dict[str, Any], out_path: str) -> None:
    per_concept_diff: Dict[str, Counter] = defaultdict(Counter)
    per_concept_src: Dict[str, Counter] = defaultdict(Counter)
    per_source: Counter = Counter()
    gen_count = 0
    exp_gen_count = 0
    for q in questions:
        per_source[f"{q['source_name']} ({q['licence']})"] += 1
        if q.get("generated"):
            gen_count += 1
        if q.get("explanation_generated"):
            exp_gen_count += 1
        for cid in q.get("concept_ids", []):
            per_concept_diff[cid][q["difficulty"]] += 1
            per_concept_src[cid]["generated" if q.get("generated") else "sourced"] += 1

    lines = [
        "# SDE Video MCQ Ingestion & Verification Report",
        "",
        f"*Generated at {datetime.now(timezone.utc).isoformat(timespec='seconds')} by `scripts/scrape_sde_mcqs.py`.*",
        "",
        "## 1. Pipeline Run Summary",
        f"- **Raw questions fetched/inspected (cached permissive sources):** {stats['fetched_total']}",
        f"- **Questions existing before run:** {stats['existing_before']}",
        f"- **Newly inserted (cleaned, verified & deduplicated):** {stats['inserted']}",
        f"- **Skipped duplicates (exact hash + near-dup):** {stats['skipped_duplicate']}",
        f"- **Rejected invalid/untagged/relevance-failed:** {sum(stats['rejected'].values())}",
        f"- **Total active SDE MCQs stored:** {len(questions)} (sourced: {len(questions) - gen_count}, verified generated: {gen_count}, `explanation_generated=true`: {exp_gen_count})",
        "",
        "### Rejection Breakdown",
    ]
    for reason, cnt in sorted(stats["rejected"].items()):
        lines.append(f"- `{reason}`: {cnt}")

    lines.extend(["", "## 2. Counts by Source & Licence", "| Source (Licence) | Count |", "|---|---|"])
    for src, cnt in per_source.most_common():
        lines.append(f"| {src} | {cnt} |")

    lines.extend([
        "",
        "## 3. Counts per Concept, Difficulty & Provenance",
        "| Concept ID | Concept Name | Easy | Medium | Hard | Sourced | Generated | Total |",
        "|---|---|---|---|---|---|---|---|",
    ])
    for c in SDE_CONCEPTS:
        cid = c["concept_id"]
        d = per_concept_diff[cid]
        ps = per_concept_src[cid]
        tot = d["easy"] + d["medium"] + d["hard"]
        lines.append(
            f"| `{cid}` | {c['name']} | {d['easy']} | {d['medium']} | {d['hard']} | {ps['sourced']} | {ps['generated']} | **{tot}** |"
        )

    if stats.get("gen_stats"):
        lines.extend(["", "## 4. LLM Generation Verification Summary", "| Concept ID | Raw Generated | Rejected Shape | Rejected Exec | Rejected Blind Consensus | Accepted |", "|---|---|---|---|---|---|"])
        for cid, gs in sorted(stats["gen_stats"].items()):
            lines.append(f"| `{cid}` | {gs.get('generated_raw',0)} | {gs.get('rejected_shape',0)} | {gs.get('rejected_exec',0)} | {gs.get('rejected_blind',0)} | **{gs.get('accepted',0)}** |")

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Scrape, clean, and ingest SDE MCQs.")
    parser.add_argument("--refresh", action="store_true", help="Ignore HTTP disk cache and re-fetch.")
    parser.add_argument("--delay", type=float, default=0.35, help="Per-host delay in seconds.")
    parser.add_argument("--max-per-concept", type=int, default=15, help="Max questions per concept.")
    parser.add_argument("--reset", action="store_true", help="Rebuild questions.json from scratch.")
    parser.add_argument("--no-llm", action="store_true", help="Skip live LLM explanation enrichment.")
    args = parser.parse_args()

    run_ingestion(
        refresh=args.refresh,
        delay_s=args.delay,
        max_per_concept=args.max_per_concept,
        reset=args.reset,
        use_llm=not args.no_llm,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
