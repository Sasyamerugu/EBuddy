"""
Re-processing: any edit to a student profile, diagnostic score, course or academic rule immediately
re-runs the deterministic pipeline (skill state -> gaps -> planner -> validator) and stores a new
roadmap version with a PlanDiff and the reason.

Two entry points
  * API edits (Admin UI)      -> synchronous: the HTTP response already contains the new version + diff.
  * Direct SQL / Adminer edits -> PostgreSQL triggers write ops.reprocess_queue; a background worker
                                  polls the queue (every 2 s), reloads the changed rows from the database
                                  and re-plans. No LLM is involved anywhere in this path.
"""
import os
import sys
import time
import logging
import threading
import subprocess
from collections import deque
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from app.services.onboarding_service import onboarding_service
from app.services.diagnostic_service import diagnostic_service
from app.services.plan_service import plan_service
from app.db import persistence

logger = logging.getLogger("ebuddy.reprocess")
_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


class ReprocessService:
    def __init__(self):
        self.log: deque = deque(maxlen=60)
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._lock = threading.RLock()
        self.poll_seconds = float(os.getenv("REPROCESS_POLL_SECONDS", "2"))

    def _record(self, kind: str, target: str, detail: str, source: str, result: Optional[Dict[str, Any]] = None):
        entry = {"at": datetime.now(timezone.utc).isoformat(), "kind": kind, "target": target, "detail": detail, "source": source}
        if result:
            entry.update(result)
        self.log.appendleft(entry)
        return entry

    # ------------------------------------------------------------------ student
    def reprocess_student(self, student_id: str, reason: str, trigger: str = "admin_edit", reload_from_db: bool = False,
                          source: str = "api") -> Dict[str, Any]:
        with self._lock:
            if reload_from_db:
                bundle = persistence.fetch_student_bundle(student_id)
                if bundle:
                    onboarding_service.load_from_bundle(bundle)
            if student_id not in onboarding_service.students:
                onboarding_service.ensure_student_onboarded(student_id)
            before = plan_service.get_plan(student_id)
            res = plan_service.create_or_update_plan(student_id, trigger=trigger, reasons=[reason])
            after = plan_service.get_plan(student_id)
            out = {
                "student_id": student_id, "old_version": before.version if before else 0, "new_version": after.version,
                "summary": after.plan_diff.summary if after.plan_diff else "",
                "validation_passed": bool(after.validation_report.passed) if after.validation_report else None,
            }
            self._record("student", student_id, reason, source, out)
            return {**out, "plan_diff": res["plan_diff"], "what_changed_and_why": res["what_changed_and_why"],
                    "validation": res["validation"], "reason": reason, "status": "reprocessed"}

    # ------------------------------------------------------------------ knowledge base
    def _course_singletons(self):
        repos = [plan_service.agent_1.course_repo]
        try:
            from app.api import ui_routes
            repos.append(ui_routes.course_repo)
        except Exception:
            pass
        try:
            from app.services.chat_service import chat_service
            repos.append(chat_service.course_repo)
        except Exception:
            pass
        return repos

    def apply_course_update(self, course_id: str, fields: Dict[str, Any], source: str = "api") -> Dict[str, Any]:
        """Applies an edited course (title, credits, syllabus, prereqs, skills, slots, offerings) to every KB view and re-plans affected students."""
        with self._lock:
            planner, validator = plan_service.planner, plan_service.validator
            if course_id not in planner.course_info:
                raise ValueError(f"Course {course_id} is not in the knowledge base.")
            old = dict(planner.course_info[course_id])
            changes: Dict[str, Any] = {}
            structural_change = False

            if fields.get("credits") is not None and float(fields["credits"]) != float(old["credits"]):
                changes["credits"] = [old["credits"], float(fields["credits"])]
                planner.course_info[course_id]["credits"] = float(fields["credits"])
                validator.valid_courses[course_id]["credits"] = float(fields["credits"])
            if fields.get("title") and fields["title"] != old["title"]:
                changes["title"] = [old["title"], fields["title"]]
                planner.course_info[course_id]["title"] = fields["title"]
                validator.valid_courses[course_id]["title"] = fields["title"]
            if fields.get("syllabus_text") is not None and fields["syllabus_text"] != (old.get("syllabus_text") or ""):
                changes["syllabus_text"] = [old.get("syllabus_text") or "", fields["syllabus_text"]]
                planner.course_info[course_id]["syllabus_text"] = fields["syllabus_text"]
            if fields.get("learning_objectives") is not None and fields["learning_objectives"] != (old.get("learning_objectives") or ""):
                changes["learning_objectives"] = [old.get("learning_objectives") or "", fields["learning_objectives"]]
                planner.course_info[course_id]["learning_objectives"] = fields["learning_objectives"]

            if "prerequisites" in fields and fields["prerequisites"] is not None:
                new_p = [p.strip().upper() for p in fields["prerequisites"] if p and p.strip()]
                old_p = sorted(set(validator.prereqs.get(course_id, [])))
                if sorted(set(new_p)) != old_p:
                    changes["prerequisites"] = [old_p, sorted(set(new_p))]
                    validator.prereqs[course_id] = sorted(set(new_p))
                    planner.rule_engine.prereqs[course_id] = set(new_p)
                    structural_change = True

            affected_skills: set = set()
            if "skill_ids" in fields and fields["skill_ids"] is not None:
                new_s = list(dict.fromkeys(s.strip() for s in fields["skill_ids"] if s and s.strip()))
                old_s = list(planner.course_skills.get(course_id, []))
                if set(new_s) != set(old_s):
                    changes["skill_ids"] = [old_s, new_s]
                    affected_skills = set(new_s) | set(old_s)
                    for sid in old_s:
                        if sid in planner.skill_courses:
                            planner.skill_courses[sid] = [c for c in planner.skill_courses[sid] if c != course_id]
                    planner.course_skills[course_id] = new_s
                    for sid in new_s:
                        planner.skill_courses.setdefault(sid, [])
                        if course_id not in planner.skill_courses[sid]:
                            planner.skill_courses[sid].append(course_id)
                    planner.relevance_engine.course_skills[course_id] = set(new_s)
                    if not hasattr(planner, "edited_course_skills"):
                        planner.edited_course_skills = set()
                    planner.edited_course_skills.add(course_id)
                    # Recompute goal relevance for this course when skills change
                    from app.services.course_intake_service import course_intake_service
                    mapped_ids = set(new_s)
                    for gid, reqs in course_intake_service._goal_requirements().items():
                        weight = sum(imp for sk, imp in reqs if sk in mapped_ids)
                        score = 3 if weight >= 1.5 else 2 if weight >= 0.8 else 1 if weight > 0 else 0
                        why = (f"Admin-edited course; teaches {', '.join(sorted(mapped_ids & {sk for sk, _ in reqs}))} needed for this goal"
                               if score else "Admin-edited course; no skill this goal needs")
                        planner.relevance_engine.relevance_map[(course_id, gid)] = (score, why, "admin_added", "ADMIN_ENTRY")
                    if new_s and planner.course_info[course_id].get("status") == "unmapped":
                        planner.course_info[course_id]["status"] = "admin_added"
                    elif not new_s and course_id in course_intake_service.added:
                        planner.course_info[course_id]["status"] = "unmapped"
                    structural_change = True

            affected_slots: set = set()
            if "elective_slots" in fields and fields["elective_slots"] is not None:
                new_slots = sorted({sl.strip() for sl in fields["elective_slots"] if sl and sl.strip()})
                old_slots = sorted(sl for sl, cids in planner.slot_options.items() if course_id in cids)
                if new_slots != old_slots:
                    changes["elective_slots"] = [old_slots, new_slots]
                    affected_slots = set(new_slots) | set(old_slots)
                    for sl in old_slots:
                        planner.slot_options[sl] = [c for c in planner.slot_options[sl] if c != course_id]
                    for sl in new_slots:
                        planner.slot_options.setdefault(sl, [])
                        if course_id not in planner.slot_options[sl]:
                            planner.slot_options[sl].append(course_id)
                    structural_change = True

            if "offerings" in fields and fields["offerings"] is not None:
                new_offs = [{"semester_number": int(o["semester_number"]), "parity": str(o["parity"]).lower(),
                             "track": str(o.get("track") or "ALL")} for o in fields["offerings"]]
                if not hasattr(planner, "offering_overrides"):
                    planner.offering_overrides = {}
                old_offs = planner.offering_overrides.get(course_id)
                if new_offs != old_offs:
                    changes["offerings"] = [old_offs or [], new_offs]
                    planner.offering_overrides[course_id] = new_offs
                    structural_change = True

            for repo in self._course_singletons():
                c = repo._courses.get(course_id)
                if c is not None:
                    upd = {}
                    if "credits" in changes:
                        upd["credits"] = changes["credits"][1]
                    if "title" in changes:
                        upd["title"] = changes["title"][1]
                    if planner.course_info[course_id].get("status") != c.status:
                        upd["status"] = planner.course_info[course_id]["status"]
                    if upd:
                        repo._courses[course_id] = c.model_copy(update=upd)

            if changes:
                from app.kb.course_notes import course_notes
                ci = planner.course_info[course_id]
                course_notes.upsert_course(course_id, title=ci["title"], credits=ci["credits"],
                                           display_code=ci.get("display_code") or course_id,
                                           department_id=ci.get("department_id"), status=ci.get("status"))
                if any(k in changes for k in ("title", "syllabus_text", "learning_objectives")):
                    from app.services.course_intake_service import course_intake_service
                    text = f"{ci['title']}. {ci.get('syllabus_text') or ''} {ci.get('learning_objectives') or ''}".strip()
                    course_intake_service._embed_course(course_id, f"{ci.get('display_code') or course_id} {ci['title']}", text)
                try:
                    from app.recommender.kb import invalidate_recommender_cache
                    invalidate_recommender_cache()
                except Exception:
                    pass

            affected = []
            if changes:
                desc = "; ".join(f"{k}: {v[0]} -> {v[1]}" for k, v in changes.items())
                reason = f"Course data edited: {course_id} ({desc}). Credit loads, caps and weekly hours were recomputed."
                slot_progs = {r["programme_id"].strip().upper() for (_, _), rows in planner.prog_requirements.items()
                              for r in rows if (r.get("slot_id") or "").strip() in affected_slots} if affected_slots else set()
                from app.services.course_intake_service import course_intake_service
                reqs = course_intake_service._goal_requirements() if affected_skills else {}
                for sid, plan in list(plan_service.plans.items()):
                    uses_course = any(it.course_id == course_id for it in plan.items) or course_id in onboarding_service.completed_courses.get(sid, [])
                    st = onboarding_service.students.get(sid)
                    goal = onboarding_service.goals.get(sid)
                    needs = {sk for sk, _ in reqs.get(goal.goal_id, [])} if (goal and affected_skills) else set()
                    in_slot_prog = bool(st and st.programme_id.upper() in slot_progs)
                    if uses_course or (structural_change and (in_slot_prog or bool(needs & affected_skills))):
                        affected.append(self.reprocess_student(sid, reason, trigger="course_edit", source=source))
                persistence.mark_plans_stale(course_id=course_id, exclude_students=list(plan_service.plans.keys()))
            self._record("course", course_id, str(changes) if changes else "no effective change", source,
                         {"students_reprocessed": len(affected)})
            return {"course_id": course_id, "changes": changes, "students_reprocessed": len(affected),
                    "affected": [{k: a[k] for k in ("student_id", "old_version", "new_version", "summary", "validation_passed")} for a in affected]}

    def apply_rule_update(self, rule_id: str, parameters: Dict[str, Any], source: str = "api") -> Dict[str, Any]:
        with self._lock:
            planner, validator = plan_service.planner, plan_service.validator
            if rule_id not in validator.academic_rules:
                raise ValueError(f"Rule {rule_id} is not in the knowledge base.")
            old = dict(validator.academic_rules[rule_id].get("parameters", {}))
            merged = {**old, **parameters}
            validator.academic_rules[rule_id]["parameters"] = merged
            planner.rule_engine._rule_params(rule_id)  # make sure the cache exists
            planner.rule_engine._rules_cache[rule_id] = merged
            reason = f"Academic rule edited: {rule_id} parameters {old} -> {merged}."
            try:
                from app.recommender.kb import invalidate_recommender_cache
                invalidate_recommender_cache()
            except Exception:
                pass
            affected = [self.reprocess_student(sid, reason, trigger="rule_edit", source=source) for sid in list(plan_service.plans)]
            persistence.mark_plans_stale(exclude_students=list(plan_service.plans.keys()))
            self._record("rule", rule_id, f"{old} -> {merged}", source, {"students_reprocessed": len(affected)})
            return {"rule_id": rule_id, "old_parameters": old, "new_parameters": merged, "students_reprocessed": len(affected),
                    "affected": [{k: a[k] for k in ("student_id", "old_version", "new_version", "summary", "validation_passed")} for a in affected]}

    # ------------------------------------------------------------------ reset
    def reset_memory(self, source: str = "api"):
        """Restores the in-memory state to the seed: students, evidence, plans, proposals and KB overlays."""
        with self._lock:
            onboarding_service.reset()
            diagnostic_service.clear_all()
            from app.services.core_progress_service import core_progress_service
            core_progress_service.clear_all()
            from app.services.mtech_progress_service import mtech_progress_service
            from app.services.video_test_service import video_test_service
            mtech_progress_service.clear_all()
            video_test_service.clear_all()
            plan_service.reset()
            plan_service.planner.skill_names.clear()          # drops skills an admin added
            plan_service.planner._load_knowledge_base()
            plan_service.validator._load_knowledge_base()
            rel = plan_service.planner.relevance_engine        # drops goal relevance / skills of admin-added courses
            rel.relevance_map.clear(); rel.course_skills.clear(); rel._load()
            plan_service.planner.rule_engine.prereqs.clear(); plan_service.planner.rule_engine._load_prereqs()
            from app.services.course_intake_service import course_intake_service
            course_intake_service.reset()
            # admin edits to faculty, MBA and M.Tech rows (including verifications) go back to the seed files
            from app.kb.core_to_core_repo import core_kb_repo
            from app.kb.core_to_mba_repo import core_to_mba_repo
            from app.kb.core_to_mtech_repo import core_to_mtech_repo
            for kb_repo in (core_kb_repo, core_to_mba_repo, core_to_mtech_repo):
                kb_repo.reload_from_seed()
            from app.services.embedding_index import embedding_index
            embedding_index.load()                              # drops runtime-added vectors
            if hasattr(plan_service.planner.rule_engine, "_rules_cache"):
                del plan_service.planner.rule_engine._rules_cache
            plan_service._load_requirements()
            for repo in self._course_singletons():
                repo._courses.clear()
                repo._load()
            from app.kb.course_notes import course_notes
            course_notes.reload()
            if hasattr(plan_service.planner, "offering_overrides"):
                del plan_service.planner.offering_overrides
            if hasattr(plan_service.planner, "edited_course_skills"):
                del plan_service.planner.edited_course_skills
            try:
                from app.recommender.kb import invalidate_recommender_cache
                invalidate_recommender_cache()
            except Exception:
                pass
            try:
                from app.services.roadmap_orchestrator import roadmap_orchestrator
                roadmap_orchestrator.reset()
            except Exception:
                # otherwise proposals from before the reset would silently survive it
                logger.exception("Resetting pending proposals failed during the system reset")
            self._record("system", "ALL", "in-memory state restored to seed", source)

    def reset_all(self) -> Dict[str, Any]:
        """Full reset: reloads the PostgreSQL seed (if reachable) and restores the in-memory state."""
        db = {"attempted": False, "ok": False, "detail": "database not reachable; in-memory state restored from seed files"}
        if persistence.db_available(ttl=0):
            db["attempted"] = True
            try:
                proc = subprocess.run([sys.executable, os.path.join(_REPO_ROOT, "scripts", "seed_loader.py"), "--reset"],
                                      capture_output=True, text=True, cwd=_REPO_ROOT, timeout=240)
                db["ok"] = proc.returncode == 0
                tail = [ln for ln in proc.stdout.splitlines() if "Total rows loaded" in ln]
                db["detail"] = tail[-1].strip() if tail else (proc.stderr or proc.stdout)[-300:]
            except Exception as e:
                db["detail"] = f"seed loader failed: {e}"
        self.reset_memory()
        # the seed loader queues a system.reset marker for other instances; this instance has just reset itself
        for ev in persistence.claim_pending_events():
            persistence.complete_events([ev["event_id"]], "reset performed by the API")
        return {"status": "reset", "database": db, "students_in_seed": len(onboarding_service.get_all_synthetic_students()),
                "plans_in_memory": len(plan_service.plans)}

    # ------------------------------------------------------------------ queue worker (Adminer / direct SQL edits)
    def process_queue_once(self) -> int:
        events = persistence.claim_pending_events()
        if not events:
            return 0
        students: Dict[str, List[int]] = {}
        done = 0
        for ev in events:
            et, eid = ev["entity_type"], ev["entity_id"]
            try:
                if et == "system.reset":
                    self.reset_memory(source="db")
                    persistence.complete_events([ev["event_id"]], "in-memory state restored to seed")
                elif et.startswith("student."):
                    students.setdefault(eid, []).append(ev["event_id"])
                    continue
                elif et in ("kb.course", "kb.course_prerequisite", "kb.course_skill", "kb.slot_option", "kb.course_offering"):
                    row = persistence.fetch_course_full(eid)
                    if row:
                        if eid in plan_service.planner.course_info:
                            r = self.apply_course_update(eid, {
                                "credits": row["credits"], "title": row["title"],
                                "syllabus_text": row["syllabus_text"], "learning_objectives": row["learning_objectives"],
                                "prerequisites": row["prerequisites"], "skill_ids": row["skill_ids"],
                                "elective_slots": row["elective_slots"], "offerings": row["offerings"],
                            }, source="db")
                            persistence.complete_events([ev["event_id"]], f"course applied; {r['students_reprocessed']} student plan(s) rebuilt")
                        else:
                            # Course inserted directly in SQL/Adminer: register incrementally into KB & re-plan affected
                            from app.services.course_intake_service import course_intake_service
                            from app.kb.course_notes import course_notes
                            from app.contracts.kb import Course
                            p, v = plan_service.planner, plan_service.validator
                            skills = [{"skill_id": s, "score": 1.0, "matched_words": [], "confidence": "db", "method": "db_insert"} for s in row["skill_ids"]]
                            status = row["status"] if row["status"] in ("admin_added", "unmapped", "verified") else ("admin_added" if skills else "unmapped")
                            p.course_info[eid] = {"credits": row["credits"], "title": row["title"], "display_code": row.get("display_code") or eid,
                                                  "code_conflict": False, "status": status, "department_id": row.get("department_id") or eid[:2],
                                                  "syllabus_text": row["syllabus_text"], "learning_objectives": row["learning_objectives"]}
                            v.valid_courses[eid] = {"credits": row["credits"], "title": row["title"], "display_code": row.get("display_code") or eid}
                            course_notes.upsert_course(eid, title=row["title"], credits=row["credits"], display_code=row.get("display_code") or eid,
                                                       department_id=row.get("department_id"), status=status)
                            for repo in self._course_singletons():
                                repo._courses[eid] = Course(course_id=eid, course_code=eid, display_code=eid, title=row["title"],
                                                            credits=row["credits"], department_id=row.get("department_id") or eid[:2],
                                                            status=status, source_id="ADMIN_ENTRY", verified=False)
                            r = self.apply_course_update(eid, {
                                "prerequisites": row["prerequisites"], "skill_ids": row["skill_ids"],
                                "elective_slots": row["elective_slots"], "offerings": row["offerings"],
                            }, source="db")
                            persistence.complete_events([ev["event_id"]], f"new DB course applied; {r['students_reprocessed']} student plan(s) rebuilt")
                    else:
                        persistence.complete_events([ev["event_id"]], "course row no longer exists; ignored")
                elif et == "kb.academic_rule":
                    n = 0
                    for rule in (persistence.fetch_academic_rules() or []):
                        cur = plan_service.validator.academic_rules.get(rule["rule_id"], {}).get("parameters")
                        if cur is not None and cur != rule["parameters"]:
                            n += self.apply_rule_update(rule["rule_id"], rule["parameters"], source="db")["students_reprocessed"]
                    persistence.complete_events([ev["event_id"]], f"rules applied; {n} student plan(s) rebuilt")
                else:
                    persistence.complete_events([ev["event_id"]], "no re-processing needed for this table")
                done += 1
            except Exception as e:
                logger.exception("re-processing failed for %s", ev)
                persistence.complete_events([ev["event_id"]], f"failed: {e}", status="failed")
        for sid, ids in students.items():
            try:
                if sid in onboarding_service.students or sid in plan_service.plans:
                    r = self.reprocess_student(sid, "Record edited directly in the database (Adminer / SQL).", trigger="db_edit",
                                               reload_from_db=True, source="db")
                    persistence.complete_events(ids, f"plan v{r['old_version']} -> v{r['new_version']}: {r['summary']}")
                else:
                    persistence.complete_events(ids, "student not loaded in memory; fresh state is read from the database on next access")
                done += len(ids)
            except Exception as e:
                logger.exception("re-processing failed for student %s", sid)
                persistence.complete_events(ids, f"failed: {e}", status="failed")
        return done

    def _loop(self):
        requeued_after_restart = False
        while not self._stop.is_set():
            # Retried until the database is reachable: events a previous process claimed but never finished
            if not requeued_after_restart and persistence.db_available():
                try:
                    n = persistence.requeue_interrupted_events()
                    if n is not None:
                        if n:
                            logger.warning("Re-queued %s database-edit event(s) interrupted by a previous restart", n)
                        requeued_after_restart = True
                except Exception:
                    logger.warning("Re-queueing interrupted database-edit events failed; retrying", exc_info=True)
            try:
                if persistence.db_available():
                    self.process_queue_once()
            except Exception:
                # warning, not debug: a failing queue means Adminer edits silently stop being applied
                logger.warning("Processing the database-edit queue failed; retrying in %ss", self.poll_seconds, exc_info=True)
            self._stop.wait(self.poll_seconds)

    def start_worker(self):
        if self._thread and self._thread.is_alive():
            return
        if not persistence.sync_enabled():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="reprocess-worker", daemon=True)
        self._thread.start()

    def stop_worker(self):
        self._stop.set()

    def status(self) -> Dict[str, Any]:
        return {"worker_running": bool(self._thread and self._thread.is_alive()), "poll_seconds": self.poll_seconds,
                "db_sync_enabled": persistence.sync_enabled(), "db_available": persistence.db_available(),
                "recent": list(self.log)[:20], "db_queue": persistence.recent_queue(12)}

reprocess_service = ReprocessService()
