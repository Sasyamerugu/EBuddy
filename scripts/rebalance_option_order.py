#!/usr/bin/env python3
"""
Rebalance MCQ Option Order deterministically to eliminate letter position bias.
Uses int(sha256(exercise_id).hexdigest(), 16) % n_options to rotate option order.
Re-letters options A..D and updates answer_key.correct_option to point to the exact same text.
Also updates explanation/solution text if an option letter is explicitly referenced.
"""

import os
import csv
import json
import re
import hashlib
from collections import Counter


def rebalance_file(filepath: str) -> Counter:
    if not os.path.exists(filepath):
        return Counter()

    rows = []
    fieldnames = []
    new_letters = Counter()

    with open(filepath, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        for row in reader:
            if row.get("kind") == "mcq" and row.get("options") and row.get("answer_key"):
                ex_id = row["exercise_id"]
                opts = json.loads(row["options"])
                ak = json.loads(row["answer_key"])

                orig_keys = sorted(opts.keys())
                orig_texts = [opts[k] for k in orig_keys]
                n = len(orig_texts)

                # Deterministic rotation shift
                shift = int(hashlib.sha256(ex_id.encode("utf-8")).hexdigest(), 16) % n
                new_texts = orig_texts[shift:] + orig_texts[:shift]

                target_keys = ["A", "B", "C", "D", "E", "F"][:n]
                new_opts = {target_keys[i]: new_texts[i] for i in range(n)}

                old_corr_letter = ak.get("correct_option", "").strip().upper()
                old_corr_text = opts.get(old_corr_letter)
                if not old_corr_text and old_corr_letter in opts:
                    old_corr_text = opts[old_corr_letter]

                # Find new letter corresponding to old_corr_text
                new_corr_letter = old_corr_letter
                for k, v in new_opts.items():
                    if v == old_corr_text:
                        new_corr_letter = k
                        break

                ak["correct_option"] = new_corr_letter
                new_letters[new_corr_letter] += 1

                # Update explanation if it references old letter
                if "explanation" in ak and isinstance(ak["explanation"], str):
                    expl = ak["explanation"]
                    # Replace Option X or option X or Choice X
                    expl = re.sub(rf"\bOption {old_corr_letter}\b", f"Option {new_corr_letter}", expl)
                    expl = re.sub(rf"\boption {old_corr_letter}\b", f"option {new_corr_letter}", expl)
                    expl = re.sub(rf"\bChoice {old_corr_letter}\b", f"Choice {new_corr_letter}", expl)
                    ak["explanation"] = expl

                row["options"] = json.dumps(new_opts, ensure_ascii=False)
                row["answer_key"] = json.dumps(ak, ensure_ascii=False)

            rows.append(row)

    with open(filepath, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return new_letters


def main():
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    kb_path = os.path.join(repo_root, "data", "seed", "kb", "exercise.csv")
    persona_path = os.path.join(repo_root, "data", "seed", "personas", "ee_power_core", "exercises.csv")

    print(f"Rebalancing {kb_path}...")
    counts = rebalance_file(kb_path)
    total = sum(counts.values())
    print(f"Rebalanced {total} MCQ items in {kb_path}:")
    for l, c in sorted(counts.items()):
        pct = (c / total) * 100 if total else 0
        print(f"  Letter {l}: {c} ({pct:.2f}%)")

    if os.path.exists(persona_path):
        print(f"Rebalancing {persona_path}...")
        rebalance_file(persona_path)

    print("Rebalancing complete.")


if __name__ == "__main__":
    main()
