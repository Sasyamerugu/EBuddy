"""Professor projects for the Core-to-Core 'Projects' dropdown: read-only, from the seed project lists."""
import csv
import os

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
SID = "CONF_STU_EE_POWER_01"
SEED = os.path.join(os.path.dirname(__file__), "..", "..", "data", "seed", "kb")


def test_projects_come_from_the_seed_lists_with_provenance():
    client.post(f"/api/v2/students/{SID}/select", json={})
    fac = client.get(f"/api/student/{SID}/faculty-matches").json()["matches"]
    ids = [m["faculty_id"] for m in fac]
    r = client.get(f"/api/student/{SID}/faculty-projects", params={"faculty_ids": ",".join(ids)}).json()
    links = {(row["project_id"], row["faculty_id"]) for row in csv.DictReader(open(os.path.join(SEED, "project_faculty.csv"), encoding="utf-8"))}
    assert set(r["projects"]) == set(ids)
    for fid, plist in r["projects"].items():
        for p in plist:
            assert (p["project_id"], fid) in links
            assert p["source_confidence"] in ("official_primary", "compiled_secondary")
    assert any(r["projects"].values()), "at least one matched professor has projects"


def test_duplicate_projects_are_left_out():
    dup = [row for row in csv.DictReader(open(os.path.join(SEED, "research_project.csv"), encoding="utf-8")) if row["duplicate_of"].strip()]
    from app.kb.research_projects_repo import _load
    shown = {p["project_id"] for plist in _load().values() for p in plist}
    assert not any(d["project_id"] in shown for d in dup)


def test_existing_faculty_matches_response_is_unchanged():
    m = client.get(f"/api/student/{SID}/faculty-matches").json()["matches"][0]
    assert "projects" not in m and {"faculty_id", "name", "match_score"} <= set(m)
