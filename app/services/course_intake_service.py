"""
New-course intake (admin): a course added at runtime is processed on its own.

Steps, all for this one course only:
  1. Validate: id is new, credits in range, prerequisites and elective slot exist.
  2. Tag against the skill taxonomy. Deterministic: words shared between the course text (title, syllabus,
     learning objectives) and each skill's name, description and the titles of courses already linked to it.
     When an LLM is configured it may suggest skills too, but a suggestion is kept only if the skill exists
     and the course text shares at least one word with it (the LLM proposes, code validates).
  3. Decide: mapped (>= 1 skill passed) or UNMAPPED. An unmapped course is stored and listed for review
     but is never offered to the planner, and the response says so. The admin can instead extend the
     taxonomy by naming a new skill, which the course is then mapped to.
  4. Update the affected links in memory: course info, course-skill graph, prerequisites, the elective slot
     it is offered in, goal relevance (from goal skill requirements) and its embedding vector.
  5. Re-plan only the students it can affect (programme offers the slot, or their goal needs a tagged skill).

Nothing is written back to the seed files, so the reset command restores the original catalogue.
"""
import csv
import logging
import os
import re
import threading
from typing import Any, Dict, List, Optional, Set, Tuple

logger = logging.getLogger("ebuddy.course_intake")

_SEED = os.path.join("data", "seed", "kb")
_STOP = {"and", "the", "for", "with", "from", "into", "using", "based", "via", "its", "their", "this", "that", "are",
         "will", "can", "course", "students", "student", "introduction", "basic", "basics", "fundamentals", "principles",
         "engineering", "system", "systems", "analysis", "design", "application", "applications", "theory", "study",
         "studies", "concepts", "concept", "topics", "topic", "unit", "module", "learn", "understand", "including",
         "various", "different", "methods", "method", "techniques", "technique", "advanced", "general", "part"}
MAX_SKILLS = 4
MIN_SCORE = 2.0
EMBED_MIN_SIM = 0.5   # cosine floor for text-embedding-3; re-check when the shipped vectors are rebuilt
COURSE_ID_RE = re.compile(r"^[A-Z]{2}[0-9][A-Z][0-9]{3}$")


def _stem(w: str) -> str:
    """Light, predictable plural/-ing stripping (drives -> drive, batteries -> battery, switching -> switch)."""
    if len(w) <= 4:
        return w
    if w.endswith("ies"):
        return w[:-3] + "y"
    if w.endswith(("ches", "shes", "sses", "xes")):
        return w[:-2]
    if w.endswith("ing") and len(w) > 6:
        return w[:-3]
    if w.endswith("s") and not w.endswith(("ss", "us", "is")):
        return w[:-1]
    return w


def tokens(text: str) -> Set[str]:
    return {_stem(w) for w in re.findall(r"[a-z]{3,}", (text or "").lower()) if w not in _STOP}


class CourseIntakeService:
    def __init__(self, seed_dir: str = _SEED):
        self.seed_dir = seed_dir
        self._lock = threading.RLock()
        self.added: Dict[str, Dict[str, Any]] = {}          # course_id -> intake record (mapped and unmapped)
        self.added_skills: Dict[str, Dict[str, Any]] = {}   # skill_id -> skill created by an admin
        self.embeddings: Dict[str, List[float]] = {}        # course_id -> vector, for courses added at runtime

    # ------------------------------------------------------------------ data helpers
    def _rows(self, name: str) -> List[Dict[str, str]]:
        path = os.path.join(self.seed_dir, name)
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def _skill_texts(self) -> Dict[str, Dict[str, Set[str]]]:
        """skill_id -> {'name': tokens, 'desc': tokens, 'courses': tokens of linked course titles}."""
        from app.services.plan_service import plan_service
        planner = plan_service.planner
        out: Dict[str, Dict[str, Set[str]]] = {}
        desc = {r["skill_id"]: r.get("description", "") for r in self._rows("skill.csv")}
        desc.update({k: v.get("description", "") for k, v in self.added_skills.items()})
        for sid, name in planner.skill_names.items():
            linked = " ".join(planner.course_info.get(c, {}).get("title", "") for c in planner.skill_courses.get(sid, []))
            out[sid] = {"name": tokens(name), "desc": tokens(desc.get(sid, "")), "courses": tokens(linked)}
        return out

    def _goal_requirements(self) -> Dict[str, List[Tuple[str, float]]]:
        req: Dict[str, List[Tuple[str, float]]] = {}
        for r in self._rows("goal_skill_requirement.csv"):
            try:
                imp = float(r.get("importance") or 1.0)
            except ValueError:
                imp = 1.0
            req.setdefault(r["goal_id"].strip(), []).append((r["skill_id"].strip(), imp))
        return req

    # ------------------------------------------------------------------ tagging
    def tag(self, title: str, syllabus: str = "", objectives: str = "") -> Dict[str, Any]:
        """Deterministic skill tagging for one course text; returns kept skills with the words that matched."""
        text = tokens(f"{title} {title} {syllabus} {objectives}")
        scored = []
        for sid, t in self._skill_texts().items():
            name_hit, desc_hit, course_hit = text & t["name"], text & t["desc"], text & t["courses"]
            score = 2.0 * len(name_hit) + 1.0 * len(desc_hit - name_hit) + 0.5 * len(course_hit - name_hit - desc_hit)
            distinct = name_hit | desc_hit
            # one shared word ("indian", "classical") is not evidence: need two distinct words from the skill itself
            if len(distinct) >= 2 and score >= MIN_SCORE:
                scored.append({"skill_id": sid, "score": round(score, 2),
                               "matched_words": sorted(name_hit | desc_hit | course_hit)})
        scored.sort(key=lambda s: (-s["score"], s["skill_id"]))
        if scored:
            best = scored[0]["score"]
            scored = [s for s in scored if s["score"] >= 0.5 * best][:MAX_SKILLS]
        for s in scored:
            s["confidence"] = "high" if s["score"] >= 4 else "medium"
            s["method"] = "keyword_overlap"
        return {"skills": scored, "course_words": sorted(text)}

    def _llm_suggestions(self, title: str, syllabus: str, objectives: str, kept: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Optional: ask the configured LLM for skill ids, then keep only real skills that share a word with the course."""
        from app.llm.client import llm_client
        from app.services.plan_service import plan_service
        if not llm_client.is_live():
            return {"used": False, "note": "No LLM configured: tagging is keyword-based only."}
        names = plan_service.planner.skill_names
        prompt = ("Pick up to 4 skill ids from this list that the course teaches. Reply with ids separated by commas, or NONE.\n"
                  + "\n".join(f"{k}: {v}" for k, v in names.items())
                  + f"\n\nCourse: {title}\nSyllabus: {syllabus[:1500]}\nObjectives: {objectives[:600]}")
        try:
            reply = llm_client.completion([{"role": "user", "content": prompt}], temperature=0.0, timeout=20,
                                          purpose="course_tagger")
        except Exception as e:  # timeouts, rate limits: tagging still works without the LLM
            return {"used": False, "note": f"LLM unavailable ({str(e)[:80]}); keyword tagging used."}
        if reply is None:
            return {"used": False, "note": f"LLM unavailable ({llm_client.last_error}); keyword tagging used."}
        proposed = [p.strip() for p in re.split(r"[,\s]+", reply or "") if p.strip().startswith("SKILL_")]
        text = tokens(f"{title} {syllabus} {objectives}")
        texts = self._skill_texts()
        have = {s["skill_id"] for s in kept}
        accepted, rejected = [], []
        for sid in proposed:
            t = texts.get(sid)
            words = sorted(text & (t["name"] | t["desc"])) if t else []
            if t and words and sid not in have:
                accepted.append({"skill_id": sid, "score": 1.0, "matched_words": words, "confidence": "medium",
                                 "method": "llm_proposed_code_checked"})
            elif not (t and words):
                rejected.append(sid)
        return {"used": True, "accepted": accepted, "rejected": rejected}

    # ------------------------------------------------------------------ embeddings
    def _embed_course(self, course_id: str, label: str, text: str) -> Tuple[Optional[List[float]], Dict[str, Any]]:
        """Embeds only this course. The vector joins the shipped index only if it is real and from the same model."""
        from app.llm.client import llm_client
        from app.services.embedding_index import embedding_index
        vec = llm_client.embed([text])[0]
        live = bool(getattr(llm_client, "last_embed_live", False))
        self.embeddings[course_id] = vec
        usable, why = embedding_index.compatible()
        embedding_index.add("course", course_id, label, text, vec if (live and usable) else None)
        return (vec if live else None), {
            "dimensions": len(vec), "model": llm_client.embedding_model if live else "deterministic placeholder (offline)",
            "updated": [course_id], "added_to_search_index": bool(live and usable),
            "note": "embedded with the live model and added to the search index" if (live and usable)
                    else f"not added to the semantic index: {why}"}

    # ------------------------------------------------------------------ main entry
    def add_course(self, req: Dict[str, Any], source: str = "api") -> Dict[str, Any]:
        from app.services.plan_service import plan_service
        from app.services.reprocess_service import reprocess_service
        with self._lock:
            planner, validator = plan_service.planner, plan_service.validator
            cid = (req.get("course_id") or "").strip().upper()
            title = (req.get("title") or "").strip()
            credits = float(req.get("credits") or 0)
            syllabus, objectives = (req.get("syllabus") or "").strip(), (req.get("learning_objectives") or "").strip()
            prereqs = [p.strip().upper() for p in (req.get("prerequisites") or []) if p.strip()]
            slot_id = (req.get("elective_slot") or "").strip() or None

            # 1. validate
            if not COURSE_ID_RE.match(cid):
                raise ValueError("course_id must look like EE4L010: 2 letters, a digit, L/P/T/S, 3 digits.")
            if cid in planner.course_info:
                raise ValueError(f"{cid} is already in the knowledge base; edit it instead of adding it.")
            if not title:
                raise ValueError("title is required.")
            if not 0 < credits <= 12:
                raise ValueError("credits must be between 0 and 12.")
            missing = [p for p in prereqs if p not in planner.course_info]
            if missing:
                raise ValueError(f"Unknown prerequisite course(s): {', '.join(missing)}.")
            if slot_id and slot_id not in planner.slot_options:
                raise ValueError(f"Unknown elective slot {slot_id}. Known slots: {', '.join(sorted(planner.slot_options))}.")

            # 2. tag
            tagged = self.tag(title, syllabus, objectives)
            skills = tagged["skills"]
            llm = self._llm_suggestions(title, syllabus, objectives, skills)
            skills += llm.get("accepted", [])[: max(0, MAX_SKILLS - len(skills))]
            # embedding similarity to the shipped skill vectors (only with real vectors from the same model)
            vec, embedding = self._embed_course(cid, f"{cid} {title}", f"{title}. {syllabus} {objectives}".strip())
            from app.services.embedding_index import embedding_index
            have = {s["skill_id"] for s in skills}
            for sid, sim in embedding_index.similar_skills(vec or [], k=MAX_SKILLS, min_score=EMBED_MIN_SIM):
                if sid not in have and len(skills) < MAX_SKILLS:
                    skills.append({"skill_id": sid, "score": sim, "matched_words": [], "confidence": "medium",
                                   "method": "embedding_similarity"})

            # 3. extend the taxonomy if asked and nothing fitted (or always, if the admin names a new skill)
            new_skill = None
            ns = req.get("new_skill") or {}
            if ns.get("name"):
                sid = "SKILL_" + re.sub(r"[^A-Z0-9]+", "_", ns["name"].upper()).strip("_")[:60]
                if sid in planner.skill_names:
                    raise ValueError(f"A skill called {ns['name']} already exists ({sid}).")
                new_skill = {"skill_id": sid, "name": ns["name"].strip(), "domain": (ns.get("domain") or "Admin added").strip(),
                             "description": (ns.get("description") or "").strip(), "status": "draft_for_review"}
                self.added_skills[sid] = new_skill
                planner.skill_names[sid] = new_skill["name"]
                skills.append({"skill_id": sid, "score": None, "matched_words": [], "confidence": "admin",
                               "method": "new_skill_created_by_admin"})

            mapped = bool(skills)
            status = "admin_added" if mapped else "unmapped"

            # 4. update the links for this course only
            info = {"credits": credits, "title": title, "display_code": cid, "code_conflict": False, "status": status,
                    "department_id": (req.get("department_id") or cid[:2]).upper(),
                    "syllabus_text": syllabus, "learning_objectives": objectives}
            planner.course_info[cid] = info
            validator.valid_courses[cid] = {"credits": credits, "title": title, "display_code": cid}
            from app.kb.course_notes import course_notes
            course_notes.upsert_course(cid, title=title, credits=credits, display_code=cid,
                                       department_id=info["department_id"], status=status)
            for p in prereqs:
                validator.prereqs.setdefault(cid, []).append(p)
                planner.rule_engine.prereqs.setdefault(cid, set()).add(p)
            rel = planner.relevance_engine
            goal_relevance: Dict[str, int] = {}
            if mapped:
                for s in skills:
                    planner.course_skills.setdefault(cid, []).append(s["skill_id"])
                    planner.skill_courses.setdefault(s["skill_id"], []).append(cid)
                    rel.course_skills.setdefault(cid, set()).add(s["skill_id"])
                mapped_ids = {s["skill_id"] for s in skills}
                for gid, reqs in self._goal_requirements().items():
                    weight = sum(imp for sk, imp in reqs if sk in mapped_ids)
                    score = 3 if weight >= 1.5 else 2 if weight >= 0.8 else 1 if weight > 0 else 0
                    goal_relevance[gid] = score
                    why = (f"Admin-added course; teaches {', '.join(sorted(mapped_ids & {sk for sk, _ in reqs}))} needed for this goal"
                           if score else "Admin-added course; no skill this goal needs")
                    rel.relevance_map[(cid, gid)] = (score, why, "admin_added", "ADMIN_ENTRY")
                if slot_id:
                    planner.slot_options[slot_id].append(cid)
            for repo in reprocess_service._course_singletons():
                try:
                    from app.contracts.kb import Course
                    repo._courses[cid] = Course(course_id=cid, course_code=cid, display_code=cid, title=title,
                                                credits=credits, department_id=info["department_id"], status=status,
                                                source_id="ADMIN_ENTRY", verified=False)
                except Exception:
                    logger.debug("course repo %s not updated for %s", type(repo).__name__, cid, exc_info=True)

            self._persist(cid, title, credits, info["department_id"], syllabus, objectives, status, skills, prereqs, slot_id, new_skill)
            try:
                from app.recommender.kb import invalidate_recommender_cache
                invalidate_recommender_cache()
            except Exception:
                pass
            from app.db import persistence
            persistence.mark_plans_stale(course_id=cid, exclude_students=list(plan_service.plans.keys()))

            # 5. re-plan only the affected students
            affected = []
            if mapped:
                skill_set = {s["skill_id"] for s in skills}
                slot_progs = {r["programme_id"].strip().upper() for (p, _), rows in planner.prog_requirements.items()
                              for r in rows if (r.get("slot_id") or "").strip() == slot_id} if slot_id else set()
                reqs = self._goal_requirements()
                from app.services.onboarding_service import onboarding_service
                reason = f"New course {cid} ({title}) was added and tagged to {', '.join(sorted(skill_set))}."
                for sid, plan in list(plan_service.plans.items()):
                    st = onboarding_service.students.get(sid)
                    goal = onboarding_service.goals.get(sid)
                    needs = {sk for sk, _ in reqs.get(goal.goal_id, [])} if goal else set()
                    if (st and st.programme_id.upper() in slot_progs) or (needs & skill_set):
                        affected.append(reprocess_service.reprocess_student(sid, reason, trigger="course_added", source=source))

            record = {"course_id": cid, "title": title, "credits": credits, "status": status,
                      "skills": skills, "prerequisites": prereqs, "elective_slot": slot_id if mapped else None,
                      "new_skill": new_skill, "goal_relevance": goal_relevance}
            self.added[cid] = record
            if mapped:
                message = (f"{cid} was tagged to {len(skills)} skill(s) and "
                           + (f"offered in {slot_id}. " if slot_id else "is not offered in any elective slot, so plans list it only where its skills are needed. ")
                           + f"{len(affected)} student plan(s) were re-processed.")
            else:
                message = (f"{cid} matches no skill in the taxonomy, so it is stored as UNMAPPED and will not be recommended. "
                           "Either add a new skill for it (extend the taxonomy) or add syllabus text that names what it teaches.")
            reprocess_service._record("course_added", cid, message, source, {"students_reprocessed": len(affected)})
            return {"status": status, "message": message, **record, "llm": llm, "embedding": embedding,
                    "course_words": tagged["course_words"][:40], "students_reprocessed": len(affected),
                    "affected": [{k: a.get(k) for k in ("student_id", "old_version", "new_version", "summary", "validation_passed")}
                                 for a in affected]}

    def _persist(self, cid, title, credits, dept, syllabus, objectives, status, skills, prereqs, slot_id, new_skill):
        """Best-effort mirror to PostgreSQL (the in-memory state above is what the buddy uses)."""
        try:
            from app.db import persistence
            if hasattr(persistence, "insert_course"):
                persistence.insert_course(cid, title, credits, dept, syllabus, objectives, status, skills, prereqs,
                                          slot_id if skills else None, new_skill)
        except Exception:
            logger.warning("Could not mirror new course %s to the database", cid, exc_info=True)

    def unmapped(self) -> List[Dict[str, Any]]:
        return [r for r in self.added.values() if r["status"] == "unmapped"]

    def reset(self):
        with self._lock:
            self.added.clear()
            self.added_skills.clear()
            self.embeddings.clear()


course_intake_service = CourseIntakeService()
