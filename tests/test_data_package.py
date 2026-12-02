"""The submission data files (data/student_profiles.csv, sources.csv, schema.md, data_quality_report.md) stay in step with the seed."""
import csv
import importlib.util
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

_spec = importlib.util.spec_from_file_location("build_data_package", os.path.join(ROOT, "scripts", "build_data_package.py"))
pkg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pkg)


def _rows(name):
    with open(os.path.join(DATA, name), encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def test_all_four_files_exist():
    for name in ("student_profiles.csv", "sources.csv", "schema.md", "data_quality_report.md"):
        assert os.path.getsize(os.path.join(DATA, name)) > 0, name


def test_student_profiles_match_the_seed():
    built = [{k: str(v) for k, v in r.items()} for r in pkg.build_profiles()]
    on_disk = _rows("student_profiles.csv")
    assert len(on_disk) == 75
    assert on_disk == built, "data/student_profiles.csv is stale: run python scripts/build_data_package.py"
    assert all(r["is_synthetic"] == "True" for r in on_disk)
    assert all(r["goal_id"] and r["goal_family"] for r in on_disk)


def test_goal_families_match_the_app():
    from app.api.buddy import GOAL_FAMILY
    assert pkg.GOAL_FAMILY == GOAL_FAMILY


def test_every_source_has_an_id_and_an_access_date():
    rows = _rows("sources.csv")
    ids = [r["source_id"] for r in rows]
    assert len(ids) == len(set(ids))
    for r in rows:
        assert re.match(r"^\d{4}-\d{2}-\d{2}", r["accessed_on"]), r["source_id"]
        assert r["date_basis"], r["source_id"]


def test_every_cited_page_in_the_seed_is_listed():
    listed = {r["url"] for r in _rows("sources.csv")}
    missing = set()
    for f in pkg.all_csvs():
        for row in pkg.read_csv(f):
            for c in pkg.PROVENANCE_COLS + pkg.RESOURCE_URL_COLS + pkg.OFFICIAL_COLS:
                v = (row.get(c) or "").strip()
                if pkg.URL_RE.match(v) and v not in listed:
                    missing.add(v)
    assert not missing, f"{len(missing)} cited links missing from data/sources.csv, e.g. {sorted(missing)[:3]}"


def test_every_registered_source_is_listed():
    listed = {r["source_id"] for r in _rows("sources.csv")}
    registered = {r["source_id"] for r in pkg.read_csv(os.path.join(DATA, "seed", "kb", "source.csv"))}
    assert registered <= listed
