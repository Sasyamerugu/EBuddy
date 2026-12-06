from typing import Dict, Any, List, Iterable, Optional
from app.contracts.chat import ContextCard
from app.llm.client import llm_client
from app.llm import guardrails


class Answerer:
    """
    Grounded free-text answer. The context handed to the model is a small, budgeted fact sheet built
    deterministically from the plan and the knowledge base; the model's output is post-filtered so that
    it cannot introduce course codes that are not in the catalogue.
    """

    def build_context(self, card: ContextCard, max_items: int = 12, question: str = "",
                      skill_names: Optional[Dict[str, str]] = None, extra_facts: Iterable[str] = ()) -> str:
        lines = [
            f"Programme: {card.programme_id} | Semester: {card.current_semester} | CGPA: {card.cgpa}",
            f"Goal: {card.goal_name} ({card.goal_id})",
        ]
        names: Dict[str, str] = dict(skill_names or {})
        try:
            from app.services.onboarding_service import onboarding_service
            from app.services.plan_service import plan_service
            planner = plan_service.planner
            if not names:
                names = planner.skill_names
            st = onboarding_service.students.get(card.student_id)
            if st is not None:
                re_eng = planner.rule_engine
                reg_cap = re_eng.regular_credit_cap()
                prob_cap = re_eng.probation_credit_cap()
                prob_cgpa = re_eng.probation_cgpa_threshold()
                on_prob = (st.cgpa is not None and float(st.cgpa) < prob_cgpa)
                minor_ok = re_eng.check_minor_eligibility(st)
                cons = planner.parse_constraints(onboarding_service.constraints.get(card.student_id, []))
                backlogs_list = onboarding_service.backlog_courses.get(card.student_id, [])
                completed = onboarding_service.completed_courses.get(card.student_id, [])
                interests = [i.get("topic") for i in onboarding_service.interests.get(card.student_id, []) if i.get("topic")]
                aims = onboarding_service.aims_and_aspirations.get(card.student_id) or st.aims
                lines[0] = (
                    f"Student: {st.name} ({card.student_id}) | Programme: {st.programme_id} | "
                    f"Semester: {st.current_semester} | CGPA: {st.cgpa} | "
                    f"Standing: {'Probation (CGPA < ' + str(prob_cgpa) + ')' if on_prob else 'Regular'} | "
                    f"Backlogs: {st.backlogs}" + (f" ({', '.join(backlogs_list)})" if backlogs_list else "") +
                    f" | Minor eligible: {'Yes' if minor_ok else 'No'}"
                )
                cap_bits = [f"Regular credit cap={reg_cap:g}", f"Probation credit cap={prob_cap:g} (CGPA<{prob_cgpa:g})"]
                if cons.get("credit_cap") is not None:
                    cap_bits.append(f"Personal credit cap={cons['credit_cap']:g}")
                if cons.get("weekly_hours") is not None:
                    cap_bits.append(f"Weekly study cap={cons['weekly_hours']:g}h/week")
                lines.append("Limits & Rules: " + " | ".join(cap_bits))
                if interests:
                    lines.append("Interests: " + ", ".join(interests[:6]))
                if aims:
                    lines.append("Stated aims: " + str(aims)[:140])
                if completed:
                    comp_labels = [f"{c} ({planner.course_info.get(c, {}).get('title', '')})" if planner.course_info.get(c, {}).get('title') else c for c in completed[:14]]
                    more = f" (+{len(completed) - 14} more)" if len(completed) > 14 else ""
                    lines.append(f"Completed courses ({len(completed)}): " + ", ".join(comp_labels) + more)
                plan = plan_service.get_plan(card.student_id)
                if plan is not None:
                    wb = (plan.horizon or {}).get("weekly_budget") or {}
                    wb_txt = f" | Weekly allocated={wb.get('allocated_hours')}h" if wb.get("allocated_hours") is not None else ""
                    diff_txt = f" | Last diff: {plan.plan_diff.summary[:120]}" if plan.plan_diff else ""
                    lines.append(f"Active plan: v{plan.version}{wb_txt}{diff_txt}")
                    mm = plan.mismatch_warning or {}
                    if isinstance(mm, dict) and mm.get("mismatch_detected"):
                        lines.append(
                            f"Interest-vs-Evidence Mismatch: severity={mm.get('severity')} | "
                            f"target={mm.get('target_interest')} | gap={mm.get('missing_prerequisite')} "
                            f"(current {mm.get('current_level')}/100 vs required {mm.get('required_level')}/100) — "
                            f"{str(mm.get('explanation', ''))[:160]}"
                        )
                try:
                    from app.services.mastery_service import mastery_service
                    m_res = mastery_service.check_mastery(card.student_id)
                    metrics = m_res.get("metrics") or {}
                    lines.append(
                        f"Proficiency & Placement Gate: status={m_res.get('status')} | "
                        f"demonstrated_proficiency={m_res.get('demonstrated_proficiency')} | "
                        f"avg_score={metrics.get('average_score', 0)}/threshold={metrics.get('threshold_score', 75)} | "
                        f"projects={metrics.get('completed_projects', 0)}/{metrics.get('required_projects', 1)} | "
                        f"timed_assessments={metrics.get('timed_assessments', 0)}/{metrics.get('required_timed_assessments', 2)} "
                        "(completing courses != demonstrated placement proficiency)"
                    )
                except Exception:
                    pass
                try:
                    from app.kb.repositories import ResourceRepo
                    rr = ResourceRepo()
                    q_low = (question or "").lower()
                    gid = (card.goal_id or "").upper()
                    picked: List[str] = []
                    if gid == "GOAL_STARTUP_FOUNDER" or "startup" in q_low:
                        for rid in ("SR08", "SR11", "SR01", "SR02", "SR05", "SR12"):
                            r = rr.get_by_id(rid)
                            if r:
                                picked.append(f"{r.title} [{getattr(r, 'provider', '')}]")
                    elif gid == "GOAL_UPSC_CSE" or "upsc" in q_low:
                        for rid in ("RS03", "RS04", "RS05", "RS07", "RS14", "RS21"):
                            r = rr.get_by_id(rid)
                            if r:
                                picked.append(f"{r.title} [{getattr(r, 'provider', '')}]")
                    elif "HIGHER_STUDIES" in gid or any(k in q_low for k in ("ms/phd", "phd", "research", "faculty", "abroad", "masters")):
                        from app.kb.core_to_core_repo import core_kb_repo as kb
                        fac_bits = [f"{f.name} ({f.lab_name or f.department}, UG={f.takes_ug_students})" for f in list(kb.faculty.values())[:3]]
                        if fac_bits:
                            lines.append("Sample KB Faculty for UG research: " + "; ".join(fac_bits))
                        picked.append("Readiness Gate: foundation skills >= 75 + mentor-reviewed taster tasks & paper summaries (>= 60)")
                    else:
                        for it in (card.current_plan_items or []):
                            cid = it.get("course_id")
                            if it.get("item_type") == "course" and cid:
                                r = rr.get_primary_resource_for_course(cid)
                                if r:
                                    picked.append(f"{cid}: {r.title}")
                                if len(picked) >= 4:
                                    break
                    if picked:
                        lines.append("Verified KB Resources / Campus Pointers: " + " | ".join(picked[:5]))
                except Exception:
                    pass
        except Exception:
            pass

        current = self.current_items(card)[:max_items]
        if current:
            credits = sum(float(it.get("credits") or 0) for it in current if it.get("item_type") == "course")
            lines.append(f"Current-semester plan items (course credits this semester: {credits:g}):")
            for it in current:
                label = " ".join(x for x in (it.get("course_id"), it.get("title")) if x) or it.get("item_type")
                size = []
                if it.get("credits"):
                    size.append(f"{float(it['credits']):g} credits")
                if it.get("estimated_hours"):
                    size.append(f"about {float(it['estimated_hours']):g} h")
                why = str((it.get("reason") or {}).get("why_this", ""))[:140]
                lines.append(f"- [{it.get('item_type')}] {label}{' (' + ', '.join(size) + ')' if size else ''}: {why}")
        if card.skill_gaps:
            try:
                from app.agents.conversation import conversation
                ranked = conversation.rank_skill_gaps(card.student_id, card, card.skill_gaps)
                other_sids = conversation._irrelevant_cross_branch_skills(card.student_id, card)
                rel = [g for g in ranked if g.get("skill_id") not in other_sids] or ranked
            except Exception:
                rel = sorted(card.skill_gaps, key=lambda g: float(g.get("estimated_level") or 0.0))
            low = sorted(rel, key=lambda g: float(g.get("estimated_level") or 0.0))[:6]
            high = sorted(rel, key=lambda g: -float(g.get("estimated_level") or 0.0))[:4]
            combined_sk = list({g.get("skill_id"): g for g in (low + high)}.values())
            lines.append("Relevant skill levels (out of 100): " + "; ".join(
                f"{names.get(g.get('skill_id', ''), g.get('skill_id', ''))}={float(g.get('estimated_level') or 0):.0f}"
                for g in combined_sk
            ))
        lines.extend(f"Knowledge base: {fact}" for fact in extra_facts)
        if card.long_term_memory:
            kept = [ln for ln in card.long_term_memory.splitlines() if not ln.startswith("Turn:")]
            if kept:
                lines.append(guardrails.wrap_untrusted("\n".join(kept), "REMEMBERED_ABOUT_STUDENT", limit=600))
        for f in card.verified_facts[:4]:
            lines.append(f"Fact: {f.get('fact')}: {f.get('value')}")
        for a in card.unverified_advisories[:3]:
            lines.append(f"Not confirmed yet: {a.get('advisory')}: {a.get('value', '')}")
        lines.append("Not confirmed yet: exact exam dates/timetables, tuition fees, future GATE/placement cut-offs.")
        return "\n".join(lines)[:5600]

    @staticmethod
    def current_items(card: ContextCard) -> List[Dict[str, Any]]:
        cur = [it for it in card.current_plan_items if it.get("semester_number") == card.current_semester]
        return cur or [it for it in card.current_plan_items if it.get("planning_status") in (None, "current")]

    @staticmethod
    def weakest_skills(card: ContextCard, limit: int) -> List[Dict[str, Any]]:
        """Weakest assessed skills, preferring those the plan targets (an assessment can also cover other branches)."""
        targeted = {s for it in card.current_plan_items for s in (it.get("reason") or {}).get("target_skills") or []}
        gaps = [g for g in card.skill_gaps if g.get("skill_id") in targeted] or card.skill_gaps
        return sorted(gaps, key=lambda g: float(g.get("estimated_level") or 0))[:limit]

    @staticmethod
    def build_history(history: Iterable[Dict[str, str]]) -> str:
        turns = [f"Student: {t.get('student', '')}\nBuddy: {t.get('buddy', '')}" for t in history]
        if not turns:
            return ""
        return guardrails.wrap_untrusted("\n".join(turns), "CONVERSATION_SO_FAR", limit=3000) + "\n\n"

    def answer(self, question: str, card: ContextCard, valid_course_ids: Iterable[str],
               history: Iterable[Dict[str, str]] = (), skill_names: Optional[Dict[str, str]] = None,
               extra_facts: Iterable[str] = ()) -> Dict[str, Any]:
        prompt = (
            "Answer Task.\nCONTEXT:\n" + self.build_context(card, question=question, skill_names=skill_names, extra_facts=extra_facts) + "\n\n"
            + self.build_history(history)
            + guardrails.wrap_untrusted(question, "STUDENT_QUESTION", limit=1200)
            + "\nAnswer this question, following your rules."
        )
        res = llm_client.generate(prompt, purpose="answerer", student_id=card.student_id)
        meta = res.get("_meta", {})
        text = res.get("content")
        if not text or meta.get("fallback_used"):
            return {"text": None, "fallback_used": True, "meta": meta, "removed_codes": []}
        clean = guardrails.sanitize_output(text, valid_course_ids)
        return {"text": clean["text"], "fallback_used": False, "meta": meta, "removed_codes": clean["removed_codes"]}
