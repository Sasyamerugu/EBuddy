from typing import Dict, Any, List, Iterable
from app.contracts.chat import ContextCard
from app.llm.client import llm_client
from app.llm import guardrails


class Answerer:
    """
    Grounded free-text answer. The context handed to the model is a small, budgeted fact sheet built
    deterministically from the plan and the knowledge base; the model's output is post-filtered so that
    it cannot introduce course codes that are not in the catalogue.
    """

    def build_context(self, card: ContextCard, max_items: int = 10, question: str = "") -> str:
        lines = [
            f"Programme: {card.programme_id} | Semester: {card.current_semester} | CGPA: {card.cgpa}",
            f"Goal: {card.goal_name} ({card.goal_id})",
        ]
        skill_names: Dict[str, str] = {}
        try:
            from app.services.onboarding_service import onboarding_service
            from app.services.plan_service import plan_service
            planner = plan_service.planner
            skill_names = planner.skill_names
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

        current = [
            it for it in card.current_plan_items
            if it.get("semester_number") == card.current_semester or it.get("planning_status") in (None, "current")
        ][:max_items]
        if current:
            lines.append("Current-semester plan items:")
            for it in current:
                label = it.get("course_id") or it.get("title") or it.get("item_type")
                why = str((it.get("reason") or {}).get("why_this", ""))[:100]
                cr = f" ({it.get('credits'):g} cr)" if it.get("item_type") == "course" and it.get("credits") else ""
                lines.append(f"- [{it.get('item_type')}] {label} {it.get('title') or ''}{cr}: {why}")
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
            lines.append("Relevant skill levels: " + "; ".join(
                f"{skill_names.get(g.get('skill_id', ''), g.get('skill_id', ''))}={float(g.get('estimated_level') or 0):.0f}/100"
                for g in combined_sk
            ))
        if card.long_term_memory:
            lines.append("Student memory:\n" + card.long_term_memory)
        for f in card.verified_facts[:4]:
            lines.append(f"Fact: {f.get('fact')}: {f.get('value')}")
        for a in card.unverified_advisories[:3]:
            lines.append(f"Not confirmed yet: {a.get('advisory')}: {a.get('value')}")
        lines.append("Not confirmed yet: exact exam dates/timetables, tuition fees, future GATE/placement cut-offs.")
        ctx = "\n".join(lines)
        return ctx[:4400]

    def answer(self, question: str, card: ContextCard, valid_course_ids: Iterable[str]) -> Dict[str, Any]:
        prompt = (
            "Answer Task.\nCONTEXT:\n" + self.build_context(card, question=question) + "\n\n"
            + guardrails.wrap_untrusted(question, "STUDENT_QUESTION", limit=600)
            + "\nAnswer using only the CONTEXT."
        )
        res = llm_client.generate(prompt, purpose="answerer", student_id=card.student_id)
        meta = res.get("_meta", {})
        text = res.get("content")
        if not text or meta.get("fallback_used"):
            return {"text": None, "fallback_used": True, "meta": meta, "removed_codes": []}
        clean = guardrails.sanitize_output(text, valid_course_ids)
        return {"text": clean["text"], "fallback_used": False, "meta": meta, "removed_codes": clean["removed_codes"]}
