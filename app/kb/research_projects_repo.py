"""
Read-only access to faculty research projects (data/seed/kb/research_project.csv + project_faculty.csv).

Additive helper for the Core-to-Core screen's "Projects" dropdown. It reads the same seed files the database is
loaded from, so it works without PostgreSQL. Every project keeps its provenance flags so the screen can say how
sure the data is: source_confidence (official_primary / compiled_secondary), verified, amount_suspect, and
duplicate_of (duplicates are left out).
"""
import csv
import os
from functools import lru_cache
from typing import Any, Dict, List

_SEED = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "seed", "kb")


def _flag(v: str) -> bool:
    return str(v or "").strip().lower() in ("true", "t", "1", "yes")


def _num(v: str):
    try:
        return float(v) if str(v).strip() else None
    except ValueError:
        return None


@lru_cache(maxsize=1)
def _load() -> Dict[str, List[Dict[str, Any]]]:
    projects: Dict[str, Dict[str, Any]] = {}
    with open(os.path.join(_SEED, "research_project.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if (r.get("duplicate_of") or "").strip():
                continue  # the same project is already listed under its original id
            projects[r["project_id"]] = {
                "project_id": r["project_id"], "title": (r.get("title") or "").strip(), "area_id": r.get("area_id") or None,
                "funding_agency": (r.get("funding_agency") or "").strip() or None,
                "grant_lakhs": _num(r.get("grant_lakhs")),
                "start_year": int(r["start_year"]) if (r.get("start_year") or "").strip().isdigit() else None,
                "end_year": int(r["end_year"]) if (r.get("end_year") or "").strip().isdigit() else None,
                "summary": (r.get("scope_text") or "").strip() or None,
                "detail_level": r.get("detail_level") or None,
                "source_confidence": r.get("source_confidence") or None,
                "verified": _flag(r.get("verified")),
                "amount_suspect": _flag(r.get("amount_suspect")),
            }
    by_faculty: Dict[str, List[Dict[str, Any]]] = {}
    with open(os.path.join(_SEED, "project_faculty.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            p = projects.get(r["project_id"])
            if p:
                by_faculty.setdefault(r["faculty_id"], []).append({**p, "role": (r.get("role") or "unspecified").strip()})
    for lst in by_faculty.values():
        lst.sort(key=lambda p: (-(p["start_year"] or 0), p["title"]))
    return by_faculty


def projects_for(faculty_ids: List[str]) -> Dict[str, List[Dict[str, Any]]]:
    data = _load()
    return {fid: list(data.get(fid, [])) for fid in faculty_ids}
