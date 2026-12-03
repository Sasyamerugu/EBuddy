"""Deterministic academic calendar generator from raw institute_calendar.csv events."""
from __future__ import annotations

import csv
from datetime import date, timedelta
from typing import Any, Dict, List


def load_calendar_events_from_csv(raw_csv_path: str) -> List[Dict[str, Any]]:
    """Load dated 2026-27 events from data/raw/institute/institute_calendar.csv."""
    events: List[Dict[str, Any]] = []
    with open(raw_csv_path, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            session = (row.get("session") or "").strip()
            start_s = (row.get("start_date") or "").strip()
            if session != "2026-27" or not start_s:
                continue
            end_s = (row.get("end_date") or "").strip() or start_s
            ret_s = (row.get("retrieved_on") or "").strip() or None
            events.append(
                {
                    "session": session,
                    "semester_label": (row.get("semester_label") or "").strip(),
                    "event_key": (row.get("event_key") or "").strip(),
                    "event": (row.get("event") or "").strip(),
                    "start_date": date.fromisoformat(start_s),
                    "end_date": date.fromisoformat(end_s),
                    "source_url": (row.get("source_url") or "").strip() or None,
                    "retrieved_on": date.fromisoformat(ret_s) if ret_s else None,
                    "verified": (row.get("verified") or "").strip().lower() in ("true", "t", "1"),
                }
            )
    return events


def _overlap_days(a_start: date, a_end: date, b_start: date, b_end: date) -> int:
    start = max(a_start, b_start)
    end = min(a_end, b_end)
    if end < start:
        return 0
    return (end - start).days + 1


def generate_academic_calendar_weeks(events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Deterministically generate weekly kb.academic_calendar rows from 2026-27 calendar events.
    Produces NO weekly rows for 2027-28 (no raw data).
    """
    sem_specs = [
        ("Autumn", "Autumn 2026", "autumn_classes_start", "end_sem"),
        ("Spring", "Spring 2027", "spring_classes_start", "spring_end_sem_start"),
        ("Summer", "Summer 2027", "summer_quarter", "summer_supp_exam"),
    ]
    weeks_out: List[Dict[str, Any]] = []

    for sem_label, sem_name, start_key, end_key in sem_specs:
        sem_events = [e for e in events if e["session"] == "2026-27" and e["semester_label"] == sem_label]
        if not sem_events:
            continue

        start_ev = next((e for e in sem_events if e["event_key"] == start_key), None)
        end_ev = next((e for e in sem_events if e["event_key"] == end_key), None)
        if not start_ev or not end_ev:
            continue

        sem_start = start_ev["start_date"]
        sem_end = end_ev["end_date"]
        ws = sem_start - timedelta(days=sem_start.weekday())  # Monday of start week

        midsem_evs = [e for e in sem_events if e["event_key"] == "mid_sem"]
        endsem_evs = [e for e in sem_events if e["event_key"] in ("end_sem", "spring_end_sem_start", "summer_supp_exam")]
        break_evs = [e for e in sem_events if e["event_key"] == "recess"]
        source_url = start_ev.get("source_url")
        verified = any(bool(e.get("verified")) for e in sem_events)

        week_num = 1
        while ws <= sem_end:
            we = ws + timedelta(days=6)
            endsem_ov = sum(_overlap_days(ws, we, e["start_date"], e["end_date"]) for e in endsem_evs)
            midsem_ov = sum(_overlap_days(ws, we, e["start_date"], e["end_date"]) for e in midsem_evs)
            break_ov = sum(_overlap_days(ws, we, e["start_date"], e["end_date"]) for e in break_evs)

            if endsem_ov >= 3:
                wtype, factor = "endsem", 0.20
            elif midsem_ov >= 3:
                wtype, factor = "midsem", 0.40
            elif break_ov >= 3:
                wtype, factor = "break", 1.50
            else:
                wtype, factor = "teaching", 1.00

            weeks_out.append(
                {
                    "semester": sem_name,
                    "week_number": week_num,
                    "week_start": ws,
                    "week_type": wtype,
                    "calendar_factor": factor,
                    "source_url": source_url,
                    "verified": verified,
                }
            )
            week_num += 1
            ws += timedelta(days=7)

    return weeks_out
