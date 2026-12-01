import os
import csv
import json
from collections import Counter

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXERCISE_CSV = os.path.join(REPO_ROOT, "data", "seed", "kb", "exercise.csv")
SNAPSHOT_FILE = os.path.join(REPO_ROOT, "tests", "fixtures", "mcq_pre_rebalance_snapshot.json")


def test_mcq_letter_distribution_balanced():
    """Asserts that in data/seed/kb/exercise.csv, no option letter exceeds 40% of MCQ items."""
    assert os.path.exists(EXERCISE_CSV), f"exercise.csv not found at {EXERCISE_CSV}"

    letter_counts = Counter()
    total_mcq = 0

    with open(EXERCISE_CSV, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("kind") == "mcq":
                total_mcq += 1
                ak = json.loads(row["answer_key"])
                correct_letter = ak.get("correct_option", "").strip().upper()
                assert correct_letter in ["A", "B", "C", "D"], f"Invalid correct_option: {correct_letter}"
                letter_counts[correct_letter] += 1

    assert total_mcq > 0, "No MCQ exercises found in exercise.csv"

    for letter, count in letter_counts.items():
        pct = count / total_mcq
        assert pct <= 0.40, f"Option letter {letter} has {count}/{total_mcq} ({pct:.1%}), exceeding the 40% threshold!"


def test_mcq_answer_texts_unchanged_vs_snapshot():
    """Asserts that for every MCQ, the text corresponding to the answer key is identical to the pre-change snapshot."""
    assert os.path.exists(SNAPSHOT_FILE), f"Snapshot file not found at {SNAPSHOT_FILE}"

    with open(SNAPSHOT_FILE, "r", encoding="utf-8") as f:
        baseline_snapshot = json.load(f)

    current_mapping = {}
    with open(EXERCISE_CSV, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("kind") == "mcq":
                ex_id = row["exercise_id"]
                opts = json.loads(row["options"])
                ak = json.loads(row["answer_key"])
                corr_letter = ak["correct_option"]
                current_mapping[ex_id] = opts[corr_letter]

    assert len(current_mapping) == len(baseline_snapshot), (
        f"Exercise count mismatch: current={len(current_mapping)}, baseline={len(baseline_snapshot)}"
    )

    for ex_id, expected_text in baseline_snapshot.items():
        assert ex_id in current_mapping, f"Exercise {ex_id} missing from current exercise.csv"
        actual_text = current_mapping[ex_id]
        assert actual_text == expected_text, (
            f"Correct answer text changed for {ex_id}! Expected '{expected_text}', got '{actual_text}'"
        )
