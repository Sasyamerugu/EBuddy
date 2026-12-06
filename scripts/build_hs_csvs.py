"""Deterministic builder for Higher Studies (EE & MME) curriculum CSVs.

Reads data/source/higher_studies_{ee,mme}/roadmap_playlists.xlsx and writes
hs_{ee,mme}/output/curriculum/*.csv using all three tiers (A, B, C). No LLM calls.
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
from typing import Any, Dict, List

import openpyxl

sys.path.insert(0, os.path.abspath("."))

HOURS_PER_STEP = 6.0

TRACK_CONFIGS: Dict[str, Dict[str, Any]] = {
    "hs_ee": {
        "xlsx": os.path.join("data", "source", "higher_studies_ee", "roadmap_playlists.xlsx"),
        "out_dir": os.path.join("hs_ee", "output", "curriculum"),
        "prefix": "HS_EE",
        "n_steps": 14,
        "phases": [
            ("HS_EE-PH1", 1, "Circuits & Network Foundations",
             "Master DC circuits, AC three-phase systems, and network theorems.", (1, 3)),
            ("HS_EE-PH2", 2, "Electromagnetics & Electrical Machines",
             "Build depth in electromagnetic fields, transformers, DC machines, and AC machines.", (4, 7)),
            ("HS_EE-PH3", 3, "Electronics, Signals & Control",
             "Cover analog/digital electronics, signals and systems, and control systems.", (8, 11)),
            ("HS_EE-PH4", 4, "Power Systems, Power Electronics & Measurements",
             "Master power systems, power electronics and drives, and instrumentation.", (12, 14)),
        ],
    },
    "hs_mme": {
        "xlsx": os.path.join("data", "source", "higher_studies_mme", "roadmap_playlists.xlsx"),
        "out_dir": os.path.join("hs_mme", "output", "curriculum"),
        "prefix": "HS_MME",
        "n_steps": 13,
        "phases": [
            ("HS_MME-PH1", 1, "Structure, Thermodynamics & Kinetics",
             "Master crystal structure, materials thermodynamics, and diffusion kinetics.", (1, 3)),
            ("HS_MME-PH2", 2, "Phase Diagrams, Transformations & Mechanical Behaviour",
             "Cover phase diagrams, heat treatment, and mechanical behaviour of materials.", (4, 6)),
            ("HS_MME-PH3", 3, "Extractive Metallurgy & Corrosion",
             "Build depth in ironmaking, steelmaking, non-ferrous extraction, and corrosion.", (7, 10)),
            ("HS_MME-PH4", 4, "Manufacturing Processing & Characterisation",
             "Master casting, welding metallurgy, and materials characterisation.", (11, 13)),
        ],
    },
}


def _phase_for_step(track_id: str, step_num: int) -> tuple:
    for ph in TRACK_CONFIGS[track_id]["phases"]:
        lo, hi = ph[4]
        if lo <= step_num <= hi:
            return ph
    raise ValueError(f"Step {step_num} out of range for {track_id}")


def _write_csv(path: str, fieldnames: List[str], rows: List[Dict[str, Any]]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def build_track(track_id: str) -> None:
    cfg = TRACK_CONFIGS[track_id]
    wb = openpyxl.load_workbook(cfg["xlsx"], data_only=True)
    n_steps = cfg["n_steps"]
    prefix = cfg["prefix"]
    out_dir = cfg["out_dir"]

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

    playlists: Dict[tuple[int, str], Dict[str, Any]] = {}
    for row in wb["Playlists"].iter_rows(min_row=2, values_only=False):
        st_c, sk_c, tier_c, title_c, creator_c, link_c, ltype_c, notes_c = row[:8]
        if st_c.value is None:
            continue
        sn = int(st_c.value)
        tier_raw = str(tier_c.value or "").strip()
        tier = tier_raw[:1].upper()
        if tier not in ("A", "B", "C"):
            raise ValueError(f"{track_id} Step {sn} unexpected tier: {tier_raw!r}")
        tier_meaning = tier_raw.split(" - ", 1)[1].strip() if " - " in tier_raw else tier_raw
        url = (link_c.hyperlink.target if link_c.hyperlink else link_c.value) or ""
        url = str(url).strip()
        if not url:
            raise ValueError(f"{track_id} Step {sn} Tier {tier} has empty URL")
        if (sn, tier) in playlists:
            raise ValueError(f"Duplicate playlist for {track_id} Step {sn} Tier {tier}")
        playlists[(sn, tier)] = {
            "step_number": sn,
            "skill": str(sk_c.value or roadmap_rows[sn]["skill"]).strip(),
            "tier": tier,
            "tier_meaning": tier_meaning,
            "title": str(title_c.value or "").strip(),
            "creator": str(creator_c.value or "user-provided").strip(),
            "url": url,
            "link_type": str(ltype_c.value or "").strip(),
            "notes": str(notes_c.value or "").strip(),
        }

    assert set(roadmap_rows.keys()) == set(range(1, n_steps + 1)), f"Expected {n_steps} steps"
    incomplete = []
    for sn in range(1, n_steps + 1):
        missing = [t for t in ("A", "B", "C") if (sn, t) not in playlists]
        if missing:
            incomplete.append((sn, missing))
    if incomplete:
        raise ValueError(f"Incomplete A/B/C playlists for {track_id}: {incomplete}")

    overview_rows, content_rows, skills_rows, summary_rows, cp_rows = [], [], [], [], []
    seen_rids = set()

    for ph_id, ph_order, ph_name, ph_obj, (lo, hi) in cfg["phases"]:
        n_ph_steps = hi - lo + 1
        ph_hours = round(n_ph_steps * HOURS_PER_STEP, 1)
        overview_rows.append({
            "phase_id": ph_id,
            "phase_order": ph_order,
            "phase_name": ph_name,
            "objective": ph_obj,
            "outcome": f"Complete {prefix} Steps {lo}-{hi} and pass step MCQ checkpoints.",
            "est_hours": ph_hours,
            "hours_basis": "design_default",
        })
        summary_rows.append({
            "phase_id": ph_id,
            "total_module_hours": ph_hours,
            "pass_threshold_pct": 70.0,
            "checkpoint_text": f"Complete Steps {lo}-{hi} and score >= 70% on step MCQ checkpoints.",
        })

    for sn in range(1, n_steps + 1):
        ph_id = _phase_for_step(track_id, sn)[0]
        rm = roadmap_rows[sn]
        for tier in ("A", "B", "C"):
            pl = playlists[(sn, tier)]
            rid = f"{prefix}-R{sn:02d}{tier}"
            assert rid not in seen_rids, f"Duplicate resource id {rid}"
            seen_rids.add(rid)
            content_rows.append({
                "step_number": sn,
                "phase_id": ph_id,
                "topic_skill": rm["skill"],
                "what_to_learn": rm["what_to_cover"],
                "tier": tier,
                "tier_meaning": pl["tier_meaning"],
                "resource_title": pl["title"],
                "creator": pl["creator"],
                "url": pl["url"],
                "link_type": pl["link_type"],
                "link_verified": "TRUE",
                "source": "user-provided",
                "usage_guidance": pl["notes"] or rm["what_to_cover"],
            })
        skills_rows.append({
            "skill_id": f"{prefix}-S{sn:02d}",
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

    _write_csv(os.path.join(out_dir, f"01_{track_id}_roadmap_overview.csv"),
               ["phase_id", "phase_order", "phase_name", "objective", "outcome", "est_hours", "hours_basis"], overview_rows)
    _write_csv(os.path.join(out_dir, "02_phase_learning_content.csv"),
               ["step_number", "phase_id", "topic_skill", "what_to_learn", "tier", "tier_meaning",
                "resource_title", "creator", "url", "link_type", "link_verified", "source", "usage_guidance"], content_rows)
    _write_csv(os.path.join(out_dir, "03_skills_catalog.csv"),
               ["skill_id", "step_number", "phase_id", "skill_name"], skills_rows)
    _write_csv(os.path.join(out_dir, "04_phase_summary_readiness_checkpoints.csv"),
               ["phase_id", "total_module_hours", "pass_threshold_pct", "checkpoint_text"], summary_rows)
    _write_csv(os.path.join(out_dir, "10_topic_checkpoints.csv"),
               ["phase_id", "step_number", "topic_skill", "checkpoint_type", "checkpoint_text", "passing_criteria_summary"], cp_rows)

    print(f"=== {track_id} ({n_steps} steps, {len(content_rows)} resources) ===")
    print("Step | Title | Hours | A | B | C")
    for sn in range(1, n_steps + 1):
        print(f"{sn:02d} | {roadmap_rows[sn]['skill']} | {HOURS_PER_STEP:.1f} | 1 | 1 | 1")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--track", choices=["hs_ee", "hs_mme", "all"], default="hs_ee")
    args = parser.parse_args()
    targets = ["hs_ee", "hs_mme"] if args.track == "all" else [args.track]
    for tid in targets:
        build_track(tid)


if __name__ == "__main__":
    main()
