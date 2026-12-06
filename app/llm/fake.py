from typing import Dict, Any, List, Optional
import json

class FakeLLM:
    """
    Deterministic offline Mock LLM for tests and airgap execution.
    Requires zero network access, produces consistent, schema-validated responses.
    """
    def __init__(self):
        self.call_history: List[Dict[str, Any]] = []

    def complete(self, prompt: str, schema: Optional[Dict[str, Any]] = None, **kwargs) -> Dict[str, Any]:
        self.call_history.append({"prompt": prompt, "schema": schema, "kwargs": kwargs})

        # Deterministic responses based on task keywords in prompt
        p_lower = prompt.lower()
        msg_content = p_lower
        if "student message: '" in p_lower:
            msg_content = p_lower.split("student message: '")[1].split("'")[0]

        if "classify intent" in p_lower or "intent_router" in p_lower:
            if any(w in msg_content for w in ["weather", "movie", "cricket", "capital", "france", "world cup", "fifa", "football", "joke", "recipe", "song", "paris"]):
                return {"intent": "off_topic", "confidence": 0.99}
            elif "change goal" in msg_content or "switch" in msg_content:
                return {"intent": "goal_change", "confidence": 0.95}
            elif "why" in msg_content or "plan" in msg_content or "course" in msg_content:
                return {"intent": "plan_query", "confidence": 0.98}
            elif "diagnostic" in msg_content or any(p in msg_content for p in ("take a quiz", "start a quiz", "quiz me", "practice quiz")):
                return {"intent": "diagnostic_request", "confidence": 0.92}
            return {"intent": "off_topic", "confidence": 0.85}

        elif "explain" in p_lower or "explainer" in p_lower:
            plan_reasons: List[str] = []
            if "plan reasons:" in p_lower:
                section = prompt.split("Plan Reasons:", 1)[1]
                for stop in ("Verified Facts:", "Skill Gaps:", "Disclaimer:", "Return JSON"):
                    if stop in section:
                        section = section.split(stop, 1)[0]
                plan_reasons = [
                    line.lstrip("- ").strip()
                    for line in section.splitlines()
                    if line.strip().startswith("-")
                ]
            if plan_reasons:
                return {
                    "short_summary": plan_reasons[0],
                    "detailed_rationale": "Stored planner reasons:\n" + "\n".join(f"- {r}" for r in plan_reasons),
                    "citations": ["Deterministic planner (stored plan reasons)"],
                }
            return {
                "short_summary": "No stored planner reasons were supplied in this prompt.",
                "detailed_rationale": "Open My Plan or ask about a specific course code (e.g. 'why is <COURSE> on my roadmap?') to see the planner's stored reasons.",
                "citations": [],
            }

        elif "grade" in p_lower or "grader" in p_lower:
            return {
                "score": 85.0,
                "is_correct": True,
                "feedback": "Sound conceptual formulation and accurate derivation."
            }

        elif "clarify" in p_lower or "clarifier" in p_lower:
            return {
                "clarifying_question": "Would you prefer to focus on core VLSI or power system tracks for your electives?",
                "options": ["Core VLSI & Embedded", "Power Systems & Smart Grid", "Software & Data Science Transition"]
            }

        return {"response": "Processed deterministically by FakeLLM."}

