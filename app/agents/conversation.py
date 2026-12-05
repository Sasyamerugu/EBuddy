"""
Conversation layer for Agent 4: the multi-turn behaviour on top of single-message routing.

  * memory      - remembers stated study preferences across sessions, recalls them on request
                  ("what do you remember about me?") and when the student comes back ("hi")
  * follow-ups  - "what are its prerequisites?" resolves "it" to the course discussed last
  * side questions - faculty, research areas, course facts, prerequisites and rules are answered, then the
                  reply returns the student to their plan ("Back to your plan: ...")
  * clarifying  - a vague goal change ("I want to change my goal", "something with computers") gets one
                  clarifying question with real goal options from the knowledge base, never a guessed goal

Everything here is deterministic and reads only the plan, the knowledge base and the stored memory.
Guardrails run before this layer (blocked messages never reach it).
"""
import re
from typing import Any, Dict, List, Optional

from app.contracts.chat import ContextCard, Intent
from app.services.chat_memory import to_second_person

_CODE = re.compile(r"\b[A-Z]{2}\d[A-Z]\d{3}(?:_[A-Z]+)?\b")
_PRONOUN = re.compile(r"\b(it|its|it's|this course|that course|the course|this subject|that subject|this one|that one)\b")
_STOP = {"the", "and", "for", "with", "who", "what", "which", "are", "is", "on", "in", "of", "a", "an", "to", "me", "my",
         "about", "working", "work", "works", "professor", "professors", "prof", "faculty", "research", "researching",
         "does", "do", "any", "there", "tell", "area", "areas", "lab", "labs", "can", "i", "systems", "system",
         "engineering", "department", "here", "at", "institute", "doing", "guide", "guides", "mentor", "under"}

GREETINGS = re.compile(r"^\s*(hi|hello|hey|hii+|good\s+(morning|afternoon|evening)|namaste|yo)\b[\s!.,]*(there|buddy)?[\s!.]*$")
RECALL = ("what do you remember", "what do you know about me", "do you remember", "what did we talk", "what did we discuss",
          "last time we", "my preferences", "what have i told you", "remember me",
          "what did i ask", "what have i asked", "asked you before", "asked before",
          "earlier question", "previous question", "last question", "chat history", "conversation history")
FORGET = ("forget my preferences", "forget what i told you", "clear my preferences", "delete my preferences", "forget everything")
FOCUS = ("this week", "focus on", "what should i do", "what should i study", "how should i study", "how do i study",
         "study plan", "what next", "what's next", "whats next", "where were we", "back to my plan",
         "back to the plan", "continue my plan", "continue with my plan", "next step",
         "what do i do now", "today's plan", "todays plan", "study today",
         "mid-sem", "midsem", "end-sem", "endsem")
VAGUE_GOAL = ("not sure what i want", "don't know what i want", "dont know what i want", "confused about my career",
              "which career", "what career", "not sure about my goal", "unsure about my goal", "don't know my goal",
              "help me choose a goal", "help me pick a goal", "change my goal", "change goal", "new goal", "different goal",
              "rethink my goal", "reconsider my goal", "something good in future", "something in future",
              "do something good", "good future", "good career", "do in future", "career in future",
              "future career", "what should i do in future", "what can i do in future", "help me decide",
              "confused about future", "not sure about future", "explore career", "career options")
PREREQ = ("prerequisite", "prereq", "pre-requisite", "before taking", "need before", "required before", "requirements for")
COURSE_FACT = ("what is", "tell me about", "details of", "details about", "how many credits", "credits does", "who teaches",
               "syllabus of", "what does", "info on", "information on", "about")

# Vague words -> goal ids worth offering. Only goals that exist for the programme are shown.
VAGUE_MAP = [
    (("computer", "computers", "coding", "code", "programming", "software", "it job", "tech job", "app", "web"),
     ["GOAL_TRACK_SDE", "GOAL_TRACK_AIML", "GOAL_TRACK_DA"]),
    (("data", "analytics", "numbers", "statistics"), ["GOAL_TRACK_DA", "GOAL_TRACK_AIML"]),
    (("ai", "artificial intelligence", "ml", "intelligent"), ["GOAL_TRACK_AIML", "GOAL_TRACK_DA"]),
    (("business", "management", "money", "manager", "consulting", "finance"), ["GOAL_MBA_CAT", "GOAL_STARTUP_FOUNDER"]),
    (("own company", "start something", "build a company", "entrepreneur"), ["GOAL_STARTUP_FOUNDER"]),
    (("government", "civil", "public service", "administration"), ["GOAL_UPSC_CSE"]),
    (("study further", "masters", "higher", "research", "professor", "phd", "teaching"),
     ["GOAL_EE_RES_HIGHER_STUDIES", "GOAL_MM_RES_HIGHER_STUDIES"]),
    (("core", "hardware", "chips", "electronics", "circuits", "electrical"), ["GOAL_EE_CORE_VLSI", "GOAL_EE_CORE_POWER"]),
    (("energy", "power", "grid", "renewable"), ["GOAL_EE_CORE_POWER"]),
    (("metals", "materials", "steel", "metallurgy"), ["GOAL_MM_RES_HIGHER_STUDIES"]),
]
ORDINALS = {"1": 0, "one": 0, "first": 0, "2": 1, "two": 1, "second": 1, "3": 2, "three": 2, "third": 2,
            "4": 3, "four": 3, "fourth": 3}


def _tokens(text: str) -> List[str]:
    out = []
    for w in re.findall(r"[a-z]+", (text or "").lower()):
        if len(w) > 2 and w not in _STOP:
            out.append(w[:-1] if w.endswith("s") and len(w) > 4 else w)
    return out


class ConversationLayer:
    # ------------------------------------------------------------------ knowledge lookups
    @staticmethod
    def _planner():
        from app.services.plan_service import plan_service
        return plan_service

    def course_title(self, code: str) -> str:
        from app.kb.course_notes import course_notes
        info = self._planner().planner.course_info
        for cid in course_notes.resolve(code) or [code]:
            if cid in info:
                return info[cid].get("title") or ""
        return ""

    def prereq_answer(self, code: str, card: ContextCard) -> Optional[str]:
        from app.kb.course_notes import course_notes
        ps = self._planner()
        ids = course_notes.resolve(code) or [code]
        known = [cid for cid in ids if cid in ps.planner.course_info]
        if not known:
            return None
        blocks = []
        for cid in known:
            title = ps.planner.course_info[cid].get("title") or ""
            pre = sorted(set(ps.validator.prereqs.get(cid, []) or []) | set(ps.planner.rule_engine.prereqs.get(cid, set())))
            if pre:
                names = [f"{p} {ps.planner.course_info.get(p, {}).get('title', '')}".strip() for p in pre]
                done = set()
                try:
                    from app.services.onboarding_service import onboarding_service
                    done = set(onboarding_service.completed_courses.get(card.student_id, []) or [])
                except Exception:
                    pass
                lines = [f"- {n}" + (" (you have completed this)" if p in done else "") for p, n in zip(pre, names)]
                blocks.append(f"**Prerequisites for {course_notes.display_code(cid)} {title}:**\n" + "\n".join(lines))
            else:
                blocks.append(f"**{course_notes.display_code(cid)} {title}** has no prerequisite recorded in the curriculum "
                              "files. Check the course page or ask the course coordinator if you are unsure.")
            blocks[-1] += "".join(f"\n**Note:** {n['text']}" for n in course_notes.notes_for(cid))
        return "\n\n".join(blocks) + "\n*Source: curriculum prerequisite table in the knowledge base.*"

    def faculty_by_area(self, message: str) -> Optional[str]:
        from app.kb.core_to_core_repo import core_kb_repo as kb
        words = set(_tokens(message))
        if not words:
            return None
        area_tokens = {aid: set(_tokens(a.name)) for aid, a in kb.research_areas.items()}
        freq: Dict[str, int] = {}
        for toks in area_tokens.values():
            for t in toks:
                freq[t] = freq.get(t, 0) + 1
        scored = []
        for aid, toks in area_tokens.items():
            hit = words & toks
            if len(hit) >= 2 or any(freq.get(t, 0) == 1 for t in hit):
                scored.append((len(hit), aid))
        if not scored:
            return None
        best = max(s for s, _ in scored)
        areas = [aid for s, aid in scored if s == best][:2]
        blocks = []
        for aid in areas:
            area = kb.research_areas[aid]
            people = []
            for fid, fac in kb.faculty.items():
                if any(fa.area_id == aid for fa in kb.get_faculty_areas(fid)):
                    people.append(f"- {fac.name} ({fac.department}){' - ' + fac.lab_name if fac.lab_name else ''}; "
                                  f"takes UG students: {fac.takes_ug_students}")
            if people:
                blocks.append(f"**Faculty working on {area.name}:**\n" + "\n".join(people[:6]))
        if not blocks:
            return None
        return "\n\n".join(blocks) + "\n*Source: faculty directory in the knowledge base (profile pages are linked on the Faculty screen).*"

    def course_fact(self, code: str, student_id: str, card: ContextCard) -> Optional[str]:
        from app.services.chat_service import chat_service
        pinned = {"plan_version": self._plan_version(student_id), "goal_name": card.goal_name}
        try:
            text = chat_service.handle_side_question(student_id, code, pinned)
        except Exception:
            return None
        if not text:
            return None
        # the legacy footer is replaced by the shared "back to your plan" line
        return re.sub(r"\n\n\*\(This was a side inquiry\..*?\)\*$", "", text, flags=re.S)

    def other_side_question(self, message: str, student_id: str, card: ContextCard) -> Optional[str]:
        """Faculty names, MBA terms, GATE portals, credit cap: the legacy side-question handler, minus course codes."""
        if _CODE.search(message.upper()):
            return None
        from app.services.chat_service import chat_service
        pinned = {"plan_version": self._plan_version(student_id), "goal_name": card.goal_name}
        try:
            text = chat_service.handle_side_question(student_id, message, pinned)
        except Exception:
            return None
        if not text:
            return None
        return re.sub(r"\n\n\*\(This was a side inquiry\..*?\)\*$", "", text, flags=re.S)

    def _plan_version(self, student_id: str):
        p = self._planner().get_plan(student_id)
        return p.version if p else 1

    # ------------------------------------------------------------------ plan focus
    @staticmethod
    def current_items(card: ContextCard) -> List[Dict[str, Any]]:
        cur = [it for it in card.current_plan_items if it.get("semester_number") == card.current_semester]
        return cur or [it for it in card.current_plan_items if it.get("planning_status") in (None, "current")]

    def focus_line(self, card: ContextCard) -> str:
        items = self.current_items(card)
        if not items:
            return "Back to your plan: open My plan to see this semester's items."
        practice = [it for it in items if it.get("item_type") != "course"]
        courses = [it for it in items if it.get("item_type") == "course"]
        pick = (practice[:1] + courses[:2]) if practice else courses[:2]
        names = [self._label(it) for it in pick]
        return f"Back to your plan: this semester your next focus is {', '.join(names)}. Ask \"what should I focus on this week?\" to continue."

    @staticmethod
    def _label(it: Dict[str, Any]) -> str:
        code = it.get("course_id")
        title = (it.get("title") or it.get("item_type") or "").strip()
        return f"{code} {title}".strip() if code and code not in title else title

    @staticmethod
    def _study_hours_budget(message: str, memory: Any = None) -> Optional[float]:
        """Extract a weekly study-hours limit from the message or stored memory preferences."""
        m = (message or "").lower()
        hm = re.search(r"\b(\d{1,2})(?:\s*-\s*\d{1,2})?\s*(?:hours?|hrs?|h)\s*(?:(?:a|per|each|every)\s*(week|day)|/\s*(week|day)|(weekly|daily))?\b", m)
        if hm and any(k in m for k in ("i have", "i've got", "i got", "only", "about", "around", "limit", "budget", "week", "daily")):
            n = float(hm.group(1))
            unit = hm.group(2) or hm.group(3) or ("week" if hm.group(4) == "weekly" else ("day" if hm.group(4) == "daily" else "week"))
            return n * 7.0 if unit == "day" else n
        if memory is not None:
            st = (getattr(memory, "preferences", {}) or {}).get("study_time") or {}
            val = str(st.get("value") or "")
            if "/" in val:
                num_s, unit = val.split("/", 1)
                try:
                    n = float(num_s)
                    return n * 7.0 if unit == "day" else n
                except ValueError:
                    pass
        return None

    def weekly_focus(self, message: str, card: ContextCard, prefs: List[str], memory: Any = None) -> str:
        items = self.current_items(card)
        if not items:
            return ("Your plan has no items for this semester yet. Open My plan and press Rebuild, or take the diagnostic "
                    "so the planner knows where to start.")
        practice = [it for it in items if it.get("item_type") != "course"]
        courses = [it for it in items if it.get("item_type") == "course"]
        is_exam = any(k in message.lower() for k in ("exam", "mid-sem", "midsem", "end-sem", "endsem"))
        budget_h = self._study_hours_budget(message, memory=memory)

        if budget_h is not None and budget_h > 0:
            # Allocate inside the stated weekly hours limit without creating a rigid timetable.
            core_courses = [it for it in courses if str(it.get("item_id", "")).startswith(("ITEM_CORE_", "ITEM_BACKLOG_", "ITEM_PREREQ_"))]
            other_courses = [it for it in courses if it not in core_courses]
            ordered = (core_courses + practice + other_courses) if is_exam else (core_courses[:3] + practice[:2] + other_courses)
            # Deduplicate by label while keeping order
            seen_labels = set()
            unique_items = []
            for it in ordered:
                lbl = self._label(it)
                if lbl and lbl not in seen_labels:
                    seen_labels.add(lbl)
                    unique_items.append(it)
            max_slots = max(2, min(len(unique_items), int(budget_h // 1.0) or 2, 4))
            chosen = unique_items[:max_slots]
            deferred = unique_items[max_slots:]

            # Split budget_h in 0.5h increments summing exactly to budget_h
            half_units = max(len(chosen), int(round(budget_h * 2)))
            base, rem = divmod(half_units, len(chosen))
            allocs = [(base + (1 if idx < rem else 0)) / 2.0 for idx in range(len(chosen))]

            head = (f"**Focused {'exam-week ' if is_exam else ''}study plan within your {budget_h:g}-hour/week limit "
                    f"(Semester {card.current_semester}, {card.goal_name}):**")
            lines = [head]
            if is_exam:
                lines.append("CGPA protection: prioritizing core semester courses and weak-skill revision first; you pick when to do each block.")
            for it, alloc in zip(chosen, allocs):
                lines.append(f"- {self._label(it)}: **{alloc:g} h/week**")
            if deferred:
                lines.append("Kept light / deferred to stay under your "
                             f"{budget_h:g} h/week cap: " + ", ".join(self._label(it) for it in deferred[:3]) + ".")
            weak = sorted([g for g in card.skill_gaps if isinstance(g.get("estimated_level"), (int, float))],
                          key=lambda g: g["estimated_level"])[:2]
            if weak:
                lines.append("Weakest assessed skills right now: " + ", ".join(f"{g['skill_id']} ({g['estimated_level']:.0f}%)" for g in weak) + ".")
            style = next((p for p in prefs if p.startswith("prefers ")), None)
            if style:
                lines.append(f"You told me you {to_second_person(style)}, so in Learn & practise start with resources of that kind.")
            lines.append("*Source: your current roadmap (deterministic planner) and your stored study-time limit.*")
            return "\n".join(lines)

        lines = [f"**Your focus for Semester {card.current_semester} ({card.goal_name}):**"]
        for it in practice[:3]:
            hrs = it.get("estimated_hours")
            lines.append(f"- {self._label(it)}" + (f" (about {hrs:g} h in total)" if isinstance(hrs, (int, float)) and hrs else ""))
        for it in courses[:4]:
            hrs = it.get("prep_hours_weekly")
            lines.append(f"- {self._label(it)}" + (f" (about {hrs:g} h a week)" if isinstance(hrs, (int, float)) and hrs else ""))
        weak = sorted([g for g in card.skill_gaps if isinstance(g.get("estimated_level"), (int, float))],
                      key=lambda g: g["estimated_level"])[:2]
        if weak:
            lines.append("Weakest assessed skills right now: " + ", ".join(f"{g['skill_id']} ({g['estimated_level']:.0f}%)" for g in weak) + ".")
        if is_exam:
            lines.append("In an exam week, keep only the course items and short revision; ask me to \"reduce my workload\" "
                         "and I will propose a lighter week for you to approve.")
        style = next((p for p in prefs if p.startswith("prefers ")), None)
        if style:
            lines.append(f"You told me you {to_second_person(style)}, so in Learn & practise start with resources of that kind.")
        lines.append("*Source: your current roadmap (deterministic planner).*")
        return "\n".join(lines)

    # ------------------------------------------------------------------ goals
    def goal_options(self, message: str, card: ContextCard) -> List[Dict[str, str]]:
        from app.services.onboarding_service import onboarding_service
        prog = card.programme_id or ""
        allowed = {}
        for g in onboarding_service.goal_repo.list_all():
            gid = g.goal_id
            if gid == card.goal_id:
                continue
            if prog == "BTECH_EE" and gid.startswith("GOAL_MM_"):
                continue
            if prog in ("BTECH_MM", "BTECH_MME") and gid.startswith("GOAL_EE_"):
                continue
            allowed[gid] = g.name
        m = f" {message.lower()} "
        wanted: List[str] = []
        for keys, gids in VAGUE_MAP:
            if any(re.search(r"\b" + re.escape(k) + r"\b", m) for k in keys):
                wanted += [g for g in gids if g in allowed and g not in wanted]
        if not wanted:  # nothing to narrow by: offer a spread of directions
            for g in ("GOAL_TRACK_SDE", "GOAL_TRACK_DA", "GOAL_MBA_CAT", "GOAL_EE_RES_HIGHER_STUDIES",
                      "GOAL_MM_RES_HIGHER_STUDIES", "GOAL_EE_CORE_VLSI", "GOAL_UPSC_CSE"):
                if g in allowed and g not in wanted:
                    wanted.append(g)
        return [{"goal_id": g, "name": allowed[g]} for g in wanted[:4]]

    @staticmethod
    def pick_option(message: str, options: List[Dict[str, str]]) -> Optional[str]:
        m = message.lower().strip()
        # 1. the full name or id (what the option buttons send)
        for o in options:
            if o["name"].lower() in m or o["goal_id"].lower() in m:
                return o["goal_id"]
        # 2. "2", "the second one"
        words = re.findall(r"[a-z0-9]+", m)
        if len(words) <= 4:
            for w in words:
                if w in ORDINALS and ORDINALS[w] < len(options):
                    return options[ORDINALS[w]]["goal_id"]
        # 3. distinctive words only ("career", "track" appear in every option), and only one clear winner
        generic = {"career", "track", "pathway", "path", "goal", "role", "the", "and"}
        said = set(_tokens(m)) - generic
        scored = sorted(((len(said & (set(_tokens(o["name"])) - generic)), o["goal_id"]) for o in options), reverse=True)
        if scored and scored[0][0] >= 1 and (len(scored) == 1 or scored[0][0] > scored[1][0]):
            return scored[0][1]
        return None

    @staticmethod
    def clarify_text(options: List[Dict[str, str]], again: bool = False) -> str:
        head = ("I still can't tell which goal you mean. " if again else
                "Happy to change your goal. Which direction do you mean? ")
        opts = "\n".join(f"{i + 1}. {o['name']}" for i, o in enumerate(options))
        return (f"{head}Here are goals in the knowledge base that fit what you said:\n{opts}\n\n"
                "Reply with a number or a name, or describe what you would like to do after graduating. "
                "Nothing changes until you approve a proposal.")

    @staticmethod
    def is_vague_goal_request(message: str) -> bool:
        m = message.lower()
        if any(k in m for k in VAGUE_GOAL):
            return True
        return bool(re.search(r"\b(do something|something good|good career|what to do|not sure|figure out)\b.*\b(future|career|life|ahead)\b", m))

    # ------------------------------------------------------------------ memory replies
    @staticmethod
    def recall_text(mem, card: ContextCard) -> str:
        if mem.is_empty():
            return ("We haven't talked before, so I don't have anything stored yet. Tell me how you like to study "
                    "(for example \"I prefer video lectures\" or \"I have 6 hours a week\") and I will remember it next time.")
        lines = ["**What I remember from our earlier chats:**"]
        prefs = mem.preferences_for_you()
        lines.append("- You " + "; you ".join(prefs) + "." if prefs else "- No study preferences yet.")
        questions = list(getattr(mem, "questions", []) or [])
        if not questions and getattr(mem, "recent", None):
            for entry in mem.recent:
                qm = re.search(r"User asked '([^']+)'", entry)
                if qm:
                    questions.append(qm.group(1))
        if questions:
            lines.append("- Earlier questions you asked: " + "; ".join(f'"{q}"' for q in questions[-5:]) + ".")
        if mem.topics:
            lines.append("- We talked about: " + ", ".join(mem.topics[-5:]) + ".")
        if mem.last_course:
            lines.append(f"- The last course we discussed was {mem.last_course}.")
        lines.append(f"- Your goal on record is {card.goal_name} (Semester {card.current_semester}).")
        lines.append("Say \"forget my preferences\" to clear what I stored.")
        return "\n".join(lines)

    @staticmethod
    def greeting_text(mem, card: ContextCard, name: str = "") -> str:
        hello = f"Hi{(' ' + name) if name else ''}!"
        if mem.is_empty() or (not mem.topics and not mem.preferences):
            return (f"{hello} I'm your learning buddy for {card.goal_name}. Ask me why a course is on your roadmap, what to "
                    "focus on this week, or about a course, faculty member or rule.")
        bits = []
        if mem.topics:
            bits.append(f"last time we talked about {mem.topics[-1]}")
        prefs = mem.preferences_for_you()
        if prefs:
            bits.append(f"I remember you {prefs[0]}")
        return (f"{hello} Welcome back - " + " and ".join(bits) + ". "
                "Want to pick up where we left off, or ask \"what should I focus on this week?\"")


conversation = ConversationLayer()
