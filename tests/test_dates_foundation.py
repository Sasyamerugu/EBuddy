"""Tests for Piece 3b: clock, academic calendar regeneration, key-date parser, indicative rule, and /api/key-dates."""
from __future__ import annotations

from datetime import date
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.core import clock
from app.engine.calendar_gen import generate_academic_calendar_weeks, load_calendar_events_from_csv
from app.engine.key_dates import (
    ParsedDate,
    build_all_key_dates,
    parse_date_text,
    project_indicative_next_cycle,
)
from app.main import app


@pytest.mark.parametrize(
    "raw_text,expected",
    [
        ("2026-08-03", ParsedDate(date(2026, 8, 3), None, "day")),
        ("2027-01-03 (2:00 pm to 5:00 pm)", ParsedDate(date(2027, 1, 3), None, "day")),
        ("2026-12-20 (tentative)", ParsedDate(date(2026, 12, 20), None, "day")),
        ("Expected around 2026-12-20", ParsedDate(date(2026, 12, 20), None, "day")),
        ("Expected 2027-02-20", ParsedDate(date(2027, 2, 20), None, "day")),
        ("2026-10-16 incl. late fee", ParsedDate(date(2026, 10, 16), None, "day")),
        ("2026-12-13; 2026-12-19; 2026-12-26", ParsedDate(date(2026, 12, 13), date(2026, 12, 26), "window")),
        ("Window 2026-11-02 to 2026-12-20", ParsedDate(date(2026, 11, 2), date(2026, 12, 20), "window")),
        ("2027-02-06, 2027-02-07, 2027-02-13, 2027-02-14", ParsedDate(date(2027, 2, 6), date(2027, 2, 14), "window")),
        ("6, 7, 13, 14, 20, 21 Feb 2027", ParsedDate(date(2027, 2, 6), date(2027, 2, 21), "window")),
        ("2026-09-02 or 2026-10-05 (sources conflict; verify)", ParsedDate(date(2026, 9, 2), date(2026, 10, 5), "window")),
        ("29 Nov 2026 (3 sessions)", ParsedDate(date(2026, 11, 29), None, "day")),
        ("First week of Jan 2027 (tentative)", ParsedDate(date(2027, 1, 1), date(2027, 1, 31), "month")),
        ("Late Jan 2027 (verify)", ParsedDate(date(2027, 1, 1), date(2027, 1, 31), "month")),
        ("Rolling", ParsedDate(None, None, "rolling")),
        ("Year-round", ParsedDate(None, None, "rolling")),
        ("Immediate", ParsedDate(None, None, "rolling")),
        ("Within 3-5 days", ParsedDate(None, None, "rolling")),
        ("Within 48 to 72 hours of each attempt", ParsedDate(None, None, "rolling")),
        ("7 days before the chosen test date", ParsedDate(None, None, "rolling")),
    ],
)
def test_parse_date_text_all_formats(raw_text: str, expected: ParsedDate):
    assert parse_date_text(raw_text) == expected


def test_indicative_only_month_precision_with_basis():
    prior = [
        {
            "context_type": "exam_cycle",
            "context_id": "MBA-EX-CAT",
            "event_type": "exam",
            "date_start": date(2026, 11, 29),
            "date_end": None,
            "precision": "day",
            "certainty": "aggregator_unverified",
            "source_url": "https://www.talkdrill.com/example",
            "original_text": "2026-11-29",
        }
    ]
    projected = project_indicative_next_cycle(
        exam_id="MBA-EX-CAT",
        exam_label="CAT",
        cycle_label="2026",
        cycle_rows=prior,
        as_of_date=date(2026, 12, 1),
    )
    assert len(projected) == 1
    row = projected[0]
    assert row["precision"] == "month"
    assert row["certainty"] == "indicative"
    assert row["date_start"] == date(2027, 11, 1)
    assert row["date_end"] == date(2027, 11, 30)
    assert row["basis"] and "November 2027" in row["basis"]


def test_no_indicative_without_prior_cycle():
    rolling_only = [
        {
            "context_type": "exam_cycle",
            "context_id": "MBA-EX-GMAT",
            "event_type": "exam",
            "date_start": None,
            "date_end": None,
            "precision": "rolling",
            "certainty": "official_unverified",
            "source_url": "https://www.mba.com",
            "original_text": "Year-round",
        }
    ]
    assert project_indicative_next_cycle("MBA-EX-GMAT", "GMAT", "Year-round", rolling_only, date(2026, 12, 1)) == []
    assert project_indicative_next_cycle("MBA-EX-NONE", "NONE", "2026", [], date(2026, 12, 1)) == []


def test_calendar_weeks_match_raw_events():
    events = load_calendar_events_from_csv("data/raw/institute/institute_calendar.csv")
    assert len(events) == 20
    weeks = generate_academic_calendar_weeks(events)

    # Zero 2027-28 weekly rows
    assert not any("2027-28" in w["semester"] or "Autumn 2027" in w["semester"] for w in weeks)

    # Autumn 2026 endsem is 2026-11-23..2026-12-03 -> weeks starting 2026-11-23 and 2026-11-30
    autumn_endsem = [w for w in weeks if w["semester"] == "Autumn 2026" and w["week_type"] == "endsem"]
    assert [w["week_start"] for w in autumn_endsem] == [date(2026, 11, 23), date(2026, 11, 30)]

    # 2026-11-09 and 2026-11-16 (old conflicting endsem weeks) are teaching under the raw PDF
    nov_teaching = {w["week_start"]: w["week_type"] for w in weeks if w["semester"] == "Autumn 2026"}
    assert nov_teaching[date(2026, 11, 9)] == "teaching"
    assert nov_teaching[date(2026, 11, 16)] == "teaching"


def test_clock_override(monkeypatch):
    monkeypatch.setenv("EBUDDY_TODAY", "2026-12-01")
    assert clock.today() == date(2026, 12, 1)
    assert clock.now().tzinfo == ZoneInfo("Asia/Kolkata")
    wk = clock.get_current_calendar_week()
    assert wk is not None
    assert wk["semester"] == "Autumn 2026"
    assert wk["week_type"] == "endsem"
    assert wk["week_start"] == date(2026, 11, 30)


def test_key_dates_for_mba_goal(monkeypatch):
    monkeypatch.setenv("EBUDDY_TODAY", "2026-12-01")
    client = TestClient(app)
    resp = client.get("/api/key-dates", params={"student_id": "CONF_STU_EE_POWER_01", "goal_id": "GOAL_CORE_TO_MBA"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["as_of"] == "2026-12-01"
    kds = body["key_dates"]

    # CAT 2026 exam (2026-11-29) is excluded as past
    assert not any(
        kd["context_id"] == "MBA-EX-CAT" and kd["event_type"] == "exam" and (kd["date_start"] or "").startswith("2026-")
        for kd in kds
    )

    # Indicative November 2027 CAT exam is present with month precision & basis
    cat_2027 = [
        kd for kd in kds
        if kd["context_id"] == "MBA-EX-CAT" and kd["event_type"] == "exam" and kd["certainty"] == "indicative"
    ]
    assert len(cat_2027) == 1
    assert cat_2027[0]["precision"] == "month"
    assert cat_2027[0]["date_start"] == "2027-11-01"
    assert "November 2027" in (cat_2027[0]["basis"] or "")

    # XAT 2027 exam on 2027-01-03 present as aggregator_unverified (or official_unverified)
    xat_exam = [kd for kd in kds if kd["context_id"] == "MBA-EX-XAT" and kd["event_type"] == "exam"]
    assert len(xat_exam) == 1
    assert xat_exam[0]["date_start"] == "2027-01-03"
    assert xat_exam[0]["certainty"] in ("aggregator_unverified", "official_unverified")
