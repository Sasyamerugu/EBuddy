"""
Video <-> Concept Mapping & Per-Video Test Builder (SDE Scope).

Reads:
  - sde/output/curriculum/02_phase_learning_content.csv (105 SDE video playlists)
  - data/seed/video_tests/questions.json (cleaned & tagged MCQs)
  - data/seed/video_tests/video_concept_overrides.json (optional human edits)

Produces:
  - data/seed/video_tests/video_concept_map.json
  - data/seed/video_tests/video_tests.json
  - docs/video_concept_mapping_report.md (coverage & low-confidence audit)

Usage:
    python scripts/map_videos_to_concepts.py [--min-questions 8] [--max-questions 12] [--low-conf 0.80]
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from scripts.mcq_cleaner import has_cross_domain_marker  # noqa: E402
from scripts.sde_concepts import (  # noqa: E402
    CONCEPT_BY_ID,
    C_SYNTAX_MARKERS,
    DSA_EXCLUSIONS,
    SDE_CONCEPTS,
    STEP_TO_CONCEPTS,
)

SDE_CONTENT_CSV = os.path.join(BASE_DIR, "sde", "output", "curriculum", "02_phase_learning_content.csv")
SEED_DIR = os.path.join(BASE_DIR, "data", "seed", "video_tests")
REPORT_PATH = os.path.join(BASE_DIR, "docs", "video_concept_mapping_report.md")


def _load_sde_videos(csv_path: str = SDE_CONTENT_CSV) -> List[Dict[str, Any]]:
    videos: List[Dict[str, Any]] = []
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            url = (row.get("url") or "").strip()
            if not url:
                continue
            step = int(float(row["step_number"]))
            tier = (row.get("tier") or "A").strip()
            vid = f"SDE-R{step:02d}{tier}"
            videos.append({
                "video_id": vid,
                "video_source": "track_resource",
                "step_number": step,
                "phase_id": (row.get("phase_id") or "").strip(),
                "topic_skill": (row.get("topic_skill") or "").strip(),
                "what_to_learn": (row.get("what_to_learn") or "").strip(),
                "key_concepts": (row.get("key_concepts_and_skills_derived") or "").strip(),
                "tier": tier,
                "tier_meaning": (row.get("tier_meaning") or "").strip(),
                "resource_title": (row.get("resource_title") or "").strip(),
                "creator": (row.get("creator") or "").strip(),
                "url": url,
                "link_type": (row.get("link_type") or "").strip(),
                "link_verified": (row.get("link_verified") or "").strip().upper() == "TRUE",
                "notes": (row.get("notes") or "").strip(),
            })
    return videos


def _keyword_score(text: str, keywords: List[str]) -> float:
    t = text.lower()
    hits = 0
    for kw in keywords:
        kw_l = kw.lower()
        if re.fullmatch(r"[a-z0-9 ]+", kw_l):
            if re.search(r"\b" + re.escape(kw_l) + r"\b", t):
                hits += 1
        elif kw_l in t:
            hits += 1
    return min(1.0, hits / max(2.0, min(6.0, len(keywords) * 0.4)))


def map_single_video(video: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Deterministically map one SDE video to its audited canonical concept(s)
    without adding spurious secondary keyword bleed.
    Note: Broad playlists / career videos (Step 27A/C, Step 35) are intentionally
    left unmapped ([] via overrides) rather than padded with unrelated concepts.
    """
    step = video["step_number"]
    if step in (27, 35):
        # Broad/career steps require explicit human override (e.g. SDE-R27B -> SLIDING_WINDOW)
        return []

    meta_text = " ".join([
        video["topic_skill"],
        video["what_to_learn"],
        video["key_concepts"],
        video["resource_title"],
    ])
    primary_cids = STEP_TO_CONCEPTS.get(step, [])
    is_search_link = "search_query=" in video["url"] or "not verified" in video["link_type"].lower()

    mappings: List[Dict[str, Any]] = []
    for cid in primary_cids:
        c = CONCEPT_BY_ID[cid]
        kw_s = _keyword_score(meta_text, c["keywords"])
        base = 0.84 + 0.14 * kw_s
        if is_search_link:
            base -= 0.04
        conf = round(max(0.80, min(0.98, base)), 3)
        mappings.append({
            "video_id": video["video_id"],
            "video_source": "track_resource",
            "concept_id": cid,
            "confidence": conf,
            "verified": True,
            "mapping_method": "step_curriculum_audit",
            "notes": f"Step {step} ({video['topic_skill']}); tier {video['tier']}",
        })
    return mappings


def _select_balanced_questions(
    candidate_qs: List[Dict[str, Any]],
    video_id: str,
    target_count: int = 10,
) -> List[Dict[str, Any]]:
    """
    Select up to target_count relevant questions for a video with a balanced
    mix of easy/medium/hard difficulties and native explanations preferred.
    Deterministic per video_id.
    """
    if len(candidate_qs) <= target_count:
        return list(candidate_qs)

    by_diff: Dict[str, List[Dict[str, Any]]] = {"easy": [], "medium": [], "hard": []}
    for q in candidate_qs:
        d = q.get("difficulty", "medium")
        by_diff.setdefault(d, []).append(q)

    # Sort each bucket deterministically with video-specific tie-breaker so Tier A/B/C vary slightly
    for d, lst in by_diff.items():
        lst.sort(
            key=lambda q: (
                1 if q.get("explanation_generated") else 0,
                hashlib.sha256(f"{video_id}:{q['question_id']}".encode("utf-8")).hexdigest(),
            )
        )

    # Target ~40% easy, ~40% medium, ~20% hard
    quotas = {
        "easy": max(1, round(target_count * 0.4)),
        "medium": max(1, round(target_count * 0.4)),
        "hard": max(1, target_count - max(1, round(target_count * 0.4)) - max(1, round(target_count * 0.4))),
    }
    picked: List[Dict[str, Any]] = []
    picked_ids = set()

    for d in ("easy", "medium", "hard"):
        for q in by_diff[d][: quotas[d]]:
            if q["question_id"] not in picked_ids:
                picked.append(q)
                picked_ids.add(q["question_id"])

    if len(picked) < target_count:
        remaining = [q for q in candidate_qs if q["question_id"] not in picked_ids]
        remaining.sort(
            key=lambda q: (
                1 if q.get("explanation_generated") else 0,
                hashlib.sha256(f"{video_id}:{q['question_id']}".encode("utf-8")).hexdigest(),
            )
        )
        for q in remaining:
            if len(picked) >= target_count:
                break
            picked.append(q)
            picked_ids.add(q["question_id"])

    return picked


def build_mappings_and_tests(
    min_questions: int = 8,
    max_questions: int = 12,
    low_conf_threshold: float = 0.80,
    seed_dir: str = SEED_DIR,
    csv_path: str = SDE_CONTENT_CSV,
    report_path: str = REPORT_PATH,
) -> Dict[str, Any]:
    videos = _load_sde_videos(csv_path)
    q_path = os.path.join(seed_dir, "questions.json")
    if not os.path.exists(q_path):
        raise FileNotFoundError(f"Questions file not found: {q_path}. Run scripts/scrape_sde_mcqs.py first.")
    with open(q_path, "r", encoding="utf-8") as f:
        questions = json.load(f)

    overrides_path = os.path.join(seed_dir, "video_concept_overrides.json")
    overrides: Dict[str, List[Dict[str, Any]]] = {}
    if os.path.exists(overrides_path):
        with open(overrides_path, "r", encoding="utf-8") as f:
            overrides = json.load(f)

    # Index questions by concept_id
    qs_by_concept: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for q in questions:
        for cid in q.get("concept_ids", []):
            qs_by_concept[cid].append(q)

    all_mappings: List[Dict[str, Any]] = []
    all_tests: List[Dict[str, Any]] = []
    low_conf_rows: List[Dict[str, Any]] = []
    under_min_videos: List[Dict[str, Any]] = []

    def _is_question_allowed_for_video(q: Dict[str, Any], video: Dict[str, Any], mapped_cids: List[str]) -> bool:
        vid = video["video_id"]
        text = f"{q.get('stem', '')}\n{q.get('explanation', '')}"
        # Language coherence for Step 1 videos
        if vid == "SDE-R01A":  # Python for Beginners
            if has_cross_domain_marker(text, C_SYNTAX_MARKERS + ["std::", "c++", "public static void main"]):
                return False
        elif vid == "SDE-R01C":  # Java + DSA
            if has_cross_domain_marker(text, C_SYNTAX_MARKERS + ["std::", "python", "list comprehension", "def __init__"]):
                return False
        # Strict cross-domain exclusion if every mapped concept is a DSA concept
        if mapped_cids and all(CONCEPT_BY_ID.get(c, {}).get("concept_group") == "dsa" for c in mapped_cids):
            if has_cross_domain_marker(text, DSA_EXCLUSIONS) is not None:
                return False
        return True

    for v in videos:
        vid = v["video_id"]
        if vid in overrides:
            v_maps = overrides[vid]
        else:
            v_maps = map_single_video(v)
        all_mappings.extend(v_maps)

        for m in v_maps:
            if float(m["confidence"]) < low_conf_threshold:
                low_conf_rows.append({**m, "video_title": v["resource_title"], "topic_skill": v["topic_skill"]})

        mapped_cids = [m["concept_id"] for m in v_maps]
        # Pool ONLY verified relevant questions from mapped concepts (relevance_score >= 0.78)
        pool_map: Dict[str, Dict[str, Any]] = {}
        for m in sorted(v_maps, key=lambda x: -float(x["confidence"])):
            cid = m["concept_id"]
            for q in qs_by_concept.get(cid, []):
                rscore = float((q.get("concept_scores") or {}).get(cid, 1.0))
                if rscore < 0.78:
                    continue
                if not _is_question_allowed_for_video(q, v, mapped_cids):
                    continue
                pool_map.setdefault(q["question_id"], q)
        pool = list(pool_map.values())
        selected = _select_balanced_questions(pool, vid, target_count=max_questions) if v_maps else []

        unpublished_reason: Optional[str] = None
        if not v_maps:
            is_pub = False
            unpublished_reason = "No single focused concept (broad playlist / mock interview / career advice — not padded)."
        elif len(selected) < min_questions:
            is_pub = False
            unpublished_reason = f"Only {len(selected)} verified relevant questions (< {min_questions} minimum required)."
        else:
            is_pub = True

        if not is_pub:
            under_min_videos.append({
                "video_id": vid,
                "title": v["resource_title"],
                "topic_skill": v["topic_skill"],
                "mapped_concepts": mapped_cids,
                "question_count": len(selected),
                "reason": unpublished_reason,
            })

        diff_counts = Counter(q["difficulty"] for q in selected)
        all_tests.append({
            "test_id": f"VTEST_{vid}",
            "video_id": vid,
            "video_source": "track_resource",
            "domain": "sde",
            "title": f"{v['topic_skill']} — Practice Quiz ({v['resource_title']})",
            "description": f"Concept-aligned MCQ check for {v['topic_skill']}: {v['what_to_learn']}",
            "time_limit_seconds": max(300, len(selected) * 60) if selected else 600,
            "pass_percentage": 70.0,
            "is_published": is_pub,
            "unpublished_reason": unpublished_reason,
            "question_ids": [q["question_id"] for q in selected],
            "difficulty_breakdown": dict(diff_counts),
        })

    with open(os.path.join(seed_dir, "video_concept_map.json"), "w", encoding="utf-8") as f:
        json.dump(all_mappings, f, indent=2, ensure_ascii=False)
    with open(os.path.join(seed_dir, "video_tests.json"), "w", encoding="utf-8") as f:
        json.dump(all_tests, f, indent=2, ensure_ascii=False)

    q_by_id = {q["question_id"]: q for q in questions}
    _write_mapping_report(
        videos, all_mappings, all_tests, q_by_id, low_conf_rows, under_min_videos, min_questions, low_conf_threshold, report_path
    )
    return {
        "videos": len(videos),
        "mappings": len(all_mappings),
        "tests": len(all_tests),
        "published_tests": sum(1 for t in all_tests if t["is_published"]),
        "low_confidence_mappings": len(low_conf_rows),
        "under_minimum_videos": len(under_min_videos),
    }


def _write_mapping_report(
    videos: List[Dict[str, Any]],
    mappings: List[Dict[str, Any]],
    tests: List[Dict[str, Any]],
    q_by_id: Dict[str, Dict[str, Any]],
    low_conf: List[Dict[str, Any]],
    under_min: List[Dict[str, Any]],
    min_q: int,
    low_conf_thr: float,
    out_path: str,
) -> None:
    lines = [
        "# Video <-> Concept Mapping & Test Coverage Report (SDE)",
        "",
        f"*Generated at {datetime.now(timezone.utc).isoformat(timespec='seconds')} by `scripts/map_videos_to_concepts.py`.*",
        "",
        "## 1. Summary",
        f"- **Total SDE videos mapped:** {len(videos)}",
        f"- **Total video-concept links:** {len(mappings)}",
        f"- **Per-video tests generated:** {len(tests)} (published: {sum(1 for t in tests if t['is_published'])}, unpublished: {sum(1 for t in tests if not t['is_published'])})",
        f"- **Minimum questions threshold:** {min_q}",
        f"- **Unpublished / flagged videos:** {len(under_min)}",
        f"- **Low-confidence mappings (< {low_conf_thr:.2f}) flagged for review:** {len(low_conf)}",
        "",
        "## 2. Unpublished Videos & Reasons",
    ]
    if not under_min:
        lines.append(f"- None: all {len(videos)} SDE videos published cleanly.")
    else:
        lines.append("| Video ID | Video Title | Mapped Concepts | Questions | Reason |")
        lines.append("|---|---|---|---|---|")
        for u in under_min:
            cstr = ", ".join(u["mapped_concepts"]) if u["mapped_concepts"] else "*(none — unmapped)*"
            lines.append(f"| `{u['video_id']}` | {u['title']} | {cstr} | {u['question_count']} | {u.get('reason', '')} |")

    lines.extend(["", f"## 3. Low-Confidence Mappings (< {low_conf_thr:.2f}) for Review"])
    if not low_conf:
        lines.append("- None: all mappings meet confidence threshold.")
    else:
        lines.append("| Video ID | Video Title | Concept ID | Confidence | Method |")
        lines.append("|---|---|---|---|---|")
        for r in low_conf:
            lines.append(f"| `{r['video_id']}` | {r['video_title']} | `{r['concept_id']}` | {r['confidence']:.3f} | {r['mapping_method']} |")

    lines.extend([
        "",
        "## 4. Published Video Tests & 3 Sample Stems Each",
        "| Video ID | Video Title | Concepts | Qs (E/M/H) | 3 Sample Question Stems |",
        "|---|---|---|---|---|",
    ])
    maps_by_vid: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for m in mappings:
        maps_by_vid[m["video_id"]].append(m)
    vid_titles = {v["video_id"]: v["resource_title"] for v in videos}
    for t in tests:
        if not t["is_published"]:
            continue
        vid = t["video_id"]
        cids = ", ".join(f"`{m['concept_id']}` ({m['confidence']:.2f})" for m in maps_by_vid[vid]) or "*(none)*"
        db = t.get("difficulty_breakdown", {})
        q_str = f"{len(t['question_ids'])} ({db.get('easy',0)}/{db.get('medium',0)}/{db.get('hard',0)})"
        stems = []
        for qid in t["question_ids"][:3]:
            s = (q_by_id.get(qid, {}).get("stem") or "").replace("\n", " ").replace("|", "/").strip()
            if len(s) > 105:
                s = s[:102] + "..."
            stems.append(f"`{qid}`: {s}")
        lines.append(f"| `{vid}` | {vid_titles.get(vid, '')} | {cids} | {q_str} | {'<br>'.join(stems)} |")

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Map SDE videos to concepts and build per-video MCQ tests.")
    parser.add_argument("--min-questions", type=int, default=8, help="Minimum required questions per video test.")
    parser.add_argument("--max-questions", type=int, default=12, help="Target questions per video test.")
    parser.add_argument("--low-conf", type=float, default=0.80, help="Confidence threshold below which mappings are flagged.")
    args = parser.parse_args()

    res = build_mappings_and_tests(
        min_questions=args.min_questions,
        max_questions=args.max_questions,
        low_conf_threshold=args.low_conf,
    )
    print("[OK] Video-concept mapping & test build complete:", res)
    if res["under_minimum_videos"] > 0:
        print(f"[WARN] {res['under_minimum_videos']} video(s) have fewer than {args.min_questions} questions. See {REPORT_PATH}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
