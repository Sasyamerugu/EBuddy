"""
CAT practice items (data/seed/mba/mba_practice_items.csv) mapped to diagnostic exercises.

One mapping is shared by scripts/seed_loader.py (rows into kb.exercise) and the in-memory item bank of
app/engine/diagnostic.py, so the database and the offline engine always serve the same questions:

- exercise_id = "MBA_" + item id
- skill by section: QA -> SKILL_QUANT_APTITUDE, DILR -> SKILL_DILR, VARC -> SKILL_VERBAL_ABILITY
  (the skills required by GOAL_MBA_CAT)
- difficulty 1/2/3 -> 25/50/75 on the 0-100 scale
- status 'draft_for_review': the items are team-written and have not been reviewed
- MCQ answer letters are deterministically rebalanced (cyclic option rotation) when any letter holds
  more than 40% of the keys, so a student cannot score by always picking one letter
- numeric (TITA) items have no options and an exact answer key (tolerance 0)
"""
import csv
import hashlib
import os
from typing import Any, Dict, List, Optional

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
MBA_ITEMS_CSV = os.path.join(_REPO_ROOT, "data", "seed", "mba", "mba_practice_items.csv")
SECTION_SKILL = {"QA": "SKILL_QUANT_APTITUDE", "DILR": "SKILL_DILR", "VARC": "SKILL_VERBAL_ABILITY"}
DIFFICULTY_0_100 = {1: 25, 2: 50, 3: 75}
LETTERS = ["A", "B", "C", "D"]
MAX_LETTER_SHARE = 0.40


def read_practice_items(path: Optional[str] = None) -> List[Dict[str, str]]:
    p = path or MBA_ITEMS_CSV
    if not os.path.exists(p):
        return []
    with open(p, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _rebalanced_targets(rows: List[Dict[str, str]]) -> Dict[str, str]:
    mcqs = [r for r in rows if r["type"].strip().lower() == "mcq"]
    counts = {k: 0 for k in LETTERS}
    for r in mcqs:
        letter = r["answer"].strip().upper()
        if letter in counts:
            counts[letter] += 1
    if not mcqs or max(counts.values()) / len(mcqs) <= MAX_LETTER_SHARE:
        return {}
    ordered = sorted(mcqs, key=lambda r: hashlib.sha256(f"MBA_{r['id']}".encode("utf-8")).hexdigest())
    return {r["id"]: LETTERS[i % 4] for i, r in enumerate(ordered)}


def practice_items_as_exercises(rows: Optional[List[Dict[str, str]]] = None) -> List[Dict[str, Any]]:
    """Returns one dict per item with kb.exercise fields; options/answer_key are plain dicts (JSON-ready)."""
    rows = read_practice_items() if rows is None else rows
    targets = _rebalanced_targets(rows)
    out: List[Dict[str, Any]] = []
    for r in rows:
        section = r["section"].strip().upper()
        kind = "mcq" if r["type"].strip().lower() == "mcq" else "numeric"
        explanation = (r.get("explanation") or "").strip()
        if kind == "mcq":
            original = [r[f"option_{c}"].strip() for c in "abcd"]
            orig_letter = r["answer"].strip().upper()
            target = targets.get(r["id"], orig_letter)
            shift = (LETTERS.index(orig_letter) - LETTERS.index(target)) % 4
            rotated = original[shift:] + original[:shift]
            options: Optional[Dict[str, str]] = {LETTERS[i]: rotated[i] for i in range(4)}
            answer_key: Dict[str, Any] = {"correct_option": target, "explanation": explanation}
        else:
            options = None
            answer_key = {"value": r["answer"].strip(), "explanation": explanation, "tolerance": 0}
        out.append({
            "exercise_id": f"MBA_{r['id'].strip()}",
            "skill_id": SECTION_SKILL[section],
            "kind": kind,
            "difficulty": DIFFICULTY_0_100.get(int(float(r["difficulty"])), 50),
            "prompt": r["stem"].strip(),
            "options": options,
            "answer_key": answer_key,
            "rubric": f"Team-written CAT {section} ({(r.get('topic') or '').strip()}) item; not yet reviewed",
            "status": "draft_for_review",
            "source_id": "TEAM_MBA_DATASET",
        })
    return out
