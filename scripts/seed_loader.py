"""
Database Seed Loader & System Reset Engine.
Loads plain CSV/JSON files from data/seed/ in topological foreign-key order.
Idempotent, fails loudly on schema/FK mismatch, and logs row counts per table.
"""

import os
import sys
import csv
import glob
import json
import hashlib
import re
import argparse
from typing import Dict, Any, List
try:
    import psycopg
except ImportError:
    psycopg = None

try:
    from scripts.check_fk_orphans import check_all_foreign_keys
except ImportError:
    try:
        from check_fk_orphans import check_all_foreign_keys
    except ImportError:
        check_all_foreign_keys = None

try:
    from dotenv import load_dotenv
    env_file = os.path.join(os.path.dirname(__file__), "..", ".env")
    if os.path.exists(env_file):
        load_dotenv(dotenv_path=env_file)
except Exception:
    pass

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://ebuddy_user:ebuddy_password@127.0.0.1:5432/ebuddy")
LOCAL_DATABASE_URL = os.getenv("LOCAL_DATABASE_URL", "postgresql://ebuddy_user:ebuddy_password@127.0.0.1:5432/ebuddy")

# If running locally on host outside docker, resolve @db: to @127.0.0.1:
if "@db:" in DATABASE_URL and not os.path.exists("/.dockerenv"):
    DATABASE_URL = LOCAL_DATABASE_URL

if DATABASE_URL.startswith("postgresql+psycopg://"):
    PG_CONN_STRING = DATABASE_URL.replace("postgresql+psycopg://", "postgresql://")
else:
    PG_CONN_STRING = DATABASE_URL

def get_connection():
    try:
        conn = psycopg.connect(PG_CONN_STRING, connect_timeout=3)
        return conn
    except Exception as e:
        print(f"[ERROR] Could not connect to database at {PG_CONN_STRING} (timeout=3s): {e}")
        return None

def reset_database(conn):
    print("Dropping existing schemas (kb, student, plan, ops)...")
    with conn.cursor() as cur:
        cur.execute("DROP SCHEMA IF EXISTS plan CASCADE;")
        cur.execute("DROP SCHEMA IF EXISTS student CASCADE;")
        cur.execute("DROP SCHEMA IF EXISTS kb CASCADE;")
        cur.execute("DROP SCHEMA IF EXISTS ops CASCADE;")
        conn.commit()

    print("Re-executing docker/init.sql...")
    init_sql_path = os.path.join(os.path.dirname(__file__), "..", "docker", "init.sql")
    with open(init_sql_path, encoding="utf-8") as f:
        init_sql = f.read()

    with conn.cursor() as cur:
        cur.execute(init_sql)
        conn.commit()
    print("Schemas and tables successfully recreated.")

def validate_integrity_rules(file_path: str, headers: List[str], rows: List[List[str]]) -> None:
    """
    Enforces PS Data Integrity Rules (§3):
    1. verified can be TRUE only when verified_by holds a non-empty name and source_type = official.
    2. Rejects files that mix SAMPLE- rows with non-SAMPLE rows.
    """
    fname = os.path.basename(file_path)
    if not rows:
        return

    sample_prefix = "SAMPLE-"
    has_sample = False
    has_real = False

    header_indices = {h.strip().lower(): idx for idx, h in enumerate(headers)}
    v_idx = header_indices.get("verified")
    vby_idx = header_indices.get("verified_by")
    stype_idx = header_indices.get("source_type")

    for r_num, row in enumerate(rows, start=2):
        is_sample_row = any(str(cell).startswith(sample_prefix) for cell in row)
        if is_sample_row:
            has_sample = True
        else:
            has_real = True

        if has_sample and has_real:
            raise ValueError(
                f"[DATA INTEGRITY VIOLATION] File '{fname}' mixes SAMPLE- rows with real verified rows at line {r_num}! "
                f"PS Rule: The import script must refuse to load a file that mixes SAMPLE- rows with real rows."
            )

        if v_idx is not None and (vby_idx is not None or stype_idx is not None) and v_idx < len(row):
            val_v = str(row[v_idx]).strip().lower()
            if val_v in ["true", "t", "1"]:
                verified_by = str(row[vby_idx]).strip() if (vby_idx is not None and vby_idx < len(row)) else ""
                source_type = str(row[stype_idx]).strip().lower() if (stype_idx is not None and stype_idx < len(row)) else ""

                if vby_idx is not None and not verified_by:
                    raise ValueError(
                        f"[DATA INTEGRITY VIOLATION] File '{fname}' line {r_num} has verified=TRUE without verified_by! "
                        f"PS Rule: verified can be TRUE only when verified_by holds a person's name."
                    )
                if stype_idx is not None and source_type != "official":
                    raise ValueError(
                        f"[DATA INTEGRITY VIOLATION] File '{fname}' line {r_num} has verified=TRUE with non-official source_type='{source_type}'! "
                        f"PS Rule: verified can be TRUE only when source_type = official."
                    )

def load_calendar_and_weeks(conn, base_dir: str) -> tuple[int, int]:
    """Load 2026-27 events from raw institute_calendar.csv and regenerate kb.academic_calendar."""
    from app.engine.calendar_gen import load_calendar_events_from_csv, generate_academic_calendar_weeks

    raw_cal = os.path.join(base_dir, "data", "raw", "institute", "institute_calendar.csv")
    events = load_calendar_events_from_csv(raw_cal)
    weeks = generate_academic_calendar_weeks(events)

    with conn.cursor() as cur:
        cur.execute("TRUNCATE TABLE kb.calendar_event RESTART IDENTITY;")
        for ev in events:
            cur.execute(
                """
                INSERT INTO kb.calendar_event
                (session, semester_label, event_key, event, start_date, end_date, source_url, retrieved_on, verified)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s);
                """,
                (
                    ev["session"],
                    ev["semester_label"],
                    ev["event_key"],
                    ev["event"],
                    ev["start_date"],
                    ev["end_date"],
                    ev["source_url"],
                    ev["retrieved_on"],
                    ev["verified"],
                ),
            )

        cur.execute("TRUNCATE TABLE kb.academic_calendar RESTART IDENTITY;")
        for w in weeks:
            cur.execute(
                """
                INSERT INTO kb.academic_calendar
                (semester, week_number, week_start, week_type, calendar_factor, source_url, verified)
                VALUES (%s, %s, %s, %s, %s, %s, %s);
                """,
                (
                    w["semester"],
                    w["week_number"],
                    w["week_start"],
                    w["week_type"],
                    w["calendar_factor"],
                    w["source_url"],
                    w["verified"],
                ),
            )
    return len(events), len(weeks)


def load_key_dates(conn, base_dir: str) -> int:
    """Populate kb.key_date from DB tables, UPSC raw facts, and indicative 1-year projections."""
    from app.core.clock import today as clock_today
    from app.engine.key_dates import build_all_key_dates

    with conn.cursor() as cur:
        cur.execute(
            "SELECT exam_id, cycle, organiser, reg_open, reg_close, exam_dates, admit_card_date, result_date, source_url, source_type, verified, verified_by FROM kb.mba_exam_cycle;"
        )
        cols = [d[0] for d in cur.description]
        mba_cycles = [dict(zip(cols, r)) for r in cur.fetchall()]

        cur.execute(
            "SELECT id, programme_name, application_deadline, official_url, source_url, source_type, verified, verified_by FROM kb.mba_programme;"
        )
        cols = [d[0] for d in cur.description]
        mba_progs = [dict(zip(cols, r)) for r in cur.fetchall()]

        cur.execute(
            "SELECT id, exam_id, cycle, organiser, reg_open, reg_close, exam_dates, admit_card_date, result_date, source_url, source_type, verified, verified_by FROM kb.exam_cycle;"
        )
        cols = [d[0] for d in cur.description]
        gate_cycles = [dict(zip(cols, r)) for r in cur.fetchall()]

        cur.execute(
            "SELECT session, semester_label, event_key, event, start_date, end_date, source_url, verified FROM kb.calendar_event;"
        )
        cols = [d[0] for d in cur.description]
        cal_events = [dict(zip(cols, r)) for r in cur.fetchall()]

    key_dates = build_all_key_dates(
        as_of_date=clock_today(),
        mba_cycles=mba_cycles,
        mba_programmes=mba_progs,
        gate_cycles=gate_cycles,
        calendar_events=cal_events,
        upsc_facts_csv=os.path.join(base_dir, "data", "raw", "higher_studies", "upsc", "facts.csv"),
        reviewers_md_path=os.path.join(base_dir, "docs", "REVIEWERS.md"),
    )

    with conn.cursor() as cur:
        cur.execute("TRUNCATE TABLE kb.key_date;")
        for kd in key_dates:
            cur.execute(
                """
                INSERT INTO kb.key_date
                (key_date_id, context_type, context_id, event_type, date_start, date_end,
                 precision, certainty, label, basis, source_url, original_text)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
                """,
                (
                    kd["key_date_id"],
                    kd["context_type"],
                    kd["context_id"],
                    kd["event_type"],
                    kd["date_start"],
                    kd["date_end"],
                    kd["precision"],
                    kd["certainty"],
                    kd["label"],
                    kd["basis"],
                    kd["source_url"],
                    kd["original_text"],
                ),
            )
    return len(key_dates)


def verify_no_mixed_sample_kb_tables(conn) -> None:
    """Fail loudly if any kb.* table mixes SAMPLE- rows with non-SAMPLE rows."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT table_name, column_name
            FROM information_schema.columns
            WHERE table_schema = 'kb' AND data_type IN ('character varying', 'text')
            ORDER BY table_name, ordinal_position;
            """
        )
        by_tbl: Dict[str, List[str]] = {}
        for t, c in cur.fetchall():
            by_tbl.setdefault(t, []).append(c)

        for t, cols in by_tbl.items():
            cur.execute(f"SELECT COUNT(*) FROM kb.{t};")
            total = cur.fetchone()[0]
            if total == 0:
                continue
            conds = " OR ".join(f"{c} LIKE 'SAMPLE-%%'" for c in cols)
            cur.execute(f"SELECT COUNT(*) FROM kb.{t} WHERE {conds};")
            sample_cnt = cur.fetchone()[0]
            if 0 < sample_cnt < total:
                raise ValueError(
                    f"[DATA INTEGRITY VIOLATION] Table 'kb.{t}' mixes SAMPLE- rows ({sample_cnt}) with non-SAMPLE rows ({total - sample_cnt})!"
                )


def load_csv(conn, file_path: str, table_name: str) -> int:
    if not os.path.exists(file_path):
        return 0

    with open(file_path, encoding="utf-8") as f:
        reader = csv.reader(f)
        try:
            headers = next(reader)
        except StopIteration:
            return 0

        rows = list(reader)
        if not rows:
            return 0

        # Validate PS Integrity rules before inserting into database
        validate_integrity_rules(file_path, headers, rows)

        placeholders = ", ".join(["%s"] * len(headers))
        cols = ", ".join([f'"{h.strip()}"' for h in headers])
        query = f"INSERT INTO {table_name} ({cols}) VALUES ({placeholders});"

        # Field index lookups for table-specific data fixes
        header_map = {h: i for i, h in enumerate(headers)}

        with conn.cursor() as cur:
            # Clean empty strings to None and apply normalization
            cleaned_rows = []
            for r in rows:
                row_vals = [None if (val == "" or str(val).lower() == "nan") else val for val in r]

                # Normalizations for programme_requirement
                if table_name == "kb.programme_requirement":
                    if "slot_type" in header_map:
                        st_idx = header_map["slot_type"]
                        if row_vals[st_idx]:
                            row_vals[st_idx] = str(row_vals[st_idx]).lower().strip()
                    if "course_type" in header_map:
                        ct_idx = header_map["course_type"]
                        if row_vals[ct_idx]:
                            row_vals[ct_idx] = str(row_vals[ct_idx]).lower().strip()
                    if "semester_number" in header_map:
                        sem_idx = header_map["semester_number"]
                        cid_idx = header_map.get("course_id")
                        cid_val = row_vals[cid_idx] if cid_idx is not None else None
                        sem_val = row_vals[sem_idx]
                        # Null semester patches
                        if (sem_val is None or str(sem_val).strip() == "") and cid_val == "EC2L005":
                            row_vals[sem_idx] = 3
                        elif (sem_val is None or str(sem_val).strip() == "") and cid_val == "EC6L004":
                            row_vals[sem_idx] = 7
                        elif sem_val is not None and str(sem_val).strip() != "":
                            try:
                                row_vals[sem_idx] = int(float(str(sem_val).strip()))
                            except (ValueError, TypeError):
                                pass

                cleaned_rows.append(row_vals)
            cur.executemany(query, cleaned_rows)
            return len(rows)

def load_json(conn, file_path: str, table_name: str, cols: List[str]) -> int:
    if not os.path.exists(file_path):
        return 0

    with open(file_path, encoding="utf-8") as f:
        items = json.load(f)

    if not items:
        return 0

    placeholders = ", ".join(["%s"] * len(cols))
    col_str = ", ".join([f'"{c.strip()}"' for c in cols])
    query = f"INSERT INTO {table_name} ({col_str}) VALUES ({placeholders});"

    rows = []
    for item in items:
        row = []
        for col in cols:
            val = item.get(col)
            if isinstance(val, (dict, list)):
                row.append(json.dumps(val))
            else:
                row.append(val)
        rows.append(row)

    with conn.cursor() as cur:
        cur.executemany(query, rows)
    return len(rows)

def _read_persona_goal_id(persona_yaml_path: str) -> str:
    """Extracts goal_id from app/personas/<persona>/persona.yaml."""
    if not os.path.exists(persona_yaml_path):
        raise FileNotFoundError(f"Persona spec missing: {persona_yaml_path}")
    with open(persona_yaml_path, "r", encoding="utf-8") as f:
        text = f.read()
    try:
        import yaml
        data = yaml.safe_load(text) or {}
        if data.get("goal_id"):
            return str(data["goal_id"]).strip()
    except ImportError:
        pass
    m = re.search(r'^goal_id:\s*["\']?([^"\'\s#]+)', text, re.MULTILINE)
    if m:
        return m.group(1).strip()
    raise ValueError(f"Missing goal_id in {persona_yaml_path}")


def load_persona_students(conn, base_dir: str) -> Dict[str, int]:
    """
    Loads every persona student directly from data/seed/personas/*/students.csv
    and app/personas/*/persona.yaml into student.student, student.completed_course,
    and student.goal (with is_active=TRUE).
    """
    prog_req_path = os.path.join(base_dir, "data", "seed", "kb", "programme_requirement.csv")
    course_sem_map: Dict[tuple, int] = {}
    if os.path.exists(prog_req_path):
        with open(prog_req_path, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                pid = (r.get("programme_id") or "").strip()
                cid = (r.get("course_id") or "").strip()
                sem_raw = (r.get("semester_number") or "").strip()
                if pid and cid and sem_raw:
                    try:
                        course_sem_map[(pid, cid)] = int(float(sem_raw))
                    except ValueError:
                        pass

    persona_files = sorted(glob.glob(os.path.join(base_dir, "data", "seed", "personas", "*", "students.csv")))
    student_rows = []
    completed_rows = []
    goal_rows = []

    for csv_path in persona_files:
        persona_id = os.path.basename(os.path.dirname(csv_path))
        goal_id = _read_persona_goal_id(os.path.join(base_dir, "app", "personas", persona_id, "persona.yaml"))

        with open(csv_path, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                sid = r["student_id"].strip()
                display_name = (r.get("name") or "").strip() or sid
                prog_id = r["programme_id"].strip()
                curr_sem = int(r["current_semester"])
                year = max(1, (curr_sem + 1) // 2)
                cgpa = float(r["cgpa"]) if r.get("cgpa") else 8.0
                backlogs = int(r.get("backlogs") or 0)
                is_syn = str(r.get("is_synthetic", "True")).strip().lower() in ("true", "t", "1", "yes")

                student_rows.append((sid, display_name, prog_id, year, curr_sem, cgpa, backlogs, is_syn, persona_id))
                goal_rows.append((sid, goal_id, 1, True))

                completed_raw = r.get("completed_courses") or ""
                seen_courses = set()
                for c in completed_raw.split(";"):
                    cid = c.strip()
                    if not cid or cid in seen_courses:
                        continue
                    seen_courses.add(cid)
                    c_sem = course_sem_map.get((prog_id, cid), 1)
                    # Synthetic persona CSV lists completed course IDs without grades -> documented 'PASS' placeholder flagged as placeholder
                    completed_rows.append((sid, cid, "PASS", c_sem, False, True))

    with conn.cursor() as cur:
        if student_rows:
            cur.executemany(
                """
                INSERT INTO student.student
                (student_id, display_name, programme_id, year, current_semester, cgpa, backlogs, is_synthetic, persona_tag)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (student_id) DO UPDATE SET
                    display_name = EXCLUDED.display_name,
                    programme_id = EXCLUDED.programme_id,
                    year = EXCLUDED.year,
                    current_semester = EXCLUDED.current_semester,
                    cgpa = EXCLUDED.cgpa,
                    backlogs = EXCLUDED.backlogs,
                    is_synthetic = EXCLUDED.is_synthetic,
                    persona_tag = EXCLUDED.persona_tag;
                """,
                student_rows,
            )
        if completed_rows:
            cur.executemany(
                """
                INSERT INTO student.completed_course
                (student_id, course_id, grade, semester, is_backlog, is_placeholder_grade)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (student_id, course_id) DO NOTHING;
                """,
                completed_rows,
            )
        if goal_rows:
            cur.executemany(
                """
                INSERT INTO student.goal (student_id, goal_id, priority, is_active)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (student_id, goal_id) DO UPDATE SET is_active = EXCLUDED.is_active;
                """,
                goal_rows,
            )

    return {
        "student.student": len(student_rows),
        "student.completed_course": len(completed_rows),
        "student.goal": len(goal_rows),
    }


def load_mba_exercises_into_kb(conn, base_dir: str) -> int:
    """
    Maps data/seed/mba/mba_practice_items.csv (already loaded into kb.mba_practice_item)
    into kb.exercise without duplicating the CSV.
    - exercise_id = "MBA_" + item id
    - skill_id mapped by section (QA -> SKILL_MBA_QA, DILR -> SKILL_MBA_DILR, VARC -> SKILL_MBA_VARC)
    - difficulty 1/2/3 -> 25/50/75
    - status = 'draft_for_review' (team-written items are not 'verified'; rubric preserves team-reviewed note)
    - MCQs are deterministically rebalanced via cyclic rotation if any letter > 40%
    - numeric (TITA) items have options=NULL and answer_key.tolerance=0
    """
    path = os.path.join(base_dir, "data", "seed", "mba", "mba_practice_items.csv")
    if not os.path.exists(path):
        return 0

    with open(path, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return 0

    section_skill = {
        "QA": "SKILL_MBA_QA",
        "DILR": "SKILL_MBA_DILR",
        "VARC": "SKILL_MBA_VARC",
    }
    diff_map = {1: 25, 2: 50, 3: 75}
    letters = ["A", "B", "C", "D"]

    mcqs = [r for r in rows if r["type"].strip().lower() == "mcq"]
    letter_counts = {k: 0 for k in letters}
    for r in mcqs:
        ans_l = r["answer"].strip().upper()
        if ans_l in letter_counts:
            letter_counts[ans_l] += 1
    needs_rebalance = bool(mcqs) and max(letter_counts.values()) / len(mcqs) > 0.40

    rebalanced_targets: Dict[str, str] = {}
    if needs_rebalance:
        ordered_mcqs = sorted(
            mcqs,
            key=lambda r: hashlib.sha256(f"MBA_{r['id']}".encode("utf-8")).hexdigest(),
        )
        for idx, r in enumerate(ordered_mcqs):
            rebalanced_targets[r["id"]] = letters[idx % 4]

    insert_rows = []
    for r in rows:
        ex_id = f"MBA_{r['id'].strip()}"
        sec = r["section"].strip().upper()
        skill_id = section_skill[sec]
        kind = "mcq" if r["type"].strip().lower() == "mcq" else "numeric"
        difficulty = diff_map.get(int(float(r["difficulty"])), 50)
        prompt = r["stem"].strip()
        explanation = r.get("explanation", "").strip()

        if kind == "mcq":
            orig_opts = [
                r["option_a"].strip(),
                r["option_b"].strip(),
                r["option_c"].strip(),
                r["option_d"].strip(),
            ]
            orig_letter = r["answer"].strip().upper()
            orig_idx = letters.index(orig_letter)
            target_letter = rebalanced_targets.get(r["id"], orig_letter)
            target_idx = letters.index(target_letter)
            shift = (orig_idx - target_idx) % 4
            new_opts = orig_opts[shift:] + orig_opts[:shift]
            opts_json = json.dumps({letters[i]: new_opts[i] for i in range(4)})
            ans_json = json.dumps({
                "correct_option": target_letter,
                "explanation": explanation,
            })
        else:
            opts_json = None
            ans_json = json.dumps({
                "value": r["answer"].strip(),
                "explanation": explanation,
                "tolerance": 0,
            })

        rubric = f"Team-written CAT {sec} ({r.get('topic', '').strip()}) item; team-written, not yet reviewed"
        insert_rows.append((
            ex_id,
            skill_id,
            None,
            kind,
            difficulty,
            prompt,
            opts_json,
            ans_json,
            rubric,
            2,
            "draft_for_review",
            "TEAM_MBA_DATASET",
            "CC-BY-4.0",
            "data/seed/mba/mba_practice_items.csv",
        ))

    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO kb.exercise
            (exercise_id, skill_id, module_id, kind, difficulty, prompt, options, answer_key, rubric, est_minutes, status, source_id, licence, source_url)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (exercise_id) DO UPDATE SET
                skill_id = EXCLUDED.skill_id,
                kind = EXCLUDED.kind,
                difficulty = EXCLUDED.difficulty,
                prompt = EXCLUDED.prompt,
                options = EXCLUDED.options,
                answer_key = EXCLUDED.answer_key,
                rubric = EXCLUDED.rubric,
                status = EXCLUDED.status,
                source_id = EXCLUDED.source_id,
                source_url = EXCLUDED.source_url;
            """,
            insert_rows,
        )
    return len(insert_rows)


def load_all_seeds(conn):
    print("Loading seed files from data/seed/ in topological FK order...")
    seed_kb = os.path.join(os.path.dirname(__file__), "..", "data", "seed", "kb")
    seed_student = os.path.join(os.path.dirname(__file__), "..", "data", "seed", "student")

    table_load_order = [
        # KB base
        (load_csv, os.path.join(seed_kb, "source.csv"), "kb.source"),
        (load_csv, os.path.join(seed_kb, "department.csv"), "kb.department"),
        (load_csv, os.path.join(seed_kb, "programme.csv"), "kb.programme"),
        (load_csv, os.path.join(seed_kb, "course.csv"), "kb.course"),
        (load_csv, os.path.join(seed_kb, "course_alias.csv"), "kb.course_alias"),
        (load_csv, os.path.join(seed_kb, "course_prerequisite.csv"), "kb.course_prerequisite"),
        (load_csv, os.path.join(seed_kb, "course_offering.csv"), "kb.course_offering"),
        (load_csv, os.path.join(seed_kb, "programme_requirement.csv"), "kb.programme_requirement"),
        (load_csv, os.path.join(seed_kb, "slot_option.csv"), "kb.slot_option"),
        (load_csv, os.path.join(seed_kb, "minor.csv"), "kb.minor"),
        (load_csv, os.path.join(seed_kb, "minor_course.csv"), "kb.minor_course"),
        (lambda c, p, t: load_json(c, p, t, ["rule_id", "rule_type", "parameters", "human_text", "status", "source_id"]),
         os.path.join(seed_kb, "academic_rule.json"), "kb.academic_rule"),
        (load_csv, os.path.join(seed_kb, "skill.csv"), "kb.skill"),
        (load_csv, os.path.join(seed_kb, "skill_prerequisite.csv"), "kb.skill_prerequisite"),
        (load_csv, os.path.join(seed_kb, "course_skill.csv"), "kb.course_skill"),
        (load_csv, os.path.join(seed_kb, "module.csv"), "kb.module"),
        (load_csv, os.path.join(seed_kb, "module_skill.csv"), "kb.module_skill"),
        (load_csv, os.path.join(seed_kb, "resource.csv"), "kb.resource"),
        (load_csv, os.path.join(seed_kb, "resource_skill.csv"), "kb.resource_skill"),
        (load_csv, os.path.join(seed_kb, "resource_course.csv"), "kb.resource_course"),
        (load_csv, os.path.join(seed_kb, "exercise.csv"), "kb.exercise"),
        (load_csv, os.path.join(seed_kb, "goal.csv"), "kb.goal"),
        (load_csv, os.path.join(seed_kb, "goal_skill_requirement.csv"), "kb.goal_skill_requirement"),
        (load_csv, os.path.join(seed_kb, "goal_milestone.csv"), "kb.goal_milestone"),
        (lambda c, p, t: load_json(c, p, t, ["criteria_id", "goal_id", "skill_id", "criteria", "status", "source_id"]),
         os.path.join(seed_kb, "mastery_criteria.json"), "kb.mastery_criteria"),
        (load_csv, os.path.join(seed_kb, "research_area.csv"), "kb.research_area"),
        (load_csv, os.path.join(seed_kb, "faculty.csv"), "kb.faculty"),
        (load_csv, os.path.join(seed_kb, "research_project.csv"), "kb.research_project"),
        (load_csv, os.path.join(seed_kb, "consultancy_engagement.csv"), "kb.consultancy_engagement"),
        (load_csv, os.path.join(seed_kb, "publication.csv"), "kb.publication"),
        (load_csv, os.path.join(seed_kb, "project_faculty.csv"), "kb.project_faculty"),
        (load_csv, os.path.join(seed_kb, "project_keyword.csv"), "kb.project_keyword"),
        (load_csv, os.path.join(seed_kb, "keyword_skill.csv"), "kb.keyword_skill"),
        (load_csv, os.path.join(seed_kb, "data_issue.csv"), "kb.data_issue"),

        # Core to Core feature tables (Section 5 & 6)
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_core", "area_skills.csv"), "kb.area_skill"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_core", "faculty_areas.csv"), "kb.faculty_area"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_core", "papers.csv"), "kb.paper"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_core", "paper_authors.csv"), "kb.paper_author"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_core", "paper_chunks.csv"), "kb.paper_chunk"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_core", "paper_skills.csv"), "kb.paper_skill"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_core", "taster_tasks.csv"), "kb.taster_task"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_core", "industry_milestones.csv"), "kb.industry_milestone"),

        # Student data
        (load_csv, os.path.join(seed_student, "student.csv"), "student.student"),
        (load_csv, os.path.join(seed_student, "completed_course.csv"), "student.completed_course"),
        (load_csv, os.path.join(seed_student, "student_goal.csv"), "student.goal"),
        (load_csv, os.path.join(seed_student, "interest.csv"), "student.interest"),
        (load_csv, os.path.join(seed_student, "constraint.csv"), "student.constraint"),
        (load_csv, os.path.join(seed_student, "preference.csv"), "student.preference"),

        # General MBA Track tables (/data/seed/mba/)
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba", "mba_routes.csv"), "kb.mba_route"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba", "mba_exams.csv"), "kb.mba_exam"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba", "mba_exam_cycles.csv"), "kb.mba_exam_cycle"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba", "mba_exam_sections.csv"), "kb.mba_exam_section"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba", "mba_syllabus_topics.csv"), "kb.mba_syllabus_topic"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba", "mba_institutions.csv"), "kb.mba_institution"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba", "mba_programmes.csv"), "kb.mba_programme"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba", "mba_admission_stats.csv"), "kb.mba_admission_stat"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba", "mba_milestones.csv"), "kb.mba_milestone"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba", "mba_prep_templates.csv"), "kb.mba_prep_template"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba", "mba_template_phases.csv"), "kb.mba_template_phase"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba", "mba_practice_items.csv"), "kb.mba_practice_item"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba", "mba_interview_questions.csv"), "kb.mba_interview_question"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba", "mba_interview_rubric.csv"), "kb.mba_interview_rubric"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba", "mba_application_checklist_items.csv"), "kb.mba_application_checklist_item"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba", "mba_learning_methods.csv"), "kb.mba_learning_method"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba", "mba_resources.csv"), "kb.mba_resource"),

        # Core to MBA tables (/data/seed/core_to_mba/)
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mba", "career_paths.csv"), "kb.career_path"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mba", "branch_pi_topics.csv"), "kb.branch_pi_topic"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mba", "branch_pi_questions.csv"), "kb.branch_pi_question"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mba", "profile_audit_rubric.csv"), "kb.profile_audit_rubric"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mba", "profile_actions.csv"), "kb.profile_action"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mba", "story_drafts.csv"), "student.story_draft"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mba", "decision_options.csv"), "student.decision_option"),

        # Core to M.Tech & Higher Studies feature tables (§6)
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mtech", "routes.csv"), "kb.route"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mtech", "exams.csv"), "kb.exam"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mtech", "exam_cycles.csv"), "kb.exam_cycle"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mtech", "exam_papers.csv"), "kb.exam_paper"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mtech", "syllabus_topics.csv"), "kb.syllabus_topic"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mtech", "topic_weightage.csv"), "kb.topic_weightage"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mtech", "course_topic_map.csv"), "kb.course_topic_map"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mtech", "pyq_items.csv"), "kb.pyq_item"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mtech", "institutions.csv"), "kb.institution"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mtech", "programmes.csv"), "kb.higher_programme"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mtech", "admission_stats.csv"), "kb.admission_stat"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mtech", "psus.csv"), "kb.psu"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mtech", "psu_cycles.csv"), "kb.psu_cycle"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mtech", "counselling_cycles.csv"), "kb.counselling_cycle"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mtech", "prep_templates.csv"), "kb.prep_template"),
        (load_csv, os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mtech", "template_phases.csv"), "kb.template_phase"),
    ]

    total_loaded = 0
    print("\n--- Seed Insertion Summary ---")
    try:
        with conn.transaction():
            for loader_func, fpath, tname in table_load_order:
                if os.path.exists(fpath):
                    count = loader_func(conn, fpath, tname)
                    print(f"  {tname:35s}: {count:5d} rows loaded from {os.path.basename(fpath)}")
                    total_loaded += count
                else:
                    # Table seed file does not exist yet (e.g. Phase 3 student seeds)
                    pass

            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
            if base_dir not in sys.path:
                sys.path.insert(0, base_dir)

            cal_ev_cnt, cal_wk_cnt = load_calendar_and_weeks(conn, base_dir)
            print(f"  {'kb.calendar_event':35s}: {cal_ev_cnt:5d} rows loaded from institute_calendar.csv")
            print(f"  {'kb.academic_calendar':35s}: {cal_wk_cnt:5d} weekly rows regenerated from kb.calendar_event")
            total_loaded += cal_ev_cnt + cal_wk_cnt

            kd_cnt = load_key_dates(conn, base_dir)
            print(f"  {'kb.key_date':35s}: {kd_cnt:5d} rows parsed & projected")
            total_loaded += kd_cnt

            verify_no_mixed_sample_kb_tables(conn)

            mba_ex_count = load_mba_exercises_into_kb(conn, base_dir)
            print(f"  {'kb.exercise (mba)':35s}: {mba_ex_count:5d} rows mapped from mba_practice_items.csv")
            total_loaded += mba_ex_count

            persona_counts = load_persona_students(conn, base_dir)
            for tname, cnt in persona_counts.items():
                print(f"  {tname:35s}: {cnt:5d} rows loaded from data/seed/personas/*/students.csv")
                total_loaded += cnt

            # Clear ops.reprocess_queue so initial seed insertions don't leave spurious pending events
            with conn.cursor() as cur:
                cur.execute("TRUNCATE TABLE ops.reprocess_queue;")
            print("  ops.reprocess_queue: Truncated to 0 (clean state after initial seed load)")

            # Write seed completion marker inside the SAME transaction
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO ops.seed_state (id, status, total_rows, completed_at, seed_version)
                    VALUES (1, 'completed', %s, CURRENT_TIMESTAMP, 'v1')
                    ON CONFLICT (id) DO UPDATE
                    SET status = 'completed', total_rows = %s, completed_at = CURRENT_TIMESTAMP;
                """, (total_loaded, total_loaded))
            print(f"  ops.seed_state: Marked 'completed' with {total_loaded} total rows")
        print("\n[OK] Entire seed dataset loaded and committed in single transaction.")
    except Exception as e:
        print(f"\n[FAILED] Error during seed load: {e}. Transaction rolled back.")
        conn.rollback()
        raise

    print(f"\nTotal rows loaded: {total_loaded}")
    
    print("\n--- Verified PostgreSQL Database Row Counts ---")
    verified_tables = [
        "kb.source", "kb.department", "kb.programme", "kb.course",
        "kb.course_alias", "kb.course_prerequisite", "kb.course_offering",
        "kb.programme_requirement", "kb.slot_option", "kb.minor",
        "kb.minor_course", "kb.academic_rule", "kb.skill",
        "kb.resource", "kb.resource_course", "kb.goal",
        "kb.mastery_criteria", "kb.research_area", "kb.faculty",
        "kb.research_project", "kb.consultancy_engagement", "kb.publication",
        "kb.project_faculty", "kb.project_keyword", "kb.data_issue",
        "kb.academic_calendar", "kb.calendar_event", "kb.key_date",
        "kb.area_skill", "kb.faculty_area",
        "kb.paper", "kb.paper_author", "kb.paper_chunk", "kb.paper_skill",
        "kb.taster_task", "kb.industry_milestone",
        "student.student", "student.completed_course", "student.goal"
    ]
    with conn.cursor() as cur:
        for t in verified_tables:
            try:
                cur.execute(f"SELECT COUNT(*) FROM {t};")
                cnt = cur.fetchone()[0]
                print(f"  {t:35s}: {cnt:5d} rows in DB")
            except Exception as e:
                print(f"  {t:35s}: Error checking count: {e}")
    generate_mba_data_quality_report()
    generate_data_quality_report()
    return total_loaded

def generate_mba_data_quality_report(report_path: str = "docs/core_to_mba_data_quality_report.md") -> str:
    """
    Generates Data Quality and Integrity Audit Report for MBA and Core to MBA datasets (§3).
    Audits:
    - foreign key integrity
    - missing required fields
    - unreviewed items used in scored diagnostics (strictly flagged)
    - conflicting values across sources
    - counts by institution type, exam sections, and branch career paths
    """
    mba_seed_dir = os.path.join(os.path.dirname(__file__), "..", "data", "seed", "mba")
    c2m_seed_dir = os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mba")
    report_lines = [
        "# Core to MBA Seed Data Quality & Integrity Report",
        "",
        f"*Generated automatically from `{mba_seed_dir}` and `{c2m_seed_dir}`.*",
        "",
        "## 1. Executive Summary",
        ""
    ]

    issues = []

    # 1. Institutions & Programmes
    inst_file = os.path.join(mba_seed_dir, "mba_institutions.csv")
    prog_file = os.path.join(mba_seed_dir, "mba_programmes.csv")
    stat_file = os.path.join(mba_seed_dir, "mba_admission_stats.csv")
    cycle_file = os.path.join(mba_seed_dir, "mba_exam_cycles.csv")
    items_file = os.path.join(mba_seed_dir, "mba_practice_items.csv")
    career_file = os.path.join(c2m_seed_dir, "career_paths.csv")

    institutions = {}
    inst_types = {}
    if os.path.exists(inst_file):
        with open(inst_file, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                institutions[r["id"]] = r
                itype = r.get("type", "Unknown")
                inst_types[itype] = inst_types.get(itype, 0) + 1

    programmes = {}
    if os.path.exists(prog_file):
        with open(prog_file, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                pid = r["id"]
                programmes[pid] = r
                iid = r.get("institution_id")
                if iid not in institutions:
                    issues.append(f"Foreign Key Error: Programme `{pid}` references unknown institution `{iid}`.")
                if not r.get("exams_accepted"):
                    issues.append(f"Programme without accepted exams: `{pid}`.")
                if not r.get("application_deadline"):
                    issues.append(f"Programme without deadline: `{pid}`.")

    # 2. Exam Cycles
    cycle_count = 0
    if os.path.exists(cycle_file):
        with open(cycle_file, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                cycle_count += 1
                cid = r.get("exam_id")
                if not r.get("exam_dates") or not r.get("source_url"):
                    issues.append(f"Exam cycle `{cid}` missing dates or source URL.")

    # 3. Admission Stats
    stat_count = 0
    if os.path.exists(stat_file):
        with open(stat_file, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                stat_count += 1
                sid = r.get("programme_id")
                if sid not in programmes:
                    issues.append(f"Foreign Key Error: AdmissionStat references unknown programme `{sid}`.")
                if not r.get("year") or not r.get("category") or not r.get("cutoff_value"):
                    issues.append(f"Cut-off row for `{sid}` missing year, category or cutoff.")

    # 4. Practice Items Audit (Unreviewed check)
    section_counts = {}
    unreviewed_items = 0
    if os.path.exists(items_file):
        with open(items_file, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                sec = r.get("section", "Unknown")
                section_counts[sec] = section_counts.get(sec, 0) + 1
                is_reviewed = str(r.get("reviewed", "FALSE")).lower() == "true"
                if not is_reviewed:
                    unreviewed_items += 1

    if unreviewed_items > 0:
        issues.append(f"Data Integrity Error: {unreviewed_items} practice items are unreviewed! Unreviewed items cannot be used in scored diagnostics.")

    # 5. Career Paths
    career_counts = {"EE": 0, "MM": 0, "any": 0}
    if os.path.exists(career_file):
        with open(career_file, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                br = r.get("branch", "any")
                career_counts[br] = career_counts.get(br, 0) + 1

    report_lines.append(f"- **Total B-Schools / Institutions Cataloged:** {len(institutions)}")
    report_lines.append(f"- **Total Management Programmes:** {len(programmes)}")
    report_lines.append(f"- **Total Admission Cut-off Stats:** {stat_count}")
    report_lines.append(f"- **Total Practice Items Audited:** {sum(section_counts.values())}")
    report_lines.append(f"- **Unreviewed Items Count:** {unreviewed_items} (Strictly 0 allowed in scored diagnostic)")
    report_lines.append(f"- **Data Integrity Issues Found:** {len(issues)}")
    report_lines.append("")
    report_lines.append("## 2. Counts by Institution Type")
    report_lines.append("")
    for itype, count in sorted(inst_types.items()):
        report_lines.append(f"- **{itype}:** {count}")
    report_lines.append("")
    report_lines.append("## 3. Practice Items by Section")
    report_lines.append("")
    for sec, count in sorted(section_counts.items()):
        report_lines.append(f"- **{sec}:** {count} items")
    report_lines.append("")
    report_lines.append("## 4. Career Paths by Core Branch")
    report_lines.append("")
    for br, count in sorted(career_counts.items()):
        report_lines.append(f"- **{br.upper()} Aligned Management Paths:** {count}")
    report_lines.append("")
    report_lines.append("## 5. Integrity Audit & Validation Log")
    report_lines.append("")
    if not issues:
        report_lines.append("✅ **Zero Data Integrity Issues:** All foreign keys, required fields, and cycle dates passed validation.")
    else:
        for iss in issues:
            report_lines.append(f"- ⚠️ {iss}")

    report_text = "\n".join(report_lines) + "\n"
    full_path = os.path.join(os.path.dirname(__file__), "..", report_path)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    with open(full_path, "w", encoding="utf-8") as f:
        f.write(report_text)
    print(f"Data quality report successfully written to {report_path} (Issues: {len(issues)}).")
    return report_text


def generate_data_quality_report(report_path: str = "docs/core_to_mtech_data_quality_report.md") -> str:
    """
    Generates a structured Data Quality & Integrity Report (§3):
    - missing required fields, unknown foreign keys, duplicates
    - exam cycles without dates or sources
    - programmes without accepted exams or deadlines
    - cut-off rows without a year, category and round
    - deadlines in the past for the current cycle
    - conflicting values for the same field from two sources
    - counts by institute type and branch
    """
    seed_dir = os.path.join(os.path.dirname(__file__), "..", "data", "seed", "core_to_mtech")
    report_lines = [
        "# Core to M.Tech Seed Data Quality & Integrity Report",
        "",
        f"*Generated automatically on seed import from `{seed_dir}`.*",
        "",
        "## 1. Executive Summary",
        ""
    ]

    issues = []
    
    # 1. Institutions & Programmes
    inst_file = os.path.join(seed_dir, "institutions.csv")
    prog_file = os.path.join(seed_dir, "programmes.csv")
    stat_file = os.path.join(seed_dir, "admission_stats.csv")
    cycle_file = os.path.join(seed_dir, "exam_cycles.csv")

    institutions = {}
    inst_types = {}
    if os.path.exists(inst_file):
        with open(inst_file, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                institutions[r["id"]] = r
                itype = r.get("type", "Unknown")
                inst_types[itype] = inst_types.get(itype, 0) + 1

    programmes = {}
    branch_counts = {"EE": 0, "MM": 0, "Interdisciplinary": 0}
    if os.path.exists(prog_file):
        with open(prog_file, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                pid = r["id"]
                programmes[pid] = r
                iid = r.get("institution_id")
                if iid not in institutions:
                    issues.append(f"Foreign Key Error: Programme `{pid}` references unknown institution `{iid}`.")
                if not r.get("exams_accepted"):
                    issues.append(f"Programme without accepted exams: `{pid}`.")
                if not r.get("application_deadline"):
                    issues.append(f"Programme without deadline: `{pid}`.")
                b_elig = r.get("branches_eligible", "")
                if "BTECH_EE" in b_elig:
                    branch_counts["EE"] += 1
                if "BTECH_MM" in b_elig:
                    branch_counts["MM"] += 1
                if "Interdisciplinary" in r.get("department", ""):
                    branch_counts["Interdisciplinary"] += 1

    # 2. Exam Cycles
    if os.path.exists(cycle_file):
        with open(cycle_file, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                cid = r["id"]
                if not r.get("exam_dates") or not r.get("source_url"):
                    issues.append(f"Exam cycle `{cid}` missing dates or source URL.")

    # 3. Admission Stats
    stat_count = 0
    if os.path.exists(stat_file):
        with open(stat_file, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                stat_count += 1
                sid = r["id"]
                pid = r.get("programme_id")
                if pid not in programmes:
                    issues.append(f"Foreign Key Error: AdmissionStat `{sid}` references unknown programme `{pid}`.")
                if not r.get("year") or not r.get("category") or not r.get("round"):
                    issues.append(f"Cut-off row `{sid}` missing year, category or round.")

    report_lines.append(f"- **Total Institutions Cataloged:** {len(institutions)}")
    report_lines.append(f"- **Total Higher Programmes:** {len(programmes)}")
    report_lines.append(f"- **Total Admission Cut-off Stats:** {stat_count}")
    report_lines.append(f"- **Data Integrity Issues Found:** {len(issues)}")
    report_lines.append("")
    report_lines.append("## 2. Counts by Institute Type")
    report_lines.append("")
    for itype, count in sorted(inst_types.items()):
        report_lines.append(f"- **{itype}:** {count}")
    report_lines.append("")
    report_lines.append("## 3. Programme Coverage by Branch")
    report_lines.append("")
    for br, count in branch_counts.items():
        report_lines.append(f"- **{br} Eligible Programmes:** {count}")
    report_lines.append("")
    report_lines.append("## 4. Integrity Audit & Validation Log")
    report_lines.append("")
    if not issues:
        report_lines.append("✅ **Zero Data Integrity Issues:** All foreign keys, required fields, and cycle dates passed validation.")
    else:
        for iss in issues:
            report_lines.append(f"- ⚠️ {iss}")

    report_text = "\n".join(report_lines) + "\n"
    full_path = os.path.join(os.path.dirname(__file__), "..", report_path)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    with open(full_path, "w", encoding="utf-8") as f:
        f.write(report_text)
    print(f"Data quality report successfully written to {report_path} (Issues: {len(issues)}).")
    return report_text

def main():
    parser = argparse.ArgumentParser(description="Load seed CSV/JSON files into PostgreSQL database.")
    parser.add_argument("--reset", action="store_true", help="Drop and recreate schemas before loading seeds.")
    args = parser.parse_args()

    # Pre-load foreign key orphan check
    if check_all_foreign_keys:
        print("Checking foreign key integrity across seed files...")
        orphans = check_all_foreign_keys()
        if orphans:
            print(f"\n[FAILED] Pre-load check detected {len(orphans)} foreign key orphan violation(s):")
            for o in orphans:
                print(f"  {o['file']}:{o['row']} {o['column']}='{o['value']}' -> {o['referenced_table']}({o['referenced_column']})")
            print("\nAborting database seed loader: database state left unchanged.")
            sys.exit(1)
        print("[OK] Foreign key pre-check passed with 0 orphans.")

    # Always generate data quality report on run
    generate_mba_data_quality_report()

    conn = get_connection()
    if not conn:
        print("[FAILED] Database unavailable. Exiting.")
        sys.exit(1)

    try:
        if args.reset:
            reset_database(conn)
        load_all_seeds(conn)
        print("Database operation complete.")
    except Exception as e:
        print(f"\n[FAILED] Database seed loader failed: {e}")
        sys.exit(1)
    finally:
        conn.close()

if __name__ == "__main__":
    main()
