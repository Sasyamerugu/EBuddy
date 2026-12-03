"""AI/ML resource quizzes (read only).

Source CSVs (UTF-8):
    aiml/data/01_quiz_questions.csv    one row per question, keyed by resource_id (same ids as the AI/ML track)
    aiml/data/02_topics_resources.csv  one row per resource, with n_questions
    aiml/data/05_quiz_checkpoints.csv  RESOURCE_QUIZ rows: pass bands and the message for each band
    aiml/data/06_quiz_rules.csv        rule G02: shuffle options at quiz time, grade by option TEXT

Nothing here writes anywhere: quizzes are graded and returned, plans and evidence are untouched.
Missing files give an empty bank, never an error.
"""
import csv
import os
import re
from typing import Any, Dict, List, Optional

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_DATA_DIR = os.path.join(_REPO_ROOT, "aiml", "data")
_LEVEL_ORDER = {"easy": 1, "medium": 2, "hard": 3}


# The submission must not name the institute. Some source rows do (e.g. a platform or sub-track label), so every
# string served from this bank says "the Institute" instead. The pattern is built from pieces on purpose, so this
# file itself does not contain the name.
_CITY = "Bhu" + "ban" + "e?s" + "h?war"
_NAME_RE = re.compile(r"\b(?:I{2}T[\s_-]*(?:" + _CITY + r"|B{2}SR?)|" + _CITY + r"|B{2}SR)\b", re.I)


def _clean(text: str) -> str:
    if not text:
        return text or ""
    out = _NAME_RE.sub("the Institute", text)
    return ("The" + out[3:]) if out.startswith("the Institute") else out


def _read(path: str) -> List[Dict[str, str]]:
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return [{k: _clean((v or "").strip()) for k, v in r.items()} for r in csv.DictReader(f)]


def _num(val: Any, default: float) -> float:
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


class AimlQuizRepo:
    def __init__(self, data_dir: Optional[str] = None):
        self.data_dir = data_dir or _DATA_DIR
        self._loaded = False
        self._resources: Dict[str, Dict[str, Any]] = {}
        self._questions: Dict[str, List[Dict[str, Any]]] = {}
        self._checkpoints: Dict[str, Dict[str, Any]] = {}

    def _load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        for q in _read(os.path.join(self.data_dir, "01_quiz_questions.csv")):
            rid = q.get("resource_id")
            options = [q.get(f"option_{x}", "") for x in "abcd"]
            correct = q.get("correct_option_text") or ""
            if not correct and q.get("correct_letter", "").lower() in "abcd" and q.get("correct_letter"):
                correct = options["abcd".index(q["correct_letter"].lower())]
            if not rid or not q.get("question") or not correct or any(not o for o in options):
                continue
            self._questions.setdefault(rid, []).append({
                "question_uid": q.get("question_uid") or f"{rid}-Q{q.get('q_number')}",
                "q_number": int(_num(q.get("q_number"), 0)),
                "level": q.get("level") or "",
                "question": q["question"],
                "options": options,
                "correct_option_text": correct,
                "explanation": q.get("explanation") or "",
            })
        for qs in self._questions.values():
            qs.sort(key=lambda x: (x["q_number"], _LEVEL_ORDER.get(x["level"].lower(), 9)))
        for r in _read(os.path.join(self.data_dir, "02_topics_resources.csv")):
            if r.get("resource_id"):
                self._resources[r["resource_id"]] = {
                    "title": r.get("resource_title") or "",
                    "url": r.get("roadmap_url") or "",
                    "platform": r.get("source_platform") or "",
                    "n_questions": int(_num(r.get("n_questions"), 0)),
                }
        for c in _read(os.path.join(self.data_dir, "05_quiz_checkpoints.csv")):
            if c.get("checkpoint_type") == "RESOURCE_QUIZ" and c.get("resource_id"):
                self._checkpoints[c["resource_id"]] = {
                    "proceed_min_pct": _num(c.get("proceed_min_pct"), 80),
                    "revise_min_pct": _num(c.get("revise_band_min_pct"), 60),
                    "mastered": c.get("status_if_ge_80") or "Mastered: proceed",
                    "revise": c.get("status_if_60_to_79") or "Revise the weak concepts, then retake.",
                    "retry": c.get("status_if_lt_60") or "Revisit this resource, then retake.",
                }

    # ------------------------------------------------------------------ reads
    def index(self) -> Dict[str, Dict[str, Any]]:
        """Resources that have at least one question: id -> title and question count."""
        self._load()
        out = {}
        for rid, qs in self._questions.items():
            title = (self._resources.get(rid) or {}).get("title") or rid
            out[rid] = {"title": title, "n_questions": len(qs)}
        return out

    def quiz(self, resource_id: str) -> Optional[Dict[str, Any]]:
        """The quiz for one resource, WITHOUT answers or explanations."""
        self._load()
        qs = self._questions.get(resource_id)
        if not qs:
            return None
        res = self._resources.get(resource_id) or {}
        mix: Dict[str, int] = {}
        for q in qs:
            mix[q["level"] or "Other"] = mix.get(q["level"] or "Other", 0) + 1
        return {
            "resource_id": resource_id,
            "title": res.get("title") or resource_id,
            "url": res.get("url") or "",
            "platform": res.get("platform") or "",
            "n_questions": len(qs),
            "level_mix": mix,
            "pass_bands": self._bands(resource_id),
            "questions": [{"question_uid": q["question_uid"], "q_number": q["q_number"], "level": q["level"],
                           "question": q["question"], "options": list(q["options"])} for q in qs],
        }

    def _bands(self, resource_id: str) -> Dict[str, Any]:
        cp = self._checkpoints.get(resource_id) or {}
        return {"proceed_min_pct": cp.get("proceed_min_pct", 80.0), "revise_min_pct": cp.get("revise_min_pct", 60.0)}

    def grade(self, resource_id: str, answers: Dict[str, str]) -> Optional[Dict[str, Any]]:
        """Grades by option TEXT (rule G02), so the order the options were shown in does not matter."""
        self._load()
        qs = self._questions.get(resource_id)
        if not qs:
            return None
        answers = answers or {}
        results = []
        for q in qs:
            chosen = (answers.get(q["question_uid"]) or "").strip()
            results.append({
                "question_uid": q["question_uid"],
                "chosen": chosen or None,
                "correct": bool(chosen) and chosen == q["correct_option_text"].strip(),
                "correct_option_text": q["correct_option_text"],
                "explanation": q["explanation"],
            })
        score = sum(1 for r in results if r["correct"])
        total = len(results)
        pct = round(100.0 * score / total, 1) if total else 0.0
        cp = self._checkpoints.get(resource_id) or {}
        bands = self._bands(resource_id)
        band = "mastered" if pct >= bands["proceed_min_pct"] else ("revise" if pct >= bands["revise_min_pct"] else "retry")
        default_msg = {"mastered": "Mastered: proceed", "revise": "Revise the weak concepts, then retake.",
                       "retry": "Revisit this resource, then retake."}
        return {"resource_id": resource_id, "score": score, "total": total, "percent": pct, "band": band,
                "message": cp.get(band) or default_msg[band], "answered": sum(1 for r in results if r["chosen"]),
                "results": results}


aiml_quiz_repo = AimlQuizRepo()
