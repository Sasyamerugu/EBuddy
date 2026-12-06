"""Deterministic builder for Higher Studies (EE & MME) step-wise MCQ seed data.

Reads data/source/higher_studies_{ee,mme}/quizzes.xlsx and merges into
data/seed/video_tests/{concepts,questions,video_concept_map,video_tests}.json.
Preserves question_type ('conceptual' | 'applied' | 'unknown') from the Excel Type column.
No LLM calls, no question generation or duplication.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from typing import Any, Dict, List

import openpyxl

sys.path.insert(0, os.path.abspath("."))

from app.config import MIN_TYPE_QUESTIONS
from scripts.build_hs_csvs import TRACK_CONFIGS, _phase_for_step

SEED_DIR = os.path.join("data", "seed", "video_tests")

PHASE_SKILLS: Dict[str, Dict[str, str]] = {
    "hs_ee": {
        "HS_EE-PH1": "SKILL_PROBABILITY_STATS",
        "HS_EE-PH2": "SKILL_EM_FIELDS",
        "HS_EE-PH3": "SKILL_SIGNALS_SYSTEMS",
        "HS_EE-PH4": "SKILL_EM_FIELDS",
    },
    "hs_mme": {
        "HS_MME-PH1": "SKILL_THERMODYNAMICS_MAT",
        "HS_MME-PH2": "SKILL_PHYSICAL_METALLURGY",
        "HS_MME-PH3": "SKILL_PHYSICAL_METALLURGY",
        "HS_MME-PH4": "SKILL_MATERIALS_CHAR",
    },
}

QUIZ_XLSX: Dict[str, str] = {
    "hs_ee": os.path.join("data", "source", "higher_studies_ee", "quizzes.xlsx"),
    "hs_mme": os.path.join("data", "source", "higher_studies_mme", "quizzes.xlsx"),
}


def _load_json(path: str) -> List[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_json(path: str, data: List[Dict[str, Any]]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def _norm_qtype(raw: Any) -> str:
    val = str(raw or "").strip().lower()
    if val in ("conceptual", "applied"):
        return val
    return "unknown"


def build_track_quizzes(track_id: str) -> None:
    cfg = TRACK_CONFIGS[track_id]
    prefix = cfg["prefix"]
    n_steps = cfg["n_steps"]
    wb = openpyxl.load_workbook(QUIZ_XLSX[track_id], data_only=True)
    topic_sheets = [s for s in wb.sheetnames if s != "Index"]

    sheets_by_step: Dict[int, str] = {}
    for sname in topic_sheets:
        m = re.match(r"^T(\d+)", sname.strip(), re.I)
        if m:
            sheets_by_step[int(m.group(1))] = sname

    index_titles: Dict[int, str] = {}
    if "Index" in wb.sheetnames:
        for row in wb["Index"].iter_rows(min_row=2, values_only=True):
            if row[0] is not None and str(row[0]).strip().isdigit():
                index_titles[int(row[0])] = str(row[1] or "").strip()

    new_concepts: List[Dict[str, Any]] = []
    new_questions: List[Dict[str, Any]] = []
    new_mappings: List[Dict[str, Any]] = []
    new_tests: List[Dict[str, Any]] = []
    pools_below_10: List[tuple] = []
    low_type_steps: List[tuple] = []

    for step in range(1, n_steps + 1):
        ph_id = _phase_for_step(track_id, step)[0]
        kb_skill = PHASE_SKILLS[track_id][ph_id]
        cid = f"CONCEPT_{prefix}_{step:02d}"
        pvids = [f"{prefix}-R{step:02d}{t}" for t in ("A", "B", "C")]
        vid = pvids[0]
        step_title = index_titles.get(step) or f"{prefix} Step {step}"

        new_concepts.append({
            "concept_id": cid,
            "name": step_title,
            "domain": track_id,
            "kb_skill_id": kb_skill,
        })
        for pvid in pvids:
            new_mappings.append({
                "video_id": pvid,
                "concept_id": cid,
                "confidence": 1.0,
                "verified": True,
            })

        sname = sheets_by_step.get(step)
        qids: List[str] = []
        n_conc, n_app = 0, 0
        if sname:
            for row in wb[sname].iter_rows(min_row=2, values_only=True):
                if row[0] is None:
                    continue
                q_no = int(row[0])
                stem = str(row[1] or "").strip()
                opts = [str(row[i] or "").strip() for i in range(2, 6)]
                corr_letter = str(row[6] or "").strip().upper()
                explanation = str(row[8] or "").strip()
                qtype = _norm_qtype(row[9] if len(row) > 9 else None)
                if not stem or any(not o for o in opts) or corr_letter not in ("A", "B", "C", "D"):
                    continue
                if qtype == "conceptual":
                    n_conc += 1
                elif qtype == "applied":
                    n_app += 1
                corr_idx = "ABCD".index(corr_letter)
                qid = f"MCQ_{prefix}_{step:02d}_{q_no:02d}"
                qids.append(qid)
                new_questions.append({
                    "question_id": qid,
                    "content_hash": hashlib.sha256(f"{qid}:{stem}".encode("utf-8")).hexdigest()[:24],
                    "domain": track_id,
                    "stem": stem,
                    "difficulty": "medium",
                    "sub_topic": step_title,
                    "question_type": qtype,
                    "explanation": explanation or f"Correct answer: {opts[corr_idx]}",
                    "explanation_generated": False,
                    "generated": False,
                    "source_name": "user-provided",
                    "source_url": f"ebuddy://user-provided-{track_id}-quizzes",
                    "licence": "user-provided",
                    "concept_ids": [cid],
                    "options": [
                        {
                            "option_id": f"{qid}__OPT_{idx + 1}",
                            "text": text,
                            "is_correct": (idx == corr_idx),
                        }
                        for idx, text in enumerate(opts)
                    ],
                })

        is_pub = len(qids) > 0
        if is_pub and len(qids) < 10:
            pools_below_10.append((step, step_title, len(qids)))
        if is_pub and (n_conc < MIN_TYPE_QUESTIONS or n_app < MIN_TYPE_QUESTIONS):
            low_type_steps.append((step, step_title, n_conc, n_app))

        new_tests.append({
            "test_id": f"STEST_{prefix}_{step:02d}",
            "video_id": vid,
            "step_number": step,
            "playlist_video_ids": pvids,
            "domain": track_id,
            "title": step_title,
            "draw_count": min(10, len(qids)) if is_pub else 0,
            "subtopics": [step_title] if is_pub else [],
            "time_limit_seconds": 600,
            "pass_percentage": 70.0,
            "is_published": is_pub,
            **({"unpublished_reason": "No quiz for this step"} if not is_pub else {}),
            "question_ids": qids,
        })

    # Merge into seed files preserving all other domains untouched
    concepts = [c for c in _load_json(os.path.join(SEED_DIR, "concepts.json")) if c.get("domain") != track_id] + new_concepts
    questions = [q for q in _load_json(os.path.join(SEED_DIR, "questions.json")) if q.get("domain") != track_id] + new_questions
    mappings = [m for m in _load_json(os.path.join(SEED_DIR, "video_concept_map.json")) if not str(m.get("video_id", "")).startswith(f"{prefix}-")] + new_mappings
    tests = [t for t in _load_json(os.path.join(SEED_DIR, "video_tests.json")) if t.get("domain") != track_id] + new_tests

    _save_json(os.path.join(SEED_DIR, "concepts.json"), concepts)
    _save_json(os.path.join(SEED_DIR, "questions.json"), questions)
    _save_json(os.path.join(SEED_DIR, "video_concept_map.json"), mappings)
    _save_json(os.path.join(SEED_DIR, "video_tests.json"), tests)

    print(f"{track_id} quiz build: {len(new_concepts)} concepts, {len(new_questions)} questions, {len(new_tests)} tests.")
    print(f"  Pools < 10 ({len(pools_below_10)}): {pools_below_10}")
    print(f"  Types < {MIN_TYPE_QUESTIONS} ({len(low_type_steps)}): {low_type_steps}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--track", choices=["hs_ee", "hs_mme", "all"], default="hs_ee")
    args = parser.parse_args()
    targets = ["hs_ee", "hs_mme"] if args.track == "all" else [args.track]
    for tid in targets:
        build_track_quizzes(tid)


if __name__ == "__main__":
    main()
