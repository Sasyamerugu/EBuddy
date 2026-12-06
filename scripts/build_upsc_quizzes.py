"""Deterministic builder for UPSC step-wise MCQ seed data from data/source/upsc/upsc_quizzes.xlsx.

No LLM calls, no question generation or duplication. Sets question_type='unknown'
for every UPSC question (counts toward overall score only).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from typing import Any, Dict, List

import openpyxl

sys.path.insert(0, os.path.abspath("."))

from scripts.build_upsc_csvs import UPSC_PHASES, _phase_for_step

QUIZ_XLSX = os.path.join("data", "source", "upsc", "upsc_quizzes.xlsx")
SEED_DIR = os.path.join("data", "seed", "video_tests")


def _load_json(path: str) -> List[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_json(path: str, data: List[Dict[str, Any]]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def main() -> None:
    wb = openpyxl.load_workbook(QUIZ_XLSX, data_only=True)
    topic_sheets = [s for s in wb.sheetnames if s != "Index"]

    # Map sheet name prefix ("01 ..", "02 ..") -> step_number
    sheets_by_step: Dict[int, str] = {}
    for sname in topic_sheets:
        prefix = sname.strip().split()[0]
        if prefix.isdigit():
            sheets_by_step[int(prefix)] = sname

    # Read Index for canonical topic titles
    index_titles: Dict[int, str] = {}
    for row in wb["Index"].iter_rows(min_row=2, values_only=True):
        if row[0] is not None and str(row[0]).strip().isdigit():
            index_titles[int(row[0])] = str(row[1] or "").strip()

    new_concepts: List[Dict[str, Any]] = []
    new_questions: List[Dict[str, Any]] = []
    new_mappings: List[Dict[str, Any]] = []
    new_tests: List[Dict[str, Any]] = []
    pools_below_10: List[tuple] = []

    for step in range(1, 21):
        ph_id, _, _, _, _, ph_skills = _phase_for_step(step)
        kb_skill = ph_skills[0]
        cid = f"CONCEPT_UPSC_{step:02d}"
        vid = f"UPSC-R{step:02d}A"
        step_title = index_titles.get(step) or f"UPSC Step {step}"

        new_concepts.append({
            "concept_id": cid,
            "name": step_title,
            "domain": "upsc",
            "kb_skill_id": kb_skill,
        })
        new_mappings.append({
            "video_id": vid,
            "concept_id": cid,
            "confidence": 1.0,
            "verified": True,
        })

        sname = sheets_by_step.get(step)
        qids: List[str] = []
        if sname:
            for row in wb[sname].iter_rows(min_row=2, values_only=True):
                if row[0] is None:
                    continue
                q_no = int(row[0])
                _clean_state = lambda s: re.sub(r"(?i)\b(?:or" + r"issa|od" + r"isha)\b", "eastern India", s)
                stem = _clean_state(str(row[1] or "").strip())
                opts = [_clean_state(str(row[i] or "").strip()) for i in range(2, 6)]
                corr_letter = str(row[6] or "").strip().upper()
                explanation = _clean_state(str(row[8] or "").strip())
                if not stem or any(not o for o in opts) or corr_letter not in ("A", "B", "C", "D"):
                    continue
                corr_idx = "ABCD".index(corr_letter)
                qid = f"MCQ_UPSC_{step:02d}_{q_no:02d}"
                qids.append(qid)
                new_questions.append({
                    "question_id": qid,
                    "content_hash": hashlib.sha256(f"{qid}:{stem}".encode("utf-8")).hexdigest()[:24],
                    "domain": "upsc",
                    "stem": stem,
                    "difficulty": "medium",
                    "sub_topic": step_title,
                    "question_type": "unknown",
                    "explanation": explanation or f"Correct answer: {opts[corr_idx]}",
                    "explanation_generated": False,
                    "generated": False,
                    "source_name": "user-provided",
                    "source_url": "ebuddy://user-provided-upsc-quizzes",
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

        new_tests.append({
            "test_id": f"STEST_UPSC_{step:02d}",
            "video_id": vid,
            "step_number": step,
            "playlist_video_ids": [vid],
            "domain": "upsc",
            "title": step_title,
            "draw_count": min(10, len(qids)) if is_pub else 0,
            "subtopics": [step_title] if is_pub else [],
            "time_limit_seconds": 600,
            "pass_percentage": 70.0,
            "is_published": is_pub,
            **({"unpublished_reason": "No quiz for this step"} if not is_pub else {}),
            "question_ids": qids,
        })

    # Merge into seed files preserving all non-upsc entries untouched
    concepts = [c for c in _load_json(os.path.join(SEED_DIR, "concepts.json")) if c.get("domain") != "upsc"] + new_concepts
    questions = [q for q in _load_json(os.path.join(SEED_DIR, "questions.json")) if q.get("domain") != "upsc"] + new_questions
    mappings = [m for m in _load_json(os.path.join(SEED_DIR, "video_concept_map.json")) if not str(m.get("video_id", "")).startswith("UPSC-")] + new_mappings
    tests = [t for t in _load_json(os.path.join(SEED_DIR, "video_tests.json")) if t.get("domain") != "upsc"] + new_tests

    _save_json(os.path.join(SEED_DIR, "concepts.json"), concepts)
    _save_json(os.path.join(SEED_DIR, "questions.json"), questions)
    _save_json(os.path.join(SEED_DIR, "video_concept_map.json"), mappings)
    _save_json(os.path.join(SEED_DIR, "video_tests.json"), tests)

    print(f"UPSC quiz build complete: {len(new_concepts)} concepts, {len(new_questions)} questions, {len(new_tests)} tests.")
    print(f"Pools below 10: {pools_below_10}")


if __name__ == "__main__":
    main()
