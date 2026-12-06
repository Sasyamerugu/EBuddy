"""MBA quiz bank (data/seed/mba/mba_quizzes.csv and mba_quiz_questions.csv), read once into memory."""
import csv
import os
from typing import Dict, List

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SEED_DIR = os.path.join(_ROOT, "data", "seed", "mba")


def _rows(name: str, seed_dir: str) -> List[Dict[str, str]]:
    path = os.path.join(seed_dir, name)
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8", newline="") as fp:
        return list(csv.DictReader(fp))


class MBAQuizRepo:
    def __init__(self, seed_dir: str = SEED_DIR):
        self.quizzes: Dict[str, Dict[str, str]] = {r["id"]: r for r in _rows("mba_quizzes.csv", seed_dir)}
        self.questions: Dict[str, List[Dict[str, str]]] = {qid: [] for qid in self.quizzes}
        for r in _rows("mba_quiz_questions.csv", seed_dir):
            if r["quiz_id"] in self.questions:
                self.questions[r["quiz_id"]].append(r)


mba_quiz_repo = MBAQuizRepo()
