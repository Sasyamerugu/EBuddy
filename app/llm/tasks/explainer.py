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
        raw_short = res.get("short_summary")
        raw_detail = res.get("detailed_rationale")
        raw_cites = res.get("citations")

        def _as_text(val: Any, default: str) -> str:
            if isinstance(val, str) and val.strip():
                return val.strip()
            if isinstance(val, list):
                parts = [str(x).strip() for x in val if x is not None and str(x).strip()]
                if not parts:
                    return default
                if any(p.endswith((".", "!", "?")) for p in parts):
                    return " ".join(p if p.endswith((".", "!", "?")) else f"{p}." for p in parts)
                return "; ".join(parts)
            if isinstance(val, dict):
                parts = [f"{k}: {v}" for k, v in val.items() if v is not None and str(v).strip()]
                if not parts:
                    return default
                return " ".join(p if p.endswith((".", "!", "?")) else f"{p}." for p in parts)
            return default

        def _as_citations(val: Any) -> List[str]:
            if isinstance(val, list):
                out = []
                for item in val:
                    if isinstance(item, str) and item.strip():
                        out.append(item.strip())
                    elif isinstance(item, dict):
                        out.append(str(item.get("code") or item.get("title") or item.get("source") or item))
                    elif item is not None:
                        out.append(str(item))
                return out
            if isinstance(val, str) and val.strip():
                return [val.strip()]
            return []

        default_short = (stored_reasons[0] if stored_reasons else
                         "Stored planner rationale unavailable; check My Plan for item-level reasons.")
        default_detail = (("Stored planner reasons:\n" + "\n".join(f"- {r}" for r in stored_reasons)) if stored_reasons
                          else "Open My Plan to inspect the deterministic planner's stored item reasons.")
        return Explanation(
            subject=item_description,
            audience="student",
            short_summary=_as_text(raw_short, default_short),
            detailed_rationale=_as_text(raw_detail, default_detail),
            citations=_as_citations(raw_cites),
        )

