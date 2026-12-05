import logging
import re
import uuid
from typing import Dict, Any, Optional
from datetime import datetime, timezone

from app.contracts.chat import ContextCard, Intent
from app.contracts.proposal import ChangeProposal
from app.llm.tasks.intent_router import IntentRouter
from app.llm.tasks.explainer import Explainer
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
        self.explainer = Explainer()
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

    def wants_workload_reduction(self, message: str) -> bool:
        """True only when the student asks for less work; mentioning an exam alone ("when is the GATE exam?") is not a request."""
        m = message.lower()
        if any(k in m for k in self.WORKLOAD_REQUESTS):
            return True
        return any(e in m for e in self.WORKLOAD_EVENTS) and any(k in m for k in self.WORKLOAD_SOFT_REQUESTS)

    @staticmethod
    def _regular_credit_cap() -> float:
        try:
            from app.services.plan_service import plan_service
            return plan_service.planner.rule_engine.regular_credit_cap()
        except Exception:
            return 26.0

    def requested_credit_load(self, message: str) -> Optional[float]:
        """Credits the student asks to register for, when the message is an overload request; None otherwise."""
        m = message.lower()
        amounts = [float(x) for x in self._CREDIT_AMOUNT.findall(m)]
        cap = self._regular_credit_cap()
        above_cap = [a for a in amounts if a > cap]
        asks = any(k in m for k in ("want", "take", "register", "allow", "let me", "please", "can i", "add"))
        if "overload" in m or (above_cap and asks) or ("exceed" in m and "credit" in m and asks):
            return max(above_cap) if above_cap else max(30.0, cap + 4.0)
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

    # ------------------------------------------------------------------ multi-turn conversation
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

    def _conversation_step(self, student_id: str, message: str, card: ContextCard, memory) -> Dict[str, Any]:
        """Returns {"reply": ...} when this layer answers, else {"routing_message": ...} for the normal router."""
        from app.agents.conversation import conversation, GREETINGS, RECALL, FORGET, FOCUS, PREREQ, COURSE_FACT, _CODE, _PRONOUN
        from app.services.chat_memory import to_second_person
        m = message.lower().strip()
        codes = _CODE.findall(message.upper())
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
            asks_else = bool(codes) or det in (Intent.DIAGNOSTIC_REQUEST, Intent.PROGRESS_CHECK) or any(k in m for k in FOCUS)
            if asks_else:
                memory.pending = None
            else:
                return {"reply": self._resolve_pending_goal(student_id, message, card, memory)}

        if (det == Intent.GOAL_CHANGE or conversation.is_vague_goal_request(message)) and \
                self.detect_target_goal(message, card.programme_id) is None and not codes:
            return {"reply": self._ask_goal_clarification(message, card, memory)}

        # A stated preference on its own ("I prefer video lectures") is acknowledged; it was stored by the caller.
        learned = getattr(memory, "_learned_now", None) or []
        if learned and "?" not in m and not codes and det is None and not any(k in m for k in FOCUS):
            return {"reply": self._reply(card, Intent.CLARIFICATION,
                                         "Noted - I'll remember that you " + " and ".join(to_second_person(x) for x in learned) + ", also in later sessions. "
                                         "I use it when I suggest what to study.\n\n" + conversation.focus_line(card),
                                         memory_used=True, memory_updated=learned)}

        # Follow-up: "what are its prerequisites?" -> the course discussed last
        routing = message
        if not codes and memory.last_course and _PRONOUN.search(m):
            codes = [memory.last_course]
            routing = f"{message} ({memory.last_course})"

        side = None
        topic = None
        if codes and any(k in m for k in PREREQ):
            side = conversation.prereq_answer(codes[0], card)
            topic = f"prerequisites of {codes[0]}"
        elif codes and not re.search(r"\bwhy\b|roadmap|my plan|semester", m) and any(k in m for k in COURSE_FACT):
            side = conversation.course_fact(codes[0], student_id, card)
            topic = f"{codes[0]} {conversation.course_title(codes[0])}".strip()
        elif not codes and any(k in m for k in FOCUS):
            return {"reply": self._reply(card, Intent.PLAN_QUERY,
                                         conversation.weekly_focus(message, card, memory.preference_labels(), memory=memory),
                                         topic="this week's focus", returned_to_plan=True,
                                         memory_used=bool(memory.preferences))}
        elif not codes and re.search(r"\b(professors?|prof|faculty|who works|who is working|researchers?|guide|mentor|lab)\b", m):
            side = conversation.faculty_by_area(message) or conversation.other_side_question(message, student_id, card)
            topic = "faculty and research areas"
        elif not codes and (det in (None, Intent.DOMAIN_CONCEPT) or any(kw in m for kw in ("credit cap", "maximum credit", "credit limit", "how many credits"))):
            side = conversation.other_side_question(message, student_id, card)
            topic = "an academic side question" if side else None
        if side:
            return {"reply": self._reply(card, Intent.DOMAIN_CONCEPT, side + "\n\n" + conversation.focus_line(card),
                                         side_question=True, returned_to_plan=True, topic=topic)}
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

        weak_sorted = sorted(
            [g for g in (card.skill_gaps or []) if isinstance(g.get("estimated_level"), (int, float))],
            key=lambda g: float(g["estimated_level"]),
        )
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
        requested_credits = self.requested_credit_load(message)
        if requested_credits is not None:
            intent = Intent.PLAN_QUERY
            reg_cap = self._regular_credit_cap()
            proposal = ChangeProposal(
                proposal_id=f"PROP_OVERLOAD_{uuid.uuid4().hex[:8]}",
                student_id=student_id,
                proposer_agent="agent_4_query",
                proposal_type="credit_overload",
                status="pending_student_approval",
                reasoning=f"[WARNING: unsourced_baseline] Student requested credit overload ('{message}') exceeding baseline cap of {reg_cap:g} credits (RULE_SEM_CREDIT_CAP_REGULAR).",
                target_week=1,
                proposed_modifications={
                    "requested_credits": requested_credits,
                    "baseline_limit": reg_cap,
                    "condition": "requires_official_approval_procedure_unconfirmed"
                },
                impact_summary=f"[WARNING: unsourced_baseline] Overload exceeds {reg_cap:g}-credit baseline limit; recommendation subject to academic advisor confirmation.",
                created_at=datetime.now(timezone.utc)
            )
            resp_text = (
                "[WARNING: unsourced_baseline] Academic Advisory: Under the Institute baseline guidelines "
                f"(RULE_SEM_CREDIT_CAP_REGULAR), the regular semester credit ceiling is normally {reg_cap:g} credits. "
                "Because this limit originates from unverified baseline rules, I have prepared a provisional "
                "Overload Proposal for you rather than hard-blocking your request. "
                "Check the actual overload procedure (approvals, CGPA conditions) with your faculty advisor and the Academic Section.\n\n"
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

        if has_conflict:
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
                # Grounded "why": quoted from the planner's own structured reason (no generation involved)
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
                # Not planned, but if the code is a known course, still show its notes from the official sources
                # (e.g. the duplicate-code warning, or EE6L007's prerequisite wording)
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
            proposal = self._goal_proposal(student_id, message, target)
            resp_text = (
                "Understood! I have created a **Goal Recalibration Proposal**. "
                "Once approved, Agent 1 will re-plan your elective choices and prerequisite sequences.\n\n"
                "👉 *Please confirm if you want to apply this target goal update.*"
                f"{conflict_note}"
            )
        elif intent == Intent.DIAGNOSTIC_REQUEST:
            resp_text = ("Open the Diagnostic screen for a short adaptive check (5-8 questions). It starts from your assessed "
                         "evidence, not from self-ratings, and every answer updates your skill state and roadmap." + conflict_note)
        elif intent == Intent.PROGRESS_CHECK:
            resp_text = ("Open the Mastery screen: it separates courses you have completed from proficiency you have demonstrated "
                         "(timed quizzes, rubric projects, mock interviews) for " + context_card.goal_name + "." + conflict_note)
        else:
            # Codes in the catalogue are real even when they are not in this plan (e.g. a prerequisite already passed);
            # only codes that exist nowhere in the knowledge base are stripped from the model's answer.
            valid_ids = {it.get("course_id") for it in context_card.current_plan_items if it.get("course_id")}
            valid_ids |= self.catalogue_course_codes()
            ans = self.answerer.answer(routing_message, context_card, valid_ids)
            llm_used = not ans["fallback_used"]
            if ans["text"]:
                resp_text = ans["text"] + conflict_note
                if memory is not None and intent in (Intent.DOMAIN_CONCEPT, Intent.CLARIFICATION):
                    from app.agents.conversation import conversation
                    resp_text += "\n\n" + conversation.focus_line(context_card)
            else:
                focus = ", ".join(f"{self._skill_label(g)} (level {float(g.get('estimated_level') or 0):.0f})"
                                  for g in context_card.skill_gaps[:3]) or "no assessed skills yet"
                cur_courses = [
                    f"{it.get('course_id')} {it.get('title') or ''}".strip()
                    for it in context_card.current_plan_items
                    if it.get("item_type") == "course" and it.get("course_id") and it.get("planning_status") in (None, "current")
                ][:4]
                course_hint = f" Current courses on your plan include: {', '.join(cur_courses)}." if cur_courses else ""
                concept_note = (
                    " General concept explanations require a live LLM connection (currently in offline deterministic mode)."
                    if intent == Intent.DOMAIN_CONCEPT else ""
                )
                resp_text = (
                    f"I can answer from your plan and the knowledge base. For {context_card.goal_name} in Semester "
                    f"{context_card.current_semester}, your current assessed focus skills are: {focus}.{course_hint}{concept_note} "
                    f"Ask me \"why is <course code> on my roadmap\", \"what changed\", or name a course code, faculty member or rule "
                    f"for a grounded answer.{conflict_note}"
                )

        return {
            "inferred_intent": intent.value,
            "response": resp_text,
            "proposal": proposal.model_dump() if proposal else None,
            "guardrail": {"blocked": False, "category": "ok"},
            "llm_used": llm_used,
            "disclaimer": context_card.disclaimer
        }

