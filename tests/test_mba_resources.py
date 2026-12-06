"""Tests for Core-to-MBA study resources across /api/mba/resources, /api/v2/students/{id}/learn, and data seed."""
import csv
import os

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.buddy import router as buddy_router
from app.api.mba import router as mba_router
from app.engine.mba_journey import mba_journey_engine
from app.engine.validator import PlanValidator

_app = FastAPI()
_app.include_router(mba_router)
_app.include_router(buddy_router)
client = TestClient(_app)


def test_mba_resources_csv_and_validator_sync():
    path = os.path.join("data", "seed", "mba", "mba_resources.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) >= 20
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids))
    validator = PlanValidator()
    for r in rows:
        assert r["url"].startswith("https://"), r
        assert r["id"] in validator.valid_resources


def test_mba_resources_endpoint_categories_and_methods():
    resp = client.get("/api/mba/resources")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == len(data["resources"]) >= 20
    cats = set(data["categories"])
    assert {"QA", "VARC", "Decision Making & GK", "WAT & PI", "Official exams"}.issubset(cats)
    assert any(c in cats for c in ("DILR", "QA & DILR"))
    for r in data["resources"]:
        assert r["url"].startswith("https://")
        assert r["verified"] is False
        assert r["category"] in cats
    assert len(data["learning_methods"]) == len(mba_journey_engine.repo.learning_methods) == 8


def test_mba_learn_v2_exposes_persona_milestones_and_resources():
    sid = "SYN_EE_S4_046"  # active goal: GOAL_MBA_CAT
    assert client.post(f"/api/v2/students/{sid}/select").status_code == 200
    resp = client.get(f"/api/v2/students/{sid}/learn")
    assert resp.status_code == 200
    persona = resp.json()["persona"]
    assert persona is not None
    assert persona["persona_id"] == "core_to_mba"
    assert len(persona["milestones"]) >= 4
    assert len(persona["resources"]) >= 20
    assert all(r["url"].startswith("https://") and r["show_unverified_link"] is True for r in persona["resources"])
    assert all(r["verified"] is False for r in persona["resources"])
