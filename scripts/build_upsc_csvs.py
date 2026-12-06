"""Deterministic builder for UPSC career-track curriculum CSVs from data/source/upsc/upsc_roadmap_playlists.xlsx.

Uses ONLY Tier 'A' playlists (ignores B and C). No LLM calls.
"""
from __future__ import annotations

import csv
import os
import sys
from typing import Any, Dict, List

import openpyxl

sys.path.insert(0, os.path.abspath("."))

XLSX_PATH = os.path.join("data", "source", "upsc", "upsc_roadmap_playlists.xlsx")
OUT_DIR = os.path.join("upsc", "output", "curriculum")
HOURS_PER_STEP = 15.0

# 5 phases × 4 steps = 20 steps, aligned to canonical SKILL_UPSC_* skills
UPSC_PHASES = [
    ("UPSC-PH1", 1, "Foundations & Indian History", "Build exam strategy and master Ancient, Medieval, and Modern India.", (1, 4), ["SKILL_UPSC_GS1_HISTORY_CULTURE", "SKILL_UPSC_PRELIMS_TESTCRAFT"]),
    ("UPSC-PH2", 2, "Art, Culture, Polity & Governance", "Cover Art & Culture and the Constitution, Union & State Governance.", (5, 8), ["SKILL_UPSC_GS1_HISTORY_CULTURE", "SKILL_UPSC_GS2_POLITY_GOVERNANCE_IR"]),
    ("UPSC-PH3", 3, "Geography & Economy Foundations", "Master Indian/World Geography and Economy fundamentals.", (9, 12), ["SKILL_UPSC_GS1_GEOGRAPHY_SOCIETY", "SKILL_UPSC_GS3_ECONOMY"]),
    ("UPSC-PH4", 4, "Economy Sectors, Environment, Sci-Tech & IR", "Cover Agriculture/Trade, Environment, Science & Tech, and Governance & IR.", (13, 16), ["SKILL_UPSC_GS3_ECONOMY", "SKILL_UPSC_GS3_STI_ENV_SECURITY", "SKILL_UPSC_GS2_POLITY_GOVERNANCE_IR"]),
    ("UPSC-PH5", 5, "Ethics, CSAT, International Orgs & Essay", "Complete GS4 Ethics, CSAT Aptitude, International Organisations, and Essay Writing.", (17, 20), ["SKILL_UPSC_GS4_ETHICS_CASES", "SKILL_UPSC_CSAT", "SKILL_UPSC_ESSAY", "SKILL_UPSC_ANSWER_WRITING"]),
]


def _phase_for_step(step_num: int) -> tuple:
    for ph in UPSC_PHASES:
        lo, hi = ph[4]
        if lo <= step_num <= hi:
            return ph
    raise ValueError(f"Step {step_num} out of UPSC phase range 1..20")


def _write_csv(path: str, fieldnames: List[str], rows: List[Dict[str, Any]]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    wb = openpyxl.load_workbook(XLSX_PATH, data_only=True)
    roadmap_rows: Dict[int, Dict[str, str]] = {}
    for row in wb["Roadmap"].iter_rows(min_row=2, values_only=True):
        if row[0] is None:
            continue
        sn = int(row[0])
        roadmap_rows[sn] = {
            "skill": str(row[1] or "").strip(),
            "what_to_cover": str(row[2] or "").strip(),
            "checkpoint": str(row[3] or "").strip(),
        }

    # Tier A playlists ONLY (ignore B and C completely)
    a_playlists: Dict[int, Dict[str, str]] = {}
    for row in wb["Playlists"].iter_rows(min_row=2, values_only=False):
        st_c, sk_c, tier_c, purp_c, title_c, creator_c, link_c, ltype_c, notes_c = row[:9]
        if st_c.value is None:
            continue
        tier = str(tier_c.value or "").strip().upper()
        if tier != "A":
            continue
        sn = int(st_c.value)
        url = (link_c.hyperlink.target if link_c.hyperlink else link_c.value) or ""
        url = str(url).strip()
        if not url:
            raise ValueError(f"UPSC Step {sn} Tier A playlist has empty URL")
        if sn in a_playlists:
            raise ValueError(f"Duplicate Tier A playlist for UPSC Step {sn}")
        a_playlists[sn] = {
            "step_number": sn,
            "skill": str(sk_c.value or roadmap_rows[sn]["skill"]).strip(),
            "purpose": str(purp_c.value or "Standard intro").strip(),
            "title": str(title_c.value or "").strip(),
            "creator": str(creator_c.value or "user-provided").strip(),
            "url": url,
            "link_type": str(ltype_c.value or "").strip(),
            "notes": str(notes_c.value or "").strip(),
        }

    assert set(roadmap_rows.keys()) == set(range(1, 21)), f"Expected 20 steps, got {sorted(roadmap_rows.keys())}"
    assert set(a_playlists.keys()) == set(range(1, 21)), f"Expected 20 Tier A playlists, got {sorted(a_playlists.keys())}"

    overview_rows, content_rows, skills_rows, summary_rows, cp_rows = [], [], [], [], []
    seen_rids = set()

    for ph_id, ph_order, ph_name, ph_obj, (lo, hi), _ in UPSC_PHASES:
        n_steps = hi - lo + 1
        ph_hours = round(n_steps * HOURS_PER_STEP, 1)
        overview_rows.append({
            "phase_id": ph_id,
            "phase_order": ph_order,
            "phase_name": ph_name,
            "objective": ph_obj,
            "outcome": f"Complete UPSC Steps {lo}-{hi} and pass step MCQ checkpoints.",
            "est_hours": ph_hours,
            "hours_basis": "design_default",
        })
        summary_rows.append({
            "phase_id": ph_id,
            "total_module_hours": ph_hours,
            "pass_threshold_pct": 70.0,
            "checkpoint_text": f"Complete Steps {lo}-{hi} and score >= 70% on step MCQ checkpoints.",
        })

    for sn in range(1, 21):
        ph_id, _, _, _, _, _ = _phase_for_step(sn)
        rm = roadmap_rows[sn]
        pl = a_playlists[sn]
        rid = f"UPSC-R{sn:02d}A"
        assert rid not in seen_rids
        seen_rids.add(rid)

        content_rows.append({
            "step_number": sn,
            "phase_id": ph_id,
            "topic_skill": rm["skill"],
            "what_to_learn": rm["what_to_cover"],
            "tier": "A",
            "tier_meaning": "Standard intro",
            "resource_title": pl["title"],
            "creator": pl["creator"],
            "url": pl["url"],
            "link_type": pl["link_type"],
            "link_verified": "TRUE",
            "source": "user-provided",
            "usage_guidance": pl["notes"] or rm["what_to_cover"],
        })
        skills_rows.append({
            "skill_id": f"UPSC-S{sn:02d}",
            "step_number": sn,
            "phase_id": ph_id,
            "skill_name": rm["skill"],
        })
        cp_rows.append({
            "phase_id": ph_id,
            "step_number": sn,
            "topic_skill": rm["skill"],
            "checkpoint_type": "STEP_MCQ_QUIZ",
            "checkpoint_text": rm["checkpoint"],
            "passing_criteria_summary": ">= 70% on step MCQ quiz",
        })

    _write_csv(os.path.join(OUT_DIR, "01_upsc_roadmap_overview.csv"),
               ["phase_id", "phase_order", "phase_name", "objective", "outcome", "est_hours", "hours_basis"], overview_rows)
    _write_csv(os.path.join(OUT_DIR, "02_phase_learning_content.csv"),
               ["step_number", "phase_id", "topic_skill", "what_to_learn", "tier", "tier_meaning",
                "resource_title", "creator", "url", "link_type", "link_verified", "source", "usage_guidance"], content_rows)
    _write_csv(os.path.join(OUT_DIR, "03_skills_catalog.csv"),
               ["skill_id", "step_number", "phase_id", "skill_name"], skills_rows)
    _write_csv(os.path.join(OUT_DIR, "04_phase_summary_readiness_checkpoints.csv"),
               ["phase_id", "total_module_hours", "pass_threshold_pct", "checkpoint_text"], summary_rows)
    _write_csv(os.path.join(OUT_DIR, "10_topic_checkpoints.csv"),
               ["phase_id", "step_number", "topic_skill", "checkpoint_type", "checkpoint_text", "passing_criteria_summary"], cp_rows)

    print("Step | Title | Hours | Resource Count")
    for sn in range(1, 21):
        print(f"{sn:02d} | {roadmap_rows[sn]['skill']} | {HOURS_PER_STEP:.1f} | 1")


if __name__ == "__main__":
    main()
