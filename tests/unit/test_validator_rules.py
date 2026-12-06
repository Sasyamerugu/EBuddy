"""Validator checks the PS names in 2.3: semester offering, minor eligibility, online (NPTEL / SWAYAM) credit limit,
and the student's own "not together" rule. Plans are built by hand so each check is tested on its own."""
import unittest

from app.contracts.plan import Plan, PlanItem, StructuredReason
from app.contracts.student import Constraint, StudentProfile
from app.engine.validator import PlanValidator


def _item(cid=None, sem=5, prefix="CORE", item_type="course", resource_id=None, credits=None):
    rid = cid or resource_id
    return PlanItem(item_id=f"ITEM_{prefix}_{rid}_S{sem}", item_type=item_type, course_id=cid, resource_id=resource_id,
                    semester_number=sem, credits=credits,
                    reason=StructuredReason(intent="test", target_skills=[], why_this="test"))


def _student(sem=5, cgpa=8.5, backlogs=0):
    return StudentProfile(student_id="STU_RULES", name="Rules Student", programme_id="BTECH_EE",
                          current_semester=sem, cgpa=cgpa, backlogs=backlogs, is_synthetic=True)


def _plan(items):
    return Plan(plan_id="PLAN_RULES", student_id="STU_RULES", goal_id="GOAL_TEST", items=items)


def _check(report, name):
    found = [c for c in report.checks if c.check_name == name]
    return found[0] if found else None


class TestSemesterOffering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = PlanValidator()
        cls.odd_only = sorted(c for c, p in cls.v.offering_parity.items() if p == {"odd"})[0]
        cls.even_only = sorted(c for c, p in cls.v.offering_parity.items() if p == {"even"})[0]

    def _run(self, cid, sem):
        return self.v.validate_plan(_plan([_item(cid, sem)]), _student(), completed_course_ids=[])

    def test_odd_course_in_odd_semester_passes(self):
        c = _check(self._run(self.odd_only, 5), "semester_offering")
        self.assertTrue(c.passed, c.message)

    def test_odd_course_in_even_semester_fails_hard(self):
        r = self._run(self.odd_only, 6)
        c = _check(r, "semester_offering")
        self.assertFalse(c.passed)
        self.assertEqual(c.severity, "error")
        self.assertIn(self.odd_only, c.message)
        self.assertIn("Semester 6", c.message)
        self.assertFalse(r.passed)

    def test_even_course_in_odd_semester_fails(self):
        self.assertFalse(_check(self._run(self.even_only, 7), "semester_offering").passed)

    def test_course_without_recorded_offering_is_named_not_failed(self):
        missing = sorted(set(self.v.valid_courses) - set(self.v.offering_parity))
        if not missing:
            self.skipTest("every course has an offering row")
        c = _check(self._run(missing[0], 6), "semester_offering")
        self.assertTrue(c.passed)
        self.assertIn(missing[0], c.message)
        self.assertIn("not checked", c.message)


class TestMinorEligibility(unittest.TestCase):
    RULE = "RULE_MINOR_ELIGIBILITY"

    @classmethod
    def setUpClass(cls):
        cls.v = PlanValidator()
        if cls.RULE not in cls.v.academic_rules:
            raise unittest.SkipTest("no minor eligibility rule in the KB")
        params = cls.v.academic_rules[cls.RULE]["parameters"]
        cls.cutoff, cls.start = float(params["min_cgpa"]), int(params["start_semester"])

    def _run(self, cgpa, backlogs=0, sem=None, minor=True):
        sem = sem or self.start
        items = [_item("CS4L003", sem, prefix="MIN" if minor else "ELEC")]
        return self.v.validate_plan(_plan(items), _student(sem=sem, cgpa=cgpa, backlogs=backlogs), completed_course_ids=[])

    def test_no_minor_course_means_rule_does_not_apply(self):
        c = _check(self._run(cgpa=5.0, minor=False), self.RULE)
        self.assertTrue(c.passed)
        self.assertIn("does not apply", c.message)

    def test_eligible_student_passes(self):
        c = _check(self._run(cgpa=self.cutoff + 0.5), self.RULE)
        self.assertTrue(c.passed, c.message)
        self.assertEqual(c.severity, "info")

    def test_cgpa_exactly_on_cutoff_is_eligible(self):
        self.assertEqual(_check(self._run(cgpa=self.cutoff), self.RULE).severity, "info")

    def test_cgpa_just_below_cutoff_is_flagged(self):
        c = _check(self._run(cgpa=self.cutoff - 0.01), self.RULE)
        self.assertNotEqual(c.severity, "info")
        self.assertIn(f"{self.cutoff - 0.01:.2f}", c.message)

    def test_backlog_is_flagged(self):
        c = _check(self._run(cgpa=self.cutoff + 1, backlogs=1), self.RULE)
        self.assertNotEqual(c.severity, "info")
        self.assertIn("backlog", c.message)

    def test_minor_before_start_semester_is_flagged(self):
        c = _check(self._run(cgpa=self.cutoff + 1, sem=self.start - 1), self.RULE)
        self.assertNotEqual(c.severity, "info")
        self.assertIn(f"before Semester {self.start}", c.message)

    def test_baseline_rule_warns_and_sourced_rule_fails_hard(self):
        status = self.v.academic_rules[self.RULE].get("status")
        try:
            self.v.academic_rules[self.RULE]["status"] = "unsourced_baseline"
            c = _check(self._run(cgpa=self.cutoff - 1), self.RULE)
            self.assertEqual(c.severity, "warning")
            self.assertTrue(c.passed)
            self.v.academic_rules[self.RULE]["status"] = "verified"
            r = self._run(cgpa=self.cutoff - 1)
            c = _check(r, self.RULE)
            self.assertEqual(c.severity, "error")
            self.assertFalse(c.passed)
            self.assertFalse(r.passed)
        finally:
            self.v.academic_rules[self.RULE]["status"] = status


class TestOnlineCreditLimit(unittest.TestCase):
    RULE = "RULE_ONLINE_CREDIT_NPTEL"

    @classmethod
    def setUpClass(cls):
        cls.v = PlanValidator()
        if cls.RULE not in cls.v.academic_rules:
            raise unittest.SkipTest("no online credit rule in the KB")
        cls.limit = float(cls.v.academic_rules[cls.RULE]["parameters"]["max_online_credits"])
        nptel = sorted(r for r, p in cls.v.resource_provider.items() if p.upper() in ("NPTEL", "SWAYAM"))
        cls.nptel = nptel[0] if nptel else None

    def _run(self, items):
        return self.v.validate_plan(_plan(items), _student(), completed_course_ids=[])

    def test_practice_resources_carry_no_credit(self):
        if not self.nptel:
            self.skipTest("no NPTEL resource in the KB")
        c = _check(self._run([_item(resource_id=self.nptel, item_type="resource", prefix="RES")]), self.RULE)
        self.assertTrue(c.passed)
        self.assertEqual(c.severity, "info")
        self.assertIn(f"0 of at most {self.limit:g}", c.message)

    def test_credit_bearing_nptel_within_limit_passes(self):
        if not self.nptel:
            self.skipTest("no NPTEL resource in the KB")
        items = [_item(resource_id=self.nptel, item_type="resource", prefix="RES", credits=self.limit)]
        self.assertEqual(_check(self._run(items), self.RULE).severity, "info")

    def test_online_credits_over_limit_are_flagged(self):
        if not self.nptel:
            self.skipTest("no NPTEL resource in the KB")
        items = [_item(resource_id=self.nptel, item_type="resource", prefix="RES", credits=self.limit + 3)]
        c = _check(self._run(items), self.RULE)
        self.assertNotEqual(c.severity, "info")
        self.assertIn(f"{self.limit + 3:g} credits", c.message)

    def test_online_mode_course_counts(self):
        v = PlanValidator()
        cid = sorted(v.valid_courses)[0]
        v.valid_courses[cid] = dict(v.valid_courses[cid], mode="online", credits=self.limit + 1)
        c = _check(v.validate_plan(_plan([_item(cid, 5)]), _student(), completed_course_ids=[]), self.RULE)
        self.assertNotEqual(c.severity, "info")


class TestNotTogether(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = PlanValidator()
        odd = sorted(c for c, p in cls.v.offering_parity.items() if "odd" in p)
        cls.a, cls.b = odd[0], odd[1]

    def _cons(self, ctype="not_together", key="courses"):
        return [Constraint(constraint_id="C1", student_id="STU_RULES", constraint_type=ctype, parameters={key: [self.a, self.b]})]

    def _run(self, sem_a, sem_b, constraints):
        items = [_item(self.a, sem_a), _item(self.b, sem_b)]
        return self.v.validate_plan(_plan(items), _student(), completed_course_ids=[], constraints=constraints)

    def test_no_rule_no_check(self):
        self.assertIsNone(_check(self._run(5, 5, []), "student_not_together"))

    def test_same_semester_fails_hard(self):
        r = self._run(5, 5, self._cons())
        c = _check(r, "student_not_together")
        self.assertFalse(c.passed)
        self.assertEqual(c.severity, "error")
        self.assertIn("Semester 5", c.message)
        self.assertFalse(r.passed)

    def test_different_semesters_pass(self):
        c = _check(self._run(5, 7, self._cons()), "student_not_together")
        self.assertTrue(c.passed, c.message)

    def test_planner_parameter_spellings_are_all_read(self):
        for ctype, key in (("mutually_exclusive", "course_ids"), ("not_together", "pair")):
            c = _check(self._run(5, 5, self._cons(ctype, key)), "student_not_together")
            self.assertFalse(c.passed, f"{ctype}/{key}")

    def test_inactive_rule_is_ignored(self):
        cons = self._cons()
        cons[0] = cons[0].model_copy(update={"is_active": False})
        self.assertIsNone(_check(self._run(5, 5, cons), "student_not_together"))


if __name__ == "__main__":
    unittest.main()
