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
_LOOSE_COURSE = re.compile(r"\b([A-Z]{2,4}\d[A-Z0-9]{2,5}(?:_[A-Z]+)?)\b")
_NON_COURSE_PREFIXES = ("GATE", "JEE", "CAT", "UPSC", "NEET", "NEP", "COVID", "ISO", "IEEE", "HTTP", "BTECH", "MTECH", "PYTHON", "CGPA", "GPA", "SEM")
_UNCONFIRMED_ADMIN_QUERY = re.compile(
    r"\b(date|dates|when\s+is|when\s+are|timetable|fee|fees|tuition|cutoff|cut-off|cut\s+off|deadline|deadlines)\b"
)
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
FOCUS = ("this week", "focus on this week", "focus this week", "what should i focus on", "what should i do this week",
         "what should i study", "how should i study", "how do i study",
         "what's next", "whats next", "where were we", "back to my plan",
         "back to the plan", "continue my plan", "continue with my plan", "next step in my plan",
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
               "syllabus of", "what does", "info on", "information on")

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

    @staticmethod
    def extract_course_tokens(message: str) -> List[str]:
        """Extract explicit strict or generic course-like codes from a student message."""
        upper = (message or "").upper()
        strict = list(dict.fromkeys(_CODE.findall(upper)))
        if strict:
            return strict
        m_low = (message or "").lower()
        asks_course = any(k in m_low for k in (
            "what is", "tell me about", "details", "syllabus", "credits", "prereq", "pre-req",
            "course", "subject", "drop", "skip", "replace", "swap", "take ",
        ))
        if not asks_course:
            return []
        found = []
        for tok in dict.fromkeys(_LOOSE_COURSE.findall(upper)):
            if any(tok.startswith(p) for p in _NON_COURSE_PREFIXES):
                continue
            found.append(tok)
        return found

    def course_resources_answer(self, code: str) -> Optional[str]:
        """Verified NPTEL / textbook / open resources for a course code from ResourceRepo."""
        from app.kb.course_notes import course_notes
        from app.kb.repositories import ResourceRepo
        ps = self._planner()
        rr = ResourceRepo()
        ids = course_notes.resolve(code) or [code]
        known = [cid for cid in ids if cid in ps.planner.course_info]
        if not known:
            return None
        lines = []
        for cid in known:
            title = ps.planner.course_info[cid].get("title") or cid
            disp = course_notes.display_code(cid)
            resources = rr.get_resources_for_course(cid)
            if resources:
                lines.append(f"**Verified Open / NPTEL Resources for {disp} {title}:**")
                for r in resources[:4]:
                    prov = getattr(r, "provider", None) or "KB Resource"
                    url = getattr(r, "url", None) or ""
                    url_part = f" ({url})" if url else ""
                    lines.append(f"- {r.title} [{prov}]{url_part}")
            else:
                lines.append(
                    f"**Resources for {disp} {title}:** No course-specific NPTEL playlist or textbook entry is "
                    "recorded in the verified knowledge base yet; check the official syllabus or Learn & Practise."
                )
        lines.append("*Source: verified KB resource catalogue.*")
        return "\n".join(lines)

    @staticmethod
    def is_focus_query(message: str) -> bool:
        """True only when asking what to study / weekly focus, never when asking official exam dates/fees/cutoffs."""
        m = (message or "").lower()
        if _UNCONFIRMED_ADMIN_QUERY.search(m):
            return False
        return any(k in m for k in FOCUS)

    def _irrelevant_cross_branch_skills(self, student_id: str, card: ContextCard) -> set:
        """Skills exclusive to another engineering branch (e.g. MME metals/biomaterials for an EE student) or unrelated tracks."""
        ps = self._planner()
        goal_reqs = {r.skill_id for r in ps.requirements_for(card.goal_id)}
        plan_sids = {
            sid
            for it in (card.current_plan_items or [])
            if it.get("course_id")
            for sid in ps.planner.course_skills.get(it["course_id"], [])
        }
        ee_sids = {sid for cid, sids in ps.planner.course_skills.items() if cid.startswith(("EE", "EC")) for sid in sids}
        mm_sids = {sid for cid, sids in ps.planner.course_skills.items() if cid.startswith("ML") for sid in sids}
        prog = (card.programme_id or "").upper()
        if "MM" in prog:
            other = (ee_sids - mm_sids) - goal_reqs - plan_sids
        else:
            other = (mm_sids - ee_sids) - goal_reqs - plan_sids
        if "UPSC" not in (card.goal_id or "").upper():
            other |= {sid for sid in ps.planner.skill_names if sid.startswith("SKILL_UPSC_") and sid not in goal_reqs and sid not in plan_sids}
        return other

    def rank_skill_gaps(self, student_id: str, card: ContextCard, gaps: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
        """Sort skill_gaps / states putting goal- & programme-relevant skills before 1st-year cross-branch spillover."""
        items = list(gaps if gaps is not None else (card.skill_gaps or []))
        other = self._irrelevant_cross_branch_skills(student_id, card)
        ps = self._planner()
        goal_reqs = {r.skill_id for r in ps.requirements_for(card.goal_id)}
        relevant = [g for g in items if g.get("skill_id") not in other]
        secondary = [g for g in items if g.get("skill_id") in other]
        key_fn = lambda g: (0 if g.get("skill_id") in goal_reqs else 1, float(g.get("estimated_level") or 0.0), g.get("skill_id", ""))
        relevant.sort(key=key_fn)
        secondary.sort(key=lambda g: (float(g.get("estimated_level") or 0.0), g.get("skill_id", "")))
        return relevant + secondary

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

    def credit_cap_answer(self, student_id: str, card: ContextCard) -> str:
        """Live, probation-aware semester credit cap answer reading RULE_SEM_CREDIT_CAP_REGULAR and RULE_SEM_CREDIT_CAP_PROBATION."""
        from app.services.onboarding_service import onboarding_service
        ps = self._planner()
        re_engine = ps.planner.rule_engine
        reg_cap = re_engine.regular_credit_cap()
        prob_cap = re_engine.probation_credit_cap()
        prob_cgpa = re_engine.probation_cgpa_threshold()

        st = onboarding_service.students.get(student_id)
        cgpa = st.cgpa if st is not None else card.cgpa
        backlogs = st.backlogs if st is not None else 0
        cons = ps.planner.parse_constraints(onboarding_service.constraints.get(student_id, []))
        student_cap = cons.get("credit_cap")

        on_probation = (cgpa is not None and float(cgpa) < prob_cgpa)
        cgpa_txt = f"{float(cgpa):.2f}" if cgpa is not None else "not recorded"
        lines = [
            "**Semester Credit Cap (RULE_SEM_CREDIT_CAP_REGULAR / RULE_SEM_CREDIT_CAP_PROBATION)**",
            "[WARNING: unsourced_baseline] These baseline limits have not been confirmed against official Institute regulations, so exceeding them raises a labelled warning rather than a hard block. Confirm overload rules with the Academic Section.",
            f"- **Regular semester cap:** {reg_cap:g} credits per semester (`RULE_SEM_CREDIT_CAP_REGULAR`).",
            f"- **Probation cap:** {prob_cap:g} credits per semester (`RULE_SEM_CREDIT_CAP_PROBATION`) when CGPA is below {prob_cgpa:g}.",
        ]
        if on_probation:
            backlog_note = f" and {backlogs} active backlog(s)" if backlogs > 0 else ""
            lines.append(
                f"- **Your current limit:** Because your CGPA is **{cgpa_txt}** (below the {prob_cgpa:g} probation threshold{backlog_note}), "
                f"the **probation cap of {prob_cap:g} credits** applies to your semester plan."
            )
        elif backlogs > 0:
            lines.append(
                f"- **Your current limit:** Your CGPA is **{cgpa_txt}** (above {prob_cgpa:g}, regular baseline {reg_cap:g} credits), "
                f"but with **{backlogs} active backlog(s)**, backlog clearance is prioritized first and exceeding {prob_cap:g} credits is checked conservatively."
            )
        else:
            lines.append(
                f"- **Your current limit:** With CGPA **{cgpa_txt}** (at or above {prob_cgpa:g}) and no active backlogs, "
                f"your applicable baseline cap is **{reg_cap:g} credits** (dropping to {prob_cap:g} credits if CGPA falls below {prob_cgpa:g})."
            )
        if student_cap is not None:
            lines.append(
                f"- **Your personal credit limit:** You set a personal limit of **{float(student_cap):g} credits**, "
                f"which is enforced as a hard constraint in your plan for {card.goal_name}."
            )
        else:
            lines.append(f"*(Any personal credit limit you set yourself is enforced as a hard limit in your plan for {card.goal_name}.)*")
        return "\n".join(lines)

    def plan_diff_answer(self, student_id: str, card: ContextCard) -> str:
        """Grounded summary of what changed in the student's roadmap from live PlanDiff and version history."""
        from app.kb.course_notes import course_notes
        from app.services.plan_service import item_label
        ps = self._planner()
        plan = ps.get_plan(student_id) or ps.get_or_create(student_id)
        versions = ps.version_log.get(student_id, [])
        diff = plan.plan_diff

        if plan.version <= 1 and (not diff or diff.previous_plan_id == "NONE"):
            cur_courses = [
                it for it in plan.items
                if it.item_type == "course" and (it.semester_number or card.current_semester) == card.current_semester
            ]
            cur_cr = sum(float(it.credits or 0.0) for it in cur_courses)
            return (
                f"**Plan Change Summary (Version 1 — Baseline):**\n"
                f"Your roadmap is still on **Version 1** (`v1`) for **{card.goal_name}** "
                f"(Semester {card.current_semester}: {len(cur_courses)} courses, {cur_cr:g} credits). "
                "No updates or revisions have been committed after the baseline plan yet.\n\n"
                "Whenever an admin updates your profile, CGPA, diagnostic scores, courses, or rules — "
                "or when you switch goals or approve a proposal — Agent 1 commits Version 2+ with a recorded diff."
            )

        def _fmt_item(it) -> str:
            if it.course_id:
                disp = course_notes.display_code(it.course_id) or it.course_id
                title = it.title or ps.planner.course_info.get(it.course_id, {}).get("title") or ""
                return f"{disp} ({title})".strip() if title else disp
            return item_label(it)

        prev_v = max(1, plan.version - 1)
        lines = [f"**What Changed in Your Plan (v{prev_v} → v{plan.version}):**"]
        if diff:
            if diff.trigger:
                lines.append(f"- **Trigger:** `{diff.trigger}`")
            lines.append(f"- **Summary:** {diff.summary}")
            if diff.reasons:
                lines.append("- **Why it changed:** " + " ".join(diff.reasons))
            if diff.added_items:
                added_str = ", ".join(_fmt_item(it) for it in diff.added_items[:6])
                if len(diff.added_items) > 6:
                    added_str += f" (+{len(diff.added_items) - 6} more)"
                lines.append(f"- **Added ({len(diff.added_items)}):** {added_str}")
            if diff.removed_items:
                rem_str = ", ".join(_fmt_item(it) for it in diff.removed_items[:6])
                if len(diff.removed_items) > 6:
                    rem_str += f" (+{len(diff.removed_items) - 6} more)"
                lines.append(f"- **Removed ({len(diff.removed_items)}):** {rem_str}")
            if diff.modified_items:
                mod_parts = []
                for m in diff.modified_items[:4]:
                    lbl = m.get("label") or m.get("course_id") or "item"
                    ch = m.get("changes") or {}
                    desc = ", ".join(f"{k}: {v[0]} → {v[1]}" for k, v in ch.items() if isinstance(v, list) and len(v) == 2)
                    mod_parts.append(f"{lbl} ({desc})" if desc else str(lbl))
                lines.append(f"- **Modified ({len(diff.modified_items)}):** " + "; ".join(mod_parts))
        elif plan.what_changed_and_why:
            lines.append(plan.what_changed_and_why)

        if plan.validation_report and not plan.validation_report.passed:
            errs = [c.message for c in plan.validation_report.checks if not c.passed and c.severity == "error"]
            if errs:
                lines.append("- **Validation alert:** " + "; ".join(errs[:3]))

        if len(versions) > 1:
            recent = [f"v{v['version']} ({v.get('trigger', 'update')}): {str(v.get('summary', '')).replace(' ...;', '…;')}" for v in versions[-3:]]
            lines.append("- **Version history:** " + " | ".join(recent))
        lines.append("*Source: deterministic PlanDiff and version audit log.*")
        return "\n".join(lines).replace(" ...;", "…;")

    def skills_summary_answer(self, student_id: str, card: ContextCard) -> str:
        """Grounded summary of weakest and strongest skills from live diagnostic_service state."""
        from app.services.diagnostic_service import diagnostic_service
        from app.services.onboarding_service import onboarding_service
        ps = self._planner()
        names = ps.planner.skill_names
        states = diagnostic_service.skill_states.get(student_id, [])
        evidence = diagnostic_service.evidence_ledger.get(student_id, [])
        completed = onboarding_service.completed_courses.get(student_id, [])

        latest_ev: Dict[str, Any] = {}
        for ev in evidence:
            latest_ev[ev.skill_id] = ev

        reqs = ps.requirements_for(card.goal_id)
        req_ids = {r.skill_id for r in reqs}
        state_map = {s.skill_id: s for s in states}

        def _fmt_skill(s) -> str:
            sname = names.get(s.skill_id, s.skill_id)
            ev = latest_ev.get(s.skill_id)
            src = f", latest: {ev.source_type} {ev.score:g}%" if ev else ""
            return f"**{sname}** ({s.estimated_level:.0f}/100{src})"

        other = self._irrelevant_cross_branch_skills(student_id, card)
        rel_states = [s for s in states if s.skill_id not in other]
        use_states = rel_states if rel_states else list(states)
        sorted_asc = sorted(use_states, key=lambda s: (0 if s.skill_id in req_ids else 1, s.estimated_level, s.skill_id))
        weak = sorted([s for s in use_states if s.estimated_level < 75.0], key=lambda s: (s.estimated_level, 0 if s.skill_id in req_ids else 1, s.skill_id))
        strong = sorted([s for s in use_states if s.estimated_level >= 75.0], key=lambda s: (-s.estimated_level, s.skill_id))
        unassessed = [names.get(r.skill_id, r.skill_id) for r in reqs if r.skill_id not in state_map]

        lines = [f"**Your Current Skill Profile for {card.goal_name}:**"]
        if weak:
            lines.append("- **Weakest skills (priority focus):** " + "; ".join(_fmt_skill(s) for s in weak[:4]))
        elif sorted_asc:
            lines.append("- **Lowest assessed skills:** " + "; ".join(_fmt_skill(s) for s in sorted_asc[:3]))
        else:
            lines.append("- **Assessed skills:** No assessed skill evidence recorded yet. Take a diagnostic check to establish your baseline.")
        if strong:
            lines.append("- **Strongest skills (>= 75):** " + "; ".join(_fmt_skill(s) for s in strong[:4]))
        if unassessed:
            lines.append("- **Goal skills not yet assessed:** " + ", ".join(unassessed[:5]))
        lines.append(
            f"- **Completed courses on transcript:** {len(completed)} course(s) (note: passing a course does not prove mastery until assessed)."
        )
        lines.append("*Source: live skill_states & evidence_ledger (updates immediately on diagnostic or admin score edits).*")
        return "\n".join(lines)

    @staticmethod
    def unknown_course_answer(code: str) -> str:
        return (
            f"I could not find **{code}** in the verified course catalogue or admin-added courses. "
            "Check the course code spelling, or view the full list of available courses in My Plan / Choose Electives."
        )

    @staticmethod
    def _programme_label(programme_id: Optional[str]) -> str:
        p = (programme_id or "").upper()
        if p == "BTECH_EE":
            return "B.Tech Electrical Engineering (BTECH_EE)"
        if p in ("BTECH_MM", "BTECH_MME"):
            return "B.Tech Metallurgical & Materials Engineering (BTECH_MM)"
        return programme_id or "Unknown programme"

    def cgpa_standing_answer(self, student_id: str, card: ContextCard) -> str:
        """Live CGPA, probation status, and minor eligibility from onboarding_service + rule_engine."""
        from app.services.onboarding_service import onboarding_service
        ps = self._planner()
        re_eng = ps.planner.rule_engine
        st = onboarding_service.students.get(student_id)
        cgpa = st.cgpa if st is not None else card.cgpa
        backlogs = st.backlogs if st is not None else 0
        sem = st.current_semester if st is not None else card.current_semester
        prob_cgpa = re_eng.probation_cgpa_threshold()
        prob_cap = re_eng.probation_credit_cap()
        reg_cap = re_eng.regular_credit_cap()
        minor_cut = re_eng.minor_cutoff()
        minor_ok = re_eng.check_minor_eligibility(st) if st is not None else False
        on_prob = (cgpa is not None and float(cgpa) < prob_cgpa)
        cgpa_txt = f"**{float(cgpa):.2f}**" if cgpa is not None else "**not recorded**"
        standing = (
            f"**On probation** (CGPA below {prob_cgpa:g}; semester cap {prob_cap:g} credits)"
            if on_prob else
            f"**Good standing** (CGPA at or above {prob_cgpa:g}; regular cap {reg_cap:g} credits)"
        )
        lines = [
            f"**Your Current CGPA & Academic Standing ({st.name if st else student_id}):**",
            f"- **CGPA:** {cgpa_txt} (Semester {sem}, active backlogs: {backlogs}).",
            f"- **Standing:** {standing}.",
            f"- **Minor eligibility:** {'Eligible' if minor_ok else 'Not currently eligible'} "
            f"(requires Semester >= 5, CGPA >= {minor_cut:g}, and 0 active backlogs; unsourced baseline).",
            "*Source: live student profile & academic rules.*",
        ]
        return "\n".join(lines)

    def goal_branch_answer(
        self,
        student_id: str,
        card: ContextCard,
        ask_goal: bool = True,
        ask_branch: bool = True,
        ask_interests: bool = False,
    ) -> str:
        """Live goal, branch/programme, semester, and optional interests/aims."""
        from app.services.onboarding_service import onboarding_service
        st = onboarding_service.students.get(student_id)
        goal = onboarding_service.goals.get(student_id)
        prog = st.programme_id if st is not None else card.programme_id
        sem = st.current_semester if st is not None else card.current_semester
        goal_name = goal.name if goal else card.goal_name
        goal_id = goal.goal_id if goal else card.goal_id
        lines = [f"**Your Profile ({st.name if st else student_id}):**"]
        if ask_branch:
            lines.append(f"- **Branch / Programme:** {self._programme_label(prog)} — **Semester {sem}**.")
        if ask_goal:
            lines.append(f"- **Target Goal:** **{goal_name}** (`{goal_id}`).")
        if ask_interests:
            interests = [i.get("topic") for i in onboarding_service.interests.get(student_id, []) if i.get("topic")]
            aims = onboarding_service.aims_and_aspirations.get(student_id) or (st.aims if st else None)
            lines.append("- **Interests:** " + (", ".join(interests) if interests else "none recorded yet") + ".")
            if aims:
                lines.append(f"- **Stated aims:** {aims}")
        lines.append("*Source: live student profile.*")
        return "\n".join(lines)

    def backlogs_answer(self, student_id: str, card: ContextCard) -> str:
        """Live active backlog count and backlog courses."""
        from app.services.onboarding_service import onboarding_service
        from app.kb.course_notes import course_notes
        ps = self._planner()
        st = onboarding_service.students.get(student_id)
        cnt = st.backlogs if st is not None else 0
        courses = onboarding_service.backlog_courses.get(student_id, [])
        if cnt == 0 and not courses:
            return (
                f"**Active Backlogs ({st.name if st else student_id}):**\n"
                "- You currently have **0 active backlogs** on record.\n"
                "*Source: live student transcript & profile.*"
            )
        course_labels = [
            f"{course_notes.display_code(c)} ({ps.planner.course_info.get(c, {}).get('title', c)})"
            for c in courses
        ]
        detail = f": {', '.join(course_labels)}" if course_labels else ""
        return (
            f"**Active Backlogs ({st.name if st else student_id}):**\n"
            f"- You currently have **{max(cnt, len(courses))} active backlog(s)**{detail}.\n"
            "- Backlog clearance is scheduled with priority before new electives in your roadmap.\n"
            "*Source: live student transcript & profile.*"
        )

    def completed_courses_answer(self, student_id: str, card: ContextCard) -> str:
        """Live completed courses / transcript list."""
        from app.services.onboarding_service import onboarding_service
        from app.kb.course_notes import course_notes
        ps = self._planner()
        info = ps.planner.course_info
        completed = onboarding_service.completed_courses.get(student_id, [])
        transcript = [t for t in onboarding_service.transcripts.get(student_id, []) if not t.get("is_backlog")]
        if not completed and not transcript:
            return (
                "**Completed Courses:**\n"
                "- No completed courses are currently recorded on your transcript.\n"
                "*Source: live student transcript.*"
            )
        rows = transcript if transcript else [{"course_id": c} for c in completed]
        formatted = []
        total_cr = 0.0
        for row in rows:
            cid = row["course_id"]
            cinfo = info.get(cid, {})
            disp = course_notes.display_code(cid)
            title = cinfo.get("title") or cid
            cr = float(cinfo.get("credits") or 0.0)
            total_cr += cr
            grade = f", grade {row['grade']}" if row.get("grade") else ""
            sem = f", Sem {row['semester']}" if row.get("semester") else ""
            formatted.append(f"- **{disp}** — {title} ({cr:g} cr{grade}{sem})")
        shown = formatted[:16]
        extra = f"\n- *...and {len(formatted) - 16} more completed course(s) (see My Progress / Admin for the full transcript).* " if len(formatted) > 16 else ""
        return (
            f"**Completed Courses on Your Transcript ({len(formatted)} courses, {total_cr:g} total credits):**\n"
            + "\n".join(shown)
            + extra
            + "\n*Source: live student transcript (passing a course is tracked separately from skill mastery).*"
        )

    def current_courses_answer(self, student_id: str, card: ContextCard) -> str:
        """Live current-semester courses and non-course plan items."""
        from app.services.onboarding_service import onboarding_service
        from app.kb.course_notes import course_notes
        ps = self._planner()
        plan = ps.get_plan(student_id) or ps.get_or_create(student_id)
        st = onboarding_service.students.get(student_id)
        sem = st.current_semester if st is not None else card.current_semester
        sem_items = [it for it in plan.items if (it.semester_number or sem) == sem]
        courses = [it for it in sem_items if it.item_type == "course"]
        other = [it for it in sem_items if it.item_type != "course"]
        total_cr = sum(float(it.credits or 0.0) for it in courses)
        re_eng = ps.planner.rule_engine
        on_prob = (st is not None and st.cgpa is not None and float(st.cgpa) < re_eng.probation_cgpa_threshold())
        cap = re_eng.probation_credit_cap() if on_prob else re_eng.regular_credit_cap()

        lines = [f"**Your Semester {sem} Courses (Plan v{plan.version}, {total_cr:g} / {cap:g} cr baseline cap):**"]
        if courses:
            for it in courses:
                cid = it.course_id or ""
                disp = course_notes.display_code(cid) if cid else ""
                title = it.title or ps.planner.course_info.get(cid, {}).get("title") or cid
                iid = str(it.item_id or "")
                kind = "Backlog" if iid.startswith("ITEM_BACKLOG_") else ("Core" if iid.startswith(("ITEM_CORE_", "ITEM_PREREQ_")) else "Elective / Track")
                label = f"**{disp} — {title}**" if disp else f"**{title}**"
                lines.append(f"- {label} ({float(it.credits or 0.0):g} cr, {kind})")
        else:
            lines.append("- No courses scheduled for this semester in your active plan.")
        if other:
            lines.append(f"- **Additional practice / goal milestones this semester:** {len(other)} item(s) (e.g., {', '.join(self._label(x.model_dump()) for x in other[:3])}).")
        lines.append("*Source: live deterministic roadmap.*")
        return "\n".join(lines)

    def weekly_hours_answer(self, student_id: str, card: ContextCard, memory: Any = None) -> str:
        """Live weekly study-hours cap and allocated hours from constraints + plan.horizon."""
        from app.services.onboarding_service import onboarding_service
        ps = self._planner()
        plan = ps.get_plan(student_id) or ps.get_or_create(student_id)
        cons = ps.planner.parse_constraints(onboarding_service.constraints.get(student_id, []))
        cap_hours = cons.get("weekly_hours")
        wb = (plan.horizon or {}).get("weekly_budget") or {}
        alloc = wb.get("allocated_hours")
        eff_cap = wb.get("cap_hours") or cap_hours
        compressed = wb.get("compressed")
        mem_time = None
        if memory is not None:
            st_mem = (getattr(memory, "preferences", {}) or {}).get("study_time") or {}
            mem_time = st_mem.get("label")

        lines = [f"**Your Weekly Study-Hours Budget (Plan v{plan.version}):**"]
        if cap_hours is not None:
            lines.append(f"- **Configured weekly hours cap:** **{float(cap_hours):g} hours/week** (hard limit).")
        else:
            lines.append("- **Configured weekly hours cap:** No personal weekly-hours cap set (planner uses the default 20 h/week baseline).")
        if alloc is not None:
            comp_txt = " — compressed to fit inside your cap" if compressed else ""
            cap_note = f" (cap: {float(eff_cap):g} h/week)" if eff_cap is not None else ""
            lines.append(f"- **Currently allocated in your plan:** **{float(alloc):g} hours/week**{cap_note}{comp_txt}.")
        if mem_time:
            lines.append(f"- **Remembered from chat:** you mentioned you {to_second_person(mem_time)}.")
        lines.append("*Source: live student constraints and deterministic planner weekly budget.*")
        return "\n".join(lines)

    def progress_summary_answer(self, student_id: str, card: ContextCard) -> str:
        """Grounded summary of overall academic progress, CGPA, completed courses, and skill mastery."""
        from app.services.onboarding_service import onboarding_service
        from app.services.diagnostic_service import diagnostic_service
        ps = self._planner()
        st = onboarding_service.students.get(student_id)
        plan = ps.get_plan(student_id)
        if plan is None and st is not None:
            plan = ps.get_or_create(student_id)
        plan_ver = plan.version if plan else 1
        completed = onboarding_service.completed_courses.get(student_id, [])
        all_states = diagnostic_service.skill_states.get(student_id, [])
        other_sids = self._irrelevant_cross_branch_skills(student_id, card)
        rel_states = [s for s in all_states if s.skill_id not in other_sids]
        states = rel_states if rel_states else all_states
        names = ps.planner.skill_names
        sorted_asc = sorted(states, key=lambda s: (s.estimated_level, s.skill_id))
        weak = [f"{names.get(s.skill_id, s.skill_id)} ({s.estimated_level:.0f}/100)" for s in sorted_asc if s.estimated_level < 75.0][:3]
        strong = [f"{names.get(s.skill_id, s.skill_id)} ({s.estimated_level:.0f}/100)" for s in reversed(sorted_asc) if s.estimated_level >= 75.0][:3]
        cgpa_txt = f"{st.cgpa:.2f}" if (st and st.cgpa is not None) else (f"{card.cgpa:.2f}" if card.cgpa is not None else "not recorded")
        lines = [
            f"**Your Academic & Goal Progress ({st.name if st else student_id} — {card.goal_name}):**",
            f"- **Profile:** Semester {st.current_semester if st else card.current_semester} | CGPA: **{cgpa_txt}** | Backlogs: {st.backlogs if st else 0} | Plan: v{plan_ver}.",
            f"- **Completed courses:** {len(completed)} course(s) on transcript (course completion is tracked separately from assessed skill mastery).",
            "- **Strongest assessed skills (>= 75):** " + (", ".join(strong) if strong else "none >= 75 yet."),
            "- **Weakest skills needing focus:** " + (", ".join(weak) if weak else ("none < 75" if states else "none assessed yet — take a diagnostic check.")),
            "*Source: live student profile, skill_states, and active roadmap.*",
        ]
        return "\n".join(lines)

    def why_weakest_skill_answer(self, student_id: str, card: ContextCard) -> str:
        """Deterministic fallback explaining why the student's weakest skill matters for their goal & courses."""
        from app.services.diagnostic_service import diagnostic_service
        ps = self._planner()
        names = ps.planner.skill_names
        other = self._irrelevant_cross_branch_skills(student_id, card)
        all_states = diagnostic_service.skill_states.get(student_id, [])
        rel_states = [s for s in all_states if s.skill_id not in other]
        pool = rel_states if rel_states else all_states
        states = sorted(pool, key=lambda s: (s.estimated_level, s.skill_id))
        if not states:
            return (
                f"You don't have assessed skill levels recorded yet for **{card.goal_name}**. "
                "Take a short diagnostic check so we can identify your weakest skill and target remedial practice."
            )
        weakest = states[0]
        w_name = names.get(weakest.skill_id, weakest.skill_id)
        reqs = {r.skill_id: r for r in ps.requirements_for(card.goal_id)}
        in_goal = weakest.skill_id in reqs
        linked_courses = [
            f"{it.get('course_id')} ({it.get('title') or it.get('course_id')})"
            for it in card.current_plan_items
            if it.get("item_type") == "course" and it.get("course_id") and weakest.skill_id in ps.planner.course_skills.get(it["course_id"], [])
        ][:3]
        why_parts = []
        if in_goal:
            why_parts.append(f"it is a direct requirement for **{card.goal_name}** (target {reqs[weakest.skill_id].required_level:g}/100)")
        if linked_courses:
            why_parts.append(f"your planned coursework ({', '.join(linked_courses)}) builds directly on it")
        if not why_parts:
            why_parts.append("strengthening foundational gaps under 40–75% prevents downstream struggles and unlocks higher-level electives")
        return (
            f"Your lowest assessed skill right now is **{w_name}** at **{weakest.estimated_level:.0f}/100**. "
            f"Focusing on it matters because " + " and ".join(why_parts) + ". "
            "Start with the targeted remedial practice / resources for it in Learn & practise."
        )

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
            ranked_gaps = self.rank_skill_gaps(card.student_id, card, [g for g in card.skill_gaps if isinstance(g.get("estimated_level"), (int, float))])
            other_sids = self._irrelevant_cross_branch_skills(card.student_id, card)
            rel_gaps = [g for g in ranked_gaps if g.get("skill_id") not in other_sids] or ranked_gaps
            weak = sorted(rel_gaps, key=lambda g: g["estimated_level"])[:2]
            if weak:
                ps = self._planner()
                names = ps.planner.skill_names
                lines.append("Weakest assessed skills right now: " + ", ".join(f"{names.get(g['skill_id'], g['skill_id'])} ({g['estimated_level']:.0f}%)" for g in weak) + ".")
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
        ranked_gaps = self.rank_skill_gaps(card.student_id, card, [g for g in card.skill_gaps if isinstance(g.get("estimated_level"), (int, float))])
        other_sids = self._irrelevant_cross_branch_skills(card.student_id, card)
        rel_gaps = [g for g in ranked_gaps if g.get("skill_id") not in other_sids] or ranked_gaps
        weak = sorted(rel_gaps, key=lambda g: g["estimated_level"])[:2]
        if weak:
            ps = self._planner()
            names = ps.planner.skill_names
            lines.append("Weakest assessed skills right now: " + ", ".join(f"{names.get(g['skill_id'], g['skill_id'])} ({g['estimated_level']:.0f}%)" for g in weak) + ".")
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
