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

    def build_context(self, card: ContextCard, max_items: int = 12,
                      skill_names: Optional[Dict[str, str]] = None, extra_facts: Iterable[str] = ()) -> str:
        names = skill_names or {}
        lines = [
            f"Programme: {card.programme_id} | Semester: {card.current_semester} | CGPA: {card.cgpa}",
            f"Goal: {card.goal_name} ({card.goal_id})",
        ]
        if card.long_term_memory:
            # only what the student told us; the turn briefs are replaced by the conversation block
            kept = [ln for ln in card.long_term_memory.splitlines() if not ln.startswith("Turn:")]
            if kept:
                lines.append(guardrails.wrap_untrusted("\n".join(kept), "REMEMBERED_ABOUT_STUDENT", limit=600))
        current = self.current_items(card)
        if current:
            credits = sum(float(it.get("credits") or 0) for it in current if it.get("item_type") == "course")
            lines.append(f"Current-semester plan items (course credits this semester: {credits:g}):")
            for it in current[:max_items]:
                label = " ".join(x for x in (it.get("course_id"), it.get("title")) if x) or it.get("item_type")
                size = []
                if it.get("credits"):
                    size.append(f"{float(it['credits']):g} credits")
                if it.get("estimated_hours"):
                    size.append(f"about {float(it['estimated_hours']):g} h")
                why = str((it.get("reason") or {}).get("why_this", ""))[:140]
                lines.append(f"- [{it.get('item_type')}] {label}{' (' + ', '.join(size) + ')' if size else ''}: {why}")
            if len(current) > max_items:
                lines.append(f"- (and {len(current) - max_items} more items on the My plan screen)")
        weakest = self.weakest_skills(card, 8)
        if weakest:
            lines.append("Skill levels out of 100, weakest first: " + "; ".join(
                f"{names.get(g.get('skill_id'), g.get('skill_id'))}={float(g.get('estimated_level') or 0):.0f}" for g in weakest))
        lines.extend(f"Knowledge base: {fact}" for fact in extra_facts)
        for f in card.verified_facts[:4]:
            lines.append(f"Fact: {f.get('fact')}: {f.get('value')}")
        for a in card.unverified_advisories[:3]:
            lines.append(f"Not confirmed yet: {a.get('advisory')}: {a.get('value', '')}")
        return "\n".join(lines)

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
            "Answer Task.\nCONTEXT:\n" + self.build_context(card, skill_names=skill_names, extra_facts=extra_facts) + "\n\n"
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
