"""MBA quizzes: serve questions without answers, grade a submission, and reveal every solution afterwards.

Rules:
1. While a quiz is open, no answer key or solution leaves the server.
2. After submit, EVERY question is returned with the correct answer and its solution, whether the student
   answered it correctly, wrongly or not at all.
3. A submitted attempt is final: submitting again returns the stored result and is not graded twice.
4. Questions are AI-drafted and not yet reviewed, so results are an indicative self-check.
"""
import math
import re
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.kb.mba_quiz_repo import mba_quiz_repo

SECTION_SKILL = {"QA": "SKILL_QUANT_APTITUDE", "DILR": "SKILL_DILR", "VARC": "SKILL_VERBAL_ABILITY"}
NOTE = ("These questions and solutions were drafted by the team's AI and have not been reviewed by a subject expert. "
        "Treat the score as an indicative self-check, not a measured level.")
MAX_ATTEMPTS_PER_STUDENT = 300


class QuizError(ValueError):
    pass


class QuizNotFound(LookupError):
    pass


class QuizForbidden(PermissionError):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _number(text: str) -> Optional[float]:
    cleaned = re.sub(r"(?i)rs\.?|%|,|\s", "", str(text))
    try:
        value = float(cleaned)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def is_correct(question: Dict[str, str], given: str) -> bool:
    given = str(given or "").strip()
    if not given:
        return False
    if question["type"] == "mcq":
        return given.upper() == question["answer"].strip().upper()
    mine, key = _number(given), _number(question["answer"])
    return mine is not None and key is not None and math.isclose(mine, key, rel_tol=1e-9, abs_tol=1e-9)


class MBAQuizEngine:
    def __init__(self, repo=None):
        self.repo = repo or mba_quiz_repo
        self.attempts: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------ serving
    @staticmethod
    def _public(q: Dict[str, str]) -> Dict[str, Any]:
        """A question as shown while the quiz is open: no answer, no solution."""
        out = {"id": q["id"], "section": q["section"], "topic": q["topic"], "difficulty": int(float(q["difficulty"])),
               "type": q["type"], "stem": q["stem"], "context": q["context"], "group": q["group"]}
        if q["type"] == "mcq":
            out["options"] = {k: q[f"option_{k.lower()}"] for k in "ABCD"}
        return out

    def _mine(self, student_id: str) -> List[Dict[str, Any]]:
        return [a for a in self.attempts.values() if a["student_id"] == student_id]

    def list_quizzes(self, student_id: str) -> Dict[str, Any]:
        out = []
        for qid, meta in self.repo.quizzes.items():
            done = sorted((a for a in self._mine(student_id) if a["quiz_id"] == qid and a["submitted_at"]), key=lambda a: a["submitted_at"])
            open_attempt = next((a for a in self._mine(student_id) if a["quiz_id"] == qid and not a["submitted_at"]), None)
            out.append({"id": qid, "section": meta["section"], "title": meta["title"], "description": meta["description"],
                        "minutes": int(meta["minutes"]), "n_questions": len(self.repo.questions[qid]),
                        "attempts": len(done), "best_percent": max((a["result"]["percent"] for a in done), default=None),
                        "last_percent": done[-1]["result"]["percent"] if done else None,
                        "open_attempt_id": open_attempt["attempt_id"] if open_attempt else None})
        return {"quizzes": out, "note": NOTE}

    def start(self, student_id: str, quiz_id: str) -> Dict[str, Any]:
        if quiz_id not in self.repo.quizzes:
            raise QuizNotFound(f"Unknown quiz {quiz_id}")
        with self._lock:
            existing = next((a for a in self._mine(student_id) if a["quiz_id"] == quiz_id and not a["submitted_at"]), None)
            if existing is None:
                if len(self._mine(student_id)) >= MAX_ATTEMPTS_PER_STUDENT:
                    raise QuizError("Too many stored quiz attempts for this student.")
                existing = {"attempt_id": f"mq_{uuid.uuid4().hex[:12]}", "student_id": student_id, "quiz_id": quiz_id,
                            "started_at": _now(), "submitted_at": None, "result": None}
                self.attempts[existing["attempt_id"]] = existing
        return self._open_payload(existing)

    def _open_payload(self, att: Dict[str, Any]) -> Dict[str, Any]:
        meta = self.repo.quizzes[att["quiz_id"]]
        return {"attempt_id": att["attempt_id"], "quiz_id": att["quiz_id"], "title": meta["title"], "minutes": int(meta["minutes"]),
                "status": "in_progress", "started_at": att["started_at"].isoformat(),
                "questions": [self._public(q) for q in self.repo.questions[att["quiz_id"]]], "note": NOTE}

    def _owned(self, student_id: str, attempt_id: str) -> Dict[str, Any]:
        att = self.attempts.get(attempt_id)
        if att is None:
            raise QuizNotFound(f"Unknown attempt {attempt_id}")
        if att["student_id"] != student_id:
            raise QuizForbidden("This attempt belongs to another student.")
        return att

    # ------------------------------------------------------------ grading
    def submit(self, student_id: str, attempt_id: str, answers: Dict[str, str]) -> Dict[str, Any]:
        with self._lock:
            att = self._owned(student_id, attempt_id)
            if att["submitted_at"]:
                return att["result"]
            questions = self.repo.questions[att["quiz_id"]]
            known = {q["id"] for q in questions}
            stray = set(answers) - known
            if stray:
                raise QuizError(f"Answers for questions that are not in this quiz: {sorted(stray)[:3]}")
            att["submitted_at"] = _now()
            att["result"] = self._grade(att, questions, answers)
            return att["result"]

    def _grade(self, att: Dict[str, Any], questions: List[Dict[str, str]], answers: Dict[str, str]) -> Dict[str, Any]:
        review, by_topic, by_section = [], {}, {}
        correct = wrong = skipped = 0
        for q in questions:
            given = str(answers.get(q["id"], "") or "").strip()
            if not given:
                status = "skipped"; skipped += 1
            elif is_correct(q, given):
                status = "correct"; correct += 1
            else:
                status = "wrong"; wrong += 1
            for bucket, key in ((by_topic, q["topic"]), (by_section, q["section"])):
                tally = bucket.setdefault(key, [0, 0])
                tally[1] += 1
                tally[0] += status == "correct"
            item = self._public(q)
            item.update({"your_answer": given, "status": status, "correct_answer": q["answer"], "solution": q["solution"]})
            if q["type"] == "mcq":
                item["correct_answer_text"] = q[f"option_{q['answer'].strip().lower()}"]
                if len(given) == 1 and given.upper() in "ABCD":
                    item["your_answer_text"] = q.get(f"option_{given.lower()}", "")
            review.append(item)
        total = len(questions)
        taken = (att["submitted_at"] - att["started_at"]).total_seconds()
        return {"attempt_id": att["attempt_id"], "quiz_id": att["quiz_id"], "title": self.repo.quizzes[att["quiz_id"]]["title"],
                "status": "submitted", "started_at": att["started_at"].isoformat(), "submitted_at": att["submitted_at"].isoformat(),
                "seconds_taken": int(taken), "score": correct, "total": total, "percent": round(100.0 * correct / total, 1) if total else 0.0,
                "correct": correct, "wrong": wrong, "skipped": skipped,
                "by_section": [{"section": k, "correct": v[0], "total": v[1]} for k, v in by_section.items()],
                "by_topic": [{"topic": k, "correct": v[0], "total": v[1]} for k, v in by_topic.items()],
                "skill_tallies": {SECTION_SKILL[k]: v for k, v in by_section.items() if k in SECTION_SKILL},
                "review": review, "note": NOTE}

    def get_attempt(self, student_id: str, attempt_id: str) -> Dict[str, Any]:
        att = self._owned(student_id, attempt_id)
        return att["result"] if att["submitted_at"] else self._open_payload(att)

    def history(self, student_id: str) -> Dict[str, Any]:
        done = sorted((a for a in self._mine(student_id) if a["submitted_at"]), key=lambda a: a["submitted_at"], reverse=True)
        rows = [{k: a["result"][k] for k in ("attempt_id", "quiz_id", "title", "submitted_at", "score", "total", "percent", "seconds_taken", "by_section")}
                for a in done]
        return {"attempts": rows}


mba_quiz_engine = MBAQuizEngine()
