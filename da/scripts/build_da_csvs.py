"""
build_da_csvs.py
eBuddy Data Analyst (DA) Knowledge Base Builder (Excel Playlist Edition)

Ingests:
  data/source/Data_Analyst_Roadmap_with_Playlists.xlsx
    - Sheet "Roadmap" (20 steps)
    - Sheet "Playlists" (60 rows = 20 steps x 3 tiers A/B/C)

Outputs (UTF-8 with BOM) in da/output/curriculum/:
  01_da_roadmap_overview.csv
  02_phase_learning_content.csv
  03_skills_catalog.csv
  04_phase_summary_readiness_checkpoints.csv
  10_topic_checkpoints.csv
Preserves existing portfolio projects (05/06), pacing templates (07), milestones (08), and methods (09).
"""

import csv
import os
import re
import sys
import openpyxl

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SOURCE_CANDIDATES = [
    os.path.join(BASE_DIR, "data", "source", "Data_Analyst_Roadmap_with_Playlists.xlsx"),
    os.path.join(BASE_DIR, "da", "data", "Data_Analyst_Roadmap_with_Playlists.xlsx"),
]
OUTPUT_DIR = os.path.join(BASE_DIR, "da", "output", "curriculum")

PHASES = [
    {
        "phase_order": 1,
        "phase_id": "DA-PH1",
        "phase_name": "Foundations",
        "steps": [1, 2, 3, 4],
        "hours_per_step": 14.0,
        "phase_objective_derived": (
            "Understand the Data Analyst role and build core fluency across spreadsheets "
            "(formulas, lookups, pivot tables), Power Query data preparation, and SQL basics."
        ),
        "learner_outcome_derived": (
            "The learner can summarize tabular datasets in Excel and Power Query and write "
            "fundamental SELECT, WHERE, ORDER BY, and GROUP BY SQL queries."
        ),
        "phase_summary_derived": (
            "You have completed Foundations (role overview, Excel fundamentals, Power Query, and SQL basics). "
            "Proceed to Phase 2 for advanced SQL joins, window functions, CTEs, and core statistics."
        ),
        "checkpoint_type": "QUIZ",
        "pass_threshold_pct": 70.0,
        "checkpoint_text": "Complete Step 1-4 topic quizzes at >= 70% and summarize a sample dataset using Excel & SQL.",
        "readiness_rule": "Pass Foundations checkpoints at >= 70%.",
        "next_phase_id": "DA-PH2",
    },
    {
        "phase_order": 2,
        "phase_id": "DA-PH2",
        "phase_name": "Core SQL & Statistics",
        "steps": [5, 6, 7],
        "hours_per_step": 22.0,
        "phase_objective_derived": (
            "Master multi-table SQL joins, CTEs, window functions, and interview-style query patterns "
            "alongside core statistics, distributions, confidence intervals, and hypothesis testing."
        ),
        "learner_outcome_derived": (
            "The learner can solve intermediate-to-advanced analytical SQL problems and explain "
            "statistical distributions, p-values, confidence intervals, and correlation."
        ),
        "phase_summary_derived": (
            "You have mastered advanced SQL querying and core analyst statistics. Proceed to Phase 3 "
            "for Python, NumPy, Pandas, data cleaning/EDA, and Python visualization."
        ),
        "checkpoint_type": "TIMED_TEST_PLUS_EXERCISE",
        "pass_threshold_pct": 70.0,
        "checkpoint_text": "Solve SQL window/CTE & interview problems and pass Statistics step quiz at >= 70%.",
        "readiness_rule": "Pass SQL & Statistics checkpoints at >= 70%.",
        "next_phase_id": "DA-PH3",
    },
    {
        "phase_order": 3,
        "phase_id": "DA-PH3",
        "phase_name": "Python, Cleaning & EDA",
        "steps": [8, 9, 10, 11, 12],
        "hours_per_step": 14.0,
        "phase_objective_derived": (
            "Build Python analytical workflows using NumPy vectorization, Pandas DataFrames, "
            "systematic data cleaning, exploratory data analysis (EDA), and Matplotlib/Seaborn charts."
        ),
        "learner_outcome_derived": (
            "The learner can load, clean, transform, explore, and visually summarize real datasets "
            "end-to-end in Python."
        ),
        "phase_summary_derived": (
            "You have built core Python, Pandas, EDA, and visualization workflows alongside portfolio project DA-P01. "
            "Proceed to Phase 4 for Power BI, DAX modeling, Tableau, storytelling, and A/B testing."
        ),
        "checkpoint_type": "PROJECT_RUBRIC",
        "pass_threshold_pct": 70.0,
        "checkpoint_text": "Pass Python/Pandas/EDA quizzes and deliver cleaned EDA project DA-P01.",
        "readiness_rule": "Pass Steps 8-12 quizzes at >= 70% and complete DA-P01.",
        "next_phase_id": "DA-PH4",
    },
    {
        "phase_order": 4,
        "phase_id": "DA-PH4",
        "phase_name": "BI Tools, Storytelling & Metrics",
        "steps": [13, 14, 15, 16, 17],
        "hours_per_step": 14.0,
        "phase_objective_derived": (
            "Build dimensional star-schema models and DAX measures in Power BI, interactive Tableau dashboards, "
            "clear stakeholder data stories, and product/business A/B experiments and funnel metrics."
        ),
        "learner_outcome_derived": (
            "The learner can model BI datasets, author DAX/calculated fields, design executive dashboards, "
            "and evaluate funnels, retention cohorts, and A/B experiments."
        ),
        "phase_summary_derived": (
            "You have mastered Power BI, DAX, Tableau, data storytelling, and business metrics/A/B testing. "
            "Proceed to Phase 5 for GitHub portfolio publishing and interview readiness."
        ),
        "checkpoint_type": "PROJECT_PLUS_QUIZ",
        "pass_threshold_pct": 70.0,
        "checkpoint_text": "Pass BI, storytelling, and A/B testing step quizzes and deliver dashboard project DA-P02.",
        "readiness_rule": "Pass Steps 13-17 quizzes at >= 70% and complete DA-P02.",
        "next_phase_id": "DA-PH5",
    },
    {
        "phase_order": 5,
        "phase_id": "DA-PH5",
        "phase_name": "GitHub, Portfolio & Interview Prep",
        "steps": [18, 19, 20],
        "hours_per_step": 16.0,
        "phase_objective_derived": (
            "Version and document analyses on GitHub, assemble three end-to-end portfolio projects, "
            "and rehearse technical SQL/Excel/Python rounds and analytics case interviews."
        ),
        "learner_outcome_derived": (
            "The learner can publish reproducible analytics repositories on GitHub, present end-to-end "
            "portfolio projects clearly, and tackle Data Analyst technical and case interviews."
        ),
        "phase_summary_derived": (
            "Congratulations! You have completed GitHub publishing, end-to-end portfolio projects, and "
            "interview preparation for Data Analyst roles."
        ),
        "checkpoint_type": "PROJECT_PLUS_MOCK_INTERVIEW",
        "pass_threshold_pct": 70.0,
        "checkpoint_text": "Publish portfolio projects on GitHub and complete 5 mock interviews.",
        "readiness_rule": "Pass Step 18 quiz at >= 70%, ship 3 portfolio projects, and complete mock interviews.",
        "next_phase_id": "END",
    },
]

STEP_TO_PHASE = {s: p for p in PHASES for s in p["steps"]}

TIER_METADATA = {
    "A": ("Standard introduction", "Start here"),
    "B": ("Conceptual / alternative explanation", "Use if A is unclear"),
    "C": ("Practice-oriented", "Spend most time here with real problems"),
}

STEP_CATEGORIES = {
    1: ("Business", "foundation"),
    2: ("Tools", "foundation"),
    3: ("Tools", "core"),
    4: ("SQL", "foundation"),
    5: ("SQL", "core"),
    6: ("SQL", "advanced"),
    7: ("Statistics", "foundation"),
    8: ("Python", "foundation"),
    9: ("Python", "core"),
    10: ("Python", "core"),
    11: ("Analysis", "core"),
    12: ("Visualisation", "core"),
    13: ("Visualisation", "core"),
    14: ("Business", "advanced"),
    15: ("Visualisation", "core"),
    16: ("Visualisation", "advanced"),
    17: ("Business", "advanced"),
    18: ("Tools", "foundation"),
    19: ("Analysis", "advanced"),
    20: ("Business", "advanced"),
}


def _resolve_excel() -> str:
    for p in SOURCE_CANDIDATES:
        if os.path.exists(p):
            return p
    raise FileNotFoundError(f"Could not find Data_Analyst_Roadmap_with_Playlists.xlsx in {SOURCE_CANDIDATES}")


def _write_csv(path: str, fieldnames: list[str], rows: list[dict]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def _cell_url(cell) -> str:
    if getattr(cell, "hyperlink", None) and cell.hyperlink.target:
        return str(cell.hyperlink.target).strip()
    val = str(cell.value or "").strip()
    return val if val.startswith("http") else ""


def build() -> None:
    excel_path = _resolve_excel()
    wb = openpyxl.load_workbook(excel_path)
    rm = wb["Roadmap"]
    pl = wb["Playlists"]

    steps_by_num = {}
    for r in range(2, rm.max_row + 1):
        s_val = rm.cell(r, 1).value
        if s_val is None:
            continue
        snum = int(s_val)
        steps_by_num[snum] = {
            "step_number": snum,
            "skill": str(rm.cell(r, 2).value or "").strip(),
            "what_to_cover": str(rm.cell(r, 3).value or "").strip(),
            "checkpoint": str(rm.cell(r, 4).value or "").strip(),
        }

    # 1. 01_da_roadmap_overview.csv
    overview_rows = []
    for p in PHASES:
        skills_in_order = " | ".join(steps_by_num[s]["skill"] for s in p["steps"])
        overview_rows.append({
            "phase_order": p["phase_order"],
            "phase_id": p["phase_id"],
            "phase_name": p["phase_name"],
            "skills_in_order": skills_in_order,
            "number_of_skills": len(p["steps"]),
            "phase_objective_derived": p["phase_objective_derived"],
            "learner_outcome_derived": p["learner_outcome_derived"],
            "next_phase_id": p["next_phase_id"],
        })
    _write_csv(
        os.path.join(OUTPUT_DIR, "01_da_roadmap_overview.csv"),
        [
            "phase_order", "phase_id", "phase_name", "skills_in_order",
            "number_of_skills", "phase_objective_derived", "learner_outcome_derived", "next_phase_id",
        ],
        overview_rows,
    )

    # 2. 02_phase_learning_content.csv (60 rows = 20 steps x 3 tiers)
    content_rows = []
    for r in range(2, pl.max_row + 1):
        s_val = pl.cell(r, 1).value
        if s_val is None:
            continue
        snum = int(s_val)
        rm_row = steps_by_num[snum]
        ph = STEP_TO_PHASE[snum]
        tier = str(pl.cell(r, 3).value or "A").strip().upper()
        tier_meaning, usage_guidance = TIER_METADATA.get(tier, ("Standard introduction", "Start here"))
        purpose = str(pl.cell(r, 4).value or "").strip()
        res_title = str(pl.cell(r, 5).value or "").strip()
        creator = str(pl.cell(r, 6).value or "").strip()
        url = _cell_url(pl.cell(r, 7))
        link_type = str(pl.cell(r, 8).value or "").strip()
        notes = str(pl.cell(r, 9).value or "").strip()
        extra_m = re.findall(r"https?://[^\s,;]+", notes)
        content_rows.append({
            "phase_order": ph["phase_order"],
            "phase_id": ph["phase_id"],
            "step_number": snum,
            "topic_skill": rm_row["skill"],
            "what_to_learn": rm_row["what_to_cover"],
            "key_concepts_and_skills_derived": rm_row["what_to_cover"],
            "tier": tier,
            "tier_meaning": tier_meaning,
            "usage_guidance": usage_guidance,
            "purpose": purpose,
            "resource_title": res_title,
            "creator": creator,
            "url": url,
            "link_type": link_type,
            "link_verified": "FALSE",
            "retrieved_on": "2026-12-05",
            "notes": notes,
            "extra_url_in_notes": " | ".join(extra_m) if extra_m else "",
        })
    content_rows.sort(key=lambda x: (int(x["step_number"]), x["tier"]))
    _write_csv(
        os.path.join(OUTPUT_DIR, "02_phase_learning_content.csv"),
        [
            "phase_order", "phase_id", "step_number", "topic_skill", "what_to_learn",
            "key_concepts_and_skills_derived", "tier", "tier_meaning", "usage_guidance",
            "purpose", "resource_title", "creator", "url", "link_type", "link_verified",
            "retrieved_on", "notes", "extra_url_in_notes",
        ],
        content_rows,
    )

    # 3. 03_skills_catalog.csv
    skill_rows = []
    for snum in sorted(steps_by_num):
        rm_row = steps_by_num[snum]
        ph = STEP_TO_PHASE[snum]
        cat, lvl = STEP_CATEGORIES.get(snum, ("Analysis", "core"))
        skill_rows.append({
            "skill_id": f"DA-S{snum:02d}",
            "skill_name": rm_row["skill"],
            "category": cat,
            "level": lvl,
            "phase_id": ph["phase_id"],
            "phase_order": ph["phase_order"],
            "step_number": snum,
            "skill_description": rm_row["what_to_cover"],
            "checkpoint": rm_row["checkpoint"],
        })
    _write_csv(
        os.path.join(OUTPUT_DIR, "03_skills_catalog.csv"),
        [
            "skill_id", "skill_name", "category", "level", "phase_id",
            "phase_order", "step_number", "skill_description", "checkpoint",
        ],
        skill_rows,
    )

    # 4. 04_phase_summary_readiness_checkpoints.csv
    summary_rows = []
    for p in PHASES:
        total_hours = int(round(len(p["steps"]) * p["hours_per_step"]))
        summary_rows.append({
            "phase_order": p["phase_order"],
            "phase_id": p["phase_id"],
            "phase_name": p["phase_name"],
            "phase_summary_derived": p["phase_summary_derived"],
            "checkpoint_text": p["checkpoint_text"],
            "checkpoint_type_derived": p["checkpoint_type"],
            "checkpoint_pass_threshold_pct": p["pass_threshold_pct"],
            "readiness_rule_for_phase_derived": p["readiness_rule"],
            "total_module_hours": total_hours,
        })
    _write_csv(
        os.path.join(OUTPUT_DIR, "04_phase_summary_readiness_checkpoints.csv"),
        [
            "phase_order", "phase_id", "phase_name", "phase_summary_derived",
            "checkpoint_text", "checkpoint_type_derived", "checkpoint_pass_threshold_pct",
            "readiness_rule_for_phase_derived", "total_module_hours",
        ],
        summary_rows,
    )

    # 5. 10_topic_checkpoints.csv (20 rows = 1 per step from Excel)
    cp_rows = []
    for snum in sorted(steps_by_num):
        rm_row = steps_by_num[snum]
        ph = STEP_TO_PHASE[snum]
        cp_rows.append({
            "phase_order": ph["phase_order"],
            "phase_id": ph["phase_id"],
            "step_number": snum,
            "topic_skill": rm_row["skill"],
            "checkpoint_text": rm_row["checkpoint"],
            "checkpoint_type": "MOCK_OR_PROJECT" if snum in (19, 20) else "STEP_MCQ_QUIZ",
            "passing_criteria_summary": rm_row["checkpoint"],
        })
    _write_csv(
        os.path.join(OUTPUT_DIR, "10_topic_checkpoints.csv"),
        [
            "phase_order", "phase_id", "step_number", "topic_skill",
            "checkpoint_text", "checkpoint_type", "passing_criteria_summary",
        ],
        cp_rows,
    )

    print(f"Built DA curriculum CSVs: {len(overview_rows)} phases, {len(content_rows)} playlist rows, {len(cp_rows)} step checkpoints.")


if __name__ == "__main__":
    build()
