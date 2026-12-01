"""
PostgreSQL-backed repository for MBA and Core-to-MBA knowledge base tables.
Replaces runtime CSV reads with live queries against kb.mba_*, kb.career_path,
kb.branch_pi_*, and kb.profile_* tables while preserving the CoreToMBARepo interface.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Dict, Optional, Any
import psycopg
from psycopg.rows import dict_row

from app.config import settings
from app.contracts.core_to_mba import (
    MBARoute,
    MBAExam,
    MBAExamCycle,
    MBAExamSection,
    MBASyllabusTopic,
    MBAInstitution,
    MBAProgramme,
    MBAAdmissionStat,
    MBAMilestone,
    MBAPrepTemplate,
    MBATemplatePhase,
    MBAPracticeItem,
    MBAInterviewQuestion,
    MBAInterviewRubric,
    MBAApplicationChecklistItem,
    MBALearningMethod,
    MBAResource,
    CareerPath,
    BranchPITopic,
    BranchPIQuestion,
    ProfileAuditRubric,
    ProfileAction,
    StoryDraft,
    DecisionOption,
)


def _norm_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize Postgres types (date, Decimal) to match Pydantic contract fields."""
    out: Dict[str, Any] = {}
    for k, v in row.items():
        if isinstance(v, (date, datetime)):
            out[k] = v.isoformat()
        elif isinstance(v, Decimal):
            out[k] = float(v)
        else:
            out[k] = v
    return out


class CoreToMBARepo:
    """
    PostgreSQL-backed repository for MBA entities and Core-to-MBA entities.
    """

    def __init__(self, db_url: Optional[str] = None):
        raw_url = db_url or settings.effective_db_url
        if raw_url.startswith("postgresql+psycopg://"):
            raw_url = raw_url.replace("postgresql+psycopg://", "postgresql://")
        self.db_url = raw_url

        # MBA entities
        self.routes: Dict[str, MBARoute] = {}
        self.exams: Dict[str, MBAExam] = {}
        self.exam_cycles: List[MBAExamCycle] = []
        self.exam_sections: List[MBAExamSection] = []
        self.syllabus_topics: Dict[str, MBASyllabusTopic] = {}
        self.institutions: Dict[str, MBAInstitution] = {}
        self.programmes: Dict[str, MBAProgramme] = {}
        self.admission_stats: List[MBAAdmissionStat] = []
        self.milestones: Dict[str, MBAMilestone] = {}
        self.prep_templates: Dict[str, MBAPrepTemplate] = {}
        self.template_phases: List[MBATemplatePhase] = []
        self.practice_items: Dict[str, MBAPracticeItem] = {}
        self.interview_questions: Dict[str, MBAInterviewQuestion] = {}
        self.interview_rubrics: Dict[str, MBAInterviewRubric] = {}
        self.application_checklist_items: List[MBAApplicationChecklistItem] = []
        self.learning_methods: Dict[str, MBALearningMethod] = {}
        self.resources: Dict[str, MBAResource] = {}

        # Core to MBA entities
        self.career_paths: Dict[str, CareerPath] = {}
        self.branch_pi_topics: Dict[str, BranchPITopic] = {}
        self.branch_pi_questions: Dict[str, BranchPIQuestion] = {}
        self.profile_audit_rubrics: Dict[str, ProfileAuditRubric] = {}
        self.profile_actions: Dict[str, ProfileAction] = {}
        self.story_drafts: List[StoryDraft] = []
        self.decision_options: List[DecisionOption] = []

        self._load()

    def _clear(self) -> None:
        self.routes.clear()
        self.exams.clear()
        self.exam_cycles.clear()
        self.exam_sections.clear()
        self.syllabus_topics.clear()
        self.institutions.clear()
        self.programmes.clear()
        self.admission_stats.clear()
        self.milestones.clear()
        self.prep_templates.clear()
        self.template_phases.clear()
        self.practice_items.clear()
        self.interview_questions.clear()
        self.interview_rubrics.clear()
        self.application_checklist_items.clear()
        self.learning_methods.clear()
        self.resources.clear()
        self.career_paths.clear()
        self.branch_pi_topics.clear()
        self.branch_pi_questions.clear()
        self.profile_audit_rubrics.clear()
        self.profile_actions.clear()

    def reload(self) -> None:
        """Reload all MBA KB tables from PostgreSQL."""
        raw_url = settings.effective_db_url
        if raw_url.startswith("postgresql+psycopg://"):
            raw_url = raw_url.replace("postgresql+psycopg://", "postgresql://")
        self.db_url = raw_url
        self._clear()
        self._load()

    def _load(self) -> None:
        with psycopg.connect(self.db_url, row_factory=dict_row, connect_timeout=3) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id, name, description, typical_timing FROM kb.mba_route ORDER BY id;")
                for r in cur.fetchall():
                    obj = MBARoute(**_norm_row(r))
                    self.routes[obj.id] = obj

                cur.execute(
                    """
                    SELECT id, name, conducting_body, route_ids, pattern, total_questions,
                           total_minutes, marking_scheme, score_scale, attempts_rule, eligibility,
                           official_url, source_url, source_type, retrieved_on, verified, verified_by
                    FROM kb.mba_exam ORDER BY id;
                    """
                )
                for r in cur.fetchall():
                    obj = MBAExam(**_norm_row(r))
                    self.exams[obj.id] = obj

                cur.execute(
                    """
                    SELECT exam_id, cycle, organiser, reg_open, reg_close, exam_dates,
                           admit_card_date, result_date, fee, notes, source_url,
                           source_type, retrieved_on, verified, verified_by
                    FROM kb.mba_exam_cycle ORDER BY id;
                    """
                )
                for r in cur.fetchall():
                    self.exam_cycles.append(MBAExamCycle(**_norm_row(r)))

                cur.execute(
                    """
                    SELECT exam_id, section, questions, minutes, notes, source_url,
                           source_type, retrieved_on, verified, verified_by
                    FROM kb.mba_exam_section ORDER BY id;
                    """
                )
                for r in cur.fetchall():
                    self.exam_sections.append(MBAExamSection(**_norm_row(r)))

                cur.execute(
                    """
                    SELECT id, exam_id, section, topic, subtopics, source_type, verified, verified_by
                    FROM kb.mba_syllabus_topic ORDER BY id;
                    """
                )
                for r in cur.fetchall():
                    obj = MBASyllabusTopic(**_norm_row(r))
                    self.syllabus_topics[obj.id] = obj

                cur.execute(
                    """
                    SELECT id, name, type, city, official_url, source_url, source_type,
                           retrieved_on, verified, verified_by
                    FROM kb.mba_institution ORDER BY id;
                    """
                )
                for r in cur.fetchall():
                    obj = MBAInstitution(**_norm_row(r))
                    self.institutions[obj.id] = obj

                cur.execute(
                    """
                    SELECT id, institution_id, programme_name, degree, duration_months,
                           exams_accepted, work_ex_policy, selection_process, application_deadline,
                           fees, official_url, source_url, source_type, retrieved_on, verified, verified_by
                    FROM kb.mba_programme ORDER BY id;
                    """
                )
                for r in cur.fetchall():
                    obj = MBAProgramme(**_norm_row(r))
                    self.programmes[obj.id] = obj

                cur.execute(
                    """
                    SELECT programme_id, year, category, stage, cutoff_value, cutoff_type,
                           source_url, source_type, retrieved_on, verified, verified_by
                    FROM kb.mba_admission_stat ORDER BY id;
                    """
                )
                for r in cur.fetchall():
                    self.admission_stats.append(MBAAdmissionStat(**_norm_row(r)))

                cur.execute(
                    "SELECT id, route_id, name, typical_timing, depends_on, exam_id FROM kb.mba_milestone ORDER BY id;"
                )
                for r in cur.fetchall():
                    obj = MBAMilestone(**_norm_row(r))
                    self.milestones[obj.id] = obj

                cur.execute(
                    """
                    SELECT id, exam_id, speed_months, weekly_hours, phases_summary, readiness_rule
                    FROM kb.mba_prep_template ORDER BY id;
                    """
                )
                for r in cur.fetchall():
                    obj = MBAPrepTemplate(**_norm_row(r))
                    self.prep_templates[obj.id] = obj

                cur.execute(
                    """
                    SELECT id, template_id, "order", name, share_of_weeks, sections, checkpoint
                    FROM kb.mba_template_phase ORDER BY template_id, "order", id;
                    """
                )
                for r in cur.fetchall():
                    self.template_phases.append(MBATemplatePhase(**_norm_row(r)))

                cur.execute(
                    """
                    SELECT id, exam_id, section, topic, difficulty, type, stem,
                           option_a, option_b, option_c, option_d, answer, explanation,
                           source_type, reviewed, reviewed_by
                    FROM kb.mba_practice_item ORDER BY id;
                    """
                )
                for r in cur.fetchall():
                    obj = MBAPracticeItem(**_norm_row(r))
                    self.practice_items[obj.id] = obj

                cur.execute(
                    """
                    SELECT id, category, question, what_good_looks_like, source_type
                    FROM kb.mba_interview_question ORDER BY id;
                    """
                )
                for r in cur.fetchall():
                    obj = MBAInterviewQuestion(**_norm_row(r))
                    self.interview_questions[obj.id] = obj

                cur.execute(
                    "SELECT criterion, score_1, score_2, score_3, score_4 FROM kb.mba_interview_rubric;"
                )
                for r in cur.fetchall():
                    obj = MBAInterviewRubric(**_norm_row(r))
                    self.interview_rubrics[obj.criterion] = obj

                cur.execute(
                    "SELECT id, item, applies_to FROM kb.mba_application_checklist_item ORDER BY id;"
                )
                for r in cur.fetchall():
                    self.application_checklist_items.append(MBAApplicationChecklistItem(**_norm_row(r)))

                cur.execute("SELECT id, name, when_to_use, how FROM kb.mba_learning_method ORDER BY id;")
                for r in cur.fetchall():
                    obj = MBALearningMethod(**_norm_row(r))
                    self.learning_methods[obj.id] = obj

                cur.execute(
                    "SELECT id, title, url, provider, type, exam_ids, free FROM kb.mba_resource ORDER BY id;"
                )
                for r in cur.fetchall():
                    obj = MBAResource(**_norm_row(r))
                    self.resources[obj.id] = obj

                cur.execute(
                    """
                    SELECT id, branch, name, description, typical_roles, skills_valued,
                           sectors, source_type, reviewed, reviewed_by
                    FROM kb.career_path ORDER BY id;
                    """
                )
                for r in cur.fetchall():
                    obj = CareerPath(**_norm_row(r))
                    self.career_paths[obj.id] = obj

                cur.execute(
                    """
                    SELECT id, branch, topic, subtopics, interview_level_notes, reviewed, reviewed_by
                    FROM kb.branch_pi_topic ORDER BY id;
                    """
                )
                for r in cur.fetchall():
                    obj = BranchPITopic(**_norm_row(r))
                    self.branch_pi_topics[obj.id] = obj

                cur.execute(
                    """
                    SELECT id, branch, topic_id, question, what_good_looks_like,
                           source_type, reviewed, reviewed_by
                    FROM kb.branch_pi_question ORDER BY id;
                    """
                )
                for r in cur.fetchall():
                    obj = BranchPIQuestion(**_norm_row(r))
                    self.branch_pi_questions[obj.id] = obj

                cur.execute(
                    "SELECT criterion, level_1, level_2, level_3, level_4 FROM kb.profile_audit_rubric;"
                )
                for r in cur.fetchall():
                    obj = ProfileAuditRubric(**_norm_row(r))
                    self.profile_audit_rubrics[obj.criterion] = obj

                cur.execute(
                    """
                    SELECT id, branch, action, criterion_improved, effort_hours,
                           timing, course_code, reviewed, reviewed_by
                    FROM kb.profile_action ORDER BY id;
                    """
                )
                for r in cur.fetchall():
                    obj = ProfileAction(**_norm_row(r))
                    self.profile_actions[obj.id] = obj

    def get_phases_for_template(self, template_id: str) -> List[MBATemplatePhase]:
        return [p for p in self.template_phases if p.template_id == template_id]

    def get_career_paths_for_branch(self, branch: str) -> List[CareerPath]:
        norm_branch = "EE" if "EE" in branch.upper() else ("MM" if "MM" in branch.upper() else branch)
        return [cp for cp in self.career_paths.values() if cp.branch.upper() in [norm_branch.upper(), "ANY"]]

    def get_pi_questions_for_branch(self, branch: str) -> List[BranchPIQuestion]:
        norm_branch = "EE" if "EE" in branch.upper() else ("MM" if "MM" in branch.upper() else branch)
        return [q for q in self.branch_pi_questions.values() if q.branch.upper() == norm_branch.upper()]


# Global Singleton Instance
core_to_mba_repo = CoreToMBARepo()
