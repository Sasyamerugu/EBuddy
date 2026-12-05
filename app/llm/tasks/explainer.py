from typing import Dict, Any, List
from app.contracts.chat import ContextCard, Explanation
from app.llm.client import llm_client

class Explainer:
    @staticmethod
    def _stored_plan_reasons(card: ContextCard, max_items: int = 8) -> List[str]:
        reasons: List[str] = []
        for it in (card.current_plan_items or []):
            if it.get("planning_status") not in (None, "current"):
                continue
            why = str((it.get("reason") or {}).get("why_this") or "").strip()
            if not why:
                continue
            code = it.get("course_id") or it.get("title") or it.get("item_type") or "item"
            title = (it.get("title") or "").strip()
            label = f"{code} {title}".strip() if title and code != title else str(code)
            reasons.append(f"{label}: {why}")
            if len(reasons) >= max_items:
                break
        return reasons

    def explain_recommendation(self, item_description: str, card: ContextCard) -> Explanation:
        stored_reasons = self._stored_plan_reasons(card)
        reasons_block = ("Plan Reasons:\n" + "\n".join(f"- {r}" for r in stored_reasons) + "\n") if stored_reasons else ""
        prompt = (
            f"Explainer Task.\n"
            f"Explain to student why {item_description} was recommended.\n"
            f"Programme: {card.programme_id} | Semester: {card.current_semester} | Goal: {card.goal_name}\n"
            f"{reasons_block}"
            f"Verified Facts: {card.verified_facts}\n"
            f"Skill Gaps: {card.skill_gaps}\n"
            f"Disclaimer: {card.disclaimer}\n"
            f"Return JSON with 'short_summary', 'detailed_rationale', and 'citations'."
        )
        res = llm_client.generate(prompt, schema={"type": "object"}, purpose="explainer", student_id=card.student_id)
        if (res.get("_meta") or {}).get("fallback_used") and stored_reasons:
            return Explanation(
                subject=item_description,
                audience="student",
                short_summary=f"Planner rationale for {card.goal_name} (Semester {card.current_semester}): {stored_reasons[0]}",
                detailed_rationale="Stored planner reasons:\n" + "\n".join(f"- {r}" for r in stored_reasons),
                citations=["Deterministic planner (stored plan reasons)"],
            )
        return Explanation(
            subject=item_description,
            audience="student",
            short_summary=res.get("short_summary", "Stored planner rationale unavailable; check My Plan for item-level reasons."),
            detailed_rationale=res.get("detailed_rationale", "Open My Plan to inspect the deterministic planner's stored item reasons."),
            citations=res.get("citations", []),
        )

