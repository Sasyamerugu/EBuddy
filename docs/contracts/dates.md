# Dates & Calendar Contract (`kb.calendar_event`, `kb.academic_calendar`, `kb.key_date`, `GET /api/key-dates`)

## 1. Clock (`app/core/clock.py`)
- Timezone: `Asia/Kolkata` (`IST`).
- `clock.today()` / `clock.now()` return the current date/datetime in `Asia/Kolkata`.
- Override: set `EBUDDY_TODAY=YYYY-MM-DD` for deterministic demos and tests.
- `clock.get_current_week_number()` resolves the active week from `kb.academic_calendar` containing `clock.today()` (falling back to next upcoming week or latest past week if between semesters).

## 2. Academic Calendar (`kb.calendar_event` -> `kb.academic_calendar`)
- `kb.calendar_event` stores dated 2026-27 events loaded from `data/raw/institute/institute_calendar.csv` (Autumn, Spring, Summer) with the official PDF `source_url`.
- `kb.academic_calendar` weekly rows are **deterministically regenerated** from `kb.calendar_event` during `seed_loader.py` (`week_type` in `teaching`, `midsem`, `endsem`, `break`; `calendar_factor` `1.00 / 0.40 / 0.20 / 1.50`).
- **2027-28 rule:** When no official 2027-28 raw calendar exists, **zero** weekly rows are generated in `kb.academic_calendar`; 2027-28 semesters appear only as `indicative` month-level blocks in `kb.key_date`.

## 3. Key Dates (`kb.key_date`)
Each row has:
- `key_date_id`, `context_type` (`exam_cycle | programme | calendar | upsc | gate`), `context_id`, `event_type`
- `date_start DATE`, `date_end DATE NULL`
- `precision` (`day | window | month | rolling`)
- `certainty` (`official_verified | official_unverified | aggregator_unverified | indicative`)
- `label TEXT`, `basis TEXT` (required when `certainty = 'indicative'`), `source_url TEXT`, `original_text TEXT`

### Certainty Rules
1. `official_verified`: `verified = TRUE` AND `verified_by` is non-empty AND listed in `docs/REVIEWERS.md`.
2. `aggregator_unverified`: `source_type = 'unverified_aggregator'` or `source_url` points to a blog/aggregator domain.
3. `official_unverified`: official site URL without a confirmed reviewer in `docs/REVIEWERS.md`.
4. `indicative`: projected by the Indicative Rule below.

### Indicative Rule
For an exam whose **most recent cycle** in the data has its `exam` / `prelims` date `< clock.today()` (and no newer cycle exists):
- Project **one year only** (`+1` year) at **MONTH precision** (`precision = 'month'`, `date_start` = 1st of month, `date_end` = last day of month).
- Set `certainty = 'indicative'` and populate `basis`, e.g.:
  `CAT 2026 exam 2026-11-29 (aggregator_unverified) -> assumed November 2027`
- **Never** project day precision; **never** project for exams with no prior dated cycle (e.g. `GMAT Year-round`).
- Unparseable/relative prose (e.g., `"Within 48 to 72 hours of each attempt"`, `"7 days before the chosen test date"`, `"Rolling"`) is kept verbatim with `precision = 'rolling'` and `date_start = NULL`.

## 4. API: `GET /api/key-dates`
Query params:
- `student_id` (optional): resolves the student's active goal (or overrides with `goal_id`).
- `goal_id` (optional): resolves the goal directly if `student_id` is omitted.

Track filtering:
- `mba` -> `context_type IN ('exam_cycle', 'programme', 'calendar')`
- `upsc` -> `context_type IN ('upsc', 'calendar')`
- `research` / `higher_studies_tech` -> `context_type IN ('gate', 'calendar')`
- default / `core_course` -> `context_type IN ('calendar')`

Returns upcoming rows (`precision = 'rolling'` OR `COALESCE(date_end, date_start) >= clock.today()`), sorted by `date_start ASC NULLS LAST, key_date_id ASC`, with `label`, `precision`, `certainty`, `basis`, and `source_url`.
