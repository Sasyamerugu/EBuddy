"""Plan change summaries name items in words, never by an internal id such as ITEM_REM_acd2ce or RS01."""
from app.contracts.plan import PlanItem, StructuredReason
from app.services.plan_service import item_label


def _reason(skills):
    return StructuredReason(intent="Mastery Remediation", target_skills=skills, why_this="x", prerequisite_for=[], rule_compliance=[])


def test_untitled_extra_practice_is_named_from_its_skill():
    it = PlanItem(item_id="ITEM_REM_acd2ce", item_type="remediation", reason=_reason(["SKILL_THERMODYNAMICS_MAT"]))
    label = item_label(it)
    assert label.startswith("Extra practice: ") and "ITEM_" not in label and "SKILL_" not in label


def test_untitled_resource_is_named_from_the_resource_list():
    it = PlanItem(item_id="ITEM_R_X", item_type="resource", resource_id="RS01", reason=_reason([]))
    assert item_label(it) != "RS01" and "UPSC" in item_label(it)


def test_titled_items_and_courses_are_unchanged():
    assert item_label(PlanItem(item_id="I1", item_type="remediation", title="Remedial foundation: X", reason=_reason(["SKILL_A"]))) == "Remedial foundation: X"
    assert item_label(PlanItem(item_id="I2", item_type="course", course_id="EE3L004", title="Power Systems", reason=_reason([]))) == "EE3L004 Power Systems"


def test_resource_names_endpoint():
    from fastapi.testclient import TestClient
    from app.main import app
    names = TestClient(app).get("/api/v2/resources/names").json()["resources"]
    assert names.get("RS01", "").startswith("UPSC")
