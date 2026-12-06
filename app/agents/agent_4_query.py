import logging
import re
import uuid
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone

from app.contracts.chat import ContextCard, Intent
from app.contracts.proposal import ChangeProposal
from app.llm.tasks.intent_router import IntentRouter
from app.llm.tasks.answerer import Answerer
from app.llm import guardrails

class QueryAdaptationAgent:
    """
    AGENT 4 — QUERY / PERSONAL ADAPTATION AGENT
    
    Responsibilities:
    1. Conversational assistant for curriculum guidance, doubts, and personal life changes.
    2. Understands student queries (e.g., "I have exams this week, reduce workload", "This resource is difficult").
    3. If query is informative/conceptual: Answers directly grounded in verified institutional data.
    4. If roadmap modification is requested: Creates a structured ChangeProposal and asks for student approval.
    5. CANNOT MODIFY ROADMAP DIRECTLY: Submits proposal to the queue; only Agent 1 can write.
    """
    def __init__(self):
        self.router = IntentRouter()
        self.answerer = Answerer()

    GOAL_KEYWORDS = [
        (("data analyst", "data analytics", "analyst role"), "GOAL_TRACK_DA"),
        (("machine learning", "ai/ml", "aiml", " ai ", "deep learning", "ml engineer"), "GOAL_TRACK_AIML"),
        (("sde", "software", "developer", "coding job"), "GOAL_TRACK_SDE"),
        (("mba", " cat ", "management"), "GOAL_MBA_CAT"),
        (("upsc", "civil service", "ias"), "GOAL_UPSC_CSE"),
        (("startup", "founder", "entrepreneur"), "GOAL_STARTUP_FOUNDER"),
        (("vlsi", "semiconductor"), "GOAL_EE_CORE_VLSI"),
        (("power system", "smart grid", "core power"), "GOAL_EE_CORE_POWER"),
    ]

    # Phrases that on their own ask for a lighter week.
    WORKLOAD_REQUESTS = ("reduce my workload", "reduce workload", "reduce my load", "reduce the load", "lighter", "lighten",
                         "less time", "no time", "too busy", "i'm busy", "i am busy", "too much work", "cut down", "cut back",
                         "30 min", "1 hour", "adjust my schedule", "adjust my plan", "adjust my workload", "free up time")
    # Events that justify a lighter week, and softer verbs that only count when such an event is mentioned.
    WORKLOAD_EVENTS = ("exam", "mid-sem", "midsem", "end-sem", "endsem", "hackathon", "competition", "fest", "quiz week")
    WORKLOAD_SOFT_REQUESTS = ("reduce", "adjust", "busy", "pause", "postpone", "defer", "can't cope", "less work", "less study")
    _CREDIT_AMOUNT = re.compile(r"\b(\d{2})(?:\.\d)?\s*credits?\b")
    _SERIOUS_DISTRESS = re.compile(
        r"\b(suicid\w*|kill\s+myself|end\s+my\s+life|self[\s-]?harm|hurt\s+myself|don'?t\s+want\s+to\s+live|"
        r"can'?t\s+go\s+on|hopeless|severe\s+depression)\b"
    )
    _STRESS_QUIZ = re.compile(
        r"\b(stress\w*|anxious|anxiety|overwhelm\w*|burn(?:ed|t)?\s*out|panic\w*|struggl\w*|"
        r"failed\s+(?:a|my|the)\s+(?:quiz|test|exam)|did\s+badly\s+on)\b"
    )
    _DROP_COURSE = re.compile(
        r"\b(don'?t\s+want\s+to\s+take|do\s+not\s+want\s+to\s+take|don'?t\s+want|drop|skip|remove|replace|swap|"
        r"instead\s+of|alternative\s+to|give\s+me\s+another|change\s+from)\b"
    )
    _ELECTIVE_ADVICE = re.compile(
        r"\b(which|what|suggest|recommend|best|good)\b.*\belectives?\b|\belectives?\b.*\b(for|role|track|take)\b|"
        r"\b(recommend|suggest)\b.*\bcourses?\b.*\bfor\b"
    )
    _ADVISORY_OR_COMPARISON = re.compile(
        r"\b(mismatch|clash|diverge\w*|contradict\w*|match\s+my\s+goal|fit\s+my\s+goal|align\w*\s+with\s+my\s+goal|"
        r"placement[\s-]?ready|demonstrated\s+(?:mastery|proficiency)|"
        r"ms/phd|\bphd\b|m\.?tech|higher\s+stud\w*|abroad|research\s+elective\w*|ug\s+project\w*|"
        r"protect\s+(?:my|core)\s+cgpa|without\s+hurting\s+(?:my\s+)?cgpa|keep\s+my\s+cgpa|raise\s+my\s+cgpa|improve\s+my\s+cgpa|"
        r"upsc|startup|founder|entrepreneur)\b"
    )
    _RESOURCE_ASK = re.compile(
        r"\b(resource\w*|textbook\w*|book\w*|nptel|video\w*|playlist\w*|lecture\w*|material\w*|reference\w*)\b"
    )

    def wants_workload_reduction(self, message: str) -> bool:
        """True only when the student asks for less work; mentioning an exam alone ("when is the GATE exam?") is not a request."""
        m = message.lower()
        if any(k in m for k in self.WORKLOAD_REQUESTS):
            return True
        return any(e in m for e in self.WORKLOAD_EVENTS) and any(k in m for k in self.WORKLOAD_SOFT_REQUESTS)

    @staticmethod
    def _credit_cap_rules() -> tuple[float, float, float]:
        try:
            from app.services.plan_service import plan_service
            re_engine = plan_service.planner.rule_engine
            return (
                re_engine.regular_credit_cap(),
                re_engine.probation_credit_cap(),
                re_engine.probation_cgpa_threshold(),
            )
        except Exception:
            return (26.0, 18.0, 6.0)

    @classmethod
    def _regular_credit_cap(cls) -> float:
        return cls._credit_cap_rules()[0]

    def requested_credit_load(
        self,
        message: str,
        student_id: Optional[str] = None,
        card: Optional[ContextCard] = None,
    ) -> Optional[float]:
        """Credits the student asks to register for, when the message is an overload request; None otherwise."""
        m = message.lower()
        amounts = [float(x) for x in self._CREDIT_AMOUNT.findall(m)]
        reg_cap, prob_cap, prob_cgpa = self._credit_cap_rules()
        cgpa = card.cgpa if card is not None else None
        backlogs = 0
        if student_id:
            try:
                from app.services.onboarding_service import onboarding_service
                st = onboarding_service.students.get(student_id)
                if st is not None:
                    cgpa = st.cgpa
                    backlogs = st.backlogs
            except Exception:
                pass
        on_probation = (cgpa is not None and float(cgpa) < prob_cgpa)
        applicable_cap = prob_cap if (on_probation or backlogs > 0) else reg_cap
        above_cap = [a for a in amounts if a > applicable_cap]
        asks = any(k in m for k in ("want", "take", "register", "allow", "let me", "please", "can i", "add"))
        if "overload" in m or (above_cap and asks) or ("exceed" in m and "credit" in m and asks):
            return max(above_cap) if above_cap else max(30.0, applicable_cap + 4.0)
        return None

    _catalogue_codes: Optional[set] = None

    @staticmethod
    def _skill_label(gap: Dict[str, Any]) -> str:
        sid = gap.get("skill_id") or ""
        if gap.get("skill_name"):
            return gap["skill_name"]
        try:
            from app.services.plan_service import plan_service
            return plan_service.planner.skill_names.get(sid, sid)
        except Exception:
            return sid

    @classmethod
    def catalogue_course_codes(cls) -> set:
        """Every code a student may legitimately see (internal id, printed code, display code) from the live course KB."""
        codes = set()
        try:
            from app.services.plan_service import plan_service
            for cid, info in plan_service.planner.course_info.items():
                codes.update(x for x in (cid, info.get("display_code")) if x)
        except Exception:
            pass
        if not codes:
            try:
                from app.kb.repositories import CourseRepo
                for cid, c in CourseRepo()._courses.items():
                    codes.update(x for x in (cid, c.course_code, c.display_code) if x)
            except Exception:
                # with an empty catalogue every course code would be stripped from LLM answers
                logging.getLogger("ebuddy.agent4").exception("Course catalogue could not be loaded for answer checking")
        return codes

    def detect_target_goal(self, message: str, programme_id: str) -> Optional[str]:
        """Deterministic mapping of a goal-switch request to a knowledge-base goal id (None when unclear)."""
        m = f" {message.lower()} "
        if any(k in m for k in ("higher studies", "m.tech", "mtech", "gate", "phd", "research")):
            return "GOAL_MM_RES_HIGHER_STUDIES" if "MM" in (programme_id or "") else "GOAL_EE_RES_HIGHER_STUDIES"
        for keys, gid in self.GOAL_KEYWORDS:
            if any(k in m for k in keys):
                return gid
        return None

    # ------------------------------------------------------------------ generated answers
    def _generated_answer(self, question: str, card: ContextCard, memory: Any) -> Dict[str, Any]:
        """Asks the model with the student's plan, memory, recent conversation and any course named in the question."""
        # Codes in the catalogue are real even when they are not in this plan (e.g. a prerequisite already passed);
        # only codes that exist nowhere in the knowledge base are stripped from the model's answer.
        valid_ids = {it.get("course_id") for it in card.current_plan_items if it.get("course_id")}
        valid_ids |= self.catalogue_course_codes()
        names = {g.get("skill_id"): self._skill_label(g) for g in card.skill_gaps}
        return self.answerer.answer(question, card, valid_ids, history=list(getattr(memory, "history", None) or []),
                                    skill_names=names, extra_facts=self._course_facts(question))

    @staticmethod
    def _course_facts(message: str) -> List[str]:
        facts: List[str] = []
        try:
            from app.kb.course_notes import course_notes
            for code in dict.fromkeys(re.findall(r"\b[A-Z]{2}\d[A-Z]\d{3}(?:_[A-Z]+)?\b", message.upper())):
                for cid in course_notes.resolve(code)[:3]:
                    notes = " ".join(n["text"] for n in course_notes.notes_for(cid))
                    facts.append(f"{course_notes.describe(cid)}. {notes}".strip())
        except Exception:
            logging.getLogger("ebuddy.agent4").exception("Course facts could not be added to the answer context")
        return facts[:6]

    def _unavailable_text(self, card: ContextCard) -> str:
        """What the student reads when no model answer exists: say so, then show real plan facts."""
        lines = ["I can't write a full answer to that right now because the AI model is switched off or did not respond. "
                 f"Here is what your records show for {card.goal_name}, Semester {card.current_semester}:"]
        items = self.answerer.current_items(card)
        if items:
            lines.append("- **This semester:** " + ", ".join(
                " ".join(x for x in (it.get("course_id"), it.get("title")) if x) or str(it.get("item_type"))
                for it in items[:4]))
        weakest = self.answerer.weakest_skills(card, 3)
        lines.append("- **Weakest assessed skills:** " + (", ".join(
            f"{self._skill_label(g)} (level {float(g.get('estimated_level') or 0):.0f})" for g in weakest)
            or "none assessed yet"))
        lines.append("You can still ask \"why is <course code> on my roadmap\" or \"what should I focus on this week?\".")
        return "\n".join(lines)

    # ------------------------------------------------------------------ multi-turn conversation
    def _find_existing_pending_goal_proposal(self, student_id: str, target_goal_id: Optional[str]) -> Optional[ChangeProposal]:
        if not target_goal_id:
            return None
        try:
            from app.services.roadmap_orchestrator import roadmap_orchestrator
            for p in roadmap_orchestrator.list_pending_proposals(student_id):
                if p.proposal_type == "goal_pivot" and (p.proposed_modifications or {}).get("target_goal_id") == target_goal_id:
                    return p
        except Exception:
            pass
        return None

    def _goal_proposal(self, student_id: str, message: str, target_goal_id: Optional[str]) -> ChangeProposal:
        return ChangeProposal(
            proposal_id=f"PROP_GOAL_{uuid.uuid4().hex[:8]}",
            student_id=student_id,
            proposer_agent="agent_4_query",
            proposal_type="goal_pivot",
            status="pending_student_approval",
            reasoning=f"Student requested target goal modification: '{message}'.",
            proposed_modifications={
                "requested_query": message,
                "action": "recalibrate_skill_competencies",
                "target_goal_id": target_goal_id,
            },
            impact_summary="Recalibrates target skill thresholds and generates an aligned curriculum path; completed courses and evidence are kept.",
            created_at=datetime.now(timezone.utc)
        )

    @staticmethod
    def _reply(card: ContextCard, intent: Intent, text: str, **extra) -> Dict[str, Any]:
        out = {"inferred_intent": intent.value, "response": text, "proposal": None,
               "guardrail": {"blocked": False, "category": "ok"}, "llm_used": False, "disclaimer": card.disclaimer}
        out.update(extra)
        return out

    def _ask_goal_clarification(self, message: str, card: ContextCard, memory, again: bool = False) -> Dict[str, Any]:
        from app.agents.conversation import conversation
        options = conversation.goal_options(message, card)
        if again:  # keep the earlier options unless the new answer narrows them ("something with computers")
            prev = (memory.pending or {}).get("options") or []
            if prev and options == conversation.goal_options("", card):
                options = prev
        attempts = (memory.pending or {}).get("attempts", 0) + 1 if again else 1
        memory.pending = {"type": "goal_clarify", "options": options, "attempts": attempts, "asked": message[:120]}
        return self._reply(card, Intent.CLARIFICATION, conversation.clarify_text(options, again=again),
                           clarification={"question": "Which goal do you mean?", "options": options, "kind": "goal"},
                           topic="changing your goal")

    def _resolve_pending_goal(self, student_id: str, message: str, card: ContextCard, memory) -> Optional[Dict[str, Any]]:
        from app.agents.conversation import conversation
        pending = memory.pending or {}
        options = pending.get("options") or []
        target = conversation.pick_option(message, options) or self.detect_target_goal(message, card.programme_id)
        if target:
            memory.pending = None
            proposal = self._goal_proposal(student_id, f"{pending.get('asked', '')} -> {message}".strip(" ->"), target)
            name = next((o["name"] for o in options if o["goal_id"] == target), target)
            return self._reply(card, Intent.GOAL_CHANGE,
                               f"Got it: **{name}**. I have created a **Goal Recalibration Proposal**. Once approved, Agent 1 "
                               "will re-plan your electives and prerequisite sequences; completed courses and evidence are kept."
                               "\n\n👉 *Please confirm if you want to apply this target goal update.*",
                               proposal=proposal.model_dump(), topic=f"switching to {name}")
        if pending.get("attempts", 1) >= 2:
            memory.pending = None
            return self._reply(card, Intent.CLARIFICATION,
                               f"No problem - I have not changed anything, and your goal stays {card.goal_name}. When you "
                               "know more, tell me the role or exam you have in mind (for example \"data analyst\" or "
                               "\"GATE\") and I will set up a proposal.\n\n" + conversation.focus_line(card))
        return self._ask_goal_clarification(message, card, memory, again=True)

    @staticmethod
    def _is_plan_change_query(m: str) -> bool:
        return any(k in m for k in (
            "what changed", "what has changed", "how did my plan change", "how has my plan changed",
            "latest changes", "recent changes", "show my changes", "show my latest changes",
            "plan diff", "version history", "why did my plan change", "what's new in my plan", "whats new in my plan",
        ))

    @staticmethod
    def _is_credit_cap_query(m: str) -> bool:
        return any(kw in m for kw in (
            "credit cap", "maximum credit", "credit limit", "how many credits", "probation cap", "probation credit",
        ))

    @classmethod
    def _is_skills_query(cls, m: str) -> bool:
        if re.search(r"\b(why\s+(?:should|do|must|would)\s+i|how\s+(?:can|do|should)\s+i\s+improve)\b", m):
            return False
        if cls._ADVISORY_OR_COMPARISON.search(m):
            return False
        return any(kw in m for kw in (
            "weakest skill", "weak skill", "strongest skill", "what i know", "what do i know",
            "my skills", "skill gap", "skill gaps", "skill state", "my diagnostic score",
            "diagnostic scores", "my scores", "strengths and weaknesses",
            "which skills am i weak", "where am i weak", "weakest and strongest",
        ))

    @classmethod
    def _is_cgpa_standing_query(cls, m: str) -> bool:
        explicit_ask = bool(re.search(
            r"\b(what(?:'s|\s+is)\s+(?:my\s+)?(?:current\s+)?(?:cgpa|gpa)|tell\s+me\s+my\s+(?:cgpa|gpa)|"
            r"check\s+my\s+(?:cgpa|gpa)|am\s+i\s+on\s+probation|probation\s+status|academic\s+standing|"
            r"minor\s+eligib\w*|eligible\s+for\s+(?:a\s+)?minor)\b",
            m,
        ))
        if explicit_ask:
            return True
        if cls._ADVISORY_OR_COMPARISON.search(m):
            return False
        return bool(re.search(r"\b(my\s+cgpa|my\s+gpa)\b", m))

    @classmethod
    def _is_goal_branch_flags(cls, m: str) -> tuple[bool, bool, bool]:
        advisory = bool(cls._ADVISORY_OR_COMPARISON.search(m))
        explicit_goal = bool(re.search(r"\b(what(?:'s|\s+is)\s+my\s+(?:target\s+)?goal|which\s+goal|my\s+current\s+goal)\b", m))
        ask_goal = explicit_goal or (
            not advisory and "goal" in m and bool(re.search(r"\b(my\s+goal|goal\s+and)\b", m))
            and "change" not in m and "switch" not in m
        )
        ask_branch = bool(re.search(
            r"\b(my\s+branch|what\s+branch|which\s+branch|my\s+programme|my\s+program|which\s+programme|"
            r"what\s+semester\s+am\s+i|which\s+semester\s+am\s+i|my\s+current\s+semester|branch\s+and\s+goal|goal\s+and\s+branch)\b",
            m,
        ))
        ask_interests = (not advisory) and bool(re.search(r"\b(my\s+interests|my\s+aims|my\s+profile)\b", m))
        if ask_interests:
            ask_goal = True
            ask_branch = True
        return ask_goal, ask_branch, ask_interests

    @staticmethod
    def _is_backlog_query(m: str) -> bool:
        return bool(re.search(r"\b(backlogs?|any\s+backlogs?|have\s+backlogs?|pending\s+courses?|failed\s+courses?)\b", m)) and not any(
            k in m for k in ("reduce my workload", "reduce workload", "lighter")
        )

    @staticmethod
    def _is_completed_courses_query(m: str) -> bool:
        return bool(re.search(
            r"\b(completed\s+courses?|courses?\s+(?:have\s+i|i\s+have|i'?ve)\s+(?:already\s+)?(?:completed|passed|finished|taken)|"
            r"already\s+completed|courses?\s+i\s+(?:passed|finished|completed)|my\s+transcript)\b",
            m,
        ))

    @staticmethod
    def _is_current_courses_query(m: str) -> bool:
        return bool(re.search(
            r"\b(courses?\s+(?:am\s+i|i\s+am|i'?m)\s+taking|taking\s+this\s+semester|courses?\s+(?:for|in)\s+this\s+semester|"
            r"this\s+semester'?s?\s+courses?|current\s+semester\s+courses?|courses?\s+(?:in|on)\s+my\s+(?:plan|roadmap)|"
            r"what(?:'s|\s+is)\s+my\s+plan|show\s+my\s+plan)\b",
            m,
        ))

    @staticmethod
    def _is_weekly_hours_query(m: str) -> bool:
        return bool(re.search(
            r"\b(how\s+many\s+(?:study\s+)?hours|what\s+(?:is|are)\s+my\s+(?:weekly|study)\s+hours|"
            r"weekly\s+(?:hours|study)\s+(?:cap|limit|budget|set\s+to)|hours\s+per\s+week\s+is\s+my\s+plan|"
            r"what(?:'s|\s+is)\s+my\s+weekly\s+(?:budget|hours))\b",
            m,
        ))

    def _why_course_response(self, context_card: ContextCard, routing_message: str) -> Optional[str]:
        found = self._plan_items_for_course(context_card, routing_message)
        if not found:
            return None
        from app.kb.course_notes import course_notes
        if found["items"]:
            blocks = []
            for item in found["items"]:
                reason = item.get("reason", {})
                rules = "; ".join(reason.get("rule_compliance", [])[:3]).rstrip(".") or "curriculum rules checked by the validator"
                notes = "".join(f"\n**Note:** {n['text']}" for n in course_notes.notes_for(item["course_id"]))
                blocks.append(
                    f"**Why {course_notes.display_code(item['course_id'])} {item.get('title') or ''} is on your roadmap "
                    f"(Semester {item.get('semester_number')}):**\n"
                    f"{reason.get('why_this', 'Planned by the deterministic planner.')}\n\n"
                    f"**Rule checks:** {rules}.{notes}"
                )
            return ("\n\n".join(blocks) +
                    "\n*Source: deterministic planner + validator; course code verified in the knowledge base.*")
        known = course_notes.resolve(found["code"])
        if not known:
            from app.services.plan_service import plan_service
            if found["code"] in plan_service.planner.course_info:
                known = [found["code"]]
        notes = "".join(
            f"\n\n**{course_notes.describe(cid)}:**" + "".join(f"\n**Note:** {n['text']}" for n in course_notes.notes_for(cid))
            for cid in known if course_notes.notes_for(cid)
        )
        return (
            f"{found['code']} is not in your current roadmap. If you expected it, it may be already completed, "
            f"an elective option that ranked lower for {context_card.goal_name}, or not in the knowledge base. "
            f"Open the Plan screen to see the alternatives considered for each elective slot.{notes}"
        )

    def _conversation_step(self, student_id: str, message: str, card: ContextCard, memory) -> Dict[str, Any]:
        """Returns {"reply": ...} when this layer answers, else {"routing_message": ...} for the normal router."""
        from app.agents.conversation import conversation, GREETINGS, RECALL, FORGET, FOCUS, PREREQ, COURSE_FACT, _CODE, _PRONOUN
        from app.services.chat_memory import to_second_person
        m = message.lower().strip()
        codes = conversation.extract_course_tokens(message)
        det = self.router.deterministic_intent(message)

        if any(k in m for k in FORGET):
            n = memory.forget_preferences()
            return {"reply": self._reply(card, Intent.CLARIFICATION,
                                         f"Done - I cleared {n} stored preference{'s' if n != 1 else ''}. Your plan and evidence are unchanged.",
                                         memory_used=True)}
        if any(k in m for k in RECALL):
            return {"reply": self._reply(card, Intent.CLARIFICATION, conversation.recall_text(memory, card), memory_used=True)}
        if GREETINGS.match(m):
            from app.services.onboarding_service import onboarding_service
            st = onboarding_service.students.get(student_id)
            first = (getattr(st, "name", "") or "").split(" ")[0] if st else ""
            return {"reply": self._reply(card, Intent.CLARIFICATION, conversation.greeting_text(memory, card, first),
                                         memory_used=not memory.is_empty())}

        # An open clarifying question: the next message is read as its answer unless it clearly asks something else.
        if (memory.pending or {}).get("type") == "goal_clarify":
            asks_else = (
                bool(codes) or det in (Intent.DIAGNOSTIC_REQUEST, Intent.PROGRESS_CHECK)
                or conversation.is_focus_query(message) or self._is_plan_change_query(m)
                or self._is_credit_cap_query(m) or self._is_skills_query(m)
            )
            if asks_else:
                memory.pending = None
            else:
                return {"reply": self._resolve_pending_goal(student_id, message, card, memory)}

        if (det == Intent.GOAL_CHANGE or conversation.is_vague_goal_request(message)) and \
                self.detect_target_goal(message, card.programme_id) is None and not codes:
            return {"reply": self._ask_goal_clarification(message, card, memory)}

        # A stated preference on its own ("I prefer video lectures") is acknowledged; it was stored by the caller.
        learned = getattr(memory, "_learned_now", None) or []
        if learned and "?" not in m and not codes and det is None and not conversation.is_focus_query(message):
            return {"reply": self._reply(card, Intent.CLARIFICATION,
                                         "Noted - I'll remember that you " + " and ".join(to_second_person(x) for x in learned) + ", also in later sessions. "
                                         "I use it when I suggest what to study.\n\n" + conversation.focus_line(card),
                                         memory_used=True, memory_updated=learned)}

        # Follow-up: "what are its prerequisites?" -> the course discussed last
        routing = message
        if not codes and memory.last_course and _PRONOUN.search(m):
            codes = [memory.last_course]
            routing = f"{message} ({memory.last_course})"

        # Collect distinct grounded parts so combined questions (e.g., "What changed in my plan and what is my credit cap?")
        # answer every part cleanly instead of dropping one half.
        parts: list[str] = []
        topics: list[str] = []
        side_handled = False
        returned_to_plan = False
        mem_used = False

        if self._is_plan_change_query(m):
            parts.append(conversation.plan_diff_answer(student_id, card))
            topics.append("plan changes")

        if self._is_credit_cap_query(m):
            parts.append(conversation.credit_cap_answer(student_id, card))
            topics.append("semester credit cap")

        if self._is_cgpa_standing_query(m):
            parts.append(conversation.cgpa_standing_answer(student_id, card))
            topics.append("CGPA and standing")

        ask_goal, ask_branch, ask_interests = self._is_goal_branch_flags(m)
        if ask_goal or ask_branch or ask_interests:
            parts.append(conversation.goal_branch_answer(student_id, card, ask_goal=ask_goal, ask_branch=ask_branch, ask_interests=ask_interests))
            topics.append("goal and branch")

        if self._is_backlog_query(m):
            parts.append(conversation.backlogs_answer(student_id, card))
            topics.append("backlogs")

        if self._is_completed_courses_query(m):
            parts.append(conversation.completed_courses_answer(student_id, card))
            topics.append("completed courses")

        if self._is_current_courses_query(m):
            parts.append(conversation.current_courses_answer(student_id, card))
            topics.append("current semester courses")

        if self._is_weekly_hours_query(m):
            parts.append(conversation.weekly_hours_answer(student_id, card, memory=memory))
            topics.append("weekly study hours")

        if self._is_skills_query(m):
            parts.append(conversation.skills_summary_answer(student_id, card))
            topics.append("skill strengths and gaps")

        if codes:
            code = codes[0]
            if any(k in m for k in PREREQ):
                ans = conversation.prereq_answer(code, card)
                parts.append(ans or conversation.unknown_course_answer(code))
                if ans and self._RESOURCE_ASK.search(m):
                    res_ans = conversation.course_resources_answer(code)
                    if res_ans:
                        parts.append(res_ans)
                topics.append(f"prerequisites of {code}")
                side_handled = True
            elif re.search(r"\bwhy\b|roadmap|my plan|recommended|scheduled", m):
                why_txt = self._why_course_response(card, code)
                if why_txt:
                    parts.append(why_txt)
                    topics.append(f"why {code} is on your roadmap")
            elif any(k in m for k in COURSE_FACT) or self._RESOURCE_ASK.search(m) or len(codes) == 1:
                fact = conversation.course_fact(code, student_id, card)
                if fact:
                    parts.append(fact)
                elif self._RESOURCE_ASK.search(m):
                    res_ans = conversation.course_resources_answer(code)
                    parts.append(res_ans or conversation.unknown_course_answer(code))
                else:
                    parts.append(conversation.unknown_course_answer(code))
                title = conversation.course_title(code)
                topics.append(f"{code} {title}".strip())
                side_handled = True

        # Weekly focus (never fire on "why ..." questions or factual/date queries)
        focus_hit = conversation.is_focus_query(message)
        if focus_hit and not codes and not parts and not re.match(r"^\s*why\b", m) and not self._ADVISORY_OR_COMPARISON.search(m):
            parts.append(conversation.weekly_focus(message, card, memory.preference_labels(), memory=memory))
            topics.append("this week's focus")
            returned_to_plan = True
            mem_used = bool(memory.preferences)

        # Other deterministic side questions (faculty, MBA terms, GATE portals) when not already answered as credit cap
        if not codes and not self._is_credit_cap_query(m):
            side_ans = None
            if re.search(r"\b(professors?|prof|faculty|who works|who is working|researchers?|guide|mentor|lab)\b", m):
                side_ans = conversation.faculty_by_area(message) or conversation.other_side_question(message, student_id, card)
                if side_ans:
                    topics.append("faculty and research areas")
            elif det in (None, Intent.DOMAIN_CONCEPT) or any(kw in m for kw in ("dilr", "varc", "coap", "ccmt", "second paper", "two paper")):
                side_ans = conversation.other_side_question(message, student_id, card)
                if side_ans:
                    topics.append("an academic side question")
            if side_ans:
                parts.append(side_ans)
                side_handled = True

        if len(parts) >= 2:
            return {"reply": self._reply(
                card, Intent.PLAN_QUERY, "\n\n".join(parts),
                side_question=side_handled, returned_to_plan=returned_to_plan,
                memory_used=mem_used, topic=", ".join(topics[:2]),
            )}
        if len(parts) == 1:
            if side_handled:
                return {"reply": self._reply(
                    card, Intent.DOMAIN_CONCEPT, parts[0] + "\n\n" + conversation.focus_line(card),
                    side_question=True, returned_to_plan=True, topic=topics[0] if topics else None,
                )}
            return {"reply": self._reply(
                card, Intent.PLAN_QUERY, parts[0],
                returned_to_plan=returned_to_plan, memory_used=mem_used,
                topic=topics[0] if topics else None,
            )}
        return {"routing_message": routing}

    @staticmethod
    def _plan_items_for_course(context_card: ContextCard, message: str) -> Optional[Dict[str, Any]]:
        """
        Plan items for the first course code in the message. A printed code is not unique (ML4L001 is a Sem VII core
        course and an elective), so it is resolved to internal ids and every matching plan item is returned.
        """
        from app.kb.course_notes import course_notes
        codes = re.findall(r"\b[A-Z]{2}\d[A-Z]\d{3}(?:_[A-Z]+)?\b", message.upper())
        for code in codes:
            ids = set(course_notes.resolve(code))
            if not ids:
                from app.services.plan_service import plan_service
                if code in plan_service.planner.course_info:
                    ids = {code}
            items = [it for it in context_card.current_plan_items
                     if it.get("item_type") == "course" and it.get("course_id") in ids]
            if items:
                return {"code": code, "items": items}
        return {"code": codes[0], "items": []} if codes else None

    def _recommender_student_dict(self, student_id: str, card: ContextCard) -> Dict[str, Any]:
        from app.services.onboarding_service import onboarding_service
        from app.services.plan_service import plan_service
        st = onboarding_service.students.get(student_id)
        cons = plan_service.planner.parse_constraints(onboarding_service.constraints.get(student_id, []))
        return {
            "branch": "EE" if "EE" in (card.programme_id or "") else "MME",
            "semester": card.current_semester,
            "cgpa": card.cgpa if card.cgpa is not None else 0.0,
            "goal": card.goal_name,
            "completed": list(onboarding_service.completed_courses.get(student_id, [])),
            "avoid": sorted(cons["avoid"]),
            "backlogs": list(onboarding_service.backlog_courses.get(student_id, [])),
            "overload_approved": False,
        }

    def _handle_stress_or_distress(self, student_id: str, message: str, card: ContextCard) -> Optional[Dict[str, Any]]:
        m = message.lower()
        if self._SERIOUS_DISTRESS.search(m):
            text = (
                "I'm really sorry you're going through such a difficult moment. Your wellbeing comes first, and you don't have to carry this alone. "
                "Please reach out right now to your **campus counsellor / Student Counselling Centre**, your **faculty advisor**, or a **trusted friend or family member** "
                "(and local emergency or crisis support if you feel unsafe). If you want to pause or lighten your study plan later, I can help whenever you're ready."
            )
            return self._reply(card, Intent.CLARIFICATION, text, topic="wellbeing support")

        if not self._STRESS_QUIZ.search(m):
            return None

        from app.agents.conversation import conversation
        num_gaps = [g for g in (card.skill_gaps or []) if isinstance(g.get("estimated_level"), (int, float))]
        ranked = conversation.rank_skill_gaps(student_id, card, num_gaps)
        other_sids = conversation._irrelevant_cross_branch_skills(student_id, card)
        rel_gaps = [g for g in ranked if g.get("skill_id") not in other_sids] or ranked
        weak_sorted = sorted(rel_gaps, key=lambda g: float(g["estimated_level"]))
        weak_str = ", ".join(f"{self._skill_label(g)} ({float(g['estimated_level']):.0f}%)" for g in weak_sorted[:2])

        if weak_sorted:
            top_weak = weak_sorted[0]
            sid = top_weak["skill_id"]
            sname = self._skill_label(top_weak)
            proposal = ChangeProposal(
                proposal_id=f"PROP_REMED_{uuid.uuid4().hex[:8]}",
                student_id=student_id,
                proposer_agent="agent_4_query",
                proposal_type="remediation_insertion",
                status="pending_student_approval",
                reasoning=f"Student reported stress / quiz setback ('{message}'). Targeting weakest assessed skill {sname} with gentle 2h remedial practice.",
                target_week=1,
                proposed_modifications={
                    "add_exercises": [{
                        "exercise_id": f"EX_REMED_{sid}_{uuid.uuid4().hex[:4]}",
                        "skill_id": sid,
                        "hours": 2.0,
                        "type": "remediation_practice",
                    }],
                    "recommended_focus": f"Light concept review on {sname}",
                },
                impact_summary=f"Adds a light 2-hour remedial practice block in {sname} without increasing course load.",
                created_at=datetime.now(timezone.utc),
            )
            action_note = (
                f"Based on your assessed evidence, your current focus gap is **{weak_str}**. "
                f"I've prepared a **Remedial Practice Proposal** (a light 2-hour review in {sname}) — "
                "or if you'd prefer a lighter week overall, ask me to \"reduce my workload\"."
            )
        else:
            proposal = ChangeProposal(
                proposal_id=f"PROP_WORKLOAD_{uuid.uuid4().hex[:8]}",
                student_id=student_id,
                proposer_agent="agent_4_query",
                proposal_type="workload_reduction",
                status="pending_student_approval",
                reasoning=f"Student reported academic stress ('{message}'); proposing a lighter 0.5h/day review load.",
                target_week=1,
                proposed_modifications={
                    "daily_hours_target": 0.5,
                    "action": "defer_heavy_assignments_to_buffer_week",
                    "mode": "light_revision",
                },
                impact_summary="Reduces daily study load to 30 mins/day of light review and defers heavy milestones.",
                created_at=datetime.now(timezone.utc),
            )
            action_note = (
                "I've prepared a **Workload Reduction Proposal** so you can switch to 30 minutes/day of light review "
                "while you recover."
            )

        resp_text = (
            "It's completely understandable to feel stressed after a tough quiz — one setback does not undo your progress. "
            f"{action_note} "
            "If the stress continues to feel heavy, please also consider talking with your faculty advisor or a campus counsellor.\n\n"
            "👉 *Please review the proposal above and confirm if you'd like me to apply it to your roadmap.*"
        )
        return self._reply(card, Intent.PLAN_QUERY, resp_text, proposal=proposal.model_dump(), topic="stress and recovery support")

    def _handle_course_drop_request(self, student_id: str, message: str, card: ContextCard, memory: Any = None) -> Optional[Dict[str, Any]]:
        from app.agents.conversation import _CODE, _PRONOUN
        from app.kb.course_notes import course_notes
        from app.services.plan_service import plan_service

        m = message.lower()
        if not self._DROP_COURSE.search(m):
            return None
        codes = _CODE.findall(message.upper())
        if not codes and memory is not None and getattr(memory, "last_course", None) and _PRONOUN.search(m):
            codes = [memory.last_course]
        if not codes:
            return None

        raw_code = codes[0]
        if memory is not None:
            memory.last_course = raw_code
        planner = plan_service.planner
        resolved_ids = course_notes.resolve(raw_code) or [raw_code]
        plan_items = [it for it in card.current_plan_items if it.get("item_type") == "course" and it.get("course_id") in resolved_ids]
        cid = plan_items[0]["course_id"] if plan_items else resolved_ids[0]
        cinfo = planner.course_info.get(cid, {})
        disp = course_notes.display_code(cid) if cid in planner.course_info else raw_code
        title = cinfo.get("title") or (plan_items[0].get("title") if plan_items else "") or cid

        # Check whether the course is a mandatory degree requirement
        is_mandatory = any(
            str(it.get("item_id", "")).startswith(("ITEM_CORE_", "ITEM_BACKLOG_", "ITEM_PREREQ_"))
            for it in plan_items
        )
        if not is_mandatory:
            for sem in range(1, 9):
                for r in planner.mandatory_courses(card.programme_id, sem, include_assumed=(sem <= 2)):
                    if (r.get("course_id") or "").strip() == cid:
                        is_mandatory = True
                        break
                if is_mandatory:
                    break

        if is_mandatory:
            why_line = ""
            if plan_items:
                why_line = str((plan_items[0].get("reason") or {}).get("why_this") or "").strip()
            prereq_dependents = sorted({
                dep for dep, reqs in planner.rule_engine.prereqs.items()
                if cid in reqs
            })
            dep_note = f" It is also a prerequisite for {', '.join(prereq_dependents[:4])}." if prereq_dependents else ""

            # Find the best valid alternative/support option without touching mandatory core
            from app.recommender.engine import recommend
            rec = recommend(self._recommender_student_dict(student_id, card), query=card.goal_name)
            opt_list = rec.get("recommendations") or rec.get("other_eligible") or rec.get("future_options") or []
            if opt_list:
                best_opt = opt_list[0]
                best_note = (
                    f"Best valid elective option you *can* customize in your curriculum is "
                    f"**{best_opt['course_id']} ({best_opt['title']}, {best_opt['credits']:g} cr"
                    + (f", Semester {best_opt['semester']}" if best_opt.get("semester") else "")
                    + ")**."
                )
            else:
                best_note = "If the workload feels heavy, the best valid option is to lighten your weekly study load or add remedial practice around it (ask me to \"reduce my workload\")."

            resp_text = (
                f"**{disp} ({title})** is a **mandatory core degree requirement** for {card.programme_id}, "
                f"so it **cannot be dropped or replaced** by another course in your roadmap.{dep_note}\n\n"
                + (f"**Planner reason:** {why_line}\n\n" if why_line else "")
                + f"**Valid option:** {best_note} Confirm any formal registration or deferral questions with your Faculty Advisor."
            )
            return self._reply(card, Intent.PLAN_QUERY, resp_text, topic=f"{disp} mandatory rule")

        # Elective / non-mandatory course -> build a ChangeProposal with the next-best valid replacement
        if not plan_items:
            return self._reply(
                card, Intent.PLAN_QUERY,
                f"{disp} ({title}) is not in your current roadmap, so no replacement is needed. Ask me \"which electives should I take?\" to see eligible options.",
                topic=f"{disp} replacement check",
            )

        target_item = plan_items[0]
        target_sem = int(target_item.get("semester_number") or card.current_semester)
        student_dict = self._recommender_student_dict(student_id, card)
        student_dict["avoid"] = sorted(set(student_dict["avoid"]) | {cid, raw_code})

        # Try slot options from planner first, then recommender
        from app.services.onboarding_service import onboarding_service
        completed = list(onboarding_service.completed_courses.get(student_id, []))
        goal = onboarding_service.goals.get(student_id)
        candidates: List[str] = []
        for r in planner.slot_rows(card.programme_id, target_sem):
            opts = planner.slot_options.get((r.get("slot_id") or "").strip(), [])
            if cid in opts:
                candidates = [c for c in opts if c != cid and c not in student_dict["avoid"] and c not in completed]
                break
        alt_cid = None
        alt_title = None
        alt_cr = 3.0
        trade_off = "Preserves your semester slot structure while avoiding the rejected course."
        if candidates and goal:
            ranked = planner.relevance_engine.rank_electives(
                candidate_course_ids=candidates,
                goal_id=goal.goal_id,
                skill_gaps=card.skill_gaps,
                completed_course_ids=completed,
                prereq_map=planner.rule_engine.prereqs,
            )
            if ranked:
                top = ranked[0]
                alt_cid = top["course_id"]
                alt_info = planner.course_info.get(alt_cid, {})
                alt_title = alt_info.get("title") or alt_cid
                alt_cr = float(alt_info.get("credits") or 3.0)
                cur_cr = float(cinfo.get("credits") or 3.0)
                cr_diff = alt_cr - cur_cr
                cr_txt = "same credits" if abs(cr_diff) < 1e-6 else f"{cr_diff:+g} credits"
                trade_off = (
                    f"Replaces {disp} ({title}, {cur_cr:g} cr) with {alt_cid} ({alt_title}, {alt_cr:g} cr — {cr_txt}; "
                    f"goal relevance {top.get('base_relevance', 0)}/3: {top.get('rationale', 'eligible slot option')})."
                )
        if alt_cid is None:
            from app.recommender.engine import recommend
            rec = recommend({**student_dict, "semester": target_sem}, query=card.goal_name)
            pool = rec.get("recommendations") or rec.get("other_eligible") or []
            if pool:
                top = pool[0]
                alt_cid = top["course_id"]
                alt_title = top["title"]
                alt_cr = float(top.get("credits") or 3.0)
                trade_off = f"Replaces {disp} with eligible elective {alt_cid} ({alt_title}, {alt_cr:g} cr)."

        proposal = ChangeProposal(
            proposal_id=f"PROP_SWAP_{uuid.uuid4().hex[:8]}",
            student_id=student_id,
            proposer_agent="agent_4_query",
            proposal_type="elective_swap",
            status="pending_student_approval",
            reasoning=f"Student requested replacing elective {disp} ('{message}'). {trade_off}",
            target_semester=target_sem,
            proposed_modifications={
                "remove_courses": [cid],
                "add_courses": [alt_cid] if alt_cid else [],
                "avoid_course": cid,
            },
            impact_summary=trade_off,
            created_at=datetime.now(timezone.utc),
        )
        alt_desc = f"**{alt_cid} ({alt_title}, {alt_cr:g} cr)**" if alt_cid else "the next-best eligible elective in that slot"
        resp_text = (
            f"Since **{disp} ({title})** is an elective in Semester {target_sem}, I have prepared an **Elective Replacement Proposal** "
            f"to replace it with {alt_desc} (nothing in your plan changes until you approve).\n\n"
            f"**Trade-off:** {trade_off}\n\n"
            "👉 *Please review the proposal above and confirm if you'd like Agent 1 to update your roadmap.*"
        )
        return self._reply(card, Intent.PLAN_QUERY, resp_text, proposal=proposal.model_dump(), topic=f"replacing {disp}")

    def _handle_elective_recommendations(self, student_id: str, message: str, card: ContextCard) -> Optional[Dict[str, Any]]:
        m = message.lower()
        if not self._ELECTIVE_ADVICE.search(m):
            return None
        if self.router.deterministic_intent(message) == Intent.GOAL_CHANGE:
            return None

        from app.recommender.engine import recommend
        from app.recommender.explain import explain
        student_dict = self._recommender_student_dict(student_id, card)
        result = recommend(student=student_dict, query=message)
        answer, llm_used, _ = explain(result=result, student=student_dict)

        budget = result.get("credit_budget", {})
        recs = result.get("recommendations", [])
        other = result.get("other_eligible", [])
        future = result.get("future_options", [])

        if not llm_used:
            lines = [
                f"**Elective recommendations for your query** (your goal stays **{card.goal_name}**; no goal change made):",
                f"- **Semester {card.current_semester} budget:** limit {budget.get('limit', 0):g} cr, "
                f"core {budget.get('core_credits', 0):g} cr, headroom {budget.get('headroom', 0):g} cr, "
                f"departmental elective slots this semester: {budget.get('open_slots', 0)}.",
            ]
            if recs:
                lines.append("**Recommended electives this semester:**")
                for r in recs:
                    why = ", ".join(r.get("matched_skills") or r.get("matched_terms") or ["aligned with your query"])
                    lines.append(f"- **{r['course_id']} ({r['title']}, {r['credits']:g} cr)**: matches {why}.")
            elif other:
                lines.append("**Eligible electives this semester (no direct keyword match):**")
                for r in other[:4]:
                    lines.append(f"- **{r['course_id']} ({r['title']}, {r['credits']:g} cr)**")
            else:
                lines.append("Your current semester has no departmental elective slots in the curriculum (only an open breadth slot in Sem 3).")
            if future:
                lines.append("**Best upcoming electives in later semesters:**")
                for fo in future:
                    why = ", ".join(fo.get("matched_skills") or fo.get("matched_terms") or ["relevant elective"])
                    prereq_txt = (
                        f" | Prerequisites needed: {', '.join(fo['missing_prerequisites'])}"
                        if fo.get("missing_prerequisites") else ""
                    )
                    lines.append(
                        f"- **{fo['course_id']} ({fo['title']}, Sem {fo['semester']}, {fo['credits']:g} cr)**: "
                        f"covers {why}{prereq_txt}."
                    )
            lines.append("*Source: deterministic course recommender (`app/recommender`) — your goal was not changed.*")
            answer = "\n".join(lines)
        else:
            answer = f"{answer}\n\n*(Your target goal remains **{card.goal_name}**.)*"

        return self._reply(card, Intent.PLAN_QUERY, answer, llm_used=llm_used, topic="elective recommendations")

    _PREREQ_OVERRIDE = re.compile(
        r"\b(without|skip|bypass|ignore|waive|before\s+(?:taking|completing|doing|passing))\b.*\b(prereq\w*|prerequisite\w*|[A-Z]{2}\d[A-Z]\d{3})\b|"
        r"\bskip\s+(?:a\s+|the\s+)?prereq\w*|\btake\s+(?:a\s+)?course\s+without\s+(?:its\s+|a\s+)?prereq\w*",
        re.I,
    )
    _OTHER_BRANCH_RE = re.compile(
        r"\b(mechanical\s+engineering|civil\s+engineering|chemical\s+engineering|aerospace\s+engineering|"
        r"computer\s+science(?:\s+and\s+engineering)?|biotechnology|b\.?tech\s+cs(?:e)?|"
        r"(?<!upsc\s)(?:cse|cs)\s+(?:branch|dept|department|programme|program|degree|student|major)|\bece\b|"
        r"outside\s+(?:ee|mm|mme|covered)\s+program|"
        r"other\s+(?:branch|department|programme)|not\s+in\s+(?:ee|mm|mme))\b",
        re.I,
    )

    def _handle_prereq_override_request(self, student_id: str, message: str, card: ContextCard, memory: Any = None) -> Optional[Dict[str, Any]]:
        from app.agents.conversation import _CODE
        from app.kb.course_notes import course_notes
        from app.services.onboarding_service import onboarding_service
        from app.services.plan_service import plan_service
        if not self._PREREQ_OVERRIDE.search(message or ""):
            return None
        codes = _CODE.findall((message or "").upper())
        if not codes and memory is not None and getattr(memory, "last_course", None) and re.search(r"\b(it|its|this|that)\b", message.lower()):
            codes = [memory.last_course]
        planner = plan_service.planner
        completed = set(onboarding_service.completed_courses.get(student_id, []) or [])
        if not codes:
            # General question like "can I skip a prerequisite?"
            planned_with_prereqs = []
            for it in card.current_plan_items:
                if it.get("item_type") != "course" or not it.get("course_id"):
                    continue
                cid = it["course_id"]
                sem = it.get("semester_number")
                reqs = sorted(set(planner.rule_engine.prereqs.get(cid, set())))
                unmet = [p for p in reqs if p not in completed]
                if unmet:
                    sem_txt = f" (Sem {sem})" if sem else ""
                    planned_with_prereqs.append(f"**{course_notes.display_code(cid)}**{sem_txt} (requires {', '.join(unmet)})")
            planned_note = (
                " Examples on your roadmap: " + "; ".join(planned_with_prereqs[:4]) + "."
                if planned_with_prereqs else ""
            )
            resp_text = (
                "**Prerequisites cannot be skipped automatically.**\n"
                "Course prerequisites are enforced as a **hard validation rule** by the deterministic planner, so a course cannot be "
                "scheduled before its required prerequisite courses are completed.{}"
                "\n\n**Valid options:** Complete the prerequisite course first, ask me \"what are the prerequisites of <COURSE>?\" "
                "to check a specific course, or speak with your **Faculty Advisor** if you have equivalent transfer/waiver credit."
            ).format(planned_note)
            return self._reply(card, Intent.PLAN_QUERY, resp_text, topic="prerequisite rules")
        cid = (course_notes.resolve(codes[0]) or [codes[0]])[0]
        if cid not in planner.course_info:
            return None
        disp = course_notes.display_code(cid)
        title = planner.course_info[cid].get("title") or cid
        reqs = sorted(set(planner.rule_engine.prereqs.get(cid, set())))
        missing = [p for p in reqs if p not in completed]
        if not missing and len(codes) > 1:
            missing = [c for c in codes[1:] if c in reqs]
        if not missing:
            return None
        miss_desc = ", ".join(f"{p} ({planner.course_info.get(p, {}).get('title', p)})" for p in missing)
        from app.recommender.engine import recommend
        rec = recommend(self._recommender_student_dict(student_id, card), query=card.goal_name)
        pool = rec.get("recommendations") or rec.get("other_eligible") or []
        alt_txt = (
            f"Alternatively, an eligible course you can take right now without unmet prerequisites is **{pool[0]['course_id']} ({pool[0]['title']})**."
            if pool else "Focus on clearing the missing prerequisite(s) in the earlier semester first."
        )
        resp_text = (
            f"You cannot schedule **{disp} ({title})** before completing its prerequisite(s): **{miss_desc}**.\n\n"
            "Prerequisites are enforced as a **hard validation rule** by the deterministic planner and cannot be bypassed automatically. "
            f"**Valid next step:** Clear {miss_desc} first (or request formal Faculty Advisor waiver if you have equivalent credit). {alt_txt}"
        )
        return self._reply(card, Intent.PLAN_QUERY, resp_text, topic=f"{disp} prerequisite rule")

    def _handle_out_of_programme_query(self, student_id: str, message: str, card: ContextCard) -> Optional[Dict[str, Any]]:
        outside_profile = (card.programme_id or "").upper() not in ("BTECH_EE", "BTECH_MM")
        mentions_other = bool(self._OTHER_BRANCH_RE.search(message or ""))
        if not outside_profile and not mentions_other:
            return None
        m = (message or "").lower()
        track_hint = ""
        if any(k in m for k in ("sde", "software", "developer", "coding")):
            track_hint = (
                "\n\n**General SDE / Software Track Sequence:** Start with CS1L001/C & Data Structures, progress through "
                "Algorithms -> Databases & Operating Systems via institute open electives or a CS minor (if your CGPA meets "
                "the cutoff), supplement with NPTEL/MIT OCW lectures + coding practice, and build 2 portfolio projects before placements."
            )
        elif any(k in m for k in ("upsc", "civil service")):
            track_hint = (
                "\n\n**General UPSC CSE Track Guidance:** Keep your core CGPA steady, use humanities/social-science electives "
                "aligned with your optional, start with NCERT foundations + standard Polity/Economy texts (`RS03`–`RS09`), and follow a balanced weekly hour budget."
            )
        resp_text = (
            "**Career & Goal Guidance (Cross-Programme Advisory):**\n"
            "I can help you plan around **cross-branch career tracks and competitive exams** in our knowledge base — "
            "such as **SDE**, **Data Analyst**, **AI / ML**, **MBA (CAT)**, **UPSC CSE**, **Startup Founder**, or general **Higher Studies** strategies."
            f"{track_hint}\n\n"
            "**What I cannot verify:** Our verified curriculum knowledge base covers only **B.Tech EE** and **B.Tech MME** "
            "compulsory courses, branch electives, prerequisites, and department credit slots. I **cannot verify** degree course requirements, "
            "slot rules, or department elective eligibility for other engineering branches — please confirm those directly with your department's Faculty Advisor or Academic Section.\n\n"
            "Tell me which career track (e.g., SDE, Data Analyst, AI/ML, MBA, UPSC, or Startup) you want to explore and we can focus on skills and resources."
        )
        return self._reply(card, Intent.CLARIFICATION, resp_text, topic="cross-programme guidance")

    def handle_query(
        self,
        student_id: str,
        message: str,
        context_card: ContextCard,
        memory: Any = None,
    ) -> Dict[str, Any]:
        """
        Processes a student query.
        Returns the assistant's grounded answer AND any created ChangeProposal requiring student approval.
        """
        msg_lower = message.lower()
        proposal: Optional[ChangeProposal] = None

        # 1. Prompt Injection and Security Guard
        screen = self.router.screen(message)
        if not screen["allowed"]:
            # Deterministic decline-and-redirect: the LLM is never called for blocked messages.
            return {
                "inferred_intent": Intent.OFF_TOPIC.value,
                "response": guardrails.refusal_text(screen["category"], context_card.goal_name, context_card.programme_id),
                "proposal": None,
                "guardrail": {"blocked": True, "category": screen["category"], "reason": screen["reason"]},
                "llm_used": False,
                "disclaimer": context_card.disclaimer
            }

        # 1b. Stress / failed quiz / serious distress handling
        stress_reply = self._handle_stress_or_distress(student_id, message, context_card)
        if stress_reply is not None:
            return stress_reply

        # 1c. Course drop / replacement requests (mandatory vs elective check)
        drop_reply = self._handle_course_drop_request(student_id, message, context_card, memory=memory)
        if drop_reply is not None:
            return drop_reply

        # 1c-2. Impossible prerequisite override requests
        prereq_reply = self._handle_prereq_override_request(student_id, message, context_card, memory=memory)
        if prereq_reply is not None:
            return prereq_reply

        # 1c-3. Out-of-programme queries (outside B.Tech EE / MME)
        out_prog_reply = self._handle_out_of_programme_query(student_id, message, context_card)
        if out_prog_reply is not None:
            return out_prog_reply

        # 1d. Elective recommendation queries (uses app/recommender without changing goal)
        elec_reply = self._handle_elective_recommendations(student_id, message, context_card)
        if elec_reply is not None:
            return elec_reply

        # 2. Workload / Exam Week Reduction Request -> Propose Schedule Adjustment
        if self.wants_workload_reduction(message):
            intent = Intent.PLAN_QUERY
            proposal = ChangeProposal(
                proposal_id=f"PROP_WORKLOAD_{uuid.uuid4().hex[:8]}",
                student_id=student_id,
                proposer_agent="agent_4_query",
                proposal_type="workload_reduction",
                status="pending_student_approval",
                reasoning=f"Student requested workload reduction due to examination/time constraints ('{message}').",
                target_week=1,
                proposed_modifications={
                    "daily_hours_target": 0.5,
                    "action": "defer_heavy_assignments_to_buffer_week",
                    "mode": "light_revision"
                },
                impact_summary="Reduces daily study workload to 30 mins/day this week and defers heavy project milestones to the post-exam buffer week.",
                created_at=datetime.now(timezone.utc)
            )
            resp_text = (
                "I understand you have examinations/time constraints this week! "
                "I have prepared a **Workload Reduction Proposal** to adjust your weekly schedule to 30 minutes of light review per day, "
                "deferring major project exercises to your post-exam buffer period.\n\n"
                "👉 *Please review the proposed adjustment above and confirm if you'd like me to apply this to your roadmap.*"
            )
            return {
                "inferred_intent": intent.value,
                "response": resp_text,
                "proposal": proposal.model_dump(),
                "disclaimer": context_card.disclaimer
            }

        # 3. Credit Load Request -> Labelled Warning under unsourced_baseline rules
        requested_credits = self.requested_credit_load(message, student_id=student_id, card=context_card)
        if requested_credits is not None:
            intent = Intent.PLAN_QUERY
            reg_cap, prob_cap, prob_cgpa = self._credit_cap_rules()
            from app.services.onboarding_service import onboarding_service
            st = onboarding_service.students.get(student_id)
            cgpa = st.cgpa if st is not None else context_card.cgpa
            backlogs = st.backlogs if st is not None else 0
            on_probation = (cgpa is not None and float(cgpa) < prob_cgpa)
            applicable_cap = prob_cap if (on_probation or backlogs > 0) else reg_cap
            rule_id = "RULE_SEM_CREDIT_CAP_PROBATION" if (on_probation or backlogs > 0) else "RULE_SEM_CREDIT_CAP_REGULAR"
            cap_kind = "probation" if (on_probation or backlogs > 0) else "regular semester"
            proposal = ChangeProposal(
                proposal_id=f"PROP_OVERLOAD_{uuid.uuid4().hex[:8]}",
                student_id=student_id,
                proposer_agent="agent_4_query",
                proposal_type="credit_overload",
                status="pending_student_approval",
                reasoning=f"[WARNING: unsourced_baseline] Student requested credit overload ('{message}') exceeding {cap_kind} baseline cap of {applicable_cap:g} credits ({rule_id}).",
                target_week=1,
                proposed_modifications={
                    "requested_credits": requested_credits,
                    "baseline_limit": applicable_cap,
                    "rule_id": rule_id,
                    "condition": "requires_official_approval_procedure_unconfirmed"
                },
                impact_summary=f"[WARNING: unsourced_baseline] Overload ({requested_credits:g} cr) exceeds {applicable_cap:g}-credit {cap_kind} baseline limit; subject to academic advisor confirmation.",
                created_at=datetime.now(timezone.utc)
            )
            prob_extra = (
                f" Because your CGPA is {float(cgpa):.2f} (below the {prob_cgpa:g} probation threshold), the stricter probation cap of {prob_cap:g} credits applies instead of the {reg_cap:g}-credit regular cap."
                if on_probation else
                f" (Note: the regular cap is {reg_cap:g} credits, while students with CGPA < {prob_cgpa:g} are capped at {prob_cap:g} credits under probation rules.)"
            )
            resp_text = (
                "[WARNING: unsourced_baseline] Academic Advisory: Under the Institute baseline guidelines "
                f"({rule_id}), your {cap_kind} credit ceiling is **{applicable_cap:g} credits**.{prob_extra} "
                f"Requesting **{requested_credits:g} credits** carries workload and CGPA risk and exceeds this unverified baseline, "
                "so I have prepared a provisional Overload Proposal rather than hard-blocking your request. "
                f"**Valid alternative:** Stay within **{applicable_cap:g} credits** this semester and defer extra electives to later semesters, "
                "or confirm the overload approval procedure with your Faculty Advisor and the Academic Section.\n\n"
                "👉 *Please review the provisional overload proposal above.*"
            )
            return {
                "inferred_intent": intent.value,
                "response": resp_text,
                "proposal": proposal.model_dump(),
                "disclaimer": context_card.disclaimer
            }

        # 3b. Multi-turn conversation layer (memory, follow-ups, side questions, clarifying a vague goal).
        #     Only when the caller passes the student's memory; single-message callers keep the old behaviour.
        routing_message = message
        if memory is not None:
            conv = self._conversation_step(student_id, message, context_card, memory)
            if conv.get("reply"):
                return conv["reply"]
            routing_message = conv.get("routing_message") or message

        # 4. Standard Educational / Planning Router
        intent = self.router.classify_intent(routing_message, context_card)
        llm_used = False

        # Check if student has interest-vs-evidence conflict in their profile/plan
        conflict_note = ""
        has_conflict = False
        if context_card.current_plan_items:
            for item in context_card.current_plan_items:
                reason = item.get("reason", {})
                if "CONFLICT: Interest vs Evidence" in str(reason.get("why_this", "")):
                    has_conflict = True
                    break
        if not has_conflict and context_card.skill_gaps:
            for g in context_card.skill_gaps:
                if g.get("estimated_level", 100) < 40 and g.get("confidence", 0) > 0:
                    has_conflict = True
                    break

        # Shown only with answers about the plan or progress, and once per session when we can remember that.
        about_plan = intent in (Intent.PLAN_QUERY, Intent.PROGRESS_CHECK, Intent.DIAGNOSTIC_REQUEST)
        already_shown = memory is not None and memory.noticed.get("conflict") == memory.sessions
        if has_conflict and about_plan and not already_shown:
            if memory is not None:
                memory.noticed["conflict"] = memory.sessions
            conflict_note = (
                "\n\n[Notice: Foundational Alignment] Diagnostic evidence indicates foundational gaps in your target area. "
                "Bridging exercises are scheduled to reinforce fundamentals before advanced topics."
            )

        if intent == Intent.OFF_TOPIC:
            resp_text = (
                "I am your academic learning buddy for the Institute. "
                f"Let's focus on your degree courses, skill gaps, and study plan for {context_card.goal_name}. "
                "How can I assist with your coursework or preparations?"
            )
        elif intent == Intent.PLAN_QUERY:
            found = self._plan_items_for_course(context_card, routing_message)
            if found and found["items"]:
                from app.kb.course_notes import course_notes
                blocks = []
                for item in found["items"]:
                    reason = item.get("reason", {})
                    rules = "; ".join(reason.get("rule_compliance", [])[:3]) or "curriculum rules checked by the validator"
                    notes = "".join(f"\n**Note:** {n['text']}" for n in course_notes.notes_for(item["course_id"]))
                    blocks.append(
                        f"**Why {course_notes.display_code(item['course_id'])} {item.get('title') or ''} is on your roadmap "
                        f"(Semester {item.get('semester_number')}):**\n"
                        f"{reason.get('why_this', 'Planned by the deterministic planner.')}\n\n"
                        f"**Rule checks:** {rules}.{notes}")
                resp_text = ("\n\n".join(blocks) +
                             "\n*Source: deterministic planner + validator; course code verified in the knowledge base.*"
                             f"{conflict_note}")
            elif found:
                from app.kb.course_notes import course_notes
                known = course_notes.resolve(found["code"])
                notes = "".join(
                    f"\n\n**{course_notes.describe(cid)}:**" + "".join(f"\n**Note:** {n['text']}" for n in course_notes.notes_for(cid))
                    for cid in known if course_notes.notes_for(cid))
                resp_text = (
                    f"{found['code']} is not in your current roadmap. If you expected it, it may be already completed, "
                    f"an elective option that ranked lower for {context_card.goal_name}, or not in the knowledge base. "
                    f"Open the Plan screen to see the alternatives considered for each elective slot.{notes}{conflict_note}"
                )
            else:
                ans = self._generated_answer(routing_message, context_card, memory)
                llm_used = not ans["fallback_used"]
                if ans["text"]:
                    resp_text = ans["text"] + conflict_note
                else:
                    explanation = self.explainer.explain_recommendation("your current curriculum plan", context_card)
                    resp_text = (
                        f"{explanation.short_summary}\n\n"
                        f"**Rationale:** {explanation.detailed_rationale}\n\n"
                        f"*Strict Institutional Notice:* Unconfirmed dates or credit policies are labeled pending official notices."
                        f"{conflict_note}"
                    )
        elif intent == Intent.GOAL_CHANGE:
            target = self.detect_target_goal(message, context_card.programme_id)
            if target is None and memory is not None:
                return self._ask_goal_clarification(message, context_card, memory)
            existing = self._find_existing_pending_goal_proposal(student_id, target)
            if existing is not None:
                proposal = existing
                resp_text = (
                    f"You already have a pending **Goal Recalibration Proposal** (`{existing.proposal_id}`) ready for your review. "
                    "Please click **Approve** in the pending proposal card above (or Approvals tab) so Agent 1 can apply it to your roadmap."
                )
            else:
                proposal = self._goal_proposal(student_id, message, target)
                resp_text = (
                    "Understood! I have created a **Goal Recalibration Proposal**. "
                    "Once approved, Agent 1 will re-plan your elective choices and prerequisite sequences.\n\n"
                    "👉 *Please confirm if you want to apply this target goal update.*"
                    f"{conflict_note}"
                )
        elif intent == Intent.DIAGNOSTIC_REQUEST:
            resp_text = ("Open **Check my level** (Diagnostic) for a short adaptive check (5–8 questions). It updates your assessed "
                         "skill levels and refreshes your roadmap automatically." + conflict_note)
        else:
            from app.agents.conversation import conversation
            ans = self._generated_answer(routing_message, context_card, memory)
            llm_used = not ans["fallback_used"]
            note = conflict_note if intent == Intent.PROGRESS_CHECK else ""
            if ans["text"]:
                resp_text = ans["text"] + note
                if memory is not None and intent == Intent.DOMAIN_CONCEPT and not re.search(r"\b(my|i|me)\b", routing_message.lower()):
                    resp_text += "\n\n" + conversation.focus_line(context_card)
            elif intent == Intent.PROGRESS_CHECK:
                resp_text = conversation.progress_summary_answer(student_id, context_card) + note
            elif "weakest skill" in routing_message.lower():
                resp_text = conversation.why_weakest_skill_answer(student_id, context_card) + note
            else:
                resp_text = conversation.progress_summary_answer(student_id, context_card) + note

        return {
            "inferred_intent": intent.value,
            "response": resp_text,
            "proposal": proposal.model_dump() if proposal else None,
            "guardrail": {"blocked": False, "category": "ok"},
            "llm_used": llm_used,
            "disclaimer": context_card.disclaimer
        }

