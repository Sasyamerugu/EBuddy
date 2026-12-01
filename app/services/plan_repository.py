"""
Plan Repository Interface and PostgreSQL Implementation (Piece 2c).
Persists active and archived plans per (student_id, goal_id) with diffs and roadmap versions.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
import json
from datetime import datetime, timezone
import psycopg
from psycopg.rows import dict_row

from app.contracts.plan import Plan, PlanItem, PlanDiff
from app.contracts.roadmap import RoadmapVersionRecord
from app.db.session import get_psycopg_dsn
from app.services.student_repository import StudentNotFoundError, GoalNotFoundError

VALID_PLAN_TRIGGERS = ("initial", "manual_regen", "proposal_commit", "admin_edit")


def compute_items_diff(old_plan: Optional[Plan], new_plan: Plan) -> Dict[str, Any]:
    """Computes a structured diff summary between two Plan versions."""
    if old_plan is None:
        return {
            "previous_plan_id": None,
            "new_plan_id": new_plan.plan_id,
            "added_items": [it.model_dump(mode="json") for it in new_plan.items],
            "removed_items": [],
            "modified_items": [],
            "summary": "Initial study plan created.",
        }

    def _key(it: PlanItem) -> str:
        return f"{it.item_type}:{it.course_id or it.exercise_id or it.resource_id or it.item_id}"

    old_map = {_key(it): it for it in old_plan.items}
    new_map = {_key(it): it for it in new_plan.items}

    added = [it.model_dump(mode="json") for k, it in new_map.items() if k not in old_map]
    removed = [it.model_dump(mode="json") for k, it in old_map.items() if k not in new_map]
    modified = []
    for k, new_it in new_map.items():
        if k in old_map:
            old_it = old_map[k]
            if (
                old_it.semester_number != new_it.semester_number
                or old_it.phase != new_it.phase
                or old_it.prep_hours_weekly != new_it.prep_hours_weekly
            ):
                modified.append({
                    "item_key": k,
                    "old_semester": old_it.semester_number,
                    "new_semester": new_it.semester_number,
                    "old_phase": old_it.phase,
                    "new_phase": new_it.phase,
                    "old_hours": old_it.prep_hours_weekly,
                    "new_hours": new_it.prep_hours_weekly,
                })

    parts = []
    if added:
        parts.append(f"Added {len(added)} item(s)")
    if removed:
        parts.append(f"Removed {len(removed)} item(s)")
    if modified:
        parts.append(f"Modified {len(modified)} item(s)")
    summary = "; ".join(parts) if parts else "Plan regenerated with identical items."

    return {
        "previous_plan_id": old_plan.plan_id,
        "new_plan_id": new_plan.plan_id,
        "added_items": added,
        "removed_items": removed,
        "modified_items": modified,
        "summary": summary,
    }


def _row_to_record(row: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(row)
    pj = out.get("plan_json")
    if isinstance(pj, str):
        pj = json.loads(pj)
    out["plan_json"] = pj
    out["plan"] = Plan.model_validate(pj) if pj is not None else None
    return out


class PlanRepository(ABC):
    """Abstract persistence interface for student goal-scoped study plans."""

    @abstractmethod
    def get_active(self, student_id: str, goal_id: str) -> Optional[Dict[str, Any]]:
        """Returns active plan record for (student_id, goal_id), or None."""
        pass

    @abstractmethod
    def save_new_version(
        self,
        plan: Plan,
        trigger: str,
        engine: str,
        inputs_fingerprint: str,
    ) -> Dict[str, Any]:
        """Archives prior active plan for (student_id, goal_id), saves new active version, and logs plan_diff."""
        pass

    @abstractmethod
    def get_by_id(self, plan_id: str) -> Optional[Dict[str, Any]]:
        """Fetches a plan row by plan_id."""
        pass

    @abstractmethod
    def list_versions(self, student_id: str, goal_id: str) -> List[Dict[str, Any]]:
        """Lists all plan versions for (student_id, goal_id) ordered by version ASC."""
        pass

    @abstractmethod
    def list_diffs(self, student_id: str) -> List[Dict[str, Any]]:
        """Lists plan_diff rows for student ordered chronologically."""
        pass

    @abstractmethod
    def count_plans_for_student(self, student_id: str) -> int:
        """Counts distinct goals that have a stored plan for this student."""
        pass

    @abstractmethod
    def save_roadmap_version(
        self,
        record: RoadmapVersionRecord,
        plan: Plan,
        diff_id: Optional[int] = None,
    ) -> int:
        """Persists a plan.roadmap_version row linked to plan.plan."""
        pass

    @abstractmethod
    def list_roadmap_versions(self, student_id: str) -> List[RoadmapVersionRecord]:
        """Lists persisted roadmap version history for a student."""
        pass


class PostgresPlanRepository(PlanRepository):
    """PostgreSQL implementation of PlanRepository."""

    def __init__(self, db_url: Optional[str] = None):
        self.db_url = db_url or get_psycopg_dsn()

    def _get_connection(self):
        return psycopg.connect(self.db_url, row_factory=dict_row, connect_timeout=3)

    def get_active(self, student_id: str, goal_id: str) -> Optional[Dict[str, Any]]:
        query = """
            SELECT plan_id, student_id, goal_id, version, status, trigger, engine, plan_json, inputs_fingerprint, created_at
            FROM plan.plan
            WHERE student_id = %s AND goal_id = %s AND status = 'active'
            LIMIT 1;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (student_id, goal_id))
                row = cur.fetchone()
                return _row_to_record(row) if row else None

    def get_by_id(self, plan_id: str) -> Optional[Dict[str, Any]]:
        query = """
            SELECT plan_id, student_id, goal_id, version, status, trigger, engine, plan_json, inputs_fingerprint, created_at
            FROM plan.plan
            WHERE plan_id = %s;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (plan_id,))
                row = cur.fetchone()
                return _row_to_record(row) if row else None

    def list_versions(self, student_id: str, goal_id: str) -> List[Dict[str, Any]]:
        query = """
            SELECT plan_id, student_id, goal_id, version, status, trigger, engine, plan_json, inputs_fingerprint, created_at
            FROM plan.plan
            WHERE student_id = %s AND goal_id = %s
            ORDER BY version ASC;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (student_id, goal_id))
                return [_row_to_record(r) for r in cur.fetchall()]

    def list_diffs(self, student_id: str) -> List[Dict[str, Any]]:
        query = """
            SELECT diff_id, student_id, old_plan_id, new_plan_id, trigger, changes, created_at
            FROM plan.plan_diff
            WHERE student_id = %s
            ORDER BY diff_id ASC;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (student_id,))
                rows = []
                for r in cur.fetchall():
                    d = dict(r)
                    if isinstance(d.get("changes"), str):
                        d["changes"] = json.loads(d["changes"])
                    rows.append(d)
                return rows

    def count_plans_for_student(self, student_id: str) -> int:
        query = """
            SELECT COUNT(DISTINCT goal_id) AS cnt
            FROM plan.plan
            WHERE student_id = %s AND status = 'active';
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (student_id,))
                row = cur.fetchone()
                return int(row["cnt"]) if row else 0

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

        try:
            with self._get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1 FROM student.student WHERE student_id = %s;", (student_id,))
                    if not cur.fetchone():
                        raise StudentNotFoundError(f"student_not_found: {student_id}")

                    cur.execute("SELECT 1 FROM kb.goal WHERE goal_id = %s;", (goal_id,))
                    if not cur.fetchone():
                        raise GoalNotFoundError(f"goal_not_found: {goal_id}")

                    # Serialize concurrent active-plan swaps per (student_id, goal_id)
                    cur.execute(
                        """
                        SELECT plan_id, version, plan_json
                        FROM plan.plan
                        WHERE student_id = %s AND goal_id = %s AND status = 'active'
                        FOR UPDATE;
                        """,
                        (student_id, goal_id),
                    )
                    old_row = cur.fetchone()

                    cur.execute(
                        "SELECT COALESCE(MAX(version), 0) AS max_ver FROM plan.plan WHERE student_id = %s AND goal_id = %s;",
                        (student_id, goal_id),
                    )
                    max_ver = int(cur.fetchone()["max_ver"])
                    next_version = max_ver + 1

                    old_plan: Optional[Plan] = None
                    old_plan_id: Optional[str] = None
                    if old_row:
                        old_plan_id = old_row["plan_id"]
                        old_pj = old_row["plan_json"]
                        if isinstance(old_pj, str):
                            old_pj = json.loads(old_pj)
                        old_plan = Plan.model_validate(old_pj)
                        cur.execute(
                            "UPDATE plan.plan SET status = 'archived' WHERE plan_id = %s;",
                            (old_plan_id,),
                        )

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
                        "created_at": None,
                    })
                    plan_json_dict = stored_plan.model_dump(mode="json", exclude={"created_at"})
                    plan_json_str = json.dumps(plan_json_dict)

                    cur.execute(
                        """
                        INSERT INTO plan.plan
                        (plan_id, student_id, goal_id, version, status, trigger, engine, plan_json, inputs_fingerprint)
                        VALUES (%s, %s, %s, %s, 'active', %s, %s, %s, %s)
                        RETURNING created_at;
                        """,
                        (
                            stored_plan.plan_id,
                            student_id,
                            goal_id,
                            next_version,
                            trigger,
                            engine,
                            plan_json_str,
                            inputs_fingerprint,
                        ),
                    )
                    created_at = cur.fetchone()["created_at"]

                    cur.execute(
                        """
                        INSERT INTO plan.plan_diff (student_id, old_plan_id, new_plan_id, trigger, changes)
                        VALUES (%s, %s, %s, %s, %s)
                        RETURNING diff_id;
                        """,
                        (
                            student_id,
                            old_plan_id,
                            stored_plan.plan_id,
                            trigger,
                            json.dumps(diff_payload),
                        ),
                    )
                    diff_id = int(cur.fetchone()["diff_id"])
                    conn.commit()

            return {
                "plan_id": stored_plan.plan_id,
                "student_id": student_id,
                "goal_id": goal_id,
                "version": next_version,
                "status": "active",
                "trigger": trigger,
                "engine": engine,
                "inputs_fingerprint": inputs_fingerprint,
                "plan_json": plan_json_dict,
                "plan": stored_plan,
                "diff_id": diff_id,
                "created_at": created_at,
            }
        except (StudentNotFoundError, GoalNotFoundError):
            raise
        except psycopg.errors.ForeignKeyViolation as e:
            raise ValueError(f"Foreign key violation saving plan: {e}") from e

    def save_roadmap_version(
        self,
        record: RoadmapVersionRecord,
        plan: Plan,
        diff_id: Optional[int] = None,
    ) -> int:
        query = """
            INSERT INTO plan.roadmap_version
            (plan_id, diff_id, student_id, version_number, commit_reason, approved_proposal_id, plan_snapshot)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING version_id;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    query,
                    (
                        record.plan_id,
                        diff_id,
                        record.student_id,
                        record.version_number,
                        record.commit_reason,
                        record.approved_proposal_id,
                        json.dumps(plan.model_dump(mode="json")),
                    ),
                )
                vid = int(cur.fetchone()["version_id"])
                conn.commit()
                return vid

    def list_roadmap_versions(self, student_id: str) -> List[RoadmapVersionRecord]:
        query = """
            SELECT version_id, plan_id, diff_id, student_id, version_number, commit_reason, approved_proposal_id, plan_snapshot, committed_at
            FROM plan.roadmap_version
            WHERE student_id = %s
            ORDER BY version_id ASC;
        """
        with self._get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (student_id,))
                records: List[RoadmapVersionRecord] = []
                for r in cur.fetchall():
                    snap = r.get("plan_snapshot")
                    if isinstance(snap, str):
                        snap = json.loads(snap)
                    items = snap.get("items", []) if isinstance(snap, dict) else []
                    diff_summary = ""
                    if isinstance(snap, dict) and isinstance(snap.get("plan_diff"), dict):
                        diff_summary = snap["plan_diff"].get("summary", "")
                    records.append(
                        RoadmapVersionRecord(
                            version_id=f"VER_DB_{r['version_id']}",
                            plan_id=r["plan_id"],
                            student_id=r["student_id"],
                            version_number=int(r["version_number"]),
                            commit_reason=r["commit_reason"],
                            approved_proposal_id=r.get("approved_proposal_id"),
                            total_items=len(items),
                            total_credits=0.0,
                            diff_summary=diff_summary or r["commit_reason"],
                            committed_at=r.get("committed_at") or datetime.now(timezone.utc),
                        )
                    )
                return records
