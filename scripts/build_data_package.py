"""Builds the four data files of the end-term submission from the repository's own data.

    python scripts/build_data_package.py               # all four files
    python scripts/build_data_package.py --no-schema   # skip schema.md (needs the ebuddy_db container)

Writes, under data/:
  student_profiles.csv     the 75 synthetic profiles, one row each, flattened from data/seed/student/*
  sources.csv              every web source and learning link the data cites, with an access date and where that date comes from
  schema.md                every table of the running PostgreSQL database (kb, student, plan, ops) with columns and keys
  data_quality_report.md   completeness, provenance, integrity and link metrics computed from the seed data

Everything is read from files in the repository (and, for schema.md, from the database the app runs on), so rerunning
gives the same output for the same data. Nothing here calls the network.
"""
from __future__ import annotations

import argparse
import collections
import csv
import glob
import json
import os
import re
import subprocess
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
SEED = os.path.join(DATA, "seed")

# kept in step with app/api/buddy.py GOAL_FAMILY (a test checks they match)
GOAL_FAMILY = {
    "GOAL_TRACK_SDE": "SDE", "GOAL_TRACK_DA": "Data Analyst", "GOAL_TRACK_AIML": "AI / ML",
    "GOAL_MBA_CAT": "MBA", "GOAL_UPSC_CSE": "UPSC", "GOAL_STARTUP_FOUNDER": "Startup",
    "GOAL_EE_RES_HIGHER_STUDIES": "Higher Studies", "GOAL_MM_RES_HIGHER_STUDIES": "Higher Studies",
}
TRUE = {"true", "1", "yes", "y"}
URL_RE = re.compile(r"^https?://", re.I)


def family(goal_id: str) -> str:
    return GOAL_FAMILY.get(goal_id, "Core")


def rel(path: str) -> str:
    return os.path.relpath(path, ROOT).replace("\\", "/")


def read_csv(path: str) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def write_csv(path: str, header: list[str], rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=header, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


_git_dates: dict[str, str] = {}


def added_on(path: str) -> str:
    """Date the file first entered git: the best available access date when a table records none."""
    r = rel(path)
    if r not in _git_dates:
        try:
            out = subprocess.run(["git", "log", "--diff-filter=A", "--follow", "--format=%ad", "--date=short", "--", r],
                                 cwd=ROOT, capture_output=True, text=True, timeout=60).stdout.split()
            _git_dates[r] = out[-1] if out else ""
        except Exception:
            _git_dates[r] = ""
    return _git_dates[r]


def all_csvs() -> list[str]:
    files = []
    for base in ("data/seed", "data/raw", "sde/output", "da/output", "aiml/output"):
        files += glob.glob(os.path.join(ROOT, base, "**", "*.csv"), recursive=True)
    return sorted(files)


# ======================================================================== student_profiles.csv
def build_profiles() -> list[dict]:
    st = os.path.join(SEED, "student")
    students = read_csv(os.path.join(st, "student.csv"))
    goals = {g["goal_id"]: g for g in read_csv(os.path.join(SEED, "kb", "goal.csv"))}
    grouped = {}
    for name in ("student_goal", "constraint", "interest", "preference", "completed_course", "skill_evidence"):
        g = collections.defaultdict(list)
        for row in read_csv(os.path.join(st, f"{name}.csv")):
            g[row["student_id"]].append(row)
        grouped[name] = g
    credits = {c["course_id"]: float(c["credits"] or 0) for c in read_csv(os.path.join(SEED, "kb", "course.csv"))}

    out = []
    for s in students:
        sid = s["student_id"]
        sg = grouped["student_goal"][sid]
        active = sorted((g for g in sg if g["status"] == "active"), key=lambda g: int(g["priority"] or 9))
        previous = [g["goal_id"] for g in sg if g["status"] != "active"]
        cons = {c["constraint_type"]: json.loads(c["parameters"] or "{}") for c in grouped["constraint"][sid]}
        pref = (grouped["preference"][sid] or [{}])[0]
        done = grouped["completed_course"][sid]
        passed = [c for c in done if c["grade"] != "F" and c["is_backlog"].upper() != "TRUE"]
        backlog_codes = sorted({c["course_id"] for c in done if c["is_backlog"].upper() == "TRUE" or c["grade"] == "F"})
        ev = grouped["skill_evidence"][sid]
        tiers = collections.Counter(e["reliability_tier"] for e in ev)
        goal_id = active[0]["goal_id"] if active else ""
        out.append({
            "student_id": sid,
            "name": s["name"],
            "is_synthetic": s["is_synthetic"].upper() == "TRUE",
            "persona_tag": s["persona_tag"],
            "programme_id": s["programme_id"],
            "year": s["year"],
            "current_semester": s["current_semester"],
            "first_year_track": s["first_year_track"],
            "cgpa": s["cgpa"],
            "backlogs": s["backlogs"],
            "backlog_courses": "|".join(backlog_codes),
            "goal_id": goal_id,
            "goal_name": goals.get(goal_id, {}).get("name", ""),
            "goal_family": family(goal_id) if goal_id else "",
            "other_active_goals": "|".join(g["goal_id"] for g in active[1:]),
            "previous_goals": "|".join(previous),
            "weekly_hours_cap": cons.get("weekly_hours", {}).get("max_hours", ""),
            "credit_cap": cons.get("credit_cap", {}).get("max_credits", cons.get("credit_cap", {}).get("max", "")),
            "preferred_learning_mode": pref.get("preferred_learning_mode", ""),
            "pace": pref.get("pace", ""),
            "interests": "|".join(f"{i['topic']}:{i['weight']}" for i in grouped["interest"][sid]),
            "completed_courses": len(passed),
            "completed_credits": round(sum(credits.get(c["course_id"], 0) for c in passed), 1),
            "skill_evidence_rows": len(ev),
            "evidence_strong": tiers.get("strong", 0),
            "evidence_medium": tiers.get("medium", 0),
            "evidence_weak": tiers.get("weak", 0),
            "edge_case_tags": s["edge_case_tags"],
            "aims": s["aims"],
        })
    return out


# ======================================================================== sources.csv
PROVENANCE_COLS = ("source_url", "source", "syllabus_source", "Details Source")
DATE_COLS = ("retrieved_on", "opened_on")
TITLE_COLS = ("title", "resource_title", "name", "event_name", "repository", "problem_title", "topic_skill", "exam_name", "institution_name", "full_name")
PUBLISHER_COLS = ("provider", "platform_author", "publisher", "organiser", "resource_provider")
VERIFIED_COLS = ("verified", "link_verified")
RESOURCE_URL_COLS = ("url", "url_or_access_reference", "resource_url", "dataset_url", "github_url")
OFFICIAL_COLS = ("official_url", "syllabus_url")
# per-item links that are better described as one collection than as thousands of rows
COLLECTIONS = {
    "problem_url": ("COLL_LEETCODE_PROBLEMS", "LeetCode problem bank used for SDE practice", "https://leetcode.com/problemset/", "LeetCode"),
    "doi_or_url": ("COLL_PAPER_LINKS", "Links to the research papers indexed for Core to Core (DOI or publisher page)", "", "Various journals"),
    "profile_url": ("COLL_FACULTY_PROFILES", "Faculty profile pages (institute directory and public scholar profiles)", "", "the Institute / Google Scholar"),
    "answer_key_source": ("COLL_ANSWER_KEYS", "Official answer keys for past exam questions", "", "Exam conducting bodies"),
}


def _domain(url: str) -> str:
    return re.sub(r"^https?://([^/]+).*$", r"\1", url).lower().removeprefix("www.")


def _title_from_url(url: str) -> str:
    path = re.sub(r"^https?://[^/]+", "", url).split("?")[0].strip("/")
    last = path.split("/")[-1] if path else ""
    last = re.sub(r"\.(html?|php|aspx|pdf)$", "", last, flags=re.I)
    last = re.sub(r"[-_]+", " ", last).strip()
    return f"{_domain(url)}: {last}" if last else f"{_domain(url)} home page"


def _first(row: dict, cols) -> str:
    for c in cols:
        v = (row.get(c) or "").strip()
        if v:
            return v
    return ""


def build_sources() -> list[dict]:
    registry = read_csv(os.path.join(SEED, "kb", "source.csv"))
    reg_by_id = {r["source_id"]: r for r in registry}
    named = {r["url"].strip(): r for r in read_csv(os.path.join(DATA, "raw", "higher_studies", "Sources.csv"))}

    def blank():
        return {"tables": set(), "n": 0, "dates": set(), "ver": [0, 0], "title": "", "publisher": "", "licence": "",
                "reg_dates": set()}
    prov = collections.defaultdict(blank)
    res = collections.defaultdict(blank)
    official = collections.defaultdict(blank)
    coll = collections.defaultdict(blank)
    reg_use = collections.defaultdict(lambda: [set(), 0])

    for f in all_csvs():
        rows = read_csv(f)
        if not rows:
            continue
        cols = rows[0].keys()
        for row in rows:
            sid = (row.get("source_id") or "").strip()
            if sid in reg_by_id:
                reg_use[sid][0].add(rel(f)); reg_use[sid][1] += 1
            d = _first(row, DATE_COLS)
            ver = _first(row, VERIFIED_COLS)
            def touch(bucket, url, title="", publisher=""):
                b = bucket[url]
                b["tables"].add(rel(f)); b["n"] += 1
                if d: b["dates"].add(d)
                if sid in reg_by_id and reg_by_id[sid]["retrieved_on"]:
                    b["reg_dates"].add(reg_by_id[sid]["retrieved_on"])
                if ver:
                    b["ver"][0] += ver.strip().lower() in TRUE; b["ver"][1] += 1
                if title and not b["title"]: b["title"] = title
                if publisher and not b["publisher"]: b["publisher"] = publisher
                if row.get("licence") and not b["licence"]: b["licence"] = row["licence"]
            for c in PROVENANCE_COLS:
                v = (row.get(c) or "").strip()
                if URL_RE.match(v):
                    touch(prov, v)
            for c in RESOURCE_URL_COLS:
                v = (row.get(c) or "").strip()
                if URL_RE.match(v):
                    touch(res, v, _first(row, TITLE_COLS), _first(row, PUBLISHER_COLS))
            for c in OFFICIAL_COLS:
                v = (row.get(c) or "").strip()
                if URL_RE.match(v):
                    touch(official, v, _first(row, TITLE_COLS))
            for c in COLLECTIONS:
                v = (row.get(c) or "").strip() if c in cols else ""
                if URL_RE.match(v):
                    touch(coll, c)
                    coll[c].setdefault("urls", set()).add(v)

    out = []

    def date_of(b, files) -> tuple[str, str]:
        if b["dates"]:
            ds = sorted(b["dates"])
            return (ds[0] if len(ds) == 1 else f"{ds[0]}..{ds[-1]}"), "recorded in the data"
        if b["reg_dates"]:
            return sorted(b["reg_dates"])[0], "retrieval date of its registered source"
        ds = sorted(x for x in (added_on(os.path.join(ROOT, t)) for t in files) if x)
        return (ds[0] if ds else ""), "date the file entered the repository (no access date recorded)"

    def verified(b) -> str:
        return f"{b['ver'][0]}/{b['ver'][1]}" if b["ver"][1] else ""

    for r in registry:
        tables, n = reg_use.get(r["source_id"], (set(), 0))
        url = r["url"].strip()
        out.append({"source_id": r["source_id"], "kind": "registered_source", "title": r["title"],
                    "url": url if URL_RE.match(url) else "", "publisher": r["publisher"],
                    "accessed_on": r["retrieved_on"], "date_basis": "recorded in the data",
                    "used_in": "|".join(sorted(tables)), "records": n, "verified": "", "licence": r["licence"],
                    "notes": (r["notes"] + ("" if URL_RE.match(url) else f" [location: {url}]")).strip()})

    seen = {o["url"] for o in out if o["url"]}
    for i, (url, b) in enumerate(sorted(prov.items()), 1):
        if url in seen:
            continue
        seen.add(url)
        acc, basis = date_of(b, b["tables"])
        nm = named.get(url, {})
        if nm.get("opened_on") and not b["dates"]:
            acc, basis = nm["opened_on"], "recorded in the data"
        out.append({"source_id": f"SRC_PAGE_{i:03d}", "kind": "provenance_page",
                    "title": nm.get("source") or _title_from_url(url), "url": url, "publisher": _domain(url),
                    "accessed_on": acc, "date_basis": basis, "used_in": "|".join(sorted(b["tables"])),
                    "records": b["n"], "verified": verified(b), "licence": "", "notes": ""})

    for i, (url, b) in enumerate(sorted(official.items()), 1):
        if url in seen:
            continue
        seen.add(url)
        acc, basis = date_of(b, b["tables"])
        out.append({"source_id": f"SRC_OFFICIAL_{i:03d}", "kind": "official_site", "title": b["title"] or _title_from_url(url),
                    "url": url, "publisher": _domain(url), "accessed_on": acc, "date_basis": basis,
                    "used_in": "|".join(sorted(b["tables"])), "records": b["n"], "verified": verified(b),
                    "licence": "", "notes": "Official site of an exam, institution or programme"})

    for i, (url, b) in enumerate(sorted(res.items()), 1):
        if url in seen:
            continue
        seen.add(url)
        acc, basis = date_of(b, b["tables"])
        out.append({"source_id": f"SRC_RES_{i:04d}", "kind": "learning_resource", "title": b["title"] or _title_from_url(url),
                    "url": url, "publisher": b["publisher"] or _domain(url), "accessed_on": acc, "date_basis": basis,
                    "used_in": "|".join(sorted(b["tables"])), "records": b["n"], "verified": verified(b),
                    "licence": b["licence"], "notes": "Recommended to students"})

    for col, (sid, title, url, pub) in COLLECTIONS.items():
        b = coll.get(col)
        if not b:
            continue
        acc, basis = date_of(b, b["tables"])
        out.append({"source_id": sid, "kind": "link_collection", "title": title, "url": url, "publisher": pub,
                    "accessed_on": acc, "date_basis": basis, "used_in": "|".join(sorted(b["tables"])),
                    "records": b["n"], "verified": verified(b), "licence": "",
                    "notes": f"{len(b['urls'])} distinct links, listed in the tables named in used_in"})

    lib = os.path.join(DATA, "raw", "library", "publications.csv")
    out.append({"source_id": "COLL_LIBRARY_CATALOGUE", "kind": "dataset_export",
                "title": "Central Library publications catalogue export (3,000 records)", "url": "",
                "publisher": "Central Library, the Institute", "accessed_on": added_on(lib),
                "date_basis": "date the file entered the repository (no access date recorded)",
                "used_in": "data/raw/library/publications.csv|data/raw/library/publications_electrical.csv|data/raw/library/publications_metallurgy.csv",
                "records": len(read_csv(lib)), "verified": "", "licence": "Institutional record",
                "notes": "Reference only; not loaded into PostgreSQL (see data/raw/library/README.md)"})
    return out


# ======================================================================== schema.md
SCHEMA_SQL = r"""
select c.table_schema, c.table_name, c.ordinal_position, c.column_name,
  case when c.data_type = 'character varying' then 'varchar' || coalesce('(' || c.character_maximum_length || ')', '')
       when c.data_type = 'numeric' and c.numeric_precision is not null then 'numeric(' || c.numeric_precision || ',' || c.numeric_scale || ')'
       when c.data_type = 'USER-DEFINED' then c.udt_name
       when c.data_type = 'ARRAY' then c.udt_name
       else c.data_type end,
  c.is_nullable,
  coalesce((select string_agg(distinct tc.constraint_type, ',') from information_schema.key_column_usage k
     join information_schema.table_constraints tc on tc.constraint_name = k.constraint_name and tc.table_schema = k.table_schema
     where k.table_schema = c.table_schema and k.table_name = c.table_name and k.column_name = c.column_name), ''),
  coalesce((select string_agg(distinct ccu.table_schema || '.' || ccu.table_name || '.' || ccu.column_name, ',')
     from information_schema.key_column_usage k
     join information_schema.table_constraints tc on tc.constraint_name = k.constraint_name and tc.table_schema = k.table_schema and tc.constraint_type = 'FOREIGN KEY'
     join information_schema.constraint_column_usage ccu on ccu.constraint_name = tc.constraint_name and ccu.constraint_schema = tc.table_schema
     where k.table_schema = c.table_schema and k.table_name = c.table_name and k.column_name = c.column_name), '')
from information_schema.columns c
join information_schema.tables t on t.table_schema = c.table_schema and t.table_name = c.table_name and t.table_type = 'BASE TABLE'
where c.table_schema in ('kb', 'student', 'plan', 'ops') order by 1, 2, 3
"""
COUNT_SQL = r"""
select format('select %L, %L, count(*) from %I.%I;', table_schema, table_name, table_schema, table_name)
from information_schema.tables where table_type = 'BASE TABLE' and table_schema in ('kb', 'student', 'plan', 'ops') order by 1
"""
SCHEMA_PURPOSE = {
    "kb": "Knowledge base: curriculum, courses, prerequisites, skills, goals, resources, exercises, research, and the "
          "career-path datasets (M.Tech/GATE, MBA, Core to Core, UPSC, startup, SDE/DA/AI-ML tracks). Read-only at run time.",
    "student": "Student state: profile, goals, completed courses, constraints, interests, preferences, skill evidence, and per-path "
               "records (applications, mock and exam results, interview sessions, projects, reflections, error logs).",
    "plan": "Plans: plans and their items, validation reports, plan diffs, change proposals from the agents, decision log, "
            "assessment attempts and weekly focus.",
    "ops": "Operations: chat conversations and messages, memory summaries, LLM call log, reprocess queue and seed state.",
}


def _psql(container: str, sql: str) -> str:
    return subprocess.run(["docker", "exec", "-i", container, "psql", "-U", "ebuddy_user", "-d", "ebuddy", "-At", "-F", "\x1f", "-v", "ON_ERROR_STOP=1"],
                          input=sql, capture_output=True, text=True, encoding="utf-8", timeout=120, check=True).stdout


def _dictionary_notes() -> dict[str, str]:
    """One-line table descriptions from docs/DATA_DICTIONARY.md, where it has them."""
    notes, cur = {}, None
    path = os.path.join(ROOT, "docs", "DATA_DICTIONARY.md")
    if not os.path.exists(path):
        return notes
    for line in open(path, encoding="utf-8"):
        m = re.match(r"^### Table: `([a-z_]+\.[a-z0-9_]+)`", line)
        if m:
            cur = m.group(1); continue
        if cur and line.strip() and not line.startswith("-") and not line.startswith("#"):
            notes[cur] = line.strip(); cur = None
        elif line.startswith("-"):
            cur = None
    return notes


def build_schema(container: str = "ebuddy_db") -> str:
    cols = [l.split("\x1f") for l in _psql(container, SCHEMA_SQL).splitlines() if l.strip()]
    count_cmds = _psql(container, COUNT_SQL)
    counts = {}
    for l in _psql(container, count_cmds).splitlines():
        p = l.split("\x1f")
        if len(p) == 3:
            counts[f"{p[0]}.{p[1]}"] = int(p[2])
    tables = collections.OrderedDict()
    for sch, tab, _pos, col, typ, nullable, keys, fk in cols:
        tables.setdefault(f"{sch}.{tab}", []).append((col, typ, nullable, keys, fk))
    notes = _dictionary_notes()
    by_schema = collections.OrderedDict((s, [t for t in tables if t.startswith(s + ".")]) for s in ("kb", "student", "plan", "ops"))
    n_fk = sum(1 for t in tables.values() for c in t if c[4])

    L = ["# Database schema", "",
         "Generated by `scripts/build_data_package.py` from the PostgreSQL database the app runs on (`docker/init.sql` creates it; "
         "the seed loader fills it from `data/seed/`). Row counts are given for the `kb` reference tables, which only the seed "
         "loader fills; tables in `student`, `plan` and `ops` change as students use the app, so their counts are left out.", "",
         f"**{len(tables)} tables** in 4 schemas, **{sum(len(v) for v in tables.values())} columns**, **{n_fk} foreign-key columns**.", "",
         "## Design rationale", "",
         "- **Four schemas by owner and lifetime.** `kb` is curated reference data that only the seed loader writes; `student` holds what "
         "we know about each learner; `plan` holds versioned roadmaps and agent proposals; `ops` holds bookkeeping. Keeping them apart "
         "lets the planner read `kb` freely while only the single-writer services touch `student` and `plan`.",
         "- **Provenance on every curated row.** Reference tables carry `source_id` (to `kb.source`) or `source_url` + `retrieved_on` + "
         "`verified`, plus a `status` such as `verified`, `draft_for_review` or `unsourced_baseline`, so the app can say how far a fact can be trusted.",
         "- **Internal ids, not printed codes.** Courses are keyed by `course_id`, with `course_code`/`display_code` kept separately, because the "
         "official curriculum reuses some codes for two different courses (`code_conflict`).",
         "- **Evidence, not scores.** Skill levels are derived from `student.skill_evidence` rows, each with a source type and reliability tier, "
         "instead of a single stored score, so the mastery rules can weigh a graded exam above a self-rating.",
         "- **Plans keep their history.** A replan is stored as a new `plan.plan` with a `plan.plan_diff` and the `plan.change_proposal` "
         "behind it, so a student can see why a recommendation changed.", "",
         "## Tables at a glance", "", "| Schema | Tables | Purpose |", "|---|---|---|"]
    for s, ts in by_schema.items():
        L.append(f"| `{s}` | {len(ts)} | {SCHEMA_PURPOSE[s]} |")
    L.append("")
    for s, ts in by_schema.items():
        L += [f"## Schema `{s}`", "", SCHEMA_PURPOSE[s], ""]
        L += (["| Table | Rows | Columns | Primary key | References |", "|---|---|---|---|---|"] if s == "kb"
              else ["| Table | Columns | Primary key | References |", "|---|---|---|---|"])
        for t in ts:
            cs = tables[t]
            pk = ", ".join(c[0] for c in cs if "PRIMARY KEY" in c[3])
            refs = sorted({f.rsplit(".", 1)[0] for c in cs for f in c[4].split(",") if f})
            rows = f" {counts.get(t, '')} |" if s == "kb" else ""
            L.append(f"| [`{t}`](#{t.replace('.', '')}) |{rows} {len(cs)} | {pk} | {', '.join(refs)} |")
        L.append("")
    L += ["## Columns", ""]
    for t, cs in tables.items():
        L += [f"### {t}", ""]
        if t in notes:
            L += [notes[t], ""]
        L += ["| Column | Type | Null | Key | References |", "|---|---|---|---|---|"]
        for col, typ, nullable, keys, fk in cs:
            k = ", ".join(x.replace("PRIMARY KEY", "PK").replace("FOREIGN KEY", "FK").replace("UNIQUE", "unique") for x in keys.split(",") if x)
            L.append(f"| `{col}` | {typ} | {'yes' if nullable == 'YES' else 'no'} | {k} | {fk.replace(',', ', ')} |")
        L.append("")
    return "\n".join(L)


# ======================================================================== data_quality_report.md
FK_CHECKS = [
    # (child table, child column, parent table, parent column)
    ("kb/course_prerequisite", "course_id", "kb/course", "course_id"),
    ("kb/course_prerequisite", "prereq_id", "kb/course", "course_id"),
    ("kb/course_offering", "course_id", "kb/course", "course_id"),
    ("kb/slot_option", "course_id", "kb/course", "course_id"),
    ("kb/course_skill", "course_id", "kb/course", "course_id"),
    ("kb/course_skill", "skill_id", "kb/skill", "skill_id"),
    ("kb/goal_skill_requirement", "goal_id", "kb/goal", "goal_id"),
    ("kb/goal_skill_requirement", "skill_id", "kb/skill", "skill_id"),
    ("kb/relevance_tags", "course_id", "kb/course", "course_id"),
    ("kb/relevance_tags", "goal_id", "kb/goal", "goal_id"),
    ("kb/resource_course", "resource_id", "kb/resource", "resource_id"),
    ("kb/resource_course", "course_id", "kb/course", "course_id"),
    ("kb/exercise", "skill_id", "kb/skill", "skill_id"),
    ("kb/minor_course", "course_id", "kb/course", "course_id"),
    ("kb/course_note", "course_id", "kb/course", "course_id"),
    ("kb/module", "course_id", "kb/course", "course_id"),
    ("kb/project_faculty", "project_id", "kb/research_project", "project_id"),
    ("kb/project_faculty", "faculty_id", "kb/faculty", "faculty_id"),
    ("student/student_goal", "student_id", "student/student", "student_id"),
    ("student/student_goal", "goal_id", "kb/goal", "goal_id"),
    ("student/completed_course", "student_id", "student/student", "student_id"),
    ("student/completed_course", "course_id", "kb/course", "course_id"),
    ("student/skill_evidence", "student_id", "student/student", "student_id"),
    ("student/skill_evidence", "skill_id", "kb/skill", "skill_id"),
    ("student/constraint", "student_id", "student/student", "student_id"),
    ("student/interest", "student_id", "student/student", "student_id"),
    ("student/preference", "student_id", "student/student", "student_id"),
]
# key columns of seed tables whose first column is not unique on its own
COMPOSITE_KEYS = {
    "kb/course_prerequisite": ("course_id", "prereq_id"), "kb/course_skill": ("course_id", "skill_id"),
    "kb/goal_skill_requirement": ("goal_id", "skill_id"), "kb/relevance_tags": ("course_id", "goal_id"),
    "kb/resource_course": ("resource_id", "course_id"), "kb/slot_option": ("slot_id", "course_id"),
    "kb/minor_course": ("minor_id", "course_id"), "kb/project_faculty": ("project_id", "faculty_id"),
    "kb/resource_skill": ("resource_id", "skill_id"), "kb/project_keyword": None, "kb/course_offering": ("id",),
    "kb/track_phase_skill": ("track_id", "phase_id", "skill_id"), "kb/course_alias": None,
    "student/student_goal": ("student_id", "goal_id"), "student/completed_course": ("student_id", "course_id", "semester"),
    "student/skill_evidence": None, "student/constraint": ("student_id", "constraint_type"), "student/interest": ("student_id", "topic"),
    "core_to_core/faculty_areas": None, "core_to_core/paper_authors": None, "core_to_core/paper_skills": None,
    "core_to_core/area_skills": None, "core_to_mtech/topic_weightage": None, "core_to_mtech/admission_stats": None,
    "core_to_mtech/course_topic_map": None, "mba/mba_template_phases": None, "core_to_mtech/template_phases": None,
}


def _pct(a, b) -> str:
    return f"{(100.0 * a / b):.1f}%" if b else "n/a"


def _is_blank(v) -> bool:
    return v is None or str(v).strip() in ("", "NULL", "null", "None", "—", "-")


def build_quality(profiles: list[dict], sources: list[dict]) -> str:
    seed_files = sorted(glob.glob(os.path.join(SEED, "**", "*.csv"), recursive=True))
    tables = {rel(f)[len("data/seed/"):-4]: read_csv(f) for f in seed_files}
    tables = {k: v for k, v in tables.items() if not k.startswith("personas/")}  # persona files are the source of student/*
    total_rows = sum(len(v) for v in tables.values())
    domain_of = lambda k: k.split("/")[0]  # noqa: E731
    domains = collections.OrderedDict()
    for k, v in tables.items():
        d = domains.setdefault(domain_of(k), {"tables": 0, "rows": 0})
        d["tables"] += 1; d["rows"] += len(v)

    # completeness and provenance per table
    comp_rows, prov_rows = [], []
    all_cells = all_filled = 0
    for k, rows in tables.items():
        if not rows:
            comp_rows.append((k, 0, 0, "n/a", "table is empty")); continue
        cols = list(rows[0].keys())
        filled = {c: sum(not _is_blank(r.get(c)) for r in rows) for c in cols}
        cells = len(rows) * len(cols); f = sum(filled.values())
        all_cells += cells; all_filled += f
        low = sorted(((filled[c] / len(rows), c) for c in cols if filled[c] < len(rows)))[:3]
        comp_rows.append((k, len(rows), len(cols), _pct(f, cells), ", ".join(f"`{c}` {100 * p:.0f}%" for p, c in low) or "all columns full"))
        has_src = [c for c in cols if c in ("source_id", "source_url", "source", "source_type")]
        if has_src:
            cited = sum(any(not _is_blank(r.get(c)) for c in has_src) for r in rows)
            dated = sum(not _is_blank(r.get("retrieved_on")) for r in rows) if "retrieved_on" in cols else None
            vcol = "verified" if "verified" in cols else ("link_verified" if "link_verified" in cols else None)
            ver = sum(str(r.get(vcol, "")).strip().lower() in TRUE for r in rows) if vcol else None
            st = collections.Counter((r.get("status") or "").strip() for r in rows if "status" in cols)
            prov_rows.append((k, len(rows), _pct(cited, len(rows)), _pct(dated, len(rows)) if dated is not None else "no date column",
                              _pct(ver, len(rows)) if ver is not None else "no flag", ", ".join(f"{s or 'blank'}: {n}" for s, n in st.most_common()) or ""))

    # duplicate keys
    dup_rows = []
    for k, rows in tables.items():
        if not rows or COMPOSITE_KEYS.get(k, ()) is None:
            continue
        key = COMPOSITE_KEYS.get(k) or (list(rows[0].keys())[0],)
        c = collections.Counter(tuple(r.get(x, "") for x in key) for r in rows)
        d = sum(n - 1 for n in c.values() if n > 1)
        if d:
            dup_rows.append((k, "+".join(key), d))

    # referential integrity
    fk_rows = []
    for child, ccol, parent, pcol in FK_CHECKS:
        if child not in tables or parent not in tables:
            continue
        keys = {r[pcol] for r in tables[parent]}
        vals = [r.get(ccol, "") for r in tables[child] if not _is_blank(r.get(ccol))]
        miss = sorted({v for v in vals if v not in keys})
        fk_rows.append((f"{child}.{ccol}", f"{parent}.{pcol}", len(vals), len(miss), ", ".join(miss[:5])))

    # prerequisite graph: acyclic?
    edges = collections.defaultdict(set)
    for r in tables.get("kb/course_prerequisite", []):
        edges[r["course_id"]].add(r["prereq_id"])
    state, cycles = {}, []
    def dfs(n, path):
        state[n] = 1
        for m in edges.get(n, ()):
            if state.get(m) == 1: cycles.append(path + [m])
            elif not state.get(m): dfs(m, path + [m])
        state[n] = 2
    for n in list(edges):
        if not state.get(n): dfs(n, [n])

    # links
    kinds = collections.Counter(s["kind"] for s in sources)
    web = [s for s in sources if s["url"]]
    def vsplit(s):
        if not s["verified"]: return (0, 0)
        a, b = s["verified"].split("/"); return int(a), int(b)
    v_yes = sum(vsplit(s)[0] for s in web); v_all = sum(vsplit(s)[1] for s in web)
    lr_yes = sum(vsplit(s)[0] for s in web if s["kind"] == "learning_resource"); lr_all = sum(vsplit(s)[1] for s in web if s["kind"] == "learning_resource")
    lc_all = sum(vsplit(s)[1] for s in web if s["source_id"] == "COLL_LEETCODE_PROBLEMS")
    basis = collections.Counter(s["date_basis"] for s in sources)
    res_links = [s for s in sources if s["kind"] == "learning_resource"]
    res_dom = collections.Counter(_domain(s["url"]) for s in res_links).most_common(8)

    # issues register
    issues = tables.get("kb/data_issue", [])
    sev = collections.Counter(i["severity"] for i in issues)
    ist = collections.Counter(i["status"] for i in issues)
    open_high = [i for i in issues if i["severity"].lower() in ("high", "critical") and i["status"].lower() not in ("resolved", "closed")]

    # profiles
    n = len(profiles)
    fam = collections.Counter(p["goal_family"] for p in profiles)
    prog = collections.Counter(p["programme_id"] for p in profiles)
    sem = collections.Counter(int(p["current_semester"]) for p in profiles)
    tags = collections.Counter(t for p in profiles for t in re.split(r"[;|]", p["edge_case_tags"] or "") if t)
    no_cgpa = sum(_is_blank(p["cgpa"]) for p in profiles)
    with_backlog = sum(int(p["backlogs"] or 0) > 0 for p in profiles)
    ev = sum(p["skill_evidence_rows"] for p in profiles)
    ev_tiers = {t: sum(p[f"evidence_{t}"] for p in profiles) for t in ("strong", "medium", "weak")}
    survey = os.path.join(DATA, "raw", "higher_studies", "survey_responses.csv")
    survey_n = len(read_csv(survey)) if os.path.exists(survey) else 0
    courses = tables.get("kb/course", [])
    no_syllabus = sum(_is_blank(c.get("syllabus_text")) for c in courses)
    conflicts = sum(str(c.get("code_conflict", "")).lower() in TRUE for c in courses)

    L = ["# Data quality report", "",
         f"Generated by `scripts/build_data_package.py` from `data/seed/` (the data the app loads) and `data/raw/`. "
         "Every number below is computed from the files, so rerunning the script after a data change updates the report. "
         "All student profiles are synthetic; no real student data is used.", "",
         "## Summary", "",
         f"- **{len(tables)} seed tables, {total_rows:,} rows** across {len(domains)} areas; {n} synthetic student profiles.",
         f"- **Completeness:** {_pct(all_filled, all_cells)} of all seed cells are filled. The largest known hole is course syllabus text "
         f"({no_syllabus} of {len(courses)} courses have none, because the curriculum sheets we have list courses without syllabi).",
         f"- **Provenance:** {len(sources)} sources listed in `data/sources.csv` ({kinds.get('registered_source', 0)} registered sources, "
         f"{kinds.get('provenance_page', 0)} source pages, {kinds.get('official_site', 0)} official sites, {kinds.get('learning_resource', 0)} learning links, "
         f"{kinds.get('link_collection', 0) + kinds.get('dataset_export', 0)} collections). "
         f"{basis.get('recorded in the data', 0)} have an access date recorded in the data; the rest carry the date their file entered the repository and say so.",
         f"- **Referential integrity:** {sum(1 for r in fk_rows if r[3] == 0)} of {len(fk_rows)} foreign-key checks pass with no orphans; "
         f"the prerequisite graph is {'acyclic' if not cycles else 'NOT acyclic'} ({sum(len(v) for v in edges.values())} edges).",
         f"- **Links:** {_pct(lr_yes, lr_all)} of learning-link rows that carry a verified flag are marked verified ({lr_yes} of {lr_all}); "
         f"the {lc_all:,}-row LeetCode problem bank is not individually verified. Across every flagged link row: {v_yes} of {v_all}.",
         f"- **Open issues:** {len(issues)} recorded in `kb.data_issue` ({', '.join(f'{k}: {v}' for k, v in sorted(ist.items()))}); "
         f"{len(open_high)} high-severity ones are still open.", "",
         "## 1. Inventory", "", "| Area | Tables | Rows |", "|---|---|---|"]
    for d, v in domains.items():
        L.append(f"| `{d}` | {v['tables']} | {v['rows']:,} |")
    L += ["", "Raw inputs that were parsed into the seed (curriculum sheets, research registers, library export, career-path research) "
          "are kept under `data/raw/` and the track folders `sde/`, `da/`, `aiml/`.", "",
          "## 2. Completeness by table", "",
          "Share of filled cells, and the three least-filled columns. Blank, `NULL` and `—` count as empty.", "",
          "| Table | Rows | Columns | Filled | Least-filled columns |", "|---|---|---|---|---|"]
    for k, r, c, p, low in comp_rows:
        L.append(f"| `{k}` | {r} | {c} | {p} | {low} |")
    L += ["", "## 3. Provenance by table", "",
          "Tables that carry a source column: share of rows that cite a source, have a retrieval date, and are marked verified; "
          "and the review status of the rows.", "",
          "| Table | Rows | Cite a source | Dated | Verified | Status |", "|---|---|---|---|---|---|"]
    for row in prov_rows:
        L.append("| `{}` | {} | {} | {} | {} | {} |".format(*row))
    L += ["", "Status values: `verified` was checked against the official curriculum document; `draft_for_review` was drafted by the team "
          "(some with AI help, see `kb.source`) and awaits faculty review; `unsourced_baseline` is a working assumption until the official "
          "regulation is supplied; `syllabus_only` appears in a syllabus but not in the semester table. A verified share of 0% means the "
          "rows cite an official page but nobody has yet re-checked them against it.", "",
          "## 4. Referential integrity", "",
          "| Reference | Must exist in | Values checked | Orphans | Examples |", "|---|---|---|---|---|"]
    for row in fk_rows:
        L.append("| `{}` | `{}` | {} | {} | {} |".format(*row))
    L += ["", f"Prerequisite graph: {len(edges)} courses with prerequisites, {sum(len(v) for v in edges.values())} edges, "
          f"{'no cycles' if not cycles else str(len(cycles)) + ' cycle(s): ' + '; '.join(' > '.join(c) for c in cycles[:3])}.", ""]
    L += ["## 5. Duplicate keys", ""]
    if dup_rows:
        L += ["| Table | Key | Duplicate rows |", "|---|---|---|"] + [f"| `{a}` | `{b}` | {c} |" for a, b, c in dup_rows]
    else:
        L.append("No duplicate keys in any seed table that has a key.")
    L += ["", f"Course codes: {conflicts} courses share a printed code with another course (`code_conflict = true`). They keep separate "
          "internal ids and students are told to confirm with the department.", "",
          "## 6. Sources and links", "",
          f"`data/sources.csv` lists {len(sources)} sources. Access dates:", "", "| Date basis | Sources |", "|---|---|"]
    for b, c in basis.most_common():
        L.append(f"| {b} | {c} |")
    L += ["", f"Learning links by site (top {len(res_dom)} of {len(res_links)} links):", "", "| Site | Links |", "|---|---|"]
    for d, c in res_dom:
        L.append(f"| {d} | {c} |")
    L += ["", "The `verified` column in `data/sources.csv` gives, per source, how many of the rows citing it are flagged verified. "
          "Rows without the flag were collected from the named page but not re-checked.", "",
          "## 7. Issues register", "",
          f"`kb.data_issue` records {len(issues)} problems found in the sources, each with how it was handled. By severity: "
          f"{', '.join(f'{k}: {v}' for k, v in sev.most_common())}.", ""]
    if open_high:
        L += ["Open high-severity issues:", "", "| Issue | Entity | Problem | Handling | Status |", "|---|---|---|---|---|"]
        for i in open_high:
            L.append(f"| `{i['issue_id']}` | {i['entity_key']} | {i['description']} | {i['resolution_notes']} | {i['status']} |")
        L.append("")
    L += ["The full register, including every curriculum discrepancy and how it was resolved, is in `docs/DATA_GAPS.md`.", "",
          "## 8. Synthetic student profiles", "",
          f"`data/student_profiles.csv` has {n} profiles (generator `scripts/generate_75_student_profiles.py`, fixed seed, "
          "so they regenerate identically). They are built to cover the cases the planner must handle, not to mirror a real cohort.", "",
          "| Goal family | Profiles |", "|---|---|"] + [f"| {k} | {v} |" for k, v in sorted(fam.items(), key=lambda x: -x[1])]
    L += ["", "| Programme | Profiles |", "|---|---|"] + [f"| {k} | {v} |" for k, v in sorted(prog.items())]
    L += ["", "| Semester | " + " | ".join(str(s) for s in sorted(sem)) + " |", "|---|" + "---|" * len(sem),
          "| Profiles | " + " | ".join(str(sem[s]) for s in sorted(sem)) + " |", "",
          "Edge cases covered (a profile can have more than one):", "", "| Edge case | Profiles |", "|---|---|"] + [f"| `{k}` | {v} |" for k, v in tags.most_common()]
    L += ["", f"{with_backlog} profiles carry backlogs and {no_cgpa} have no CGPA. They hold {ev:,} skill-evidence rows "
          f"(strong {ev_tiers['strong']:,}, medium {ev_tiers['medium']:,}, weak {ev_tiers['weak']:,}). "
          "Strong rows are graded work (course grades, diagnostics, timed quizzes, rubrics, mock interviews); weak rows are self-declarations.", "",
          "## 9. Known gaps", "",
          f"- **Syllabus text** is missing for {no_syllabus} of {len(courses)} courses because the curriculum sheets we have do not include it. "
          "Course content is described through course titles, mapped skills and linked resources until the syllabi are supplied.",
          "- **MME semesters I–II** are absent from the source document; no first-year MME courses are assumed.",
          "- **Academic regulations** (credit caps, minor eligibility, backlog rules) use a documented baseline until the official ordinance is supplied; "
          "those rows are marked `unsourced_baseline`.",
          "- **Curriculum currency:** the curriculum sheets are the 2016-17 version; newer changes are not reflected.",
          "- **Skill and goal mappings** were drafted by the team and are labelled `draft_for_review` until faculty review them.",
          f"- **Survey responses:** `data/raw/higher_studies/survey_responses.csv` has {survey_n} rows; survey results are reported separately.", "",
          "## How to reproduce", "", "```", "python scripts/build_data_package.py", "```", ""]
    return "\n".join(L)


# ======================================================================== main
PROFILE_HEADER = ["student_id", "name", "is_synthetic", "persona_tag", "programme_id", "year", "current_semester", "first_year_track",
                  "cgpa", "backlogs", "backlog_courses", "goal_id", "goal_name", "goal_family", "other_active_goals", "previous_goals",
                  "weekly_hours_cap", "credit_cap", "preferred_learning_mode", "pace", "interests", "completed_courses",
                  "completed_credits", "skill_evidence_rows", "evidence_strong", "evidence_medium", "evidence_weak",
                  "edge_case_tags", "aims"]
SOURCE_HEADER = ["source_id", "kind", "title", "url", "publisher", "accessed_on", "date_basis", "used_in", "records", "verified", "licence", "notes"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--no-schema", action="store_true", help="skip data/schema.md (it reads the running database)")
    ap.add_argument("--container", default="ebuddy_db")
    a = ap.parse_args(argv)
    profiles = build_profiles()
    write_csv(os.path.join(DATA, "student_profiles.csv"), PROFILE_HEADER, profiles)
    sources = build_sources()
    write_csv(os.path.join(DATA, "sources.csv"), SOURCE_HEADER, sources)
    with open(os.path.join(DATA, "data_quality_report.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(build_quality(profiles, sources))
    print(f"student_profiles.csv: {len(profiles)} rows; sources.csv: {len(sources)} rows; data_quality_report.md written")
    if not a.no_schema:
        try:
            md = build_schema(a.container)
        except Exception as e:  # docker not running, container missing...
            print(f"schema.md NOT written: could not read the database in container '{a.container}': {e}", file=sys.stderr)
            return 1
        with open(os.path.join(DATA, "schema.md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(md)
        print("schema.md written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
