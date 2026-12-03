"""
AI/ML Assessment (Quiz) Knowledge Base Pipeline for eBuddy
Adobe Personalised Learning Buddy (Inter IIT Tech Meet 15.0)

Transforms AI_ML_Roadmap_Topic_Quiz_Bank.xlsx (with optional enrichment from
AI_ML_Learning_Roadmap_KnowledgeBase-v2.xlsx) into six relational CSV files
in aiml/data/:
  1. 01_quiz_questions.csv
  2. 02_topics_resources.csv
  3. 03_domain_topics.csv
  4. 04_related_domains.csv
  5. 05_quiz_checkpoints.csv
  6. 06_quiz_rules.csv
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import re
import sys
from collections import Counter, defaultdict
from typing import Any

import openpyxl

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


# ==============================================================================
# HARDCODED DESIGN STRUCTURES (TAXONOMY, RELATIONS, CHECKPOINT CONSTANTS, RULES)
# ==============================================================================

STAGE_ORDER: dict[str, int] = {
    "0_Foundations": 1,
    "1_Classical_ML": 2,
    "2_Deep_Learning": 3,
    "3_Projects": 4,
    "4_Specialization": 5,
    "5_Research": 6,
}

LEVEL_NUM_MAP: dict[str, int] = {
    "Easy": 1,
    "Medium": 2,
    "Hard": 3,
}

DOMAIN_FAMILIES: list[tuple[str, str, list[str]]] = [
    (
        "FAM-01",
        "Programming & tooling",
        ["Python & Data Stack", "Developer Ecosystem", "Experiment Tracking", "MLOps & Production"],
    ),
    (
        "FAM-02",
        "Math & statistics",
        ["Mathematics for ML", "Statistics Intuition", "Mathematical ML Theory"],
    ),
    (
        "FAM-03",
        "Classical ML",
        [
            "Core Classical ML",
            "Tree & Ensemble Models",
            "Applied Classical ML",
            "End-to-End Classical ML",
            "Tabular & Classic Benchmarks",
        ],
    ),
    (
        "FAM-04",
        "Deep learning",
        [
            "Neural Networks Core",
            "Visual Intuition",
            "Neural Network Theory",
            "PyTorch Framework",
            "From-Scratch DL & GPT",
            "Practical Deep Learning",
        ],
    ),
    (
        "FAM-05",
        "Computer vision",
        ["Computer Vision", "Computer Vision Projects"],
    ),
    (
        "FAM-06",
        "NLP & LLMs",
        [
            "NLP & Transformers",
            "NLP Theory",
            "Generative AI & RAG",
            "LLM Fine-Tuning",
            "LLM Architecture & Pretraining",
            "Reasoning Models & Post-Training",
        ],
    ),
    (
        "FAM-07",
        "Reinforcement learning",
        ["Reinforcement Learning"],
    ),
    (
        "FAM-08",
        "Research & benchmarks",
        [
            "Daily Paper Discovery",
            "Deep Technical Blogs",
            "Research Summaries",
            "Top AI Conferences",
            "Visual Research Articles",
            "SOTA Benchmarks",
        ],
    ),
    (
        "FAM-09",
        "Career & orientation",
        ["Interview & Career Prep", "Curated Roadmaps & Lists"],
    ),
    (
        "FAM-10",
        "College coursework (the Institute)",
        [
            "College Prerequisite (the Institute)",
            "College Core / Elective (the Institute)",
            "College Elective (the Institute)",
            "College Specialization (the Institute)",
        ],
    ),
]

CROSS_FAMILY_RELATIONS: list[tuple[str, str, str]] = [
    ("FAM-02", "FAM-03", "STRONG"),
    ("FAM-03", "FAM-04", "STRONG"),
    ("FAM-04", "FAM-05", "STRONG"),
    ("FAM-04", "FAM-06", "STRONG"),
    ("FAM-04", "FAM-07", "STRONG"),
    ("FAM-01", "FAM-03", "MODERATE"),
    ("FAM-01", "FAM-04", "MODERATE"),
    ("FAM-02", "FAM-04", "MODERATE"),
    ("FAM-05", "FAM-08", "MODERATE"),
    ("FAM-06", "FAM-08", "MODERATE"),
    ("FAM-10", "FAM-02", "MODERATE"),
    ("FAM-10", "FAM-03", "MODERATE"),
    ("FAM-10", "FAM-04", "MODERATE"),
]

CHECKPOINT_CONSTANTS = {
    "proceed_min_pct": 80,
    "revise_band_min_pct": 60,
    "status_if_ge_80": "Mastered: proceed",
    "status_if_60_to_79": "Revise: review the weak concepts, then retake before proceeding",
    "status_if_lt_60": "Retry: revisit this resource and the earlier topics first",
    "resource_question_selection": "ALL questions of the resource",
    "stage_question_selection": (
        "15 questions, stratified random: at least 1 per resource of the stage, level mix as below"
    ),
    "stage_num_questions": 15,
    "stage_level_mix_easy": 30,
    "stage_level_mix_medium": 50,
    "stage_level_mix_hard": 20,
}


def build_quiz_rules(longest_count: int, total_questions: int) -> list[dict[str, str]]:
    """Construct the machine-readable rules table for 06_quiz_rules.csv."""
    longest_pct = (longest_count / total_questions * 100.0) if total_questions else 0.0
    return [
        {
            "rule_id": "G01",
            "scenario": "ITEM_AND_GRADING",
            "rule_name": "ITEM_SCHEMA_VERIFIED_BANK",
            "parameter": "question_format",
            "value": "single_answer_mcq_4_options;source_type=VERIFIED_BANK",
            "description": (
                "Each quiz item is one row of 01_quiz_questions.csv; every item is single-answer "
                "multiple choice (4 options A/B/C/D) and is labelled VERIFIED_BANK."
            ),
            "source_type": "SOURCE_DATA",
        },
        {
            "rule_id": "G02",
            "scenario": "ITEM_AND_GRADING",
            "rule_name": "SHUFFLE_AND_GRADE_BY_TEXT",
            "parameter": "grade_by",
            "value": "correct_option_text",
            "description": (
                "Shuffle the four options at quiz time and grade by option TEXT "
                "(correct_option_text), never by letter."
            ),
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "G03",
            "scenario": "ITEM_AND_GRADING",
            "rule_name": "LENGTH_CUE_WARNING",
            "parameter": "longest_correct_share",
            "value": f"{longest_count}/{total_questions} ({longest_pct:.1f}%)",
            "description": (
                f"In the bank the correct option is strictly longest in {longest_count}/{total_questions} "
                f"({longest_pct:.1f}%) questions; shuffling does not remove this cue. Flag for content "
                "review and do not over-interpret a perfect score on Easy items."
            ),
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "G04",
            "scenario": "ITEM_AND_GRADING",
            "rule_name": "SHOW_EXPLANATION_AFTER_ANSWER",
            "parameter": "show_explanation",
            "value": "AFTER_EACH_ANSWER",
            "description": "After each answer, show the explanation from the bank.",
            "source_type": "SOURCE_DATA",
        },
        {
            "rule_id": "T01",
            "scenario": "THRESHOLDS",
            "rule_name": "MASTERED_THRESHOLD",
            "parameter": "mastered_min_pct",
            "value": "80",
            "description": "MASTERED: >= 80% correct.",
            "source_type": "SOURCE_DATA",
        },
        {
            "rule_id": "T02",
            "scenario": "THRESHOLDS",
            "rule_name": "REVISE_THRESHOLD",
            "parameter": "revise_pct_range",
            "value": "60-79",
            "description": "REVISE (partially understood): 60-79% correct.",
            "source_type": "SOURCE_DATA",
        },
        {
            "rule_id": "T03",
            "scenario": "THRESHOLDS",
            "rule_name": "RETRY_THRESHOLD",
            "parameter": "retry_max_pct_exclusive",
            "value": "<60",
            "description": "RETRY (not yet completed): < 60% correct.",
            "source_type": "SOURCE_DATA",
        },
        {
            "rule_id": "T04",
            "scenario": "THRESHOLDS",
            "rule_name": "INDEX_STATUS_WORDS",
            "parameter": "allowed_statuses",
            "value": "Not started | In progress | Mastered | Revise | Retry",
            "description": "Official Index status words from the workbook.",
            "source_type": "SOURCE_DATA",
        },
        {
            "rule_id": "D01",
            "scenario": "DECLARED_KNOWLEDGE",
            "rule_name": "DECLARED_INPUTS",
            "parameter": "inputs",
            "value": "declared_domain_topics (D01..D39); claimed_level (Easy|Medium|Hard)",
            "description": (
                "Accept a list of declared domain topics from 03_domain_topics.csv (a stage name expands "
                "to all its domain topics; a resource id maps to its domain topic) and the hardest level "
                "the learner says they can solve (Easy | Medium | Hard)."
            ),
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "D02",
            "scenario": "DECLARED_KNOWLEDGE",
            "rule_name": "QUIZ_LENGTH_BY_DECLARED_COUNT",
            "parameter": "n_to_quiz_length",
            "value": "n<=7->10;n=8-9->12;n=10->14;n=11->15;n>11->rounds_of_max_11_by_earliest_learning_order",
            "description": (
                "Quiz length by declared topics n: n<=7 -> 10 questions; n=8-9 -> 12; n=10 -> 14; "
                "n=11 -> 15. If n>11, split into rounds of at most 11 topics ordered by earliest_learning_order, "
                "each round its own quiz of at most 15 questions."
            ),
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "D03",
            "scenario": "DECLARED_KNOWLEDGE",
            "rule_name": "RELATED_TOPIC_SHARE",
            "parameter": "related_questions_formula",
            "value": "max(2, ceil(0.25 * quiz_length)); difficulty=max(Easy, claimed_level-1)",
            "description": (
                "Related questions = ceil(25% of quiz length) (at least 2); declared-topic questions = the rest. "
                "Related topics come from 04_related_domains.csv (STRONG first) and are NOT among declared topics; "
                "related question difficulty = claimed level minus one (minimum Easy)."
            ),
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "D04",
            "scenario": "DECLARED_KNOWLEDGE",
            "rule_name": "COVERAGE_GUARANTEE",
            "parameter": "selection_algorithm",
            "value": "step1_one_per_declared;step2_related;step3_weighted_fill_by_n_resources;seed_stored",
            "description": (
                "Every declared topic gets >=1 question. Step 1: 1 random question per declared topic (random "
                "resource rotating across attempts, random question in allowed levels). Step 2: pick related "
                "questions. Step 3: fill remaining declared slots weighted by n_resources using D05 mix. No repeats; store seed."
            ),
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "D05",
            "scenario": "DECLARED_KNOWLEDGE",
            "rule_name": "LEVEL_MIX_BY_CLAIM",
            "parameter": "easy_medium_hard_pct",
            "value": "Easy:70/30/0;Medium:20/60/20;Hard:0/30/70",
            "description": (
                "Claim Easy -> 70/30/0; claim Medium -> 20/60/20; claim Hard -> 0/30/70 (share above claim is "
                "a stretch probe). If preferred level has no unused question in topic, step down to nearest lower level and note it."
            ),
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "D06",
            "scenario": "DECLARED_KNOWLEDGE",
            "rule_name": "FOLLOW_UP_PROBE",
            "parameter": "single_wrong_followup_count",
            "value": "3",
            "description": (
                "A declared topic with only 1 question that is answered wrongly gets a 3-question follow-up "
                "from its unused questions before classification (or fewer if fewer remain)."
            ),
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "D07",
            "scenario": "DECLARED_KNOWLEDGE",
            "rule_name": "TOPIC_STATUS_WEIGHTED",
            "parameter": "weights_and_bands",
            "value": "Easy=1,Medium=2,Hard=3;STRONG>=80;PARTIAL=60-79;WEAK<60;single_correct=INDICATIVE_OK",
            "description": (
                "Difficulty-weighted accuracy (Easy 1, Medium 2, Hard 3): STRONG >= 80%; PARTIAL 60-79%; "
                "WEAK < 60%. A topic with a single question and a correct answer is INDICATIVE_OK (not STRONG)."
            ),
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "D08",
            "scenario": "DECLARED_KNOWLEDGE",
            "rule_name": "OVERALL_VERDICT",
            "parameter": "weighted_accuracy_bands",
            "value": "Confirmed>=80;Partially confirmed=60-79;Not confirmed<60",
            "description": (
                "Overall verdict on declared topics: Confirmed if weighted accuracy >= 80%; "
                "Partially confirmed 60-79%; Not confirmed < 60%."
            ),
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "D09",
            "scenario": "DECLARED_KNOWLEDGE",
            "rule_name": "PLAN_FROM_RESULT",
            "parameter": "scheduling_action",
            "value": "skip_or_light_revise_STRONG;schedule_PARTIAL_WEAK_related_lt60_and_undeclared",
            "description": (
                "Skip or lightly revise STRONG topics; schedule PARTIAL and WEAK declared topics, "
                "related topics scored below 60%, and all undeclared topics; weak first."
            ),
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "S01",
            "scenario": "SCRATCH_LEARNER",
            "rule_name": "QUIZ_TRIGGER",
            "parameter": "trigger_events",
            "value": "resource_completed->RESOURCE_QUIZ;stage_last_resource_completed->PHASE_REVIEW_QUIZ_optional",
            "description": (
                "Offer the RESOURCE_QUIZ from 05_quiz_checkpoints.csv as soon as the learner marks a resource "
                "completed; offer PHASE_REVIEW_QUIZ after the last resource of a stage (optional)."
            ),
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "S02",
            "scenario": "SCRATCH_LEARNER",
            "rule_name": "SCRATCH_SCORING",
            "parameter": "score_formula",
            "value": "number_correct/number_of_questions",
            "description": (
                "Score = number correct / number of questions (plain percent; source scoring). "
                "Status follows T01-T03 (80% Mastered, 60-79% Revise, <60% Retry)."
            ),
            "source_type": "SOURCE_DATA",
        },
        {
            "rule_id": "S03",
            "scenario": "SCRATCH_LEARNER",
            "rule_name": "PROCEED_RULE",
            "parameter": "progression_bands",
            "value": ">=80:proceed;60-79:review_weak_concepts_then_retake;<60:revisit_resource_and_earlier_topics_then_retake",
            "description": (
                ">= 80% proceed; 60-79% review weak concepts then retake; < 60% revisit the resource "
                "and its earlier_resources_for_review, then retake."
            ),
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "S04",
            "scenario": "SCRATCH_LEARNER",
            "rule_name": "RETAKE_POLICY",
            "parameter": "retake_order_and_escalation",
            "value": "wrong_questions_first;shuffle_options_and_order;revisit_earlier_after_2_failed_attempts",
            "description": (
                "Each resource has only 8-10 questions, so a retake reuses the bank: put questions answered "
                "wrongly first, shuffle options and order; after 2 failed attempts recommend earlier_resources_for_review before a third attempt."
            ),
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "P01",
            "scenario": "PLANNING",
            "rule_name": "PRIORITY_ORDER",
            "parameter": "sort_keys",
            "value": "weak_first;lowest_weighted_accuracy;earlier_stage_order;earlier_learning_order",
            "description": (
                "Schedule weak topics first; among weak topics sort by lowest weighted accuracy, "
                "then earlier stage_order, then earlier learning_order."
            ),
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "P02",
            "scenario": "PLANNING",
            "rule_name": "PREREQUISITES_FIRST",
            "parameter": "remedial_ordering",
            "value": "weak_earlier_resources_for_review_before_target",
            "description": "A weak topic's weak earlier resources (earlier_resources_for_review) are scheduled before it.",
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "P03",
            "scenario": "PLANNING",
            "rule_name": "SPACED_REVISION",
            "parameter": "weak_topic_requiz_days",
            "value": "7",
            "description": "Re-quiz a WEAK topic at least 7 days after the result.",
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "P04",
            "scenario": "PLANNING",
            "rule_name": "STRONG_TOPICS_LIGHT_REVISION",
            "parameter": "light_revision_questions_before_stage_5",
            "value": "5_questions_before_4_Specialization",
            "description": "Keep one light revision quiz (5 questions) on STRONG topics before 4_Specialization.",
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "L01",
            "scenario": "POOL_AND_GENERATION",
            "rule_name": "NO_REPEAT_AND_AVOID_RECENT",
            "parameter": "dedup_scope",
            "value": "no_repeat_within_quiz;avoid_previous_attempt_when_alternatives_exist",
            "description": (
                "Never repeat a question within one quiz; avoid questions from the learner's previous "
                "attempt on the same topic when unused alternatives exist."
            ),
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "L02",
            "scenario": "POOL_AND_GENERATION",
            "rule_name": "ITEM_GENERATION_GUARDRAILS",
            "parameter": "generated_item_label",
            "value": "GENERATED_UNVERIFIED",
            "description": (
                "If the bank cannot fill a quiz or retakes keep repeating, generated items must match the bank "
                "format (4 options, 1 correct letter, explanation), be labelled GENERATED_UNVERIFIED until reviewed, "
                "randomize correct position, and keep options of similar length."
            ),
            "source_type": "DESIGN_DEFAULT",
        },
        {
            "rule_id": "L03",
            "scenario": "POOL_AND_GENERATION",
            "rule_name": "VERIFIED_BANK_PROVENANCE",
            "parameter": "verified_label",
            "value": "VERIFIED_BANK",
            "description": "Only items from 01_quiz_questions.csv are labelled VERIFIED_BANK.",
            "source_type": "DESIGN_DEFAULT",
        },
    ]


# ==============================================================================
# HELPERS
# ==============================================================================

def resolve_input_file(filename: str) -> str | None:
    """Locate input Excel workbook across workspace root, aiml/data, or script directory."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(os.getcwd(), filename),
        os.path.join(script_dir, "..", "data", filename),
        os.path.join(os.getcwd(), "aiml", "data", filename),
        os.path.join(os.getcwd(), "data", filename),
        os.path.join(script_dir, filename),
    ]
    for path in candidates:
        if os.path.exists(path):
            return os.path.abspath(path)
    return None


def is_formula(val: Any) -> bool:
    return isinstance(val, str) and val.startswith("=")


def cell_text(val: Any) -> str:
    """Return exact string value without altering content; reject formulas."""
    if val is None or is_formula(val):
        return ""
    if isinstance(val, str):
        return val
    return str(val)


def write_csv(path: str, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    """Write CSV with UTF-8 BOM, QUOTE_MINIMAL, no index column, no blank lines."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, quoting=csv.QUOTE_MINIMAL)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def parse_a2_metadata(a2_text: str) -> dict[str, str]:
    """Parse 'Stage: ... | Domain: ... | Source: ... | Est. hours: ...' from topic sheet A2."""
    pattern = re.compile(
        r"^Stage:\s*(?P<stage>.+?)\s*\|\s*Domain:\s*(?P<domain>.+?)\s*\|\s*"
        r"Source:\s*(?P<source>.+?)\s*\|\s*Est\.\s*hours:\s*(?P<hours>\d+)\s*$"
    )
    m = pattern.match(a2_text.strip())
    if not m:
        raise ValueError(f"Unexpected A2 metadata format: {a2_text!r}")
    return {
        "stage": m.group("stage").strip(),
        "domain": m.group("domain").strip(),
        "source": m.group("source").strip(),
        "est_hours": int(m.group("hours")),
    }


def check_d02_arithmetic() -> None:
    """Assert that for every n in 1..11, declared-topic questions >= n."""
    for n in range(1, 12):
        if n <= 7:
            q_len = 10
        elif n <= 9:
            q_len = 12
        elif n == 10:
            q_len = 14
        else:
            q_len = 15
        related = max(2, math.ceil(0.25 * q_len))
        declared_q = q_len - related
        assert declared_q >= n, f"D02 check failed for n={n}: declared_q={declared_q} < {n}"


# ==============================================================================
# MAIN PIPELINE
# ==============================================================================

def main(output_dir: str | None = None) -> None:
    flagged_notes: list[str] = []

    quiz_xlsx = resolve_input_file("AI_ML_Roadmap_Topic_Quiz_Bank.xlsx")
    if not quiz_xlsx:
        raise FileNotFoundError("Required input file AI_ML_Roadmap_Topic_Quiz_Bank.xlsx not found.")
    roadmap_xlsx = resolve_input_file("AI_ML_Learning_Roadmap_KnowledgeBase-v2.xlsx")

    script_dir = os.path.dirname(os.path.abspath(__file__))
    out_dir = os.path.abspath(output_dir or os.path.join(script_dir, "..", "data"))

    print(f"Quiz bank workbook : {quiz_xlsx}")
    print(f"Roadmap workbook   : {roadmap_xlsx if roadmap_xlsx else 'NOT FOUND'}")
    print(f"Output directory   : {out_dir}")

    # Load with data_only=False so formulas are visible and explicitly skipped
    wb = openpyxl.load_workbook(quiz_xlsx, data_only=False)

    # 1. Verify sheet names & Index layout
    assert "Index" in wb.sheetnames, "Missing 'Index' sheet"
    assert "All_Questions" in wb.sheetnames, "Missing 'All_Questions' sheet"
    topic_sheet_names = [s for s in wb.sheetnames if s not in ("Index", "All_Questions")]

    ws_idx = wb["Index"]
    idx_headers = [ws_idx.cell(6, c).value for c in range(1, 11)]
    expected_idx_headers = [
        "Resource ID",
        "Milestone Stage",
        "Resource Title",
        "Domain / Sub-Track",
        "# Questions",
        "Easy",
        "Medium",
        "Hard",
        "Your Score",
        "Status",
    ]
    assert idx_headers == expected_idx_headers, f"Index headers differ: {idx_headers}"

    index_rows: list[dict[str, Any]] = []
    for row_num in range(7, 62):
        rid = cell_text(ws_idx.cell(row_num, 1).value)
        if not rid:
            raise ValueError(f"Blank Resource ID in Index row {row_num}")
        stage = cell_text(ws_idx.cell(row_num, 2).value)
        title = cell_text(ws_idx.cell(row_num, 3).value)
        domain = cell_text(ws_idx.cell(row_num, 4).value)
        # Columns 5..10 on Index are Excel formulas / learner status: verify and ignore
        for c in range(5, 11):
            raw_v = ws_idx.cell(row_num, c).value
            if is_formula(raw_v):
                continue
        assert stage in STAGE_ORDER, f"Unknown stage {stage!r} for {rid}"
        index_rows.append(
            {
                "index_row_order": row_num - 6,
                "resource_id": rid,
                "milestone_stage": stage,
                "stage_order": STAGE_ORDER[stage],
                "resource_title": title,
                "domain_sub_track": domain,
            }
        )

    assert len(index_rows) == 55, f"Expected 55 Index rows, got {len(index_rows)}"
    index_ids = [r["resource_id"] for r in index_rows]
    assert len(set(index_ids)) == 55, "Duplicate Resource IDs in Index"
    assert set(index_ids) == set(topic_sheet_names), (
        f"Index IDs != topic sheets: {set(index_ids) ^ set(topic_sheet_names)}"
    )

    # 2. Read All_Questions (primary question source)
    ws_aq = wb["All_Questions"]
    aq_headers = [ws_aq.cell(1, c).value for c in range(1, 13)]
    expected_aq_headers = [
        "Resource ID",
        "Milestone Stage",
        "Resource Title",
        "Q#",
        "Level",
        "Question",
        "Option A",
        "Option B",
        "Option C",
        "Option D",
        "Correct Answer",
        "Explanation",
    ]
    assert aq_headers == expected_aq_headers, f"All_Questions headers differ: {aq_headers}"

    aq_rows: list[dict[str, Any]] = []
    for row_num in range(2, ws_aq.max_row + 1):
        rid = cell_text(ws_aq.cell(row_num, 1).value)
        if not rid:
            continue
        q_num_raw = ws_aq.cell(row_num, 4).value
        assert not is_formula(q_num_raw) and q_num_raw is not None, f"Invalid Q# in All_Questions row {row_num}"
        q_num = int(q_num_raw)
        aq_rows.append(
            {
                "resource_id": rid,
                "milestone_stage": cell_text(ws_aq.cell(row_num, 2).value),
                "resource_title": cell_text(ws_aq.cell(row_num, 3).value),
                "q_number": q_num,
                "level": cell_text(ws_aq.cell(row_num, 5).value),
                "question": cell_text(ws_aq.cell(row_num, 6).value),
                "option_a": cell_text(ws_aq.cell(row_num, 7).value),
                "option_b": cell_text(ws_aq.cell(row_num, 8).value),
                "option_c": cell_text(ws_aq.cell(row_num, 9).value),
                "option_d": cell_text(ws_aq.cell(row_num, 10).value),
                "correct_letter": cell_text(ws_aq.cell(row_num, 11).value),
                "explanation": cell_text(ws_aq.cell(row_num, 12).value),
            }
        )

    assert len(aq_rows) == 487, f"Expected 487 rows in All_Questions, got {len(aq_rows)}"
    aq_ids = {r["resource_id"] for r in aq_rows}
    assert set(index_ids) == aq_ids, f"Index IDs != All_Questions IDs: {set(index_ids) ^ aq_ids}"

    # 3. Read all 55 topic sheets and validate metadata & question multiset parity
    topic_sheet_meta: dict[str, dict[str, Any]] = {}
    sheet_question_rows: list[dict[str, Any]] = []
    expected_topic_headers = [
        "#",
        "Level",
        "Question",
        "Option A",
        "Option B",
        "Option C",
        "Option D",
        "Correct Answer",
        "Your Answer",
        "Result",
        "Explanation",
    ]

    for idx_rec in index_rows:
        rid = idx_rec["resource_id"]
        ws_t = wb[rid]
        a1 = cell_text(ws_t["A1"].value)
        a2 = cell_text(ws_t["A2"].value)
        a3 = cell_text(ws_t["A3"].value)

        expected_a1 = f"{rid} — {idx_rec['resource_title']}"
        if a1 != expected_a1:
            msg = f"A1 title mismatch on {rid}: {a1!r} != {expected_a1!r}"
            flagged_notes.append(msg)
            print(f"FLAG: {msg}")

        meta = parse_a2_metadata(a2)
        assert meta["stage"] == idx_rec["milestone_stage"], (
            f"Stage mismatch on {rid}: A2={meta['stage']!r} vs Index={idx_rec['milestone_stage']!r}"
        )
        assert meta["domain"] == idx_rec["domain_sub_track"], (
            f"Domain mismatch on {rid}: A2={meta['domain']!r} vs Index={idx_rec['domain_sub_track']!r}"
        )
        assert a3.startswith("Concepts covered:"), f"Unexpected A3 format on {rid}: {a3!r}"
        concepts_covered = a3[len("Concepts covered:") :].lstrip(" ")

        hdr = [ws_t.cell(7, c).value for c in range(1, 12)]
        assert hdr == expected_topic_headers, f"Header mismatch on sheet {rid}: {hdr}"

        sheet_q_count = 0
        for row_num in range(8, ws_t.max_row + 1):
            q_val = ws_t.cell(row_num, 1).value
            if q_val is None or is_formula(q_val):
                continue
            sheet_q_count += 1
            sheet_question_rows.append(
                {
                    "resource_id": rid,
                    "q_number": int(q_val),
                    "level": cell_text(ws_t.cell(row_num, 2).value),
                    "question": cell_text(ws_t.cell(row_num, 3).value),
                    "option_a": cell_text(ws_t.cell(row_num, 4).value),
                    "option_b": cell_text(ws_t.cell(row_num, 5).value),
                    "option_c": cell_text(ws_t.cell(row_num, 6).value),
                    "option_d": cell_text(ws_t.cell(row_num, 7).value),
                    "correct_letter": cell_text(ws_t.cell(row_num, 8).value),
                    "explanation": cell_text(ws_t.cell(row_num, 11).value),
                }
            )

        topic_sheet_meta[rid] = {
            "source_platform": meta["source"],
            "est_hours": meta["est_hours"],
            "concepts_covered": concepts_covered,
            "sheet_question_count": sheet_q_count,
        }

    def row_key(r: dict[str, Any]) -> tuple[Any, ...]:
        return (
            r["resource_id"],
            r["q_number"],
            r["level"],
            r["question"],
            r["option_a"],
            r["option_b"],
            r["option_c"],
            r["option_d"],
            r["correct_letter"],
            r["explanation"],
        )

    aq_counter = Counter(row_key(r) for r in aq_rows)
    sheet_counter = Counter(row_key(r) for r in sheet_question_rows)
    if aq_counter != sheet_counter:
        diff_aq = list((aq_counter - sheet_counter).elements())
        diff_sh = list((sheet_counter - aq_counter).elements())
        msg = f"All_Questions differs from topic sheets: +AQ={len(diff_aq)}, +Sheet={len(diff_sh)}"
        flagged_notes.append(msg)
        print(f"FLAG: {msg}")
    else:
        print("VALIDATION OK: All_Questions equals the union of all 55 topic-sheet rows (487 rows).")

    # 4. Question content validations on All_Questions
    seen_questions: dict[str, str] = {}
    for q in aq_rows:
        assert q["correct_letter"] in ("A", "B", "C", "D"), (
            f"Invalid Correct Answer {q['correct_letter']!r} in {q['resource_id']} Q{q['q_number']}"
        )
        assert q["level"] in LEVEL_NUM_MAP, (
            f"Invalid Level {q['level']!r} in {q['resource_id']} Q{q['q_number']}"
        )
        for opt_col in ("option_a", "option_b", "option_c", "option_d"):
            assert q[opt_col].strip() != "", f"Empty {opt_col} in {q['resource_id']} Q{q['q_number']}"
        assert q["explanation"].strip() != "", (
            f"Empty explanation in {q['resource_id']} Q{q['q_number']}"
        )
        q_text = q["question"]
        assert q_text.strip() != "", f"Empty question in {q['resource_id']} Q{q['q_number']}"
        assert q_text not in seen_questions, (
            f"Duplicate question text in {q['resource_id']} Q{q['q_number']} (prev: {seen_questions[q_text]}): {q_text!r}"
        )
        seen_questions[q_text] = f"{q['resource_id']}-Q{q['q_number']:02d}"

    print("VALIDATION OK: 55 Index IDs == 55 topic sheets == All_Questions IDs; Stage/Domain match A2.")
    print("VALIDATION OK: All 487 questions have A/B/C/D answer, 4 non-empty options, non-empty explanation, unique question text, valid Easy/Medium/Hard level.")

    # 5. Optional Roadmap enrichment
    roadmap_by_id: dict[str, dict[str, str]] = {}
    if roadmap_xlsx:
        wb_rm = openpyxl.load_workbook(roadmap_xlsx, data_only=False)
        assert "AI_ML_Learning_Roadmap" in wb_rm.sheetnames, "Missing 'AI_ML_Learning_Roadmap' sheet"
        ws_rm = wb_rm["AI_ML_Learning_Roadmap"]
        rm_headers = [cell_text(ws_rm.cell(6, c).value) for c in range(1, 13)]
        rm_col_idx = {name: i + 1 for i, name in enumerate(rm_headers)}
        for r_num in range(7, ws_rm.max_row + 1):
            rid = cell_text(ws_rm.cell(r_num, rm_col_idx["Resource ID"]).value)
            if not rid:
                continue
            roadmap_by_id[rid] = {
                "title": cell_text(ws_rm.cell(r_num, rm_col_idx["Resource Title"]).value),
                "resource_type": cell_text(ws_rm.cell(r_num, rm_col_idx["Resource Type"]).value),
                "prerequisites_raw": cell_text(ws_rm.cell(r_num, rm_col_idx["Prerequisites"]).value),
                "roadmap_url": cell_text(ws_rm.cell(r_num, rm_col_idx["Direct URL / Access Reference"]).value),
            }
        missing_in_rm = [rid for rid in index_ids if rid not in roadmap_by_id]
        assert not missing_in_rm, f"Quiz bank Resource IDs missing from roadmap: {missing_in_rm}"
        title_mismatches = 0
        for rec in index_rows:
            rid = rec["resource_id"]
            if roadmap_by_id[rid]["title"] != rec["resource_title"]:
                title_mismatches += 1
                msg = (
                    f"Roadmap title mismatch for {rid}: "
                    f"Quiz={rec['resource_title']!r} vs Roadmap={roadmap_by_id[rid]['title']!r}"
                )
                flagged_notes.append(msg)
                print(f"FLAG: {msg}")
        if title_mismatches == 0:
            print("VALIDATION OK: All 55 quiz-bank Resource IDs joined to roadmap with exact title match.")
    else:
        print("Roadmap file not found; prerequisite-based features skipped")
        flagged_notes.append("Roadmap file not found; prerequisite-based features skipped")

    # 6. Build Domain Topic IDs (D01..D39 in order of first appearance in the Index)
    domain_to_id: dict[str, str] = {}
    domain_order: list[str] = []
    for rec in index_rows:
        dom = rec["domain_sub_track"]
        if dom not in domain_to_id:
            domain_order.append(dom)
            domain_to_id[dom] = f"D{len(domain_order):02d}"
    assert len(domain_order) == 39, f"Expected 39 distinct domain topics, got {len(domain_order)}"

    # Assert family assignment covers all 39 domains exactly once
    domain_to_family: dict[str, tuple[str, str]] = {}
    for fam_id, fam_name, members in DOMAIN_FAMILIES:
        for dom in members:
            assert dom not in domain_to_family, f"Domain {dom!r} assigned to multiple families"
            domain_to_family[dom] = (fam_id, fam_name)
    assert set(domain_to_family.keys()) == set(domain_order), (
        f"Family mapping mismatch: {set(domain_to_family.keys()) ^ set(domain_order)}"
    )
    print("VALIDATION OK: All 39 domain names are assigned to exactly one of the 10 families.")

    # 7. Sort resources by learning order: stage_order, then Index row order
    ordered_resources = sorted(index_rows, key=lambda r: (r["stage_order"], r["index_row_order"]))
    for pos, rec in enumerate(ordered_resources, start=1):
        rec["learning_order"] = pos
        rec["domain_topic_id"] = domain_to_id[rec["domain_sub_track"]]
    res_by_id = {r["resource_id"]: r for r in ordered_resources}

    # 8. Build FILE 1: 01_quiz_questions.csv
    option_key_by_letter = {"A": "option_a", "B": "option_b", "C": "option_c", "D": "option_d"}
    aq_sorted = sorted(
        aq_rows,
        key=lambda q: (res_by_id[q["resource_id"]]["learning_order"], q["q_number"]),
    )

    file1_rows: list[dict[str, Any]] = []
    level_counts = Counter()
    letter_counts = Counter()
    longest_count = 0
    per_topic_levels: dict[str, Counter[str]] = defaultdict(Counter)

    for q in aq_sorted:
        rid = q["resource_id"]
        res_rec = res_by_id[rid]
        assert q["milestone_stage"] == res_rec["milestone_stage"], (
            f"Stage mismatch in All_Questions for {rid} Q{q['q_number']}"
        )
        assert q["resource_title"] == res_rec["resource_title"], (
            f"Title mismatch in All_Questions for {rid} Q{q['q_number']}"
        )
        opts = {
            "A": q["option_a"],
            "B": q["option_b"],
            "C": q["option_c"],
            "D": q["option_d"],
        }
        correct_text = opts[q["correct_letter"]]
        other_lengths = [len(v) for k, v in opts.items() if k != q["correct_letter"]]
        is_longest = len(correct_text) > max(other_lengths)
        if is_longest:
            longest_count += 1

        level_counts[q["level"]] += 1
        letter_counts[q["correct_letter"]] += 1
        per_topic_levels[rid][q["level"]] += 1

        file1_rows.append(
            {
                "question_uid": f"{rid}-Q{q['q_number']:02d}",
                "resource_id": rid,
                "milestone_stage": q["milestone_stage"],
                "stage_order": res_rec["stage_order"],
                "resource_title": q["resource_title"],
                "domain_sub_track": res_rec["domain_sub_track"],
                "domain_topic_id": res_rec["domain_topic_id"],
                "q_number": q["q_number"],
                "level": q["level"],
                "level_num_derived": LEVEL_NUM_MAP[q["level"]],
                "question": q["question"],
                "option_a": q["option_a"],
                "option_b": q["option_b"],
                "option_c": q["option_c"],
                "option_d": q["option_d"],
                "correct_letter": q["correct_letter"],
                "correct_option_text": correct_text,
                "explanation": q["explanation"],
                "correct_option_is_longest": "TRUE" if is_longest else "FALSE",
                "source_type": "VERIFIED_BANK",
                "data_quality_note": "",
            }
        )

    assert len(file1_rows) == 487

    # 9. Build FILE 2: 02_topics_resources.csv
    bank_id_set = set(res_by_id.keys())
    file2_rows: list[dict[str, Any]] = []
    stage_resources_map: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for idx_pos, rec in enumerate(ordered_resources):
        rid = rec["resource_id"]
        stage = rec["milestone_stage"]
        stage_resources_map[stage].append(rec)

        meta = topic_sheet_meta[rid]
        c_easy = per_topic_levels[rid]["Easy"]
        c_med = per_topic_levels[rid]["Medium"]
        c_hard = per_topic_levels[rid]["Hard"]
        n_q = c_easy + c_med + c_hard

        assert n_q == meta["sheet_question_count"], (
            f"Question count mismatch for {rid}: File1={n_q} vs Sheet={meta['sheet_question_count']}"
        )
        assert c_easy > 0 and c_med > 0 and c_hard > 0, (
            f"Topic {rid} missing a difficulty level: E={c_easy}, M={c_med}, H={c_hard}"
        )

        pool_note = (
            "Only 1 Hard question; Hard claims cannot be probed twice" if c_hard < 2 else ""
        )

        rm = roadmap_by_id.get(rid, {})
        rm_type = rm.get("resource_type", "")
        rm_url = rm.get("roadmap_url", "")
        if roadmap_xlsx:
            raw_prereq = rm.get("prerequisites_raw", "")
            tokens = [t.strip() for t in re.split(r"[,;]", raw_prereq) if t.strip()]
            prereq_ids = [t for t in tokens if re.match(r"^AIML-\d{3}$", t)]
            prereq_str = ";".join(prereq_ids)
        else:
            prereq_ids = []
            prereq_str = ""

        # Earlier resources for review derivation
        in_bank_prereqs = [p for p in prereq_ids if p in bank_id_set and p != rid]
        missing_bank_prereqs = [p for p in prereq_ids if p not in bank_id_set]

        if in_bank_prereqs:
            earlier = in_bank_prereqs
            dq_note = "derived from roadmap prerequisites"
            if missing_bank_prereqs:
                msg = (
                    f"{rid}: roadmap prerequisite {', '.join(missing_bank_prereqs)} not in 55-topic bank; "
                    "omitted from earlier_resources_for_review_derived"
                )
                flagged_notes.append(msg)
                dq_note += f"; omitted non-bank prerequisite: {','.join(missing_bank_prereqs)}"
        else:
            same_stage_prev = [
                r["resource_id"]
                for r in ordered_resources[:idx_pos]
                if r["milestone_stage"] == stage and r["resource_id"] != rid
            ]
            if same_stage_prev:
                earlier = same_stage_prev[-2:]
            else:
                prev_stage_order = rec["stage_order"] - 1
                prev_stage_items = [
                    r["resource_id"]
                    for r in ordered_resources[:idx_pos]
                    if r["stage_order"] == prev_stage_order and r["resource_id"] != rid
                ]
                earlier = prev_stage_items[-1:] if prev_stage_items else []
            dq_note = "derived from learning order"
            if missing_bank_prereqs:
                msg = (
                    f"{rid}: roadmap prerequisite {', '.join(missing_bank_prereqs)} not in 55-topic bank; "
                    "fell back to learning order"
                )
                flagged_notes.append(msg)
                dq_note += f"; omitted non-bank prerequisite: {','.join(missing_bank_prereqs)}"

        earlier_str = ";".join(earlier)
        assert rid not in earlier, f"Self-reference in earlier_resources_for_review_derived for {rid}"

        file2_rows.append(
            {
                "resource_id": rid,
                "milestone_stage": stage,
                "stage_order": rec["stage_order"],
                "learning_order": rec["learning_order"],
                "resource_title": rec["resource_title"],
                "domain_sub_track": rec["domain_sub_track"],
                "domain_topic_id": rec["domain_topic_id"],
                "source_platform": meta["source_platform"],
                "est_hours": meta["est_hours"],
                "concepts_covered": meta["concepts_covered"],
                "n_questions": n_q,
                "n_easy": c_easy,
                "n_medium": c_med,
                "n_hard": c_hard,
                "pool_note": pool_note,
                "resource_type_from_roadmap": rm_type,
                "prerequisite_resource_ids": prereq_str,
                "roadmap_url": rm_url,
                "earlier_resources_for_review_derived": earlier_str,
                "data_quality_note": dq_note,
            }
        )

    assert len(file2_rows) == 55
    assert sum(r["n_questions"] for r in file2_rows) == 487
    file2_by_id = {r["resource_id"]: r for r in file2_rows}

    # 10. Build FILE 3: 03_domain_topics.csv
    file3_rows: list[dict[str, Any]] = []
    domain_by_id: dict[str, dict[str, Any]] = {}
    for dom in domain_order:
        did = domain_to_id[dom]
        fam_id, fam_name = domain_to_family[dom]
        dom_res = [r for r in ordered_resources if r["domain_sub_track"] == dom]
        stages_seen: list[str] = []
        for r in dom_res:
            if r["milestone_stage"] not in stages_seen:
                stages_seen.append(r["milestone_stage"])
        n_e = sum(file2_by_id[r["resource_id"]]["n_easy"] for r in dom_res)
        n_m = sum(file2_by_id[r["resource_id"]]["n_medium"] for r in dom_res)
        n_h = sum(file2_by_id[r["resource_id"]]["n_hard"] for r in dom_res)
        row = {
            "domain_topic_id": did,
            "domain_sub_track": dom,
            "family_id": fam_id,
            "family_name": fam_name,
            "stages_present": " | ".join(stages_seen),
            "resource_ids": ";".join(r["resource_id"] for r in dom_res),
            "n_resources": len(dom_res),
            "n_questions": n_e + n_m + n_h,
            "n_easy": n_e,
            "n_medium": n_m,
            "n_hard": n_h,
            "earliest_stage_order": min(r["stage_order"] for r in dom_res),
            "earliest_learning_order": min(r["learning_order"] for r in dom_res),
            "related_note": "",
        }
        file3_rows.append(row)
        domain_by_id[did] = row

    assert len(file3_rows) == 39
    assert sum(r["n_questions"] for r in file3_rows) == 487

    # 11. Build FILE 4: 04_related_domains.csv (symmetric, no self-pairs, no duplicates)
    pair_relations: dict[tuple[str, str], dict[str, Any]] = {}

    def add_symmetric_relation(
        d1: str, d2: str, rel_type: str, strength: str, reason: str
    ) -> None:
        if d1 == d2:
            return
        for a, b in ((d1, d2), (d2, d1)):
            key = (a, b)
            if key not in pair_relations:
                pair_relations[key] = {
                    "types": [rel_type],
                    "strength": strength,
                    "reasons": [reason],
                }
            else:
                entry = pair_relations[key]
                if rel_type not in entry["types"]:
                    entry["types"].append(rel_type)
                if strength == "STRONG":
                    entry["strength"] = "STRONG"
                if reason not in entry["reasons"]:
                    entry["reasons"].append(reason)

    # Same family -> STRONG
    for did_a in [r["domain_topic_id"] for r in file3_rows]:
        for did_b in [r["domain_topic_id"] for r in file3_rows]:
            if did_a >= did_b:
                continue
            da = domain_by_id[did_a]
            db = domain_by_id[did_b]
            if da["family_id"] == db["family_id"]:
                add_symmetric_relation(
                    did_a,
                    did_b,
                    "SAME_FAMILY",
                    "STRONG",
                    f"Both belong to {da['family_name']}",
                )

    # Cross-family relations
    fam_name_by_id = {fid: fname for fid, fname, _ in DOMAIN_FAMILIES}
    for f1, f2, strength in CROSS_FAMILY_RELATIONS:
        d_f1 = [r["domain_topic_id"] for r in file3_rows if r["family_id"] == f1]
        d_f2 = [r["domain_topic_id"] for r in file3_rows if r["family_id"] == f2]
        reason = f"Related families: {fam_name_by_id[f1]} and {fam_name_by_id[f2]}"
        assert len(reason.split()) <= 12, f"Reason exceeds 12 words: {reason}"
        for did_a in d_f1:
            for did_b in d_f2:
                add_symmetric_relation(did_a, did_b, "CROSS_FAMILY", strength, reason)

    # Roadmap prerequisite relations (if roadmap workbook is present)
    if roadmap_xlsx:
        for r2 in file2_rows:
            rid = r2["resource_id"]
            did_a = r2["domain_topic_id"]
            prereqs = [p for p in r2["prerequisite_resource_ids"].split(";") if p and p in res_by_id]
            for pid in prereqs:
                did_b = res_by_id[pid]["domain_topic_id"]
                if did_a != did_b:
                    reason = "Prerequisite link between domains in the roadmap"
                    add_symmetric_relation(did_a, did_b, "ROADMAP_PREREQUISITE", "STRONG", reason)

    file4_rows: list[dict[str, Any]] = []
    for (did_a, did_b) in sorted(pair_relations.keys()):
        entry = pair_relations[(did_a, did_b)]
        # Keep deterministic ordering of relation types
        type_order = {"SAME_FAMILY": 0, "CROSS_FAMILY": 1, "ROADMAP_PREREQUISITE": 2}
        types_sorted = sorted(entry["types"], key=lambda t: type_order.get(t, 99))
        # Pick primary reason matching the strongest / highest-priority relation; keep <= 12 words
        if "SAME_FAMILY" in types_sorted:
            reason = f"Both belong to {domain_by_id[did_a]['family_name']}"
        elif "ROADMAP_PREREQUISITE" in types_sorted and entry["strength"] == "STRONG":
            reason = "Direct prerequisite link in the roadmap"
            if "CROSS_FAMILY" in types_sorted:
                reason = "Prerequisite link across related families"
        else:
            fa = domain_by_id[did_a]["family_name"]
            fb = domain_by_id[did_b]["family_name"]
            if did_a < did_b:
                reason = f"Related families: {fa} and {fb}"
            else:
                reason = f"Related families: {fb} and {fa}"
        assert len(reason.split()) <= 12, f"Reason too long ({len(reason.split())} words): {reason}"
        file4_rows.append(
            {
                "domain_topic_id": did_a,
                "related_domain_topic_id": did_b,
                "domain_sub_track": domain_by_id[did_a]["domain_sub_track"],
                "related_domain_sub_track": domain_by_id[did_b]["domain_sub_track"],
                "relation_type": "; ".join(types_sorted),
                "relation_strength": entry["strength"],
                "reason_short": reason,
            }
        )

    # Assert symmetry and no duplicates
    pair_map = {(r["domain_topic_id"], r["related_domain_topic_id"]): r for r in file4_rows}
    assert len(pair_map) == len(file4_rows), "Duplicate pairs in File 4"
    for (a, b), r_ab in pair_map.items():
        assert a != b, f"Self-pair found: {a}"
        assert (b, a) in pair_map, f"Missing reverse pair for {(a, b)}"
        r_ba = pair_map[(b, a)]
        assert r_ab["relation_type"] == r_ba["relation_type"], f"Asymmetric relation_type for {(a, b)}"
        assert r_ab["relation_strength"] == r_ba["relation_strength"], f"Asymmetric strength for {(a, b)}"

    # 12. Build FILE 5: 05_quiz_checkpoints.csv (55 RESOURCE_QUIZ + 6 PHASE_REVIEW_QUIZ)
    file5_rows: list[dict[str, Any]] = []
    for r2 in file2_rows:
        rid = r2["resource_id"]
        file5_rows.append(
            {
                "checkpoint_id": f"QZ-{rid}",
                "checkpoint_type": "RESOURCE_QUIZ",
                "trigger": f"completion of resource {rid}",
                "milestone_stage": r2["milestone_stage"],
                "stage_order": r2["stage_order"],
                "resource_id": rid,
                "resource_title": r2["resource_title"],
                "question_selection": CHECKPOINT_CONSTANTS["resource_question_selection"],
                "num_questions": r2["n_questions"],
                "level_mix_easy": r2["n_easy"],
                "level_mix_medium": r2["n_medium"],
                "level_mix_hard": r2["n_hard"],
                "proceed_min_pct": CHECKPOINT_CONSTANTS["proceed_min_pct"],
                "revise_band_min_pct": CHECKPOINT_CONSTANTS["revise_band_min_pct"],
                "status_if_ge_80": CHECKPOINT_CONSTANTS["status_if_ge_80"],
                "status_if_60_to_79": CHECKPOINT_CONSTANTS["status_if_60_to_79"],
                "status_if_lt_60": CHECKPOINT_CONSTANTS["status_if_lt_60"],
                "earlier_resources_for_review": r2["earlier_resources_for_review_derived"],
                "stage_resources_covered": "",
                "sufficient_questions": "TRUE",
            }
        )

    for stage, s_order in sorted(STAGE_ORDER.items(), key=lambda kv: kv[1]):
        st_res = stage_resources_map[stage]
        st_ids = [r["resource_id"] for r in st_res]
        total_st_q = sum(file2_by_id[rid]["n_questions"] for rid in st_ids)
        st_ids_str = ";".join(st_ids)
        file5_rows.append(
            {
                "checkpoint_id": f"QZ-STAGE-{s_order}",
                "checkpoint_type": "PHASE_REVIEW_QUIZ",
                "trigger": f"completion of all resources of stage {stage}",
                "milestone_stage": stage,
                "stage_order": s_order,
                "resource_id": "",
                "resource_title": "",
                "question_selection": CHECKPOINT_CONSTANTS["stage_question_selection"],
                "num_questions": CHECKPOINT_CONSTANTS["stage_num_questions"],
                "level_mix_easy": CHECKPOINT_CONSTANTS["stage_level_mix_easy"],
                "level_mix_medium": CHECKPOINT_CONSTANTS["stage_level_mix_medium"],
                "level_mix_hard": CHECKPOINT_CONSTANTS["stage_level_mix_hard"],
                "proceed_min_pct": CHECKPOINT_CONSTANTS["proceed_min_pct"],
                "revise_band_min_pct": CHECKPOINT_CONSTANTS["revise_band_min_pct"],
                "status_if_ge_80": CHECKPOINT_CONSTANTS["status_if_ge_80"],
                "status_if_60_to_79": CHECKPOINT_CONSTANTS["status_if_60_to_79"],
                "status_if_lt_60": CHECKPOINT_CONSTANTS["status_if_lt_60"],
                "earlier_resources_for_review": st_ids_str,
                "stage_resources_covered": st_ids_str,
                "sufficient_questions": "TRUE" if total_st_q >= 15 else "FALSE",
            }
        )

    assert len(file5_rows) == 61, f"Expected 61 checkpoints, got {len(file5_rows)}"

    # 13. Build FILE 6: 06_quiz_rules.csv
    file6_rows = build_quiz_rules(longest_count=longest_count, total_questions=len(file1_rows))
    expected_rule_ids = {
        "G01", "G02", "G03", "G04",
        "T01", "T02", "T03", "T04",
        "D01", "D02", "D03", "D04", "D05", "D06", "D07", "D08", "D09",
        "S01", "S02", "S03", "S04",
        "P01", "P02", "P03", "P04",
        "L01", "L02", "L03",
    }
    assert {r["rule_id"] for r in file6_rows} >= expected_rule_ids
    check_d02_arithmetic()
    print("VALIDATION OK: D02 arithmetic check passed for n = 1..11 (declared-topic questions >= n).")

    # 14. Write CSV outputs
    f1_cols = [
        "question_uid", "resource_id", "milestone_stage", "stage_order", "resource_title",
        "domain_sub_track", "domain_topic_id", "q_number", "level", "level_num_derived",
        "question", "option_a", "option_b", "option_c", "option_d", "correct_letter",
        "correct_option_text", "explanation", "correct_option_is_longest", "source_type",
        "data_quality_note",
    ]
    f2_cols = [
        "resource_id", "milestone_stage", "stage_order", "learning_order", "resource_title",
        "domain_sub_track", "domain_topic_id", "source_platform", "est_hours",
        "concepts_covered", "n_questions", "n_easy", "n_medium", "n_hard", "pool_note",
        "resource_type_from_roadmap", "prerequisite_resource_ids", "roadmap_url",
        "earlier_resources_for_review_derived", "data_quality_note",
    ]
    f3_cols = [
        "domain_topic_id", "domain_sub_track", "family_id", "family_name", "stages_present",
        "resource_ids", "n_resources", "n_questions", "n_easy", "n_medium", "n_hard",
        "earliest_stage_order", "earliest_learning_order", "related_note",
    ]
    f4_cols = [
        "domain_topic_id", "related_domain_topic_id", "domain_sub_track",
        "related_domain_sub_track", "relation_type", "relation_strength", "reason_short",
    ]
    f5_cols = [
        "checkpoint_id", "checkpoint_type", "trigger", "milestone_stage", "stage_order",
        "resource_id", "resource_title", "question_selection", "num_questions",
        "level_mix_easy", "level_mix_medium", "level_mix_hard", "proceed_min_pct",
        "revise_band_min_pct", "status_if_ge_80", "status_if_60_to_79", "status_if_lt_60",
        "earlier_resources_for_review", "stage_resources_covered", "sufficient_questions",
    ]
    f6_cols = [
        "rule_id", "scenario", "rule_name", "parameter", "value", "description", "source_type",
    ]

    out_specs = [
        ("01_quiz_questions.csv", f1_cols, file1_rows),
        ("02_topics_resources.csv", f2_cols, file2_rows),
        ("03_domain_topics.csv", f3_cols, file3_rows),
        ("04_related_domains.csv", f4_cols, file4_rows),
        ("05_quiz_checkpoints.csv", f5_cols, file5_rows),
        ("06_quiz_rules.csv", f6_cols, file6_rows),
    ]
    for fname, cols, rows in out_specs:
        write_csv(os.path.join(out_dir, fname), cols, rows)

    # 15. Re-read source and compare every 'exact' column in generated CSVs
    wb_verify = openpyxl.load_workbook(quiz_xlsx, data_only=False)
    ws_aq_v = wb_verify["All_Questions"]
    src_by_key: dict[tuple[str, int], dict[str, str]] = {}
    for row_num in range(2, ws_aq_v.max_row + 1):
        rid = cell_text(ws_aq_v.cell(row_num, 1).value)
        if not rid:
            continue
        qn = int(ws_aq_v.cell(row_num, 4).value)
        src_by_key[(rid, qn)] = {
            "milestone_stage": cell_text(ws_aq_v.cell(row_num, 2).value),
            "resource_title": cell_text(ws_aq_v.cell(row_num, 3).value),
            "level": cell_text(ws_aq_v.cell(row_num, 5).value),
            "question": cell_text(ws_aq_v.cell(row_num, 6).value),
            "option_a": cell_text(ws_aq_v.cell(row_num, 7).value),
            "option_b": cell_text(ws_aq_v.cell(row_num, 8).value),
            "option_c": cell_text(ws_aq_v.cell(row_num, 9).value),
            "option_d": cell_text(ws_aq_v.cell(row_num, 10).value),
            "correct_letter": cell_text(ws_aq_v.cell(row_num, 11).value),
            "explanation": cell_text(ws_aq_v.cell(row_num, 12).value),
        }

    with open(os.path.join(out_dir, "01_quiz_questions.csv"), "r", encoding="utf-8-sig", newline="") as fh:
        csv_q_rows = list(csv.DictReader(fh))
    assert len(csv_q_rows) == 487
    for crow in csv_q_rows:
        srow = src_by_key[(crow["resource_id"], int(crow["q_number"]))]
        for col, expected_val in srow.items():
            assert crow[col] == expected_val, (
                f"Exact comparison failed for {crow['question_uid']} col={col}: {crow[col]!r} != {expected_val!r}"
            )
    print("VALIDATION OK: Re-read source workbook and verified all exact columns across 487 CSV rows.")

    # 16. Print summary statistics & previews
    print("\n=== SUMMARY ===")
    print(f"File 1 rows: {len(file1_rows)}")
    print(f"Counts by level: Easy={level_counts['Easy']}, Medium={level_counts['Medium']}, Hard={level_counts['Hard']}")
    print(
        "Correct-letter distribution: "
        + ", ".join(f"{k}={letter_counts[k]}" for k in ("A", "B", "C", "D"))
    )
    print(
        f"Correct option strictly longest: {longest_count}/{len(file1_rows)} "
        f"({longest_count / len(file1_rows) * 100:.1f}%)"
    )

    dist_summary = Counter(
        (r["n_easy"], r["n_medium"], r["n_hard"]) for r in file2_rows
    )
    print("\nPer-topic level distribution:")
    for (e, m, h), cnt in sorted(dist_summary.items()):
        print(f"  {e} Easy / {m} Medium / {h} Hard: {cnt} topics")

    only_one_hard = [r["resource_id"] for r in file2_rows if r["n_hard"] == 1]
    print(f"Topics with only 1 Hard question ({len(only_one_hard)}): {', '.join(only_one_hard)}")

    print(f"\nFile 2 rows: {len(file2_rows)}, sum(n_questions)={sum(r['n_questions'] for r in file2_rows)}")
    print(f"File 3 rows: {len(file3_rows)}, sum(n_questions)={sum(r['n_questions'] for r in file3_rows)}")
    print(f"File 4 rows: {len(file4_rows)} (symmetric, no duplicates, no self-pairs)")
    print(f"File 5 rows: {len(file5_rows)} (55 RESOURCE_QUIZ + 6 PHASE_REVIEW_QUIZ)")
    print(f"File 6 rows: {len(file6_rows)}")

    print("\n=== FIRST 3 ROWS OF EACH CSV ===")
    for fname, _, _ in out_specs:
        fpath = os.path.join(out_dir, fname)
        print(f"\n--- {fname} ---")
        with open(fpath, "r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.reader(fh)
            for i, r in enumerate(reader):
                if i > 3:
                    break
                print(f"  [{i}] {r}")

    print("\n=== FLAGGED ITEMS ===")
    if flagged_notes:
        for note in flagged_notes:
            print(f"  - {note}")
    else:
        print("  None")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build AI/ML quiz knowledge base CSVs.")
    parser.add_argument("--output-dir", default=None, help="Output directory (defaults to aiml/data)")
    args = parser.parse_args()
    main(output_dir=args.output_dir)
