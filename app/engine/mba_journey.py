"""Core to MBA: where a student stands today, and how their CAT percentiles compare with published minimums.

Everything factual comes from data/seed/mba (collected from official sites, see scripts/generate_mba_seeds.py).
No row is verified yet, so every item carries its source link and verified flag. Nothing here predicts admission.
"""
import calendar
import re
from datetime import date
from typing import Any, Dict, List, Optional

from app.kb.core_to_mba_repo import core_to_mba_repo

DATA_NOTE = ("Collected from official exam and institute websites on {day}. No person has checked these rows yet: "
             "open the source link before you rely on a date, fee or cut-off.")
_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
_METRICS = [("percentile", "overall", "Overall"), ("percentile_VARC", "varc", "VARC"),
            ("percentile_DILR", "dilr", "DILR"), ("percentile_QA", "qa", "QA")]


def _dates(text: Optional[str]) -> List[date]:
    return [date.fromisoformat(d) for d in _ISO.findall(text or "")]


class MBAJourneyEngine:
    def __init__(self, repo=None):
        self.repo = repo or core_to_mba_repo

    # ------------------------------------------------------------ timing
    @staticmethod
    def graduation_year(semester: int, today: date) -> int:
        """Year the B.Tech ends: academic years run July to June, eight semesters in four years."""
        academic_year_end = today.year + 1 if today.month >= 7 else today.year
        return academic_year_end + 4 - (semester + 1) // 2

    def _events(self, today: date) -> List[Dict[str, Any]]:
        exams = self.repo.exams
        events: List[Dict[str, Any]] = []

        def add(day, label, kind, exam_id, source, verified, note=""):
            if day >= today:
                events.append({"date": day.isoformat(), "days_left": (day - today).days, "label": label, "kind": kind,
                               "exam_id": exam_id, "source_url": source, "verified": verified, "note": note})

        for c in self.repo.exam_cycles:
            name = f"{exams[c.exam_id].name if c.exam_id in exams else c.exam_id} {c.cycle}"
            for field, kind, label in (("reg_close", "register", "registration closes"), ("admit_card_date", "admit_card", "admit card"),
                                       ("exam_dates", "exam", "test day"), ("result_date", "result", "result")):
                for day in _dates(getattr(c, field)):
                    add(day, f"{name}: {label}", kind, c.exam_id, c.source_url, c.verified)
        for p in self.repo.programmes.values():
            institute = self.repo.institutions.get(p.institution_id)
            for day in _dates(p.application_deadline):
                add(day, f"{institute.name if institute else p.id}: last application date", "apply",
                    p.exams_accepted, p.source_url, p.verified,
                    "needs full-time work experience" if (p.work_ex_policy or "").startswith("At least") else "")
        return sorted(events, key=lambda e: (e["date"], e["label"]))

    def journey(self, semester: int = 6, today: Optional[date] = None) -> Dict[str, Any]:
        today = today or date.today()
        semester = min(8, max(1, int(semester)))
        grad = self.graduation_year(semester, today)
        cat_year = grad - 1                      # the CAT taken in the final year
        cat = next((c for c in self.repo.exam_cycles if c.exam_id == "MBA-EX-CAT" and c.cycle == str(cat_year)), None)
        latest = max((int(c.cycle) for c in self.repo.exam_cycles if c.exam_id == "MBA-EX-CAT"), default=None)
        events = self._events(today)
        # last Sunday of November: only used to say roughly how long there is, never shown as an announced date
        last_sunday = max(w[calendar.SUNDAY] for w in calendar.monthcalendar(cat_year, 11))
        months_left = max(0, round((date(cat_year, 11, last_sunday) - today).days / 30.4))
        entry = f"A two-year MBA straight after B.Tech would start in {grad}."

        if cat:
            stage = "this_cycle"
            headline = f"You graduate in {grad}: the current admission season is yours."
            open_now = [e for e in events if e["kind"] in ("register", "apply") and e["days_left"] <= 60 and not e["note"]]
            steps = [f"{e['label']} on {e['date']} ({e['days_left']} days left)" for e in open_now]
            steps += [f"CAT {cat_year} was held on {cat.exam_dates}. If you did not register, the next one is in late {cat_year + 1}.",
                      "SNAP tests are only for those who registered in time. Check each institute's own deadline before shortlisting.",
                      "Start interview and writing practice now: shortlists begin in January."]
        elif latest is not None and cat_year > latest:
            stage = "prepare" if cat_year == latest + 1 else "early"
            headline = (f"Your CAT is CAT {cat_year}, about {months_left} months away." if stage == "prepare"
                        else f"Your CAT is CAT {cat_year}. You have about {months_left} months, so build the base first.")
            steps = (["Take the aptitude check under Prepare to find your weakest section.",
                      "Follow the weekly guidance; it cuts back during mid-sems and end-sems.",
                      f"CAT {cat_year} dates are not announced. CAT {latest} registration ran in August and September, with the test in late November."]
                     if stage == "prepare" else
                     ["Protect your CGPA: it, with your Class 10 and 12 marks, counts in several shortlists.",
                      "Read widely each week; the verbal section takes longest to improve.",
                      "Build projects, an internship and a position of responsibility you can talk about."])
        else:
            stage = "graduating_no_data"
            headline = f"No exam cycle for CAT {cat_year} is in the data."
            steps = ["Check iimcat.ac.in for the current dates."]

        routes = [
            {"id": "now", "title": "MBA right after B.Tech", "when": f"CAT {cat_year} (late November), join in {grad}",
             "fits": "You can protect your semester marks while preparing.",
             "cost": "Little or no work-experience credit; preparation competes with end-sems and placements."},
            {"id": "work", "title": "Work first, then MBA", "when": f"Work from {grad}; apply after 2 or more years",
             "fits": "ISB needs at least 24 months of full-time work; several IIMs give points for experience.",
             "cost": "Preparing alongside a job."},
            {"id": "core", "title": "Stay in core", "when": "Switch back at any time",
             "fits": "Your courses and test results are kept if you change goal.",
             "cost": "None to look: this changes nothing until you switch."},
        ]
        retrieved = max((c.retrieved_on or "" for c in self.repo.exam_cycles), default="")
        return {"as_of": today.isoformat(), "semester": semester, "graduation_year": grad, "cat_year": cat_year,
                "stage": stage, "headline": headline, "entry_note": entry, "months_to_cat": months_left,
                "steps": steps, "upcoming": events[:12], "routes": routes,
                "data_note": DATA_NOTE.format(day=retrieved)}

    # ------------------------------------------------------------ facts
    @staticmethod
    def _resource_category(res_type: Optional[str]) -> str:
        t = (res_type or "").strip()
        tl = t.lower()
        if tl.startswith("official"):
            return "Official exams"
        if "qa & dilr" in tl:
            return "QA & DILR"
        if tl.startswith("qa") or tl == "video course":
            return "QA"
        if tl.startswith("dilr"):
            return "DILR"
        if tl.startswith("varc"):
            return "VARC"
        if tl.startswith("decision making") or tl.startswith("gk"):
            return "Decision Making & GK"
        if tl.startswith("wat") or "interview" in tl:
            return "WAT & PI"
        return "Study material"

    def resources(self) -> Dict[str, Any]:
        """All MBA exam and section study resources plus learning methods, grouped for the Prepare & Interview tabs."""
        order = ["QA", "DILR", "QA & DILR", "VARC", "Decision Making & GK", "WAT & PI", "Official exams", "Study material"]
        items: List[Dict[str, Any]] = []
        seen_cats = set()
        for r in self.repo.resources.values():
            cat = self._resource_category(r.type)
            seen_cats.add(cat)
            exam_names = [
                self.repo.exams[eid].name if eid in self.repo.exams else eid
                for eid in (r.exam_ids or "").split(";") if eid.strip()
            ]
            items.append({**r.model_dump(), "category": cat, "exam_names": exam_names, "verified": False})
        categories = [c for c in order if c in seen_cats] + sorted(seen_cats - set(order))
        return {
            "count": len(items),
            "categories": categories,
            "resources": items,
            "learning_methods": [m.model_dump() for m in self.repo.learning_methods.values()],
            "note": ("Free and official links collected from exam sites and open educational platforms. "
                     "Study resources have not yet been reviewed by faculty: open the link directly to check coverage."),
        }

    def exams(self) -> List[Dict[str, Any]]:
        out = []
        for e in self.repo.exams.values():
            cycle = next((c for c in self.repo.exam_cycles if c.exam_id == e.id), None)
            out.append({**e.model_dump(),
                        "sections": [s.model_dump() for s in self.repo.exam_sections if s.exam_id == e.id],
                        "cycle": cycle.model_dump() if cycle else None,
                        "resources": [r.model_dump() for r in self.repo.resources.values() if e.id in (r.exam_ids or "").split(";")]})
        return out

    def colleges(self, category: str = "GEN", scores: Optional[Dict[str, Optional[float]]] = None) -> Dict[str, Any]:
        """Each programme with its published minimum percentiles for the category, compared with any scores given."""
        category = (category or "GEN").upper().strip()
        scores = scores or {}
        categories = sorted({s.category for s in self.repo.admission_stats})
        out = []
        for p in self.repo.programmes.values():
            institute = self.repo.institutions.get(p.institution_id)
            stats = {s.cutoff_type: s for s in self.repo.admission_stats if s.programme_id == p.id and s.category == category}
            minimums = []
            for kind, key, label in _METRICS:
                if kind not in stats:
                    continue
                mine = scores.get(key)
                minimums.append({"metric": label, "minimum": stats[kind].cutoff_value, "yours": mine,
                                 "met": None if mine is None else mine >= stats[kind].cutoff_value})
            if not minimums:
                status, text = "no_minimum", "No published minimum for CAT percentiles was collected."
            elif any(m["met"] is False for m in minimums):
                status, text = "below", "Below the published minimum in " + ", ".join(m["metric"] for m in minimums if m["met"] is False) + "."
            elif all(m["met"] for m in minimums):
                status, text = "meets", "Meets every published minimum. This only gets you considered; shortlists are usually higher."
            else:
                status, text = "incomplete", "Enter all four percentiles to compare."
            source = next(iter(stats.values())).source_url if stats else p.source_url
            out.append({**p.model_dump(), "institution": institute.name if institute else p.institution_id,
                        "city": institute.city if institute else "", "minimums": minimums, "status": status,
                        "status_text": text, "minimum_source_url": source})
        order = {"meets": 0, "below": 1, "incomplete": 2, "no_minimum": 3}
        out.sort(key=lambda r: (order[r["status"]], r["institution"]))
        return {"category": category, "categories": categories or ["GEN"], "programmes": out,
                "note": "Published minimums to be considered, for CAT 2026. They are not final cut-offs and not a prediction."}


mba_journey_engine = MBAJourneyEngine()
