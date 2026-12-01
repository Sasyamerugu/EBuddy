"""In-memory PlanRepository implementation for fast contract & unit testing."""

from typing import Dict, Any, List, Optional
from datetime import datetime, timezone

from app.contracts.plan import Plan, PlanItem, PlanDiff
from app.contracts.roadmap import RoadmapVersionRecord
from app.services.plan_repository import PlanRepository, compute_items_diff, VALID_PLAN_TRIGGERS


class InMemoryPlanRepository(PlanRepository):
    def __init__(self):
        self.plans: Dict[str, Dict[str, Any]] = {}  # plan_id -> row dict
        self.diffs: List[Dict[str, Any]] = []
        self.roadmap_versions: List[Dict[str, Any]] = []
        self._diff_seq = 0
        self._rv_seq = 0

    def get_active(self, student_id: str, goal_id: str) -> Optional[Dict[str, Any]]:
        for row in self.plans.values():
            if row["student_id"] == student_id and row["goal_id"] == goal_id and row["status"] == "active":
                return dict(row)
        return None

    def get_by_id(self, plan_id: str) -> Optional[Dict[str, Any]]:
        row = self.plans.get(plan_id)
        return dict(row) if row else None

    def list_versions(self, student_id: str, goal_id: str) -> List[Dict[str, Any]]:
        rows = [
            dict(r)
            for r in self.plans.values()
            if r["student_id"] == student_id and r["goal_id"] == goal_id
        ]
        rows.sort(key=lambda r: r["version"])
        return rows

    def list_diffs(self, student_id: str) -> List[Dict[str, Any]]:
        return [dict(d) for d in self.diffs if d["student_id"] == student_id]

    def count_plans_for_student(self, student_id: str) -> int:
        return len({
            r["goal_id"]
            for r in self.plans.values()
            if r["student_id"] == student_id and r["status"] == "active"
        })

    def save_new_version(
        self,
        plan: Plan,
        trigger: str,
        engine: str,
        inputs_fingerprint: str,
    ) -> Dict[str, Any]:
        if trigger not in VALID_PLAN_TRIGGERS:
            raise ValueError(f"Invalid plan trigger '{trigger}'; expected one of {VALID_PLAN_TRIGGERS}")
        student_id = plan.student_id
        goal_id = plan.goal_id

        versions = self.list_versions(student_id, goal_id)
        max_ver = max((r["version"] for r in versions), default=0)
        next_version = max_ver + 1

        old_row = self.get_active(student_id, goal_id)
        old_plan: Optional[Plan] = None
        old_plan_id: Optional[str] = None
        if old_row:
            old_plan_id = old_row["plan_id"]
            self.plans[old_plan_id]["status"] = "archived"
            if isinstance(self.plans[old_plan_id].get("plan"), Plan):
                self.plans[old_plan_id]["plan"] = self.plans[old_plan_id]["plan"].model_copy(update={"is_active": False})
            old_plan = old_row["plan"]

        diff_payload = compute_items_diff(old_plan, plan)
        if plan.plan_diff is None:
            plan_diff_obj = PlanDiff(
                previous_plan_id=old_plan_id or "NONE",
                new_plan_id=plan.plan_id,
                added_items=[PlanItem.model_validate(it) for it in diff_payload["added_items"]],
                removed_items=[PlanItem.model_validate(it) for it in diff_payload["removed_items"]],
                modified_items=diff_payload["modified_items"],
                summary=diff_payload["summary"],
            )
        else:
            plan_diff_obj = plan.plan_diff

        stored_plan = plan.model_copy(update={
            "version": next_version,
            "is_active": True,
            "plan_diff": plan_diff_obj,
        })
        now = datetime.now(timezone.utc)
        rec = {
            "plan_id": stored_plan.plan_id,
            "student_id": student_id,
            "goal_id": goal_id,
            "version": next_version,
            "status": "active",
            "trigger": trigger,
            "engine": engine,
            "inputs_fingerprint": inputs_fingerprint,
            "plan_json": stored_plan.model_dump(mode="json", exclude={"created_at"}),
            "plan": stored_plan,
            "created_at": now,
        }
        self.plans[stored_plan.plan_id] = rec

        self._diff_seq += 1
        diff_row = {
            "diff_id": self._diff_seq,
            "student_id": student_id,
            "old_plan_id": old_plan_id,
            "new_plan_id": stored_plan.plan_id,
            "trigger": trigger,
            "changes": diff_payload,
            "created_at": now,
        }
        self.diffs.append(diff_row)

        out = dict(rec)
        out["diff_id"] = self._diff_seq
        return out

    def save_roadmap_version(
        self,
        record: RoadmapVersionRecord,
        plan: Plan,
        diff_id: Optional[int] = None,
    ) -> int:
        self._rv_seq += 1
        self.roadmap_versions.append({
            "version_id": self._rv_seq,
            "record": record,
            "plan": plan,
            "diff_id": diff_id,
        })
        return self._rv_seq

    def list_roadmap_versions(self, student_id: str) -> List[RoadmapVersionRecord]:
        return [
            r["record"]
            for r in self.roadmap_versions
            if r["record"].student_id == student_id
        ]
