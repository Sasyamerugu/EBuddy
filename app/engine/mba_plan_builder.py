"""
DB-backed MBA Plan Builder (H2).
Reads MBA KB tables from PostgreSQL via CoreToMBARepo + kb.exercise,
derives verbal_gap from persisted MasteryService skill states, reuses
MBAPlannerEngine pacing/CGPA-protection logic, and outputs a canonical Plan.
"""

import hashlib
from typing import Dict, List, Any, Optional
import psycopg
from psycopg.rows import dict_row

from app.contracts.student import StudentProfile, SkillState
from app.contracts.goal import Goal
from app.contracts.plan import Plan, PlanItem, StructuredReason, ValidationReport, ValidationCheck
from app.engine.mba_planner import MBAPlannerEngine
from app.kb.core_to_mba_repo import CoreToMBARepo, core_to_mba_repo


def _det_hex(seed: str, length: int = 6) -> str:
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:length]


class _DbCourseValidator:
    """Lightweight DB-backed course validator for MBA profile action course codes (no CSV reads)."""

    def __init__(self, db_url: str):
        self.valid_courses = set()
        try:
            with psycopg.connect(db_url, connect_timeout=3) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT course_id FROM kb.course;")
                    self.valid_courses = {r[0] for r in cur.fetchall()}
        except Exception:
            self.valid_courses = set()


class MbaPlanBuilder:
    """
    Builds an adaptive CAT/MBA preparation Plan persisted in plan.plan (engine='mba_planner').

    Verbal-gap rule (H2b):
    - If SKILL_MBA_VARC has no evidence (state missing or confidence <= 0): verbal_gap_status = 'unknown'
      and the first item in the plan is 'Take the MBA diagnostic' citing real MBA_ exercises.
    - Otherwise: verbal_gap = (estimated_level < 60.0 and confidence >= 0.25).
    """

    def __init__(self, repo: Optional[CoreToMBARepo] = None):
        self.repo = repo or core_to_mba_repo

    def _load_mba_exercises_by_skill(self) -> Dict[str, List[str]]:
        by_skill: Dict[str, List[str]] = {"SKILL_MBA_QA": [], "SKILL_MBA_DILR": [], "SKILL_MBA_VARC": []}
        with psycopg.connect(self.repo.db_url, row_factory=dict_row, connect_timeout=3) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT exercise_id, skill_id
                    FROM kb.exercise
                    WHERE exercise_id LIKE 'MBA_%'
                    ORDER BY exercise_id ASC;
                    """
                )
                for r in cur.fetchall():
                    by_skill.setdefault(r["skill_id"], []).append(r["exercise_id"])
        return by_skill

    @staticmethod
    def evaluate_verbal_gap(skill_states: List[SkillState]) -> Dict[str, Any]:
        """Returns {'status': 'unknown'|'active'|'clear', 'verbal_gap': bool, 'level': float|None, 'confidence': float}."""
        varc = next((s for s in (skill_states or []) if s.skill_id == "SKILL_MBA_VARC"), None)
        if varc is None or varc.confidence <= 0.0:
            return {"status": "unknown", "verbal_gap": False, "level": None, "confidence": 0.0}
        is_gap = (varc.estimated_level < 60.0) and (varc.confidence >= 0.25)
        return {
            "status": "active" if is_gap else "clear",
            "verbal_gap": is_gap,
            "level": round(varc.estimated_level, 1),
            "confidence": round(varc.confidence, 2),
        }

    def build_plan(
        self,
        student: StudentProfile,
        goal: Goal,
        skill_states: List[SkillState],
        version: int = 1,
        total_weeks: int = 16,
    ) -> Plan:
        # Ensure live DB state is reflected (no stale in-memory cache or CSV reads)
        self.repo.reload()

        prog_upper = (student.programme_id or "").upper()
        branch = "EE" if "EE" in prog_upper else ("MM" if "MM" in prog_upper else "EE")
        backlogs = int(getattr(student, "backlogs", 0) or 0)

        vg_info = self.evaluate_verbal_gap(skill_states)
        verbal_gap = vg_info["verbal_gap"]
        vg_status = vg_info["status"]

        # Reuse MBAPlannerEngine logic with DB-backed repo & validator
        mba_engine = MBAPlannerEngine(repo=self.repo, validator=_DbCourseValidator(self.repo.db_url))
        raw_plan = mba_engine.generate_plan(
            student_id=student.student_id,
            branch=branch,
            current_cgpa=float(student.cgpa),
            backlogs=backlogs,
            free_hours_per_week=14.0,
            total_weeks=total_weeks,
            target_exam_id="MBA-EX-CAT",
            verbal_gap=verbal_gap,
        )

        template_id = raw_plan["template_id"]
        phases = sorted(
            [p for p in self.repo.template_phases if p.template_id == template_id],
            key=lambda p: (p.order, p.id or 0),
        )
        mba_exercises = self._load_mba_exercises_by_skill()
        all_mba_ex_ids = (
            mba_exercises.get("SKILL_MBA_VARC", [])[:2]
            + mba_exercises.get("SKILL_MBA_DILR", [])[:2]
            + mba_exercises.get("SKILL_MBA_QA", [])[:2]
        )

        topics_by_section: Dict[str, List[str]] = {}
        for tid, top in sorted(self.repo.syllabus_topics.items()):
            if top.exam_id == "MBA-EX-CAT":
                topics_by_section.setdefault(top.section.upper(), []).append(tid)

        cat_resource_ids = sorted(
            rid for rid, res in self.repo.resources.items() if "MBA-EX-CAT" in (res.exam_ids or "")
        )
        milestone_ids = sorted(self.repo.milestones.keys())

        items: List[PlanItem] = []

        # If no VARC evidence yet, prepend "Take the MBA diagnostic" first
        if vg_status == "unknown":
            diag_ex_id = all_mba_ex_ids[0] if all_mba_ex_ids else None
            diag_refs = list(all_mba_ex_ids[:3])
            if not diag_refs and cat_resource_ids:
                diag_refs = [cat_resource_ids[0]]
            items.append(
                PlanItem(
                    item_id=f"ITEM_MBA_DIAG_{_det_hex(f'{student.student_id}:{goal.goal_id}:diag')}",
                    item_type="exercise",
                    course_id=None,
                    exercise_id=diag_ex_id,
                    resource_id=None,
                    semester_number=student.current_semester,
                    scheduled_week=1,
                    week_start=1,
                    week_end=1,
                    estimated_hours=1.5,
                    phase="Diagnostic Baseline (Week 1)",
                    prep_hours_weekly=1.5,
                    kb_refs=diag_refs,
                    reason=StructuredReason(
                        intent="Take the MBA diagnostic",
                        target_skills=["SKILL_MBA_VARC", "SKILL_MBA_DILR", "SKILL_MBA_QA"],
                        why_this=(
                            "No VARC mastery evidence found yet (verbal_gap='unknown'). "
                            "Complete the adaptive CAT diagnostic (QA, DILR, VARC) to calibrate verbal-gap remediation."
                        ),
                        rule_compliance=[
                            "Verbal-gap protocol pending baseline evidence",
                            "Zero core-curriculum courses recommended",
                        ],
                    ),
                )
            )

        # Build phase items from kb.mba_template_phase + MBAPlannerEngine weekly schedule
        weekly_sched = raw_plan.get("weekly_schedule", [])
        cur_w = 1
        for idx, phase in enumerate(phases):
            w_count = max(1, round(phase.share_of_weeks * total_weeks))
            w_start = cur_w
            w_end = total_weeks if idx == len(phases) - 1 else min(total_weeks, cur_w + w_count - 1)
            cur_w = w_end + 1

            phase_weeks = [w for w in weekly_sched if w_start <= w["week_number"] <= w_end]
            avg_mba_h = (
                round(sum(w["hours_budget"]["mba_total"] for w in phase_weeks) / len(phase_weeks), 1)
                if phase_weeks
                else 8.0
            )
            total_phase_h = round(sum(w["hours_budget"]["mba_total"] for w in phase_weeks), 1)
            exam_weeks_in_phase = [w["week_number"] for w in phase_weeks if w.get("is_exam_week")]

            # Collect real KB refs for this phase
            refs: List[str] = []
            if phase.id is not None:
                refs.append(f"mba_template_phase:{phase.id}")
            for sec in ("VARC", "DILR", "QA"):
                if sec in (phase.sections or "").upper():
                    refs.extend(topics_by_section.get(sec, [])[:1])
            if idx < len(milestone_ids):
                refs.append(milestone_ids[idx])

            # Pick an exercise or resource KB link
            ex_id: Optional[str] = None
            res_id: Optional[str] = None
            if idx % 2 == 0 and all_mba_ex_ids:
                ex_id = all_mba_ex_ids[idx % len(all_mba_ex_ids)]
                if ex_id not in refs:
                    refs.append(ex_id)
                item_type = "exercise"
            elif cat_resource_ids:
                res_id = cat_resource_ids[idx % len(cat_resource_ids)]
                if res_id not in refs:
                    refs.append(res_id)
                item_type = "resource"
            else:
                item_type = "milestone"

            vg_note = (
                "Verbal-gap protocol ACTIVE (45% VARC allocation: SKILL_MBA_VARC < 60 with confidence >= 0.25)."
                if verbal_gap
                else (
                    "Verbal-gap status 'unknown' until MBA diagnostic is taken."
                    if vg_status == "unknown"
                    else "Verbal-gap protocol clear (balanced QA/DILR/VARC split)."
                )
            )
            cgpa_note = (
                f"CGPA protection throttles MBA prep to <= 2 hrs/wk during exam weeks {exam_weeks_in_phase}."
                if exam_weeks_in_phase
                else "Regular non-exam pacing."
            )
            if raw_plan.get("cgpa_protection_active"):
                cgpa_note += f" Academic recovery active (CGPA={student.cgpa}, backlogs={backlogs})."

            items.append(
                PlanItem(
                    item_id=f"ITEM_MBA_P{phase.order}_{_det_hex(f'{student.student_id}:{goal.goal_id}:p{phase.order}:{phase.name}')}",
                    item_type=item_type,
                    course_id=None,
                    exercise_id=ex_id,
                    resource_id=res_id,
                    semester_number=student.current_semester,
                    scheduled_week=w_start,
                    week_start=w_start,
                    week_end=w_end,
                    estimated_hours=total_phase_h,
                    phase=f"Phase {phase.order}: {phase.name} (Weeks {w_start}-{w_end})",
                    prep_hours_weekly=avg_mba_h,
                    kb_refs=refs,
                    reason=StructuredReason(
                        intent=f"{phase.name} (Weeks {w_start}-{w_end})",
                        target_skills=["SKILL_MBA_VARC", "SKILL_MBA_DILR", "SKILL_MBA_QA"],
                        why_this=(
                            f"Checkpoint: {phase.checkpoint or 'Phase milestone'}. "
                            f"Weekly MBA budget ~{avg_mba_h} hrs/wk. {vg_note} {cgpa_note}"
                        ),
                        rule_compliance=[
                            f"Template {template_id}",
                            "Relative weeks only (no calendar dates)",
                            "Zero core-curriculum courses recommended",
                        ],
                    ),
                )
            )

        plan_id = f"PLAN_{student.student_id}_{_det_hex(f'{student.student_id}:{goal.goal_id}:v{version}', 8)}"
        checks = [
            ValidationCheck(
                check_name="no_core_courses_in_mba_plan",
                passed=all(it.course_id is None for it in items),
                severity="error",
                message="MBA plan contains zero core-curriculum course recommendations.",
            ),
            ValidationCheck(
                check_name="mba_kb_refs_present",
                passed=all(len(it.kb_refs) >= 1 for it in items),
                severity="error",
                message="Every MBA plan item cites at least one DB KB reference.",
            ),
            ValidationCheck(
                check_name="relative_weeks_only",
                passed=all(it.week_start is not None and it.week_end is not None for it in items),
                severity="error",
                message="All MBA plan items use relative week ranges only.",
            ),
        ]
        report = ValidationReport(
            plan_id=plan_id,
            passed=all(c.passed for c in checks),
            checks=checks,
            messages=[c.message for c in checks],
        )

        return Plan(
            plan_id=plan_id,
            student_id=student.student_id,
            goal_id=goal.goal_id,
            version=version,
            items=items,
            validation_report=report,
            is_active=True,
        )
