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

from scripts.sde_concepts import CONCEPT_BY_ID, SDE_CONCEPTS, STEP_TO_CONCEPTS  # noqa: E402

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
    Deterministically map one SDE video to 1-3 canonical concepts with a confidence score.
    Confidence blends step alignment, keyword overlap in topic/what_to_learn/title, and link specificity.
    """
    step = video["step_number"]
    meta_text = " ".join([
        video["topic_skill"],
        video["what_to_learn"],
        video["key_concepts"],
        video["resource_title"],
    ])
    primary_cids = STEP_TO_CONCEPTS.get(step, [])
    is_search_link = "search_query=" in video["url"] or "not verified" in video["link_type"].lower()
    is_broad_course = any(
        w in (video["resource_title"] + " " + video["notes"]).lower()
        for w in ("full course", "covers ", "mixed", "cs50x", "blind 75", "150 set", "mock")
    )

    mappings: List[Dict[str, Any]] = []
    for cid in primary_cids:
        c = CONCEPT_BY_ID[cid]
        kw_s = _keyword_score(meta_text, c["keywords"])
        base = 0.72 + 0.24 * kw_s
        if is_search_link:
            base -= 0.08
        if is_broad_course:
            base -= 0.05
        conf = round(max(0.45, min(0.98, base)), 3)
        mappings.append({
            "video_id": video["video_id"],
            "video_source": "track_resource",
            "concept_id": cid,
            "confidence": conf,
            "verified": False,
            "mapping_method": "step_and_metadata_keyword",
            "notes": f"Step {step} ({video['topic_skill']}); tier {video['tier']}",
        })

    # Secondary related concepts from keyword overlap (especially for mixed/review steps like Step 27, 35, or broad playlists)
    secondary: List[Tuple[float, str]] = []
    for c in SDE_CONCEPTS:
        cid = c["concept_id"]
        if cid in primary_cids:
            continue
        kw_s = _keyword_score(meta_text + " " + video["notes"], c["keywords"])
        if kw_s >= 0.45 or (step == 27 and cid in (
            "CONCEPT_SDE_SLIDING_WINDOW", "CONCEPT_SDE_DP_FUNDAMENTALS", "CONCEPT_SDE_GRAPHS_TRAVERSAL", "CONCEPT_SDE_BINARY_TREES"
        )) or (step == 35 and cid in (
            "CONCEPT_SDE_SYSTEM_DESIGN_HLD", "CONCEPT_SDE_INTERVIEW_PATTERNS"
        )):
            sec_conf = round(max(0.55, min(0.84, 0.52 + 0.35 * kw_s)), 3)
            secondary.append((sec_conf, cid))

    secondary.sort(key=lambda x: (-x[0], x[1]))
    for sec_conf, cid in secondary[:2]:
        mappings.append({
            "video_id": video["video_id"],
            "video_source": "track_resource",
            "concept_id": cid,
            "confidence": sec_conf,
            "verified": False,
            "mapping_method": "secondary_keyword_overlap",
            "notes": f"Secondary overlap from Step {step} metadata",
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

    # Target ~30% easy, ~50% medium, ~20% hard
    quotas = {
        "easy": max(1, round(target_count * 0.3)),
        "medium": max(1, round(target_count * 0.5)),
        "hard": max(1, target_count - max(1, round(target_count * 0.3)) - max(1, round(target_count * 0.5))),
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

        # Pool relevant questions from mapped concepts (primary concept first)
        pool_map: Dict[str, Dict[str, Any]] = {}
        for m in sorted(v_maps, key=lambda x: -float(x["confidence"])):
            for q in qs_by_concept.get(m["concept_id"], []):
                pool_map.setdefault(q["question_id"], q)
        pool = list(pool_map.values())
        selected = _select_balanced_questions(pool, vid, target_count=max_questions)

        if len(selected) < min_questions:
            under_min_videos.append({
                "video_id": vid,
                "title": v["resource_title"],
                "topic_skill": v["topic_skill"],
                "mapped_concepts": [m["concept_id"] for m in v_maps],
                "question_count": len(selected),
            })

        diff_counts = Counter(q["difficulty"] for q in selected)
        all_tests.append({
            "test_id": f"VTEST_{vid}",
            "video_id": vid,
            "video_source": "track_resource",
            "domain": "sde",
            "title": f"{v['topic_skill']} — Practice Quiz ({v['resource_title']})",
            "description": f"Concept-aligned MCQ check for {v['topic_skill']}: {v['what_to_learn']}",
            "time_limit_seconds": max(300, len(selected) * 60),
            "pass_percentage": 70.0,
            "is_published": len(selected) >= min_questions,
            "question_ids": [q["question_id"] for q in selected],
            "difficulty_breakdown": dict(diff_counts),
        })

    with open(os.path.join(seed_dir, "video_concept_map.json"), "w", encoding="utf-8") as f:
        json.dump(all_mappings, f, indent=2, ensure_ascii=False)
    with open(os.path.join(seed_dir, "video_tests.json"), "w", encoding="utf-8") as f:
        json.dump(all_tests, f, indent=2, ensure_ascii=False)

    _write_mapping_report(
        videos, all_mappings, all_tests, low_conf_rows, under_min_videos, min_questions, low_conf_threshold, report_path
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
        f"- **Per-video tests generated:** {len(tests)} (published: {sum(1 for t in tests if t['is_published'])})",
        f"- **Minimum questions threshold:** {min_q}",
        f"- **Videos below minimum question threshold:** {len(under_min)}",
        f"- **Low-confidence mappings (< {low_conf_thr:.2f}) flagged for review:** {len(low_conf)}",
        "",
        "## 2. Videos Below Minimum Question Coverage",
    ]
    if not under_min:
        lines.append(f"- None: all {len(videos)} SDE videos meet the >= {min_q} questions threshold.")
    else:
        lines.append("| Video ID | Topic | Mapped Concepts | Question Count |")
        lines.append("|---|---|---|---|")
        for u in under_min:
            lines.append(f"| `{u['video_id']}` | {u['topic_skill']} | {', '.join(u['mapped_concepts'])} | {u['question_count']} |")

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
        "## 4. Coverage Snapshot by Video (Step 1-35)",
        "| Video ID | Topic | Concepts | Questions (E/M/H) | Published |",
        "|---|---|---|---|---|",
    ])
    maps_by_vid: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for m in mappings:
        maps_by_vid[m["video_id"]].append(m)
    for t in tests:
        vid = t["video_id"]
        cids = ", ".join(f"`{m['concept_id']}` ({m['confidence']:.2f})" for m in maps_by_vid[vid])
        db = t.get("difficulty_breakdown", {})
        q_str = f"{len(t['question_ids'])} ({db.get('easy',0)}/{db.get('medium',0)}/{db.get('hard',0)})"
        lines.append(f"| `{vid}` | {t['title'].split(' — ')[0]} | {cids} | {q_str} | {'Yes' if t['is_published'] else 'No'} |")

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
