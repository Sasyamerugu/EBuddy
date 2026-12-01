"""Centralized Asia/Kolkata clock with EBUDDY_TODAY override for demos and tests."""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

import psycopg

from app.db.session import get_psycopg_dsn

IST = ZoneInfo("Asia/Kolkata")


def now() -> datetime:
    """Return current datetime in Asia/Kolkata, honoring EBUDDY_TODAY=YYYY-MM-DD."""
    current_ist = datetime.now(IST)
    override = os.getenv("EBUDDY_TODAY", "").strip()
    if override:
        d = date.fromisoformat(override)
        return datetime.combine(d, current_ist.time(), tzinfo=IST)
    return current_ist


def today() -> date:
    """Return current date in Asia/Kolkata, honoring EBUDDY_TODAY=YYYY-MM-DD."""
    return now().date()


def _load_calendar_weeks_from_db() -> List[Dict[str, Any]]:
    try:
        with psycopg.connect(get_psycopg_dsn(), connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT semester, week_number, week_start, week_type, calendar_factor
                    FROM kb.academic_calendar
                    ORDER BY week_start ASC, week_number ASC
                    """
                )
                rows = cur.fetchall()
                return [
                    {
                        "semester": r[0],
                        "week_number": int(r[1]),
                        "week_start": r[2] if isinstance(r[2], date) else date.fromisoformat(str(r[2])),
                        "week_type": r[3],
                        "calendar_factor": float(r[4]),
                    }
                    for r in rows
                ]
    except Exception:
        return []


def get_current_calendar_week(target_date: Optional[date] = None) -> Optional[Dict[str, Any]]:
    """Resolve the academic calendar week containing target_date (defaults to clock.today())."""
    d = target_date or today()
    weeks = _load_calendar_weeks_from_db()
    if not weeks:
        from app.kb.core_to_core_repo import core_kb_repo

        weeks = [
            {
                "semester": w.semester,
                "week_number": int(w.week_number),
                "week_start": date.fromisoformat(str(w.week_start)),
                "week_type": w.week_type,
                "calendar_factor": float(w.calendar_factor),
            }
            for w in core_kb_repo.academic_calendar
        ]
        weeks.sort(key=lambda x: (x["week_start"], x["week_number"]))

    if not weeks:
        return None

    for w in weeks:
        ws = w["week_start"]
        if ws <= d <= ws + timedelta(days=6):
            return w

    # Between semesters or outside calendar range: pick next upcoming week, else latest past week
    for w in weeks:
        if w["week_start"] > d:
            return w
    return weeks[-1]


def get_current_week_number(target_date: Optional[date] = None) -> int:
    """Return the current academic week_number derived from clock.today()."""
    w = get_current_calendar_week(target_date=target_date)
    return int(w["week_number"]) if w else 1
