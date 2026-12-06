"""
Best-effort PostgreSQL persistence helpers (psycopg, short timeouts, never raise to callers).

The deterministic engine works fully in memory from the seed files; when PostgreSQL is reachable the
same state is mirrored there so that it can be inspected and edited in Adminer. Connection settings
come only from the environment (DATABASE_URL / LOCAL_DATABASE_URL) - nothing is hard-coded.

EBUDDY_DB_SYNC=off disables every read/write here (used by the offline test-suite).
"""
import os
import json
import time
import logging
from typing import Any, Dict, List, Optional
from app.config import settings

logger = logging.getLogger("ebuddy.db")
_state = {"ok": None, "checked_at": 0.0}


def sync_enabled() -> bool:
    return os.getenv("EBUDDY_DB_SYNC", "auto").strip().lower() not in ("off", "0", "false", "no")


def dsn() -> str:
    return settings.effective_db_url.replace("postgresql+psycopg://", "postgresql://")


def connect(timeout: int = 2):
    import psycopg
    return psycopg.connect(dsn(), connect_timeout=timeout)


def db_available(ttl: float = 10.0) -> bool:
    if not sync_enabled():
        return False
    now = time.time()
    if _state["ok"] is not None and now - _state["checked_at"] < ttl:
        return bool(_state["ok"])
    try:
        with connect(1) as c, c.cursor() as cur:
            cur.execute("SELECT 1 FROM information_schema.tables WHERE table_schema='student' AND table_name='student'")
            _state["ok"] = cur.fetchone() is not None
    except Exception:
        _state["ok"] = False
    _state["checked_at"] = now
    return bool(_state["ok"])


def _run(fn, default=None):
    if not db_available():
        return default
    try:
        with connect() as c:
            with c.cursor() as cur:
                cur.execute("SELECT set_config('ebuddy.source', 'api', false)")
                out = fn(cur)
            c.commit()
            return out
    except Exception as e:
        # the database was reachable a moment ago, so this is a failed read/write, not "database off"
        logger.warning("Database operation failed (in-memory state is unaffected): %s", e)
        _state["checked_at"] = 0.0
        return default


# ----------------------------------------------------------------------------- reads
def fetch_student_bundle(student_id: str) -> Optional[Dict[str, Any]]:
    def q(cur):
        cur.execute("""SELECT student_id, programme_id, year, current_semester, cgpa, persona_tag, name, backlogs,
                              first_year_track, edge_case_tags, aims FROM student.student WHERE student_id=%s""", (student_id,))
        r = cur.fetchone()
        if not r:
            return None
        b: Dict[str, Any] = {"profile": dict(student_id=r[0], programme_id=r[1], year=r[2], current_semester=r[3],
                                             cgpa=float(r[4]) if r[4] is not None else None, persona_tag=r[5], name=r[6],
                                             backlogs=r[7] or 0, first_year_track=r[8] or "A",
                                             edge_case_tags=[t for t in (r[9] or "").split(";") if t], aims=r[10])}
        cur.execute("SELECT course_id, grade, semester, is_backlog FROM student.completed_course WHERE student_id=%s ORDER BY semester, id", (student_id,))
        b["courses"] = [dict(course_id=x[0], grade=x[1], semester=x[2], is_backlog=bool(x[3])) for x in cur.fetchall()]
        cur.execute("SELECT goal_id, priority, status, since_semester FROM student.goal WHERE student_id=%s ORDER BY priority, id", (student_id,))
        b["goals"] = [dict(goal_id=x[0], priority=x[1], status=x[2] or "active", since_semester=x[3]) for x in cur.fetchall()]
        cur.execute("SELECT topic, weight, declared_strength FROM student.interest WHERE student_id=%s ORDER BY id", (student_id,))
        b["interests"] = [dict(topic=x[0], weight=float(x[1] or 1.0), declared_strength=x[2], reliability_tier="weak") for x in cur.fetchall()]
        cur.execute("""SELECT evidence_id, skill_id, source_type, score, recorded_at, reliability_tier, notes
                       FROM student.skill_evidence WHERE student_id=%s ORDER BY recorded_at, evidence_id""", (student_id,))
        b["evidence"] = [dict(evidence_id=f"EV_DB_{x[0]}", skill_id=x[1], source_type=x[2], score=float(x[3]),
                              recorded_at=x[4], reliability_tier=x[5], notes=x[6]) for x in cur.fetchall()]
        cur.execute("SELECT constraint_type, parameters FROM student.constraint WHERE student_id=%s ORDER BY constraint_id", (student_id,))
        b["constraints"] = [dict(constraint_type=x[0], parameters=x[1] if isinstance(x[1], dict) else json.loads(x[1] or "{}")) for x in cur.fetchall()]
        cur.execute("SELECT preferred_learning_mode, pace FROM student.preference WHERE student_id=%s", (student_id,))
        p = cur.fetchone()
        b["preference"] = dict(preferred_learning_mode=p[0], pace=p[1]) if p else None
        return b
    return _run(q)


def fetch_course(course_id: str) -> Optional[Dict[str, Any]]:
    def q(cur):
        cur.execute("SELECT course_id, title, credits, status FROM kb.course WHERE course_id=%s", (course_id,))
        r = cur.fetchone()
        return dict(course_id=r[0], title=r[1], credits=float(r[2]), status=r[3]) if r else None
    return _run(q)


def fetch_academic_rules() -> Optional[List[Dict[str, Any]]]:
    def q(cur):
        cur.execute("SELECT rule_id, rule_type, parameters, human_text, status, source_id FROM kb.academic_rule ORDER BY rule_id")
        return [dict(rule_id=r[0], rule_type=r[1], parameters=r[2] if isinstance(r[2], dict) else json.loads(r[2] or "{}"),
                     human_text=r[3], status=r[4], source_id=r[5]) for r in cur.fetchall()]
    return _run(q)


def fetch_plan_history(student_id: str) -> List[Dict[str, Any]]:
    """All stored roadmap versions of one student, oldest first (used to restore plans after a restart)."""
    def q(cur):
        cur.execute("""SELECT plan_id, version, status, trigger, plan_snapshot, created_at FROM plan.plan
                       WHERE student_id=%s AND plan_snapshot IS NOT NULL ORDER BY version, created_at""", (student_id,))
        return [dict(plan_id=r[0], version=r[1], status=r[2], trigger=r[3],
                     snapshot=r[4] if isinstance(r[4], dict) else json.loads(r[4] or "{}"), created_at=r[5])
                for r in cur.fetchall()]
    return _run(q, []) or []


def table_counts(tables: List[str]) -> Dict[str, int]:
    def q(cur):
        out = {}
        for t in tables:
            cur.execute(f"SELECT COUNT(*) FROM {t}")
            out[t] = cur.fetchone()[0]
        return out
    return _run(q, {}) or {}


# ----------------------------------------------------------------------------- writes (marked as API writes)
def write_student_profile(student_id: str, fields: Dict[str, Any]) -> bool:
    allowed = {"name", "cgpa", "backlogs", "current_semester", "year", "first_year_track", "aims", "edge_case_tags"}
    sets = {k: v for k, v in fields.items() if k in allowed}
    if not sets:
        return False

    def q(cur):
        cur.execute(f"UPDATE student.student SET {', '.join(k + '=%s' for k in sets)} WHERE student_id=%s",
                    list(sets.values()) + [student_id])
        return cur.rowcount > 0
    return bool(_run(q, False))


def upsert_student(profile: Dict[str, Any]) -> bool:
    def q(cur):
        cur.execute("""INSERT INTO student.student (student_id, programme_id, year, current_semester, cgpa, is_synthetic, persona_tag,
                                                     name, backlogs, first_year_track, edge_case_tags, aims)
                       VALUES (%(student_id)s, %(programme_id)s, %(year)s, %(current_semester)s, %(cgpa)s, TRUE, %(persona_tag)s,
                               %(name)s, %(backlogs)s, %(first_year_track)s, %(edge_case_tags)s, %(aims)s)
                       ON CONFLICT (student_id) DO UPDATE SET programme_id=EXCLUDED.programme_id, year=EXCLUDED.year,
                               current_semester=EXCLUDED.current_semester, cgpa=EXCLUDED.cgpa, name=EXCLUDED.name,
                               backlogs=EXCLUDED.backlogs, aims=EXCLUDED.aims""", profile)
        return True
    return bool(_run(q, False))


def insert_evidence(student_id: str, skill_id: str, source_type: str, score: float, tier: Optional[str], notes: Optional[str]) -> Optional[int]:
    def q(cur):
        cur.execute("""INSERT INTO student.skill_evidence (student_id, skill_id, source_type, score, reliability_tier, notes)
                       VALUES (%s,%s,%s,%s,%s,%s) RETURNING evidence_id""", (student_id, skill_id, source_type, score, tier, notes))
        r = cur.fetchone()
        return int(r[0]) if r else None
    return _run(q, None)


def update_evidence_score(db_evidence_id: int, score: float) -> bool:
    def q(cur):
        cur.execute("UPDATE student.skill_evidence SET score=%s WHERE evidence_id=%s", (score, db_evidence_id))
        return cur.rowcount > 0
    return bool(_run(q, False))


def set_active_goal(student_id: str, goal_id: str, since_semester: Optional[int]) -> bool:
    def q(cur):
        cur.execute("UPDATE student.goal SET status='previous', priority=2 WHERE student_id=%s AND status='active' AND goal_id<>%s", (student_id, goal_id))
        cur.execute("SELECT id FROM student.goal WHERE student_id=%s AND goal_id=%s", (student_id, goal_id))
        r = cur.fetchone()
        if r:
            cur.execute("UPDATE student.goal SET status='active', priority=1, since_semester=%s WHERE id=%s", (since_semester, r[0]))
        else:
            cur.execute("INSERT INTO student.goal (student_id, goal_id, priority, status, since_semester) VALUES (%s,%s,1,'active',%s)",
                        (student_id, goal_id, since_semester))
        return True
    return bool(_run(q, False))


def replace_constraint(student_id: str, constraint_type: str, parameters: Optional[Dict[str, Any]]) -> bool:
    def q(cur):
        cur.execute("DELETE FROM student.constraint WHERE student_id=%s AND constraint_type=%s", (student_id, constraint_type))
        if parameters is not None:
            cur.execute("INSERT INTO student.constraint (student_id, constraint_type, parameters) VALUES (%s,%s,%s)",
                        (student_id, constraint_type, json.dumps(parameters)))
        return True
    return bool(_run(q, False))


def add_avoid_course(student_id: str, course_id: str) -> bool:
    def q(cur):
        cur.execute("INSERT INTO student.constraint (student_id, constraint_type, parameters) VALUES (%s,'avoid_course',%s)",
                    (student_id, json.dumps({"course_id": course_id})))
        return True
    return bool(_run(q, False))


def replace_interests(student_id: str, interests: List[Dict[str, Any]]) -> bool:
    def q(cur):
        cur.execute("DELETE FROM student.interest WHERE student_id=%s", (student_id,))
        for it in interests:
            topic = (it.get("topic") or "").strip()
            if topic:
                cur.execute(
                    "INSERT INTO student.interest (student_id, topic, weight, declared_strength) VALUES (%s,%s,%s,%s)",
                    (student_id, topic, float(it.get("weight", 1.0)), it.get("declared_strength") or "moderate"),
                )
        return True
    return bool(_run(q, False))


def replace_completed_courses(student_id: str, courses: List[Dict[str, Any]]) -> bool:
    def q(cur):
        cur.execute("DELETE FROM student.completed_course WHERE student_id=%s", (student_id,))
        for c in courses:
            cur.execute(
                "INSERT INTO student.completed_course (student_id, course_id, grade, semester, is_backlog) VALUES (%s,%s,%s,%s,%s)",
                (student_id, c["course_id"], c.get("grade") or "B", int(c.get("semester") or 1), bool(c.get("is_backlog", False))),
            )
        return True
    return bool(_run(q, False))


def write_course(course_id: str, fields: Dict[str, Any]) -> bool:
    sets = {k: v for k, v in fields.items() if k in {"title", "credits", "status", "syllabus_text", "learning_objectives"}}
    if not sets:
        return False

    def q(cur):
        cur.execute(f"UPDATE kb.course SET {', '.join(k + '=%s' for k in sets)} WHERE course_id=%s", list(sets.values()) + [course_id])
        return cur.rowcount > 0
    return bool(_run(q, False))


def write_course_full(course_id: str, fields: Dict[str, Any]) -> bool:
    """Persists full course edits (core columns plus prerequisites, skills, slots, offerings) to PostgreSQL."""
    def q(cur):
        sets = {k: v for k, v in fields.items() if k in {"title", "credits", "status", "syllabus_text", "learning_objectives"}}
        if sets:
            cur.execute(f"UPDATE kb.course SET {', '.join(k + '=%s' for k in sets)} WHERE course_id=%s", list(sets.values()) + [course_id])
        if "prerequisites" in fields and fields["prerequisites"] is not None:
            cur.execute("DELETE FROM kb.course_prerequisite WHERE course_id=%s AND relation='required'", (course_id,))
            for p in fields["prerequisites"]:
                cur.execute("INSERT INTO kb.course_prerequisite (course_id, prereq_id, relation) VALUES (%s,%s,'required') ON CONFLICT DO NOTHING", (course_id, p))
        if "skill_ids" in fields and fields["skill_ids"] is not None:
            cur.execute("DELETE FROM kb.course_skill WHERE course_id=%s", (course_id,))
            for sid in fields["skill_ids"]:
                cur.execute("""INSERT INTO kb.course_skill (course_id, skill_id, level_taught, weight, mapping_method, status)
                               VALUES (%s,%s,50.0,1.0,'admin_edit','draft_for_review') ON CONFLICT DO NOTHING""", (course_id, sid))
        if "elective_slots" in fields and fields["elective_slots"] is not None:
            cur.execute("DELETE FROM kb.slot_option WHERE course_id=%s", (course_id,))
            for slot_id in fields["elective_slots"]:
                cur.execute("INSERT INTO kb.slot_option (slot_id, course_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (slot_id, course_id))
        if "offerings" in fields and fields["offerings"] is not None:
            cur.execute("DELETE FROM kb.course_offering WHERE course_id=%s", (course_id,))
            for off in fields["offerings"]:
                cur.execute("""INSERT INTO kb.course_offering (course_id, semester_number, parity, track, offering_basis)
                               VALUES (%s,%s,%s,%s,'admin_edit')""",
                            (course_id, int(off["semester_number"]), str(off["parity"]).lower(), str(off.get("track") or "ALL")))
        return True
    return bool(_run(q, False))


def fetch_kb_overlay() -> Optional[Dict[str, Any]]:
    """Loads KB course/skill/prereq/slot/offering/rule state from PostgreSQL for startup sync."""
    def q(cur):
        cur.execute("""SELECT course_id, display_code, code_conflict, title, department_id, credits,
                              syllabus_text, learning_objectives, status, source_id
                       FROM kb.course""")
        courses = [dict(course_id=r[0], display_code=r[1], code_conflict=bool(r[2]), title=r[3], department_id=r[4],
                        credits=float(r[5]), syllabus_text=r[6] or "", learning_objectives=r[7] or "",
                        status=r[8], source_id=r[9]) for r in cur.fetchall()]
        cur.execute("SELECT skill_id, name, domain, description, status FROM kb.skill")
        skills = [dict(skill_id=r[0], name=r[1], domain=r[2], description=r[3] or "", status=r[4]) for r in cur.fetchall()]
        cur.execute("SELECT course_id, skill_id FROM kb.course_skill")
        course_skills = [(r[0], r[1]) for r in cur.fetchall()]
        cur.execute("SELECT course_id, prereq_id FROM kb.course_prerequisite WHERE relation='required'")
        prereqs = [(r[0], r[1]) for r in cur.fetchall()]
        cur.execute("SELECT slot_id, course_id FROM kb.slot_option")
        slot_options = [(r[0], r[1]) for r in cur.fetchall()]
        cur.execute("SELECT course_id, semester_number, parity, track FROM kb.course_offering")
        offerings = [dict(course_id=r[0], semester_number=r[1], parity=r[2], track=r[3]) for r in cur.fetchall()]
        cur.execute("SELECT rule_id, parameters FROM kb.academic_rule")
        rules = [(r[0], r[1] if isinstance(r[1], dict) else json.loads(r[1] or "{}")) for r in cur.fetchall()]
        return dict(courses=courses, skills=skills, course_skills=course_skills, prereqs=prereqs,
                    slot_options=slot_options, offerings=offerings, rules=rules)
    return _run(q)


def fetch_course_full(course_id: str) -> Optional[Dict[str, Any]]:
    def q(cur):
        cur.execute("""SELECT course_id, title, credits, status, syllabus_text, learning_objectives, department_id, display_code
                       FROM kb.course WHERE course_id=%s""", (course_id,))
        r = cur.fetchone()
        if not r:
            return None
        cur.execute("SELECT prereq_id FROM kb.course_prerequisite WHERE course_id=%s AND relation='required'", (course_id,))
        prereqs = [x[0] for x in cur.fetchall()]
        cur.execute("SELECT skill_id FROM kb.course_skill WHERE course_id=%s", (course_id,))
        skill_ids = [x[0] for x in cur.fetchall()]
        cur.execute("SELECT slot_id FROM kb.slot_option WHERE course_id=%s", (course_id,))
        slots = [x[0] for x in cur.fetchall()]
        cur.execute("SELECT semester_number, parity, track FROM kb.course_offering WHERE course_id=%s ORDER BY semester_number", (course_id,))
        offerings = [dict(semester_number=x[0], parity=x[1], track=x[2]) for x in cur.fetchall()]
        return dict(course_id=r[0], title=r[1], credits=float(r[2]), status=r[3], syllabus_text=r[4] or "",
                    learning_objectives=r[5] or "", department_id=r[6], display_code=r[7],
                    prerequisites=prereqs, skill_ids=skill_ids, elective_slots=slots, offerings=offerings)
    return _run(q)


def mark_plans_stale(course_id: Optional[str] = None, exclude_students: Optional[List[str]] = None) -> int:
    """Marks un-loaded active DB plans stale so they rebuild on next restore."""
    excl = list(exclude_students or [])
    def q(cur):
        if course_id:
            cur.execute(
                """UPDATE plan.plan SET status='stale'
                   WHERE status='active'
                     AND NOT (student_id = ANY(%s))
                     AND (plan_id IN (SELECT plan_id FROM plan.plan_item WHERE entity_id=%s)
                          OR student_id IN (SELECT student_id FROM student.completed_course WHERE course_id=%s))""",
                (excl, course_id, course_id),
            )
        else:
            cur.execute("UPDATE plan.plan SET status='stale' WHERE status='active' AND NOT (student_id = ANY(%s))", (excl,))
        return cur.rowcount
    return int(_run(q, 0) or 0)


def insert_course(course_id: str, title: str, credits: float, department_id: str, syllabus: str, objectives: str,
                  status: str, skills: List[Dict[str, Any]], prereqs: List[str], slot_id: Optional[str],
                  new_skill: Optional[Dict[str, Any]]) -> bool:
    """Mirrors an admin-added course (and its skill links, prerequisites, slot and any new skill) to PostgreSQL."""
    def q(cur):
        if new_skill:
            cur.execute("""INSERT INTO kb.skill (skill_id, name, domain, description, status) VALUES (%s,%s,%s,%s,%s)
                           ON CONFLICT (skill_id) DO NOTHING""",
                        (new_skill["skill_id"], new_skill["name"], new_skill["domain"], new_skill["description"], new_skill["status"]))
        cur.execute("""INSERT INTO kb.course (course_id, course_code, display_code, title, department_id, credits,
                       syllabus_text, learning_objectives, in_semester_table, status)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,FALSE,%s) ON CONFLICT (course_id) DO NOTHING""",
                    (course_id, course_id, course_id, title, department_id, credits, syllabus or None, objectives or None, status))
        for s in skills:
            cur.execute("""INSERT INTO kb.course_skill (course_id, skill_id, level_taught, weight, mapping_method, status)
                           VALUES (%s,%s,%s,%s,%s,'draft_for_review') ON CONFLICT DO NOTHING""",
                        (course_id, s["skill_id"], 50.0, 1.0, s.get("method", "keyword_overlap")[:50]))
        for p in prereqs:
            cur.execute("INSERT INTO kb.course_prerequisite (course_id, prereq_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (course_id, p))
        if slot_id:
            cur.execute("INSERT INTO kb.slot_option (slot_id, course_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (slot_id, course_id))
        return True
    return bool(_run(q, False))


def write_rule_parameters(rule_id: str, parameters: Dict[str, Any]) -> bool:
    def q(cur):
        cur.execute("UPDATE kb.academic_rule SET parameters=%s WHERE rule_id=%s", (json.dumps(parameters), rule_id))
        return cur.rowcount > 0
    return bool(_run(q, False))


def persist_plan(plan_dict: Dict[str, Any], trigger: str, reason: str, diff_dict: Optional[Dict[str, Any]], previous_plan_id: Optional[str]) -> bool:
    def q(cur):
        sid = plan_dict["student_id"]
        cur.execute("SELECT 1 FROM student.student WHERE student_id=%s", (sid,))
        if not cur.fetchone():
            return False
        cur.execute("UPDATE plan.plan SET status='archived' WHERE student_id=%s AND status='active'", (sid,))
        cur.execute("""INSERT INTO plan.plan (plan_id, student_id, version, status, trigger, goal_id, reason, plan_snapshot)
                       VALUES (%s,%s,%s,'active',%s,%s,%s,%s) ON CONFLICT (plan_id) DO NOTHING""",
                    (plan_dict["plan_id"], sid, plan_dict.get("version", 1), trigger[:50], plan_dict.get("goal_id"), reason,
                     json.dumps(plan_dict, default=str)))
        for it in plan_dict.get("items", []):
            ent = it.get("course_id") or it.get("resource_id") or it.get("track_phase_id") or it.get("item_id")
            cur.execute("INSERT INTO plan.plan_item (plan_id, semester, item_type, entity_id, credits, status) VALUES (%s,%s,%s,%s,%s,%s)",
                        (plan_dict["plan_id"], it.get("semester_number") or 0, it.get("item_type"), str(ent)[:100],
                         it.get("credits") or 0.0, (it.get("planning_status") or "planned")[:20]))
        rep = plan_dict.get("validation_report") or {}
        checks = rep.get("checks", [])
        cur.execute("INSERT INTO plan.validation_report (plan_id, passed, checks_run, violations, warnings) VALUES (%s,%s,%s,%s,%s)",
                    (plan_dict["plan_id"], bool(rep.get("passed", True)), json.dumps(checks),
                     json.dumps([c for c in checks if not c.get("passed")]),
                     json.dumps([c for c in checks if c.get("severity") == "warning"])))
        if diff_dict and previous_plan_id:
            cur.execute("SELECT 1 FROM plan.plan WHERE plan_id=%s", (previous_plan_id,))
            if cur.fetchone():
                cur.execute("INSERT INTO plan.plan_diff (student_id, old_plan_id, new_plan_id, trigger, changes) VALUES (%s,%s,%s,%s,%s)",
                            (sid, previous_plan_id, plan_dict["plan_id"], trigger[:50], json.dumps(diff_dict, default=str)))
        return True
    return bool(_run(q, False))


def persist_proposal(p: Dict[str, Any]) -> bool:
    def q(cur):
        cur.execute("SELECT 1 FROM student.student WHERE student_id=%s", (p["student_id"],))
        if not cur.fetchone():
            return False
        cur.execute("""INSERT INTO plan.change_proposal (proposal_id, student_id, proposer_agent, proposal_type, status, reasoning,
                                                          target_week, target_semester, proposed_modifications, impact_summary, student_feedback)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (proposal_id) DO UPDATE SET status=EXCLUDED.status, student_feedback=EXCLUDED.student_feedback,
                                                               resolved_at=CURRENT_TIMESTAMP""",
                    (p["proposal_id"], p["student_id"], p["proposer_agent"], p["proposal_type"], p["status"], p["reasoning"],
                     p.get("target_week"), p.get("target_semester"), json.dumps(p.get("proposed_modifications", {}), default=str),
                     p["impact_summary"], p.get("student_feedback")))
        return True
    return bool(_run(q, False))


def log_llm_call(model: str, purpose: str, prompt_tokens: int, completion_tokens: int, duration_ms: int, student_id: Optional[str] = None) -> bool:
    def q(cur):
        cur.execute("""INSERT INTO ops.llm_call_log (student_id, model_name, purpose, prompt_tokens, completion_tokens, cost_usd, duration_ms)
                       VALUES (%s,%s,%s,%s,%s,%s,%s)""", (student_id, model[:100], purpose[:100], prompt_tokens, completion_tokens, 0.0, duration_ms))
        return True
    return bool(_run(q, False))


def load_memory_summary(student_id: str) -> Optional[str]:
    def q(cur):
        cur.execute("SELECT summary_text FROM ops.memory_summary WHERE student_id=%s ORDER BY updated_at DESC LIMIT 1", (student_id,))
        r = cur.fetchone()
        return r[0] if r else None
    return _run(q)


def save_memory_summary(student_id: str, text: str) -> bool:
    def q(cur):
        cur.execute("SELECT 1 FROM student.student WHERE student_id=%s", (student_id,))
        if not cur.fetchone():
            return False
        cur.execute("INSERT INTO ops.memory_summary (student_id, summary_text) VALUES (%s,%s)", (student_id, text))
        return True
    return bool(_run(q, False))


def append_chat_turn(student_id: str, user_message: str, assistant_response: str) -> bool:
    """Persists one user + assistant chat turn into ops.conversation and ops.message."""
    def q(cur):
        cur.execute("SELECT 1 FROM student.student WHERE student_id=%s", (student_id,))
        if not cur.fetchone():
            return False
        conv_id = f"CONV_{student_id}"
        cur.execute(
            "INSERT INTO ops.conversation (conversation_id, student_id) VALUES (%s,%s) ON CONFLICT (conversation_id) DO NOTHING",
            (conv_id, student_id),
        )
        cur.execute("INSERT INTO ops.message (conversation_id, role, content) VALUES (%s,'user',%s)", (conv_id, user_message))
        cur.execute("INSERT INTO ops.message (conversation_id, role, content) VALUES (%s,'assistant',%s)", (conv_id, assistant_response))
        return True
    return bool(_run(q, False))


def fetch_chat_history(student_id: str, limit: int = 100) -> List[Dict[str, Any]]:
    """Returns persisted chat messages for a student in chronological order."""
    def q(cur):
        cur.execute(
            """SELECT role, content, created_at FROM (
                   SELECT m.message_id, m.role, m.content, m.created_at
                   FROM ops.message m
                   JOIN ops.conversation c ON c.conversation_id = m.conversation_id
                   WHERE c.student_id = %s
                   ORDER BY m.message_id DESC
                   LIMIT %s
               ) sub ORDER BY message_id ASC""",
            (student_id, limit),
        )
        return [
            {"role": r[0], "content": r[1], "created_at": r[2].isoformat() if r[2] else None}
            for r in cur.fetchall()
        ]
    return _run(q, []) or []


# ----------------------------------------------------------------------------- re-processing queue
def claim_pending_events(limit: int = 50) -> List[Dict[str, Any]]:
    def q(cur):
        cur.execute("""UPDATE ops.reprocess_queue SET status='processing'
                       WHERE event_id IN (SELECT event_id FROM ops.reprocess_queue WHERE status='pending' ORDER BY event_id LIMIT %s)
                       RETURNING event_id, entity_type, entity_id, action""", (limit,))
        return [dict(event_id=r[0], entity_type=r[1], entity_id=r[2], action=r[3]) for r in cur.fetchall()]
    return _run(q, []) or []


def requeue_interrupted_events() -> Optional[int]:
    """
    Puts events left in 'processing' back to 'pending'. Called when the worker starts: this process has not claimed
    anything yet, so such rows were claimed by a process that stopped mid-way (crash, restart) and would otherwise
    never be applied. Assumes one app instance per database, which is how docker-compose.yml runs it.
    """
    def q(cur):
        cur.execute("UPDATE ops.reprocess_queue SET status='pending' WHERE status='processing'")
        return cur.rowcount
    return _run(q, None)  # None = the update did not run (database error); the caller retries


def complete_events(event_ids: List[int], result: str, status: str = "completed") -> None:
    if not event_ids:
        return

    def q(cur):
        cur.execute("UPDATE ops.reprocess_queue SET status=%s, processed_at=CURRENT_TIMESTAMP, result=%s WHERE event_id = ANY(%s)",
                    (status, result[:2000], event_ids))
    _run(q)


def recent_queue(limit: int = 15) -> List[Dict[str, Any]]:
    def q(cur):
        cur.execute("""SELECT event_id, entity_type, entity_id, action, status, enqueued_at, processed_at, result
                       FROM ops.reprocess_queue ORDER BY event_id DESC LIMIT %s""", (limit,))
        return [dict(event_id=r[0], entity_type=r[1], entity_id=str(r[2])[:120], action=r[3], status=r[4],
                     enqueued_at=str(r[5]), processed_at=str(r[6]) if r[6] else None, result=r[7]) for r in cur.fetchall()]
    return _run(q, []) or []


def list_resource_done_rows(student_id: str) -> List[tuple]:
    def q(cur):
        cur.execute("SELECT resource_id, track_id FROM student.student_resource_done WHERE student_id=%s", (student_id,))
        return [(str(r[0]), str(r[1])) for r in cur.fetchall()]
    return _run(q, []) or []


def mark_resource_done(student_id: str, resource_id: str, track_id: str) -> bool:
    def q(cur):
        cur.execute(
            """INSERT INTO student.student_resource_done (student_id, resource_id, track_id)
               VALUES (%s, %s, %s)
               ON CONFLICT (student_id, resource_id) DO UPDATE SET track_id = EXCLUDED.track_id, marked_at = CURRENT_TIMESTAMP""",
            (student_id, resource_id, track_id),
        )
        return True
    return bool(_run(q, False))


def unmark_resource_done(student_id: str, resource_id: str) -> bool:
    def q(cur):
        cur.execute("DELETE FROM student.student_resource_done WHERE student_id=%s AND resource_id=%s", (student_id, resource_id))
        return True
    return bool(_run(q, False))
