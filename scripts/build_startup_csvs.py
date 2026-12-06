"""Deterministic builder for Startup career-track curriculum CSVs from data/source/startup/startup_roadmap_playlists.xlsx.

Single playlist per step (stored with internal tier 'A'). No LLM calls.
"""
from __future__ import annotations

import csv
import os
import sys
from typing import Any, Dict, List

import openpyxl

sys.path.insert(0, os.path.abspath("."))

XLSX_PATH = os.path.join("data", "source", "startup", "startup_roadmap_playlists.xlsx")
OUT_DIR = os.path.join("startup", "output", "curriculum")
HOURS_PER_STEP = 15.0

STARTUP_PHASES = [
    ("STARTUP-PH1", 1, "Ideation, Discovery & Business Model", "Validate founder fit, problem discovery, market sizing, and business model.", (1, 4), ["SKILL_STARTUP_CUSTOMER_DISCOVERY", "SKILL_STARTUP_BUSINESS_MODEL"]),
    ("STARTUP-PH2", 2, "MVP & Product Execution", "Build and ship an MVP with technical depth and early user feedback.", (5, 8), ["SKILL_STARTUP_MVP_BUILD", "SKILL_STARTUP_TECH_DEPTH"]),
    ("STARTUP-PH3", 3, "Launch, GTM & Product Metrics", "Acquire early users, run GTM/sales, and track retention and analytics.", (9, 12), ["SKILL_STARTUP_GTM_SALES", "SKILL_STARTUP_PRODUCT_ANALYTICS"]),
    ("STARTUP-PH4", 4, "Unit Economics, Legal & Team", "Master unit economics, company formation/IP compliance, and team execution.", (13, 15), ["SKILL_STARTUP_UNIT_ECONOMICS_FINANCE", "SKILL_STARTUP_IP_LEGAL_COMPLIANCE", "SKILL_STARTUP_TEAM_EXECUTION"]),
    ("STARTUP-PH5", 5, "Fundraising, Pitch & Ecosystem", "Prepare pitch decks, fundraising strategy, and leverage startup ecosystem schemes.", (16, 18), ["SKILL_STARTUP_PITCH_FUNDRAISING", "SKILL_STARTUP_ECOSYSTEM_SCHEMES"]),
]


def _phase_for_step(step_num: int) -> tuple:
    for ph in STARTUP_PHASES:
        lo, hi = ph[4]
        if lo <= step_num <= hi:
            return ph
    raise ValueError(f"Step {step_num} out of Startup phase range 1..18")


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

    playlists: Dict[int, Dict[str, str]] = {}
    for row in wb["Playlists"].iter_rows(min_row=2, values_only=False):
        st_c, sk_c, title_c, creator_c, link_c, ltype_c, notes_c = row[:7]
        if st_c.value is None:
            continue
        sn = int(st_c.value)
        url = (link_c.hyperlink.target if link_c.hyperlink else link_c.value) or ""
        url = str(url).strip()
        if not url:
            raise ValueError(f"Startup Step {sn} playlist has empty URL")
        if sn in playlists:
            raise ValueError(f"Duplicate playlist for Startup Step {sn}")
        playlists[sn] = {
            "step_number": sn,
            "skill": str(sk_c.value or roadmap_rows[sn]["skill"]).strip(),
            "title": str(title_c.value or "").strip(),
            "creator": str(creator_c.value or "user-provided").strip(),
            "url": url,
            "link_type": str(ltype_c.value or "").strip(),
            "notes": str(notes_c.value or "").strip(),
        }

    assert set(roadmap_rows.keys()) == set(range(1, 19)), f"Expected 18 steps, got {sorted(roadmap_rows.keys())}"
    assert set(playlists.keys()) == set(range(1, 19)), f"Expected 18 playlists, got {sorted(playlists.keys())}"

    overview_rows, content_rows, skills_rows, summary_rows, cp_rows = [], [], [], [], []
    seen_rids = set()

    for ph_id, ph_order, ph_name, ph_obj, (lo, hi), _ in STARTUP_PHASES:
        n_steps = hi - lo + 1
        ph_hours = round(n_steps * HOURS_PER_STEP, 1)
        overview_rows.append({
            "phase_id": ph_id,
            "phase_order": ph_order,
            "phase_name": ph_name,
            "objective": ph_obj,
            "outcome": f"Complete Startup Steps {lo}-{hi} and real-world founder checkpoints.",
            "est_hours": ph_hours,
            "hours_basis": "design_default",
        })
        summary_rows.append({
            "phase_id": ph_id,
            "total_module_hours": ph_hours,
            "pass_threshold_pct": 70.0,
            "checkpoint_text": f"Complete Startup Steps {lo}-{hi} founder checkpoints.",
        })

    for sn in range(1, 19):
        ph_id, _, _, _, _, _ = _phase_for_step(sn)
        rm = roadmap_rows[sn]
        pl = playlists[sn]
        rid = f"STARTUP-R{sn:02d}A"
        assert rid not in seen_rids
        seen_rids.add(rid)

        content_rows.append({
            "step_number": sn,
            "phase_id": ph_id,
            "topic_skill": rm["skill"],
            "what_to_learn": rm["what_to_cover"],
            "tier": "A",
            "tier_meaning": "Standard",
            "resource_title": pl["title"],
            "creator": pl["creator"],
            "url": pl["url"],
            "link_type": pl["link_type"],
            "link_verified": "TRUE",
            "source": "user-provided",
            "usage_guidance": pl["notes"] or rm["what_to_cover"],
        })
        skills_rows.append({
            "skill_id": f"STARTUP-S{sn:02d}",
            "step_number": sn,
            "phase_id": ph_id,
            "skill_name": rm["skill"],
        })
        cp_rows.append({
            "phase_id": ph_id,
            "step_number": sn,
            "topic_skill": rm["skill"],
            "checkpoint_type": "FOUNDER_CHECKPOINT",
            "checkpoint_text": rm["checkpoint"],
            "passing_criteria_summary": "Complete real-world founder checkpoint",
        })

    _write_csv(os.path.join(OUT_DIR, "01_startup_roadmap_overview.csv"),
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
    for sn in range(1, 19):
        print(f"{sn:02d} | {roadmap_rows[sn]['skill']} | {HOURS_PER_STEP:.1f} | 1")


if __name__ == "__main__":
    main()
