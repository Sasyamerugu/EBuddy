"""Knowledge Base loaders and slot mapping utilities for EBuddy Recommender.

Loads and caches seed KB data (CSV/JSON) and branch curriculum semester tables.
"""

import json
import logging
import re
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

logger = logging.getLogger("ebuddy.recommender.kb")

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
SEED_KB_DIR = DATA_DIR / "seed" / "kb"
RAW_DATA_DIR = DATA_DIR / "raw"

# Explicit assumption mapping for Metallurgical & Materials Engineering (MME) slots.
# NOTE: Verify against the MME PDF. MME slot options carry no semester numbers in slot_option.csv.
MME_SLOT_SEMESTER_MAP: Dict[str, int] = {
    "MM_LATERAL_1": 4,
    "MM_LATERAL_2": 5,
    "MM_LATERAL_3": 6,
    "MM_ELECTIVE_1": 7,
    "MM_ELECTIVE_2": 7,
    "MM_ELECTIVE_3": 8,
    "MM_ELECTIVE_4": 8,
    "MM_ELECTIVE_5": 8,
}


def _live_services():
    """Return live (planner, validator, intake) if services are already loaded, else (None, None, None)."""
    ps_mod = sys.modules.get("app.services.plan_service")
    if ps_mod is None or not hasattr(ps_mod, "plan_service"):
        return None, None, None
    ps = ps_mod.plan_service
    ci_mod = sys.modules.get("app.services.course_intake_service")
    ci = getattr(ci_mod, "course_intake_service", None) if ci_mod is not None else None
    return ps.planner, ps.validator, ci


def invalidate_recommender_cache() -> None:
    """Clear cached KB dataframes/rules after admin edits, course additions, or reset."""
    for fn in (
        get_courses,
        get_course_offerings,
        get_course_prerequisites,
        get_course_skills,
        get_skills,
        get_slot_options,
        get_academic_rules,
    ):
        fn.cache_clear()


@lru_cache(maxsize=1)
def get_courses() -> pd.DataFrame:
    """Load course catalog dataframe, overlaid with live admin course edits/additions."""
    path = SEED_KB_DIR / "course.csv"
    df = pd.read_csv(path, dtype=str)
    # Cast boolean columns
    if "is_placeholder" in df.columns:
        df["is_placeholder"] = df["is_placeholder"].astype(str).str.lower().isin(["true", "1", "t"])
    if "code_conflict" in df.columns:
        df["code_conflict"] = df["code_conflict"].astype(str).str.lower().isin(["true", "1", "t"])
    if "in_semester_table" in df.columns:
        df["in_semester_table"] = df["in_semester_table"].astype(str).str.lower().isin(["true", "1", "t"])
    planner, _, intake = _live_services()
    if planner is not None:
        existing = set(df["course_id"].astype(str))
        for idx, row in df.iterrows():
            cid = str(row["course_id"])
            live = planner.course_info.get(cid)
            if live:
                if "title" in live:
                    df.at[idx, "title"] = str(live["title"])
                if "credits" in live:
                    df.at[idx, "credits"] = str(live["credits"])
                if "status" in live and live["status"] is not None:
                    df.at[idx, "status"] = str(live["status"])
                if "syllabus_text" in live and live["syllabus_text"] is not None:
                    df.at[idx, "syllabus_text"] = str(live["syllabus_text"])
                if "learning_objectives" in live and live["learning_objectives"] is not None:
                    df.at[idx, "learning_objectives"] = str(live["learning_objectives"])
        extra_rows = []
        added_meta = intake.added if intake is not None else {}
        for cid, live in planner.course_info.items():
            if cid not in existing:
                meta = added_meta.get(cid, {})
                extra_rows.append({
                    "course_id": cid,
                    "course_code": live.get("display_code") or cid,
                    "display_code": live.get("display_code") or cid,
                    "code_conflict": bool(live.get("code_conflict", False)),
                    "title": str(live.get("title") or cid),
                    "department_id": str(live.get("department_id") or cid[:2]),
                    "credits": str(live.get("credits") or 3.0),
                    "syllabus_text": str(live.get("syllabus_text") or meta.get("syllabus") or ""),
                    "learning_objectives": str(live.get("learning_objectives") or meta.get("learning_objectives") or ""),
                    "in_semester_table": False,
                    "status": str(live.get("status") or "admin_added"),
                    "source_id": "ADMIN_ENTRY",
                    "is_placeholder": False,
                })
        if extra_rows:
            df = pd.concat([df, pd.DataFrame(extra_rows)], ignore_index=True)
    return df


@lru_cache(maxsize=1)
def get_course_offerings() -> pd.DataFrame:
    """Load course offering semester and parity information, overlaid with live admin edits."""
    path = SEED_KB_DIR / "course_offering.csv"
    df = pd.read_csv(path, dtype=str)
    if "semester_number" in df.columns:
        df["semester_number"] = pd.to_numeric(df["semester_number"], errors="coerce")
    planner, _, _ = _live_services()
    overrides = getattr(planner, "offering_overrides", None) if planner is not None else None
    if overrides:
        df = df[~df["course_id"].isin(overrides.keys())].copy()
        extra = []
        for cid, offs in overrides.items():
            for o in offs:
                extra.append({
                    "course_id": cid,
                    "semester_number": float(o["semester_number"]),
                    "parity": str(o["parity"]).lower(),
                    "track": str(o.get("track") or "ALL"),
                    "offering_basis": "admin_edit",
                })
        if extra:
            df = pd.concat([df, pd.DataFrame(extra)], ignore_index=True)
    return df


@lru_cache(maxsize=1)
def get_course_prerequisites() -> pd.DataFrame:
    """Load course prerequisites relations, overlaid with live planner/validator edits."""
    path = SEED_KB_DIR / "course_prerequisite.csv"
    df = pd.read_csv(path, dtype=str)
    _, validator, _ = _live_services()
    if validator is not None:
        rows = []
        for cid, plist in validator.prereqs.items():
            for pid in plist:
                rows.append({"course_id": cid, "prereq_id": pid, "relation": "required"})
        # Preserve non-required relations from CSV if any, replace required from live validator
        non_req = df[df["relation"].astype(str).str.lower() != "required"] if "relation" in df.columns else df.iloc[0:0]
        df = pd.concat([non_req, pd.DataFrame(rows, columns=["course_id", "prereq_id", "relation"])], ignore_index=True)
    return df


@lru_cache(maxsize=1)
def get_course_skills() -> pd.DataFrame:
    """Load course-to-skill mappings with weights, overlaid with live planner edits."""
    path = SEED_KB_DIR / "course_skill.csv"
    df = pd.read_csv(path, dtype=str)
    if "weight" in df.columns:
        df["weight"] = pd.to_numeric(df["weight"], errors="coerce").fillna(1.0)
    if "level_taught" in df.columns:
        df["level_taught"] = pd.to_numeric(df["level_taught"], errors="coerce").fillna(0.0)
    planner, _, _ = _live_services()
    if planner is not None:
        existing_pairs = set(zip(df["course_id"].astype(str), df["skill_id"].astype(str)))
        live_pairs = {(cid, sid) for cid, sids in planner.course_skills.items() for sid in sids}
        edited_courses = getattr(planner, "edited_course_skills", set())
        if edited_courses:
            df = df[~df["course_id"].isin(edited_courses)].copy()
            existing_pairs = set(zip(df["course_id"].astype(str), df["skill_id"].astype(str)))
        extra = []
        for cid, sid in sorted(live_pairs - existing_pairs):
            extra.append({
                "course_id": cid,
                "skill_id": sid,
                "level_taught": 50.0,
                "weight": 1.0,
                "mapping_method": "admin_edit",
                "status": "draft_for_review",
                "source_id": "ADMIN_ENTRY",
            })
        if extra:
            df = pd.concat([df, pd.DataFrame(extra)], ignore_index=True)
    return df


@lru_cache(maxsize=1)
def get_skills() -> pd.DataFrame:
    """Load skill definitions catalog, overlaid with admin-created skills."""
    path = SEED_KB_DIR / "skill.csv"
    df = pd.read_csv(path, dtype=str)
    _, _, intake = _live_services()
    if intake is not None and intake.added_skills:
        existing = set(df["skill_id"].astype(str))
        extra = [
            {
                "skill_id": sid,
                "name": sk.get("name", sid),
                "domain": sk.get("domain", "Admin added"),
                "description": sk.get("description", ""),
                "level_scale": "0-100",
                "status": sk.get("status", "draft_for_review"),
                "source_id": "ADMIN_ENTRY",
            }
            for sid, sk in intake.added_skills.items() if sid not in existing
        ]
        if extra:
            df = pd.concat([df, pd.DataFrame(extra)], ignore_index=True)
    return df


@lru_cache(maxsize=1)
def get_slot_options() -> pd.DataFrame:
    """Load slot option mappings, overlaid with live planner slot options."""
    path = SEED_KB_DIR / "slot_option.csv"
    df = pd.read_csv(path, dtype=str)
    planner, _, _ = _live_services()
    if planner is not None:
        rows = [{"slot_id": slot_id, "course_id": cid}
                for slot_id, cids in planner.slot_options.items()
                for cid in dict.fromkeys(cids)]
        if rows:
            df = pd.DataFrame(rows, columns=["slot_id", "course_id"])
    return df


@lru_cache(maxsize=1)
def get_resources() -> pd.DataFrame:
    """Load educational learning resources."""
    path = SEED_KB_DIR / "resource.csv"
    return pd.read_csv(path, dtype=str)


@lru_cache(maxsize=1)
def get_resource_courses() -> pd.DataFrame:
    """Load mappings between courses and resources."""
    path = SEED_KB_DIR / "resource_course.csv"
    return pd.read_csv(path, dtype=str)


@lru_cache(maxsize=1)
def get_academic_rules() -> List[Dict[str, Any]]:
    """Load baseline academic rules, overlaid with live validator rule edits."""
    path = SEED_KB_DIR / "academic_rule.json"
    with open(path, "r", encoding="utf-8") as f:
        rules = json.load(f)
    _, validator, _ = _live_services()
    if validator is not None and validator.academic_rules:
        return [dict(r) for r in validator.academic_rules.values()]
    return rules


@lru_cache(maxsize=2)
def get_curriculum_table(branch: str) -> pd.DataFrame:
    """Load curriculum semester table for specified branch (EE or MME)."""
    branch_key = branch.strip().lower()
    if branch_key in ["ee", "electrical"]:
        path = RAW_DATA_DIR / "ee" / "curriculum_semester_table.csv"
    elif branch_key in ["mme", "metallurgical", "metallurgy"]:
        path = RAW_DATA_DIR / "mme" / "curriculum_semester_table.csv"
    else:
        raise ValueError(f"Unsupported branch '{branch}'. Must be 'EE' or 'MME'.")

    return pd.read_csv(path, dtype=str)


def slot_semester(slot_id: str) -> Optional[int]:
    """Determine the semester number for a slot identifier."""
    if not slot_id or not isinstance(slot_id, str):
        return None
    slot = slot_id.strip()

    # MME slot assumption dictionary
    if slot in MME_SLOT_SEMESTER_MAP:
        return MME_SLOT_SEMESTER_MAP[slot]

    # EE slot naming convention (e.g. SLOT_SEM4_LATERAL_1, SLOT_SEM7_ELECTIVE_2)
    match = re.search(r"SLOT_SEM(\d)_", slot, re.IGNORECASE)
    if match:
        return int(match.group(1))

    return None


def slot_branch(slot_id: str) -> str:
    """Determine the academic branch for a slot identifier (MME or EE)."""
    if not slot_id or not isinstance(slot_id, str):
        return "EE"
    slot = slot_id.strip().upper()
    if slot.startswith("MM_"):
        return "MME"
    return "EE"


def resolve_course_id(code: str, is_core: bool = False) -> str:
    """Resolve a course code to its canonical course_id in course.csv.

    Specifically handles duplicate code conflicts (e.g. ML4L001-ML4L003 in MME),
    mapping Sem VII core rows to `*_CORE` and slot/elective rows to `*_ELEC`.
    """
    clean_code = code.strip()
    courses_df = get_courses()

    # Check for exact course_id first
    if clean_code in courses_df["course_id"].values:
        return clean_code

    # Check if there is a code conflict flag for this code
    conflicts = courses_df[
        (courses_df["course_code"] == clean_code) & (courses_df["code_conflict"] == True)
    ]
    if not conflicts.empty:
        target_suffix = "_CORE" if is_core else "_ELEC"
        for cid in conflicts["course_id"].values:
            if cid.endswith(target_suffix):
                return cid
        logger.warning(
            "Code conflict for %s (is_core=%s) but no matching %s found; using %s",
            clean_code,
            is_core,
            target_suffix,
            conflicts["course_id"].iloc[0],
        )
        return conflicts["course_id"].iloc[0]

    # Standard non-conflict mapping: return the matching course_id
    matches = courses_df[courses_df["course_code"] == clean_code]
    if not matches.empty:
        return matches["course_id"].iloc[0]

    return clean_code


def get_primary_resource(course_id: str) -> Optional[Dict[str, str]]:
    """Retrieve primary learning resource for a course if available."""
    rc_df = get_resource_courses()
    primary_rc = rc_df[(rc_df["course_id"] == course_id) & (rc_df["role"] == "primary")]
    if primary_rc.empty:
        return None

    res_id = primary_rc["resource_id"].iloc[0]
    res_df = get_resources()
    res = res_df[res_df["resource_id"] == res_id]
    if res.empty:
        return None

    row = res.iloc[0]
    return {
        "title": str(row.get("title", "") or ""),
        "url": str(row.get("url", "") or ""),
        "provider": str(row.get("provider", "") or ""),
    }
