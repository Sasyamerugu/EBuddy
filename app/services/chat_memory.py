"""
Structured chat memory for one student, kept across sessions.

It is stored in the existing ops.memory_summary table (summary_text), so no schema change is needed:
the text is a tag followed by JSON. Older rows that hold the plain rolling summary are still read and kept.

What is remembered (all deterministic, no model involved):
  preferences   things the student told us about how they study ("I prefer video lectures", "I have 6 hours a week")
  last_course   the course code the conversation was last about, so "what are its prerequisites?" works
  pending       an open question the buddy asked (e.g. which goal a vague goal change means)
  topics        short labels of what was discussed, newest last
  history       the last few questions and answers (shortened), so the model can follow the conversation
  noticed       which one-off notices were already shown, and in which session
  recent        the old-style rolling turn briefs (kept so earlier behaviour and tests still hold)
"""
import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

TAG = "EBUDDY_MEMORY_V2 "
MAX_TOPICS = 8
MAX_RECENT = 4
MAX_QUESTIONS = 8
MAX_HISTORY = 4           # exchanges replayed to the model
HISTORY_QUESTION_CHARS = 200
HISTORY_ANSWER_CHARS = 450

_COURSE_CODE = re.compile(r"\b[A-Z]{2}\d[A-Z]\d{3}(?:_[A-Z]+)?\b")

_PREF_VERBS = re.compile(r"\b(i\s+(really\s+)?(prefer|like|love|enjoy|learn\s+best|learn\s+better|do\s+better|find)|"
                         r"i'?d\s+rather|i\s+would\s+rather|works?\s+better\s+for\s+me|better\s+for\s+me|"
                         r"i\s+(don'?t|do\s+not)\s+(like|enjoy)|i\s+hate|i\s+dislike|not\s+a\s+fan\s+of)\b")
_NEGATIVE = re.compile(r"\b(i\s+(don'?t|do\s+not)\s+(like|enjoy)|i\s+hate|i\s+dislike|not\s+a\s+fan\s+of)\b")
_STYLES = [
    ("video", ("video", "youtube", "watch", "nptel lecture", "lecture videos", "recorded lecture")),
    ("reading", ("reading", "read ", "books", "textbook", "notes", "articles")),
    ("practice", ("hands-on", "hands on", "practice problems", "solving problems", "projects", "coding practice", "by doing")),
]
_HOURS = re.compile(r"\b(\d{1,2})(?:\s*-\s*\d{1,2})?\s*(?:hours?|hrs?|h)\s*(?:(?:a|per|each|every)\s*(week|day)|/\s*(week|day)|(weekly|daily))\b")
_SLOT = re.compile(r"\b(morning|mornings|evening|evenings|night|nights|late\s+night|weekend|weekends)\b")
_INTEREST = re.compile(r"\b(?:i\s+am|i'm)\s+(?:really\s+)?interested\s+in\s+([a-z0-9 &/+\-]{3,40})")
_REMEMBER = re.compile(r"\b(?:please\s+)?remember\s+that\s+(.{3,120})", re.I)


_SECOND_PERSON = [("prefers ", "prefer "), ("has ", "have "), ("studies ", "study "), ("is ", "are "),
                  ("would rather ", "would rather ")]


def to_second_person(label: str) -> str:
    for third, second in _SECOND_PERSON:
        if label.startswith(third):
            return second + label[len(third):]
    return label


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class StudentMemory:
    def __init__(self, data: Optional[Dict[str, Any]] = None, legacy: str = ""):
        d = data or {}
        self.preferences: Dict[str, Dict[str, Any]] = dict(d.get("preferences") or {})
        self.last_course: Optional[str] = d.get("last_course")
        self.pending: Optional[Dict[str, Any]] = d.get("pending")
        self.topics: List[str] = list(d.get("topics") or [])
        self.recent: List[str] = list(d.get("recent") or [])
        self.questions: List[str] = list(d.get("questions") or [])
        self.history: List[Dict[str, str]] = list(d.get("history") or [])
        self.noticed: Dict[str, int] = dict(d.get("noticed") or {})
        self.turns: int = int(d.get("turns") or 0)
        self.sessions: int = int(d.get("sessions") or 0)
        self.updated_at: Optional[str] = d.get("updated_at")
        self.legacy: str = d.get("legacy") or legacy or ""
        self._learned_now: List[str] = []  # set per turn by the caller, never stored

    # ------------------------------------------------------------------ storage format
    @classmethod
    def parse(cls, text: Optional[str]) -> "StudentMemory":
        if not text:
            return cls()
        if text.startswith(TAG):
            try:
                return cls(json.loads(text[len(TAG):]))
            except (ValueError, TypeError):
                return cls(legacy=text[:400])
        return cls(legacy=text[-400:])  # an old plain rolling summary

    def dump(self) -> str:
        return TAG + json.dumps({
            "preferences": self.preferences, "last_course": self.last_course, "pending": self.pending,
            "topics": self.topics[-MAX_TOPICS:], "recent": self.recent[-MAX_RECENT:],
            "questions": self.questions[-MAX_QUESTIONS:], "turns": self.turns,
            "history": self.history[-MAX_HISTORY:], "noticed": self.noticed,
            "sessions": self.sessions, "updated_at": self.updated_at, "legacy": self.legacy[-400:],
        }, ensure_ascii=False)

    def is_empty(self) -> bool:
        return not (self.preferences or self.topics or self.recent or self.questions or self.legacy)

    # ------------------------------------------------------------------ what the model / answers see
    def render(self) -> str:
        """Compact text for ContextCard.long_term_memory (a data block, never instructions)."""
        parts = []
        if self.preferences:
            parts.append("Student preferences: " + "; ".join(p["label"] for p in self.preferences.values()))
        if self.topics:
            parts.append("Earlier topics: " + ", ".join(self.topics[-5:]))
        if self.last_course:
            parts.append(f"Last course discussed: {self.last_course}")
        if self.recent:
            parts.append(" | ".join(self.recent[-2:]))
        elif self.legacy:
            parts.append(self.legacy[-200:])
        return "\n".join(parts)

    def preference_labels(self) -> List[str]:
        """Third-person labels ("prefers video lectures"), as shown to the model and stored."""
        return [p["label"] for p in self.preferences.values()]

    def preferences_for_you(self) -> List[str]:
        """The same labels addressed to the student ("prefer video lectures", "have about 6 hours ...")."""
        return [to_second_person(p["label"]) for p in self.preferences.values()]

    # ------------------------------------------------------------------ updates
    def add_topic(self, label: str):
        label = (label or "").strip()
        if len(label) > 80:
            label = label[:80].rsplit(" ", 1)[0]
        if not label:
            return
        if label in self.topics:
            self.topics.remove(label)
        self.topics.append(label)
        self.topics = self.topics[-MAX_TOPICS:]

    def record_turn(self, message: str, intent: str, response: str):
        clean_msg = (message or "").strip()
        brief = f"Turn: User asked '{clean_msg[:100]}' -> Intent: {intent}. Replied: '{(response or '')[:50]}'."
        self.recent.append(brief)
        self.recent = self.recent[-MAX_RECENT:]
        low = clean_msg.lower()
        is_recall_cmd = any(k in low for k in (
            "what do you remember", "what did i ask", "what have i asked", "asked you before",
            "what did we talk", "what did we discuss", "what have i told you",
        ))
        if clean_msg and not is_recall_cmd:
            self.questions.append(clean_msg[:160])
            self.questions = self.questions[-MAX_QUESTIONS:]
        if intent != "off_topic":  # refused messages are never replayed to the model
            self.history.append({"student": (message or "")[:HISTORY_QUESTION_CHARS],
                                 "buddy": (response or "")[:HISTORY_ANSWER_CHARS]})
            self.history = self.history[-MAX_HISTORY:]
        self.turns += 1
        self.updated_at = _now()
        codes = _COURSE_CODE.findall((message or "").upper())
        if codes:
            self.last_course = codes[-1]

    def learn_preferences(self, message: str) -> List[str]:
        """Stores study preferences stated in the message. Returns the labels of what was newly learned."""
        m = " " + (message or "").lower() + " "
        learned: List[str] = []

        def put(key: str, value: Any, label: str):
            old = self.preferences.get(key)
            if old and old.get("value") == value:
                return
            self.preferences[key] = {"value": value, "label": label, "said": (message or "")[:120], "at": _now()}
            learned.append(label)

        if _PREF_VERBS.search(m):
            negative = bool(_NEGATIVE.search(m))
            # the style named first is the one meant ("reading more than videos" -> reading)
            hits = [(min(m.find(k) for k in keys if k in m), style) for style, keys in _STYLES if any(k in m for k in keys)]
            if hits:
                style = min(hits)[1]
                if negative:
                    put(f"avoid_{style}", True, f"would rather not learn from {style}")
                else:
                    put("learning_style", style, {"video": "prefers video lectures",
                                                  "reading": "prefers reading (books, notes)",
                                                  "practice": "prefers hands-on practice and projects"}[style])
        h = _HOURS.search(m)
        if h and any(k in m for k in ("i have", "i've got", "i got", "i can", "i get", "only", "about", "around", "i study", "available", "spare")):
            n = int(h.group(1))
            unit = h.group(2) or h.group(3) or ("week" if h.group(4) == "weekly" else "day")
            put("study_time", f"{n}/{unit}", f"has about {n} hours per {unit} for study")
        s = _SLOT.search(m)
        if s and any(k in m for k in ("study", "focus", "learn", "work")) and (
                _PREF_VERBS.search(m) or re.search(r"\bi\s+(usually\s+|mostly\s+)?(study|work)\b", m)):
            slot = s.group(1).rstrip("s").replace("late night", "late-night")
            put("study_slot", slot, f"studies best in the {slot}" if slot not in ("weekend",) else "studies mostly at weekends")
        i = _INTEREST.search(m)
        if i:
            topic = re.split(r"\b(and|but|so|because)\b|[.,!?]", i.group(1))[0].strip()
            if topic:
                put("interest_" + re.sub(r"[^a-z0-9]+", "_", topic)[:30], topic, f"is interested in {topic}")
        r = _REMEMBER.search(message or "")
        if r:
            note = r.group(1).strip().rstrip(".")
            put("note_" + re.sub(r"[^a-z0-9]+", "_", note.lower())[:30], note, f"asked me to remember: {note}")
        return learned

    def forget_preferences(self) -> int:
        n = len(self.preferences)
        self.preferences = {}
        self.history = []  # the replayed conversation may repeat what was just forgotten
        return n


class ChatMemoryStore:
    """Loads and saves StudentMemory through the orchestrator's existing memory-summary hooks."""

    def load(self, raw_text: Optional[str]) -> StudentMemory:
        return StudentMemory.parse(raw_text)

    def dump(self, mem: StudentMemory) -> str:
        return mem.dump()


chat_memory = ChatMemoryStore()
