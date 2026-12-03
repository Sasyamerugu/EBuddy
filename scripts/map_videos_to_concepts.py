"""
Excel-Driven Step <-> Concept Mapping & Shared Step Pool Test Builder (SDE Scope).

Single authoritative mapping path:
  Excel (data/source/SDE_Prep_Roadmap_with_Playlists.xlsx) Step (1..35)
    -> Canonical Concept (STEP_TO_CONCEPTS[step])
    -> Step Question Pool (~15-20 verified, sub-topic tagged MCQs)
    -> Shared across the Step's 3 Playlist rows (A/B/C: SDE-R{step:02d}{A|B|C})

Reads:
  - data/source/SDE_Prep_Roadmap_with_Playlists.xlsx (Sheets: Roadmap, Playlists)
  - data/seed/video_tests/questions.json (cleaned, verified & sub-topic tagged MCQs)
  - data/seed/video_tests/video_concept_overrides.json (optional step-keyed overrides)

Produces:
  - data/seed/video_tests/video_concept_map.json
  - data/seed/video_tests/video_tests.json
  - docs/video_concept_mapping_report.md (Step x Sub-Topic Coverage Matrix + 35-step sample table)

Usage:
    python scripts/map_videos_to_concepts.py [--min-pool 12] [--target-pool 20] [--draw-count 10]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import openpyxl

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from scripts.mcq_cleaner import has_cross_domain_marker  # noqa: E402
from scripts.sde_concepts import (  # noqa: E402
    CONCEPT_BY_ID,
    DSA_EXCLUSIONS,
    SDE_CONCEPTS,
    STEP_SUBTOPICS,
    STEP_TO_CONCEPTS,
)

ROADMAP_XLSX = os.path.join(BASE_DIR, "data", "source", "SDE_Prep_Roadmap_with_Playlists.xlsx")
SEED_DIR = os.path.join(BASE_DIR, "data", "seed", "video_tests")
REPORT_PATH = os.path.join(BASE_DIR, "docs", "video_concept_mapping_report.md")

# DSA steps sampled for Step 27 ("Mixed interview pattern practice")
MIXED_PRACTICE_SOURCE_STEPS = list(range(4, 27))

# Low-value diagram/meta stems from static webbooks that shouldn't appear in concept quizzes
_BANNED_META_PHRASES = (
    "still image of the concept map",
    "concept map for the topic",
    "which textbook chapter",
)


def load_excel_roadmap(
    xlsx_path: str = ROADMAP_XLSX,
) -> Tuple[Dict[int, Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Read the authoritative 35 steps from 'Roadmap' and 105 playlist rows from 'Playlists'.
    Zero title heuristics — step_number and tier come verbatim from the Excel columns.
    """
    if not os.path.exists(xlsx_path):
        raise FileNotFoundError(f"Roadmap Excel not found: {xlsx_path}")

    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    roadmap_ws = wb["Roadmap"]
    playlists_ws = wb["Playlists"]

    steps_by_num: Dict[int, Dict[str, Any]] = {}
    for row in roadmap_ws.iter_rows(min_row=2, values_only=True):
        if not row or row[0] is None:
            continue
        step_num = int(float(row[0]))
        steps_by_num[step_num] = {
            "step_number": step_num,
            "skill": str(row[1] or "").strip(),
            "what_to_cover": str(row[2] or "").strip(),
            "checkpoint": str(row[3] or "").strip(),
            "subtopics": STEP_SUBTOPICS.get(step_num, []),
        }

    playlists: List[Dict[str, Any]] = []
    for row_cells in playlists_ws.iter_rows(min_row=2):
        step_val = row_cells[0].value
        if step_val is None:
            continue
        step_num = int(float(step_val))
        tier = str(row_cells[2].value or "A").strip().upper()
        vid = f"SDE-R{step_num:02d}{tier}"
        link_cell = row_cells[6]
        url = ""
        if link_cell.hyperlink and link_cell.hyperlink.target:
            url = str(link_cell.hyperlink.target).strip()
        elif link_cell.value and str(link_cell.value).strip().startswith("http"):
            url = str(link_cell.value).strip()

        step_meta = steps_by_num.get(step_num, {})
        playlists.append({
            "video_id": vid,
            "video_source": "track_resource",
            "step_number": step_num,
            "tier": tier,
            "tier_meaning": str(row_cells[3].value or "").strip(),
            "topic_skill": str(row_cells[1].value or step_meta.get("skill", "")).strip(),
            "what_to_learn": step_meta.get("what_to_cover", ""),
            "checkpoint": step_meta.get("checkpoint", ""),
            "resource_title": str(row_cells[4].value or "").strip(),
            "creator": str(row_cells[5].value or "").strip(),
            "url": url,
            "link_type": str(row_cells[7].value or "").strip(),
            "notes": str(row_cells[8].value or "").strip(),
        })

    playlists.sort(key=lambda p: (p["step_number"], p["tier"]))
    return steps_by_num, playlists


def _is_question_valid_for_step(q: Dict[str, Any], step_num: int, concept_id: str) -> bool:
    """Enforce relevance, structural integrity, and DSA domain purity for a step."""
    if not q.get("is_active", True):
        return False
    opts = q.get("options") or []
    if len(opts) != 4 or sum(1 for o in opts if o.get("is_correct")) != 1:
        return False
    if all((o.get("text") or "").strip().upper() in ("A", "B", "C", "D") for o in opts):
        return False
    if not (q.get("explanation") or "").strip():
        return False

    valid_subs = STEP_SUBTOPICS.get(step_num) or []
    if valid_subs and step_num not in (27, 35) and q.get("sub_topic") not in valid_subs:
        return False

    stem_low = (q.get("stem") or "").lower()
    if any(p in stem_low for p in _BANNED_META_PHRASES):
        return False

    rscore = float((q.get("concept_scores") or {}).get(concept_id, 1.0))
    if rscore < 0.78:
        return False

    cmeta = CONCEPT_BY_ID.get(concept_id, {})
    if cmeta.get("concept_group") == "dsa":
        text = f"{q.get('stem', '')}\n{q.get('explanation', '')}"
        if has_cross_domain_marker(text, DSA_EXCLUSIONS) is not None:
            return False

    return True


def _question_sort_key(q: Dict[str, Any], salt: str) -> Tuple[int, int, str]:
    """Prefer native explanations and diverse non-duplicate stems deterministically."""
    is_gen = 1 if q.get("generated") else 0
    exp_gen = 1 if q.get("explanation_generated") else 0
    h = hashlib.sha256(f"{salt}:{q['question_id']}".encode("utf-8")).hexdigest()
    return (exp_gen, is_gen, h)


def _select_step_pool(
    candidates: List[Dict[str, Any]],
    step_num: int,
    subtopics: List[str],
    target_pool: int = 20,
) -> List[Dict[str, Any]]:
    """
    Build a balanced step question pool (up to target_pool, aiming for >= 15 and
    >= 2 per sub-topic, with ~40% easy / ~40% medium / ~20% hard, and balanced
    language_tag diversity on Steps 1 & 28).
    """
    if not candidates:
        return []

    salt = f"STEP_{step_num:02d}"
    picked: List[Dict[str, Any]] = []
    picked_ids: set[str] = set()

    def _add(q: Dict[str, Any]) -> None:
        qid = q["question_id"]
        if qid not in picked_ids:
            picked.append(q)
            picked_ids.add(qid)

    # Pass 1: Guarantee sub-topic coverage (up to 2 per sub-topic first, preferring varied difficulties)
    by_sub: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for q in candidates:
        st = q.get("sub_topic") or ""
        by_sub[st].append(q)
    for lst in by_sub.values():
        lst.sort(key=lambda q: _question_sort_key(q, salt))

    for round_idx in range(2):
        for st in subtopics:
            avail = [q for q in by_sub.get(st, []) if q["question_id"] not in picked_ids]
            if not avail or len(picked) >= target_pool:
                continue
            # Prefer a difficulty we still need in round 2
            if round_idx == 1:
                diff_order = ("medium", "easy", "hard")
                already_d = picked[-1].get("difficulty") if picked else None
                avail.sort(
                    key=lambda q: (
                        1 if q.get("difficulty") == already_d else 0,
                        diff_order.index(q.get("difficulty", "medium"))
                        if q.get("difficulty") in diff_order
                        else 1,
                        _question_sort_key(q, salt),
                    )
                )
            _add(avail[0])

    # Pass 1b: For language-split steps (1 and 28), ensure language diversity across python/java/cpp/agnostic
    if step_num in (1, 28) and len(picked) < target_pool:
        for lang in ("python", "java", "cpp", "agnostic"):
            lang_cands = [
                q
                for q in candidates
                if q["question_id"] not in picked_ids and (q.get("language_tag") or "agnostic") == lang
            ]
            lang_cands.sort(key=lambda q: _question_sort_key(q, salt))
            for q in lang_cands[:3]:
                if len(picked) >= target_pool:
                    break
                _add(q)

    # Pass 2: Top up to target_pool respecting ~40% easy / ~40% medium / ~20% hard
    quotas = {
        "easy": round(target_pool * 0.4),
        "medium": round(target_pool * 0.4),
        "hard": max(1, target_pool - 2 * round(target_pool * 0.4)),
    }
    diff_counts = Counter(q.get("difficulty", "medium") for q in picked)
    for diff in ("easy", "medium", "hard"):
        need = max(0, quotas[diff] - diff_counts.get(diff, 0))
        if need <= 0 or len(picked) >= target_pool:
            continue
        rem = [
            q
            for q in candidates
            if q["question_id"] not in picked_ids and q.get("difficulty", "medium") == diff
        ]
        rem.sort(key=lambda q: _question_sort_key(q, salt))
        for q in rem[:need]:
            if len(picked) >= target_pool:
                break
            _add(q)
            diff_counts[diff] += 1

    # Pass 3: Fill any remaining slots up to target_pool from best candidates
    if len(picked) < target_pool:
        rem = [q for q in candidates if q["question_id"] not in picked_ids]
        rem.sort(key=lambda q: _question_sort_key(q, salt))
        for q in rem:
            if len(picked) >= target_pool:
                break
            _add(q)

    return picked


def _select_mixed_practice_pool(
    candidates_by_step: Dict[int, List[Dict[str, Any]]],
    target_pool: int = 22,
) -> List[Dict[str, Any]]:
    """
    Build Step 27 ("Mixed interview pattern practice") by sampling verified DSA
    questions across Steps 4..26 while keeping each question's own concept_id.
    """
    picked: List[Dict[str, Any]] = []
    picked_ids: set[str] = set()
    # One clean question from each core DSA step (cycles difficulty e/m/h)
    diff_cycle = ("easy", "medium", "hard", "medium", "easy")
    for idx, src_step in enumerate(MIXED_PRACTICE_SOURCE_STEPS):
        cands = [q for q in candidates_by_step.get(src_step, []) if q["question_id"] not in picked_ids]
        if not cands:
            continue
        desired_diff = diff_cycle[idx % len(diff_cycle)]
        cands.sort(
            key=lambda q: (
                0 if q.get("difficulty") == desired_diff else 1,
                _question_sort_key(q, f"MIXED_{src_step:02d}"),
            )
        )
        picked.append(cands[0])
        picked_ids.add(cands[0]["question_id"])
        if len(picked) >= target_pool:
            break
    return picked


def build_mappings_and_tests(
    min_pool: int = 12,
    target_pool: int = 20,
    draw_count: int = 10,
    min_per_subtopic: int = 1,
    seed_dir: str = SEED_DIR,
    xlsx_path: str = ROADMAP_XLSX,
    report_path: str = REPORT_PATH,
) -> Dict[str, Any]:
    steps_by_num, playlists = load_excel_roadmap(xlsx_path)

    q_path = os.path.join(seed_dir, "questions.json")
    if not os.path.exists(q_path):
        raise FileNotFoundError(f"Questions file not found: {q_path}")
    with open(q_path, "r", encoding="utf-8-sig") as f:
        questions: List[Dict[str, Any]] = json.load(f)

    overrides_path = os.path.join(seed_dir, "video_concept_overrides.json")
    overrides: Dict[str, Dict[str, Any]] = {}
    if os.path.exists(overrides_path):
        with open(overrides_path, "r", encoding="utf-8-sig") as f:
            raw_ov = json.load(f)
            if isinstance(raw_ov, dict):
                overrides = raw_ov

    # Index valid questions by concept_id
    qs_by_concept: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for q in questions:
        for cid in q.get("concept_ids", []):
            qs_by_concept[cid].append(q)

    playlists_by_step: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for p in playlists:
        playlists_by_step[p["step_number"]].append(p)

    # Precompute valid candidate pool per standard step so Step 27 can sample from Steps 4..26
    candidates_by_step: Dict[int, List[Dict[str, Any]]] = {}
    for step_num in sorted(steps_by_num):
        ov = overrides.get(str(step_num)) or overrides.get(f"step_{step_num}") or {}
        cids = ov.get("concept_ids") if "concept_ids" in ov else STEP_TO_CONCEPTS.get(step_num, [])
        step_pool_map: Dict[str, Dict[str, Any]] = {}
        for cid in cids:
            for q in qs_by_concept.get(cid, []):
                if _is_question_valid_for_step(q, step_num, cid):
                    step_pool_map.setdefault(q["question_id"], q)
        candidates_by_step[step_num] = list(step_pool_map.values())

    all_mappings: List[Dict[str, Any]] = []
    all_tests: List[Dict[str, Any]] = []
    step_coverage_rows: List[Dict[str, Any]] = []
    unpublished_steps: List[Dict[str, Any]] = []

    for step_num in sorted(steps_by_num):
        step_meta = steps_by_num[step_num]
        step_playlists = playlists_by_step.get(step_num, [])
        if not step_playlists:
            continue

        ov = overrides.get(str(step_num)) or overrides.get(f"step_{step_num}") or {}
        test_mode = ov.get("test_mode") or ("none" if step_num == 35 else ("mixed" if step_num == 27 else "step"))
        cids = ov.get("concept_ids") if "concept_ids" in ov else STEP_TO_CONCEPTS.get(step_num, [])
        subtopics = list(step_meta.get("subtopics") or STEP_SUBTOPICS.get(step_num, []))
        step_draw = int(ov.get("draw_count", draw_count))

        # 1. Emit deterministic Excel step -> concept mappings for every A/B/C playlist of this step
        if test_mode != "none":
            for p in step_playlists:
                for cid in cids:
                    all_mappings.append({
                        "video_id": p["video_id"],
                        "video_source": "track_resource",
                        "step_number": step_num,
                        "tier": p["tier"],
                        "concept_id": cid,
                        "confidence": 1.0,
                        "verified": True,
                        "mapping_method": "excel_step_roadmap",
                        "notes": f"Excel Step {step_num}: {step_meta['skill']} (Tier {p['tier']})",
                    })

        # 2. Select shared step pool & compute sub-topic coverage matrix
        if test_mode == "none":
            selected: List[Dict[str, Any]] = []
        elif test_mode == "mixed":
            selected = _select_mixed_practice_pool(candidates_by_step, target_pool=max(target_pool, 20))
        else:
            selected = _select_step_pool(
                candidates_by_step.get(step_num, []),
                step_num=step_num,
                subtopics=subtopics,
                target_pool=target_pool,
            )

        subtopic_counts: Dict[str, int] = {st: 0 for st in subtopics}
        for q in selected:
            st = q.get("sub_topic") or ""
            if st in subtopic_counts:
                subtopic_counts[st] += 1

        uncovered = [st for st, cnt in subtopic_counts.items() if cnt < min_per_subtopic]

        # 3. Enforce Strict Publish Gate
        unpublished_reason: Optional[str] = None
        if test_mode == "none" or ov.get("is_published") is False:
            is_pub = False
            unpublished_reason = ov.get(
                "unpublished_reason",
                f"Step {step_num} ({step_meta['skill']}) has no MCQ test by curriculum design.",
            )
        elif len(selected) < min_pool:
            is_pub = False
            unpublished_reason = (
                f"Pool has only {len(selected)} verified questions (< {min_pool} minimum required)."
            )
        elif test_mode == "step" and uncovered:
            is_pub = False
            unpublished_reason = (
                f"Uncovered sub-topic(s) with < {min_per_subtopic} verified question(s): "
                + "; ".join(uncovered)
            )
        else:
            is_pub = True

        if not is_pub:
            unpublished_steps.append({
                "step_number": step_num,
                "skill": step_meta["skill"],
                "pool_count": len(selected),
                "uncovered_subtopics": uncovered,
                "reason": unpublished_reason,
            })

        anchor_vid = next((p["video_id"] for p in step_playlists if p["tier"] == "A"), step_playlists[0]["video_id"])
        playlist_vids = [p["video_id"] for p in step_playlists]
        diff_counts = Counter(q.get("difficulty", "medium") for q in selected)
        effective_draw = min(step_draw, len(selected)) if selected else 0

        step_test = {
            "test_id": f"STEST_SDE_{step_num:02d}",
            "step_number": step_num,
            "video_id": anchor_vid,
            "playlist_video_ids": playlist_vids,
            "video_source": "track_resource",
            "domain": "sde",
            "test_mode": test_mode,
            "title": f"Step {step_num}: {step_meta['skill']} — Checkpoint Quiz",
            "description": (
                f"Covers: {step_meta['what_to_cover']}. "
                f"Checkpoint: {step_meta['checkpoint']}"
            ).strip(),
            "subtopics": subtopics,
            "subtopic_coverage": subtopic_counts,
            "draw_count": effective_draw,
            "time_limit_seconds": max(300, effective_draw * 60) if is_pub else 600,
            "pass_percentage": 70.0,
            "is_published": is_pub,
            "unpublished_reason": unpublished_reason,
            "question_ids": [q["question_id"] for q in selected],
            "difficulty_breakdown": dict(diff_counts),
            "language_breakdown": dict(Counter(q.get("language_tag") or "agnostic" for q in selected)),
        }
        all_tests.append(step_test)
        step_coverage_rows.append({
            "step_number": step_num,
            "skill": step_meta["skill"],
            "test_mode": test_mode,
            "concept_ids": cids,
            "pool_size": len(selected),
            "draw_count": effective_draw,
            "subtopic_counts": subtopic_counts,
            "uncovered": uncovered,
            "is_published": is_pub,
            "diff_counts": dict(diff_counts),
        })

    os.makedirs(seed_dir, exist_ok=True)
    with open(os.path.join(seed_dir, "video_concept_map.json"), "w", encoding="utf-8") as f:
        json.dump(all_mappings, f, indent=2, ensure_ascii=False)
    with open(os.path.join(seed_dir, "video_tests.json"), "w", encoding="utf-8") as f:
        json.dump(all_tests, f, indent=2, ensure_ascii=False)

    q_by_id = {q["question_id"]: q for q in questions}
    _write_mapping_report(
        steps_by_num=steps_by_num,
        playlists_by_step=playlists_by_step,
        tests=all_tests,
        q_by_id=q_by_id,
        coverage_rows=step_coverage_rows,
        unpublished_steps=unpublished_steps,
        min_pool=min_pool,
        out_path=report_path,
    )

    return {
        "steps": len(steps_by_num),
        "playlists": len(playlists),
        "mappings": len(all_mappings),
        "step_tests": len(all_tests),
        "published_steps": sum(1 for t in all_tests if t["is_published"]),
        "unpublished_steps": len(unpublished_steps),
        "total_zero_subtopics": sum(
            len(r["uncovered"]) for r in step_coverage_rows if r["test_mode"] == "step"
        ),
    }


def _write_mapping_report(
    steps_by_num: Dict[int, Dict[str, Any]],
    playlists_by_step: Dict[int, List[Dict[str, Any]]],
    tests: List[Dict[str, Any]],
    q_by_id: Dict[str, Dict[str, Any]],
    coverage_rows: List[Dict[str, Any]],
    unpublished_steps: List[Dict[str, Any]],
    min_pool: int,
    out_path: str,
) -> None:
    pub_count = sum(1 for t in tests if t["is_published"])
    lines = [
        "# Excel-Driven Step <-> Concept Mapping & Sub-Topic Coverage Report",
        "",
        f"*Generated at {datetime.now(timezone.utc).isoformat(timespec='seconds')} by `scripts/map_videos_to_concepts.py`.*",
        "",
        "## 1. Summary",
        f"- **Roadmap steps:** {len(steps_by_num)} (`data/source/SDE_Prep_Roadmap_with_Playlists.xlsx`)",
        f"- **Playlist videos linked (A/B/C per step):** {sum(len(v) for v in playlists_by_step.values())}",
        f"- **Step tests built (`STEST_SDE_01`..`STEST_SDE_35`):** {len(tests)} (published: {pub_count}, unpublished: {len(tests) - pub_count})",
        f"- **Publish gate:** `pool >= {min_pool}` verified MCQs AND every Excel sub-topic covered (`>= 1` Q, target `>= 2` Qs); Step 27 = mixed DSA set; Step 35 = intentionally unpublished.",
        "",
        "## 2. Unpublished Steps & Reasons",
    ]
    if not unpublished_steps:
        lines.append("- None.")
    else:
        lines.append("| Step | Skill | Pool Size | Missing Sub-Topics | Reason |")
        lines.append("|---|---|---|---|---|")
        for u in unpublished_steps:
            miss = ", ".join(u["uncovered_subtopics"]) if u["uncovered_subtopics"] else "—"
            lines.append(
                f"| Step {u['step_number']} | {u['skill']} | {u['pool_count']} | {miss} | {u['reason']} |"
            )

    lines.extend([
        "",
        "## 3. Step x Sub-Topic Coverage Matrix",
        "| Step | Skill | Mode | Pool (E/M/H) | Published | Sub-Topic Counts (`what_to_cover`) |",
        "|---|---|---|---|---|---|",
    ])
    for r in coverage_rows:
        db = r["diff_counts"]
        pool_str = f"{r['pool_size']} ({db.get('easy', 0)}/{db.get('medium', 0)}/{db.get('hard', 0)})"
        pub_flag = "YES" if r["is_published"] else "NO"
        if r["test_mode"] == "mixed":
            cov_text = f"Mixed DSA set sampled across **{r['pool_size']}** Steps 4-26 topics (OK)"
        elif r["test_mode"] == "none":
            cov_text = "*(none — mock/behavioural step, unpublished)*"
        else:
            st_parts = []
            for st_name, cnt in r["subtopic_counts"].items():
                mark = "OK" if cnt >= 2 else ("LOW" if cnt == 1 else "GAP")
                st_parts.append(f"{st_name}: **{cnt}** ({mark})")
            cov_text = " ; ".join(st_parts)
        lines.append(
            f"| {r['step_number']} | {r['skill']} | `{r['test_mode']}` | {pool_str} | {pub_flag} | {cov_text} |"
        )

    lines.extend([
        "",
        "## 4. All 35 Roadmap Steps — Concept Mapping & 3 Sample Question Stems",
        "| Step | Skill | Playlists (A / B / C) | Concept ID(s) | Pool & Draw | Status | 3 Sample Question Stems |",
        "|---|---|---|---|---|---|---|",
    ])
    for t in tests:
        snum = t["step_number"]
        skill = steps_by_num[snum]["skill"]
        pl_str = "<br>".join(
            f"`{p['video_id']}`: {p['resource_title']}" for p in playlists_by_step.get(snum, [])
        )
        cids = ", ".join(f"`{c}`" for c in STEP_TO_CONCEPTS.get(snum, [])) or "*(none)*"
        if t["test_mode"] == "mixed":
            cids = "`CONCEPT_SDE_INTERVIEW_PATTERNS` (mixed across Steps 4-26)"
        elif t["test_mode"] == "none":
            cids = "*(none — no MCQ)*"
        pool_draw = f"pool={len(t['question_ids'])}, draw={t['draw_count']}"
        status = "Published" if t["is_published"] else f"Unpublished ({t.get('unpublished_reason', '')})"
        stems = []
        for qid in t["question_ids"][:3]:
            q = q_by_id.get(qid, {})
            s = (q.get("stem") or "").replace("\n", " ").replace("|", "/").strip()
            if len(s) > 100:
                s = s[:97] + "..."
            st_tag = q.get("sub_topic") or "—"
            stems.append(f"`{qid}` [{st_tag}]: {s}")
        stems_str = "<br>".join(stems) if stems else "*(none)*"
        lines.append(
            f"| {snum} | {skill} | {pl_str} | {cids} | {pool_draw} | {status} | {stems_str} |"
        )

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Excel step-driven MCQ pools & shared A/B/C tests.")
    parser.add_argument("--min-pool", type=int, default=12, help="Minimum verified MCQs required to publish a step.")
    parser.add_argument("--target-pool", type=int, default=20, help="Maximum questions stored per step pool.")
    parser.add_argument("--draw-count", type=int, default=10, help="Questions drawn per attempt.")
    args = parser.parse_args()

    res = build_mappings_and_tests(
        min_pool=args.min_pool,
        target_pool=args.target_pool,
        draw_count=args.draw_count,
    )
    print("[OK] Excel step mapping & pool build complete:", res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
