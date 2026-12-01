"""Deterministic key-date parser, certainty classifier, and indicative projection engine."""
from __future__ import annotations

import calendar
import csv
import os
import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

AGGREGATOR_DOMAINS = (
    "talkdrill.com",
    "cracku.in",
    "aglasem.com",
    "shiksha.com",
    "collegedunia.com",
    "mbauniverse.com",
    "legacyias.com",
)


@dataclass(frozen=True)
class ParsedDate:
    date_start: Optional[date]
    date_end: Optional[date]
    precision: str  # 'day' | 'window' | 'month' | 'rolling'


def parse_date_text(text: Optional[str]) -> ParsedDate:
    """
    Deterministically parse raw date-like TEXT values into (date_start, date_end, precision).
    Never invents dates: unparseable/relative/rolling prose returns precision='rolling' with None dates.
    """
    raw = (text or "").strip()
    if not raw:
        return ParsedDate(None, None, "rolling")

    low = raw.lower()
    if any(
        tok in low
        for tok in ("rolling", "year-round", "immediate", "within ", "before the chosen", "n/a")
    ) or raw == "(verify)":
        return ParsedDate(None, None, "rolling")

    # 1. All ISO dates YYYY-MM-DD in text
    iso_matches = [date.fromisoformat(m) for m in re.findall(r"\b(\d{4}-\d{2}-\d{2})\b", raw)]
    if len(iso_matches) == 1:
        return ParsedDate(iso_matches[0], None, "day")
    if len(iso_matches) >= 2:
        return ParsedDate(min(iso_matches), max(iso_matches), "window")

    # 2. Natural-language day list with month & year: e.g. "6, 7, 13, 14, 20, 21 Feb 2027"
    multi_day = re.search(
        r"\b(\d{1,2}(?:\s*,\s*\d{1,2})+)\s+([A-Za-z]+)\s+(\d{4})\b",
        raw,
    )
    if multi_day:
        days = [int(d.strip()) for d in multi_day.group(1).split(",")]
        m = MONTH_MAP.get(multi_day.group(2).lower())
        y = int(multi_day.group(3))
        if m and days:
            dates = [date(y, m, d) for d in days]
            return ParsedDate(min(dates), max(dates), "window")

    # 3. Single natural-language date: e.g. "29 Nov 2026 (3 sessions)", "3 Jan 2027, 2-5 pm"
    single_nat = re.search(r"\b(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})\b", raw)
    if single_nat:
        d = int(single_nat.group(1))
        m = MONTH_MAP.get(single_nat.group(2).lower())
        y = int(single_nat.group(3))
        if m:
            return ParsedDate(date(y, m, d), None, "day")

    # 4. Month + Year only: e.g. "First week of Jan 2027 (tentative)", "Late Jan 2027 (verify)", "November 2027"
    month_yr = re.search(
        r"\b(january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sept|sep|october|oct|november|nov|december|dec)\s+(\d{4})\b",
        low,
    )
    if month_yr:
        m = MONTH_MAP[month_yr.group(1)]
        y = int(month_yr.group(2))
        last_day = calendar.monthrange(y, m)[1]
        return ParsedDate(date(y, m, 1), date(y, m, last_day), "month")

    return ParsedDate(None, None, "rolling")


def determine_certainty(
    verified: bool,
    verified_by: Optional[str],
    source_type: Optional[str],
    source_url: Optional[str],
    confirmed_reviewers: Set[str],
) -> str:
    """Classify certainty per D3 provenance rules."""
    vby = (verified_by or "").strip()
    if verified and vby and vby in confirmed_reviewers:
        return "official_verified"

    stype = (source_type or "").strip().lower()
    url_low = (source_url or "").strip().lower()
    if stype == "unverified_aggregator" or any(dom in url_low for dom in AGGREGATOR_DOMAINS):
        return "aggregator_unverified"

    return "official_unverified"


def _month_bounds(year: int, month: int) -> Tuple[date, date]:
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def project_indicative_next_cycle(
    exam_id: str,
    exam_label: str,
    cycle_label: str,
    cycle_rows: List[Dict[str, Any]],
    as_of_date: date,
) -> List[Dict[str, Any]]:
    """
    INDICATIVE RULE (D3):
    For an exam whose most recent cycle in the data has its exam/prelims date < as_of_date
    (and no newer cycle exists), project the next cycle's events (+1 year) at MONTH precision
    with certainty='indicative' and explicit basis. Never projects if no prior dated cycle exists.
    """
    exam_events = [r for r in cycle_rows if r["event_type"] in ("exam", "prelims") and r["date_start"] is not None]
    if not exam_events:
        return []

    latest_exam_end = max(r["date_end"] or r["date_start"] for r in exam_events)
    if latest_exam_end >= as_of_date:
        return []

    projected: List[Dict[str, Any]] = []
    for r in cycle_rows:
        ds: Optional[date] = r["date_start"]
        if ds is None or r["precision"] == "rolling":
            continue
        target_year = ds.year + 1
        m_start, m_end = _month_bounds(target_year, ds.month)
        month_name = calendar.month_name[ds.month]
        orig_str = str(ds) if r["date_end"] is None else f"{ds}..{r['date_end']}"
        basis = f"{exam_label} {cycle_label} {r['event_type']} {orig_str} ({r['certainty']}) -> assumed {month_name} {target_year}"
        projected.append(
            {
                "key_date_id": f"KD_IND_{r['context_id']}_{target_year}_{r['event_type']}".upper(),
                "context_type": r["context_type"],
                "context_id": r["context_id"],
                "event_type": r["event_type"],
                "date_start": m_start,
                "date_end": m_end,
                "precision": "month",
                "certainty": "indicative",
                "label": f"{exam_label} {target_year} {r['event_type'].replace('_', ' ').title()} (Indicative)",
                "basis": basis,
                "source_url": r.get("source_url"),
                "original_text": r["original_text"],
            }
        )
    return projected


def load_confirmed_reviewers(reviewers_md_path: str = "docs/REVIEWERS.md") -> Set[str]:
    if not os.path.exists(reviewers_md_path):
        return set()
    reviewers: Set[str] = set()
    with open(reviewers_md_path, "r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s.startswith("- "):
                name = s[2:].strip()
                if name:
                    reviewers.add(name)
    return reviewers


def build_all_key_dates(
    as_of_date: date,
    mba_cycles: List[Dict[str, Any]],
    mba_programmes: List[Dict[str, Any]],
    gate_cycles: List[Dict[str, Any]],
    calendar_events: List[Dict[str, Any]],
    upsc_facts_csv: str = "data/raw/higher_studies/upsc/facts.csv",
    reviewers_md_path: str = "docs/REVIEWERS.md",
) -> List[Dict[str, Any]]:
    """Build all kb.key_date rows deterministically from DB/raw sources + indicative rule."""
    reviewers = load_confirmed_reviewers(reviewers_md_path)
    out: List[Dict[str, Any]] = []

    # 1. MBA exam cycles (grouped by exam_id to check indicative projection on latest cycle)
    mba_by_exam: Dict[str, List[Dict[str, Any]]] = {}
    for row in mba_cycles:
        mba_by_exam.setdefault(row["exam_id"], []).append(row)

    field_map = [
        ("reg_open", "registration_open"),
        ("reg_close", "registration_close"),
        ("admit_card_date", "admit_card"),
        ("exam_dates", "exam"),
        ("result_date", "result"),
    ]

    for exam_id, rows in sorted(mba_by_exam.items()):
        exam_short = exam_id.replace("MBA-EX-", "")
        latest_cycle_rows: List[Dict[str, Any]] = []
        latest_cycle_label = ""
        for row in rows:
            cyc = str(row["cycle"]).strip()
            cert = determine_certainty(
                bool(row.get("verified")),
                row.get("verified_by"),
                row.get("source_type"),
                row.get("source_url"),
                reviewers,
            )
            cyc_entries: List[Dict[str, Any]] = []
            for col, ev_type in field_map:
                raw_val = (row.get(col) or "").strip()
                if not raw_val:
                    continue
                parsed = parse_date_text(raw_val)
                entry = {
                    "key_date_id": f"KD_{exam_id}_{cyc}_{ev_type}".replace(" ", "_").upper(),
                    "context_type": "exam_cycle",
                    "context_id": exam_id,
                    "event_type": ev_type,
                    "date_start": parsed.date_start,
                    "date_end": parsed.date_end,
                    "precision": parsed.precision,
                    "certainty": cert,
                    "label": f"{exam_short} {cyc} {ev_type.replace('_', ' ').title()}",
                    "basis": None,
                    "source_url": row.get("source_url"),
                    "original_text": raw_val,
                }
                out.append(entry)
                cyc_entries.append(entry)
            latest_cycle_rows = cyc_entries
            latest_cycle_label = cyc

        if latest_cycle_rows and latest_cycle_label.lower() != "year-round":
            out.extend(
                project_indicative_next_cycle(
                    exam_id=exam_id,
                    exam_label=exam_short,
                    cycle_label=latest_cycle_label,
                    cycle_rows=latest_cycle_rows,
                    as_of_date=as_of_date,
                )
            )

    # 2. MBA programme application deadlines
    for p in sorted(mba_programmes, key=lambda x: x["id"]):
        raw_dl = str(p.get("application_deadline") or "").strip()
        if not raw_dl:
            continue
        parsed = parse_date_text(raw_dl)
        cert = determine_certainty(
            bool(p.get("verified")),
            p.get("verified_by"),
            p.get("source_type"),
            p.get("source_url"),
            reviewers,
        )
        out.append(
            {
                "key_date_id": f"KD_PROG_{p['id']}_DEADLINE".upper(),
                "context_type": "programme",
                "context_id": p["id"],
                "event_type": "application_deadline",
                "date_start": parsed.date_start,
                "date_end": parsed.date_end,
                "precision": parsed.precision,
                "certainty": cert,
                "label": f"{p['id'].replace('MBA-PG-', '')} {p['programme_name']} Application Deadline",
                "basis": None,
                "source_url": p.get("source_url") or p.get("official_url"),
                "original_text": raw_dl,
            }
        )

    # 3. GATE exam cycles (kb.exam_cycle)
    for g in sorted(gate_cycles, key=lambda x: (x["exam_id"], str(x["cycle"]))):
        cyc = str(g["cycle"]).strip()
        cert = determine_certainty(
            bool(g.get("verified")),
            g.get("verified_by"),
            g.get("source_type"),
            g.get("source_url"),
            reviewers,
        )
        for col, ev_type in field_map:
            raw_val = str(g.get(col) or "").strip()
            if not raw_val:
                continue
            parsed = parse_date_text(raw_val)
            out.append(
                {
                    "key_date_id": f"KD_{g['id']}_{ev_type}".replace(" ", "_").upper(),
                    "context_type": "gate",
                    "context_id": g["exam_id"],
                    "event_type": ev_type,
                    "date_start": parsed.date_start,
                    "date_end": parsed.date_end,
                    "precision": parsed.precision,
                    "certainty": cert,
                    "label": f"GATE {cyc} {ev_type.replace('_', ' ').title()}",
                    "basis": None,
                    "source_url": g.get("source_url"),
                    "original_text": raw_val,
                }
            )

    # 4. UPSC facts (data/raw/higher_studies/upsc/facts.csv)
    if os.path.exists(upsc_facts_csv):
        with open(upsc_facts_csv, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                fid = (row.get("fact_id") or "").strip()
                if fid not in ("F11", "F12"):
                    continue
                exam_code = (row.get("domain") or "").strip().upper()
                cyc = (row.get("applies_to_cycle") or "").strip()
                val = (row.get("value") or "").strip()
                src = (row.get("source_url") or "").strip() or None
                ver = (row.get("verified") or "").strip().lower() in ("true", "t", "1")
                cert = determine_certainty(ver, None, "official", src, reviewers)

                upsc_patterns = [
                    ("notification", r"notification\s+(\d{4}-\d{2}-\d{2})"),
                    ("application_close", r"last date(?:\s+for\s+applications)?\s+(\d{4}-\d{2}-\d{2})"),
                    ("prelims", r"Prelims\s+(\d{4}-\d{2}-\d{2})"),
                    ("mains", r"Mains(?:\s+from)?\s+(\d{4}-\d{2}-\d{2})"),
                ]
                for ev_type, pat in upsc_patterns:
                    m = re.search(pat, val, flags=re.IGNORECASE)
                    if not m:
                        continue
                    d = date.fromisoformat(m.group(1))
                    out.append(
                        {
                            "key_date_id": f"KD_UPSC_{cyc}_{ev_type}".replace("-", "_").upper(),
                            "context_type": "upsc",
                            "context_id": exam_code,
                            "event_type": ev_type,
                            "date_start": d,
                            "date_end": None,
                            "precision": "day",
                            "certainty": cert,
                            "label": f"{cyc} {ev_type.replace('_', ' ').title()}",
                            "basis": None,
                            "source_url": src,
                            "original_text": val,
                        }
                    )

    # 5. Academic Calendar (2026-27 events + indicative 2027-28 semester blocks)
    cal_cert = "official_unverified"  # REVIEWERS.md has no confirmed reviewers yet
    for ev in calendar_events:
        key = ev["event_key"]
        if key not in (
            "autumn_classes_start", "mid_sem", "recess", "end_sem",
            "spring_classes_start", "spring_end_sem_start",
            "summer_quarter", "summer_supp_exam",
        ):
            continue
        ds = ev["start_date"]
        de = ev["end_date"]
        prec = "day" if ds == de else "window"
        out.append(
            {
                "key_date_id": f"KD_CAL_2026_27_{ev['semester_label']}_{key}".upper(),
                "context_type": "calendar",
                "context_id": f"{ev['semester_label']} 2026-27",
                "event_type": key,
                "date_start": ds,
                "date_end": None if prec == "day" else de,
                "precision": prec,
                "certainty": cal_cert,
                "label": f"{ev['semester_label']} 2026-27: {ev['event']}",
                "basis": None,
                "source_url": ev.get("source_url"),
                "original_text": f"{ds}" if ds == de else f"{ds} to {de}",
            }
        )

    # Indicative 2027-28 semester blocks (month precision only, projected +1 year from 2026-27)
    for sem_name, start_m, end_m, basis_ref in [
        ("Autumn 2027", 7, 12, "Autumn 2026-27 (2026-07-24 to 2026-12-03)"),
        ("Spring 2028", 1, 5, "Spring 2026-27 (2027-01-07 to 2027-05-15)"),
    ]:
        yr = int(sem_name.split()[1])
        ms_start, ms_end = _month_bounds(yr, start_m)
        me_start, me_end = _month_bounds(yr, end_m)
        out.append(
            {
                "key_date_id": f"KD_CAL_{sem_name.replace(' ', '_')}_START".upper(),
                "context_type": "calendar",
                "context_id": sem_name,
                "event_type": "semester_start",
                "date_start": ms_start,
                "date_end": ms_end,
                "precision": "month",
                "certainty": "indicative",
                "label": f"{sem_name} Semester Start (Indicative)",
                "basis": f"{basis_ref} ({cal_cert}) -> assumed {calendar.month_name[start_m]} {yr}",
                "source_url": None,
                "original_text": f"Projected +1 year from {basis_ref}",
            }
        )
        out.append(
            {
                "key_date_id": f"KD_CAL_{sem_name.replace(' ', '_')}_END".upper(),
                "context_type": "calendar",
                "context_id": sem_name,
                "event_type": "semester_end",
                "date_start": me_start,
                "date_end": me_end,
                "precision": "month",
                "certainty": "indicative",
                "label": f"{sem_name} Endsem / Semester End (Indicative)",
                "basis": f"{basis_ref} ({cal_cert}) -> assumed {calendar.month_name[end_m]} {yr}",
                "source_url": None,
                "original_text": f"Projected +1 year from {basis_ref}",
            }
        )

    return out
