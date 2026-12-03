"""Precomputed embeddings: build script format, model guard, stale detection, search method switching.

No real model is called: a stand-in embedder returns deterministic vectors, which is enough to test the plumbing.
"""
import hashlib
import json
import math

import pytest

from app.services import embedding_index as ei
from app.llm.client import llm_client


def fake_vec(text, dim=768):
    v = [int(hashlib.sha256(f"{text}|{i}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF - 0.5 for i in range(dim)]
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v]


@pytest.fixture
def live(monkeypatch):
    """Pretend a live openai/text-embedding-3-small @ 768 is configured."""
    monkeypatch.setenv("EMBEDDING_MODEL", "openai/text-embedding-3-small")
    monkeypatch.setenv("EMBEDDING_DIMENSIONS", "768")
    monkeypatch.setattr(type(llm_client), "is_live", lambda self: True)
    monkeypatch.setattr(type(llm_client), "is_configured", lambda self: True)

    def embed(self, texts, strict=False):
        self.last_embed_live = True
        return [fake_vec(t) for t in texts]
    monkeypatch.setattr(type(llm_client), "embed", embed)


def build(tmp_path, monkeypatch):
    from scripts import build_embeddings
    out = tmp_path / "kb_embeddings.jsonl"
    monkeypatch.setattr("sys.argv", ["build_embeddings.py", "--out", str(out)])
    assert build_embeddings.main() == 0
    return out


def test_build_writes_one_real_vector_per_item(tmp_path, monkeypatch, live):
    out = build(tmp_path, monkeypatch)
    lines = out.read_text(encoding="utf-8").splitlines()
    meta = json.loads(lines[0])
    items = ei.kb_texts()
    assert meta["model"] == "openai/text-embedding-3-small" and meta["dimensions"] == 768
    assert len(lines) - 1 == len(items) == meta["items"]
    first = json.loads(lines[1])
    assert len(ei.unpack(first["vec"])) == 768 and first["hash"] == ei.text_hash(items[0]["text"])


def test_build_refuses_without_a_model(tmp_path, monkeypatch):
    from scripts import build_embeddings
    monkeypatch.setenv("LLM_MODEL", "fake")
    monkeypatch.setenv("LLM_API_KEY", "")
    out = tmp_path / "x.jsonl"
    monkeypatch.setattr("sys.argv", ["build_embeddings.py", "--out", str(out)])
    assert build_embeddings.main() == 2 and not out.exists()


def test_index_uses_vectors_and_search_is_semantic(tmp_path, monkeypatch, live):
    idx = ei.EmbeddingIndex(path=str(build(tmp_path, monkeypatch)))
    assert idx.status()["in_use"] and idx.status()["vectors"] == len(ei.kb_texts())
    target = next(t for t in ei.kb_texts() if t["kind"] == "skill")
    res = idx.search(target["text"], kinds=["skill"], k=3)
    assert res["method"] == "embedding" and res["results"][0]["id"] == target["id"]


def test_vectors_from_another_model_are_never_compared(tmp_path, monkeypatch, live):
    out = build(tmp_path, monkeypatch)
    monkeypatch.setenv("EMBEDDING_MODEL", "gemini/text-embedding-004")
    idx = ei.EmbeddingIndex(path=str(out))
    ok, why = idx.compatible()
    assert not ok and "different models" in why
    # the shipped vectors are discarded and everything is re-embedded with the configured model before use
    res = idx.search("power electronics")
    assert res["method"] == "embedding" and idx.meta["model"] == "gemini/text-embedding-004"
    assert "in memory" in idx.status()["source"]


def test_no_shipped_file_but_live_model_builds_in_memory(tmp_path, monkeypatch, live):
    idx = ei.EmbeddingIndex(path=str(tmp_path / "none.jsonl"))
    assert idx.search("renewable energy microgrid")["method"] == "embedding"
    assert idx.status()["vectors"] == len(ei.kb_texts()) and not (tmp_path / "none.jsonl").exists()


def test_failed_in_memory_build_falls_back_to_keywords(tmp_path, monkeypatch, live):
    def broken(self, texts, strict=False):
        raise RuntimeError("rate limited")
    monkeypatch.setattr(type(llm_client), "embed", broken)
    idx = ei.EmbeddingIndex(path=str(tmp_path / "none.jsonl"))
    assert idx.search("renewable energy microgrid")["method"] == "keyword"


def test_changed_text_is_marked_stale(tmp_path, monkeypatch, live):
    out = build(tmp_path, monkeypatch)
    lines = out.read_text(encoding="utf-8").splitlines()
    row = json.loads(lines[1]); row["hash"] = "0" * 16
    lines[1] = json.dumps(row)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    idx = ei.EmbeddingIndex(path=str(out))
    assert idx.status()["stale"] == 1 and (row["kind"], row["id"]) not in idx.vectors


def test_offline_search_falls_back_to_keywords_and_says_why():
    idx = ei.EmbeddingIndex(path="does/not/exist.jsonl")
    res = idx.search("renewable energy microgrid")
    assert res["method"] == "keyword" and res["note"] and res["results"][0]["matched_words"]


def test_failed_query_embedding_is_not_compared(tmp_path, monkeypatch, live):
    idx = ei.EmbeddingIndex(path=str(build(tmp_path, monkeypatch)))

    def failing(self, texts, strict=False):
        self.last_embed_live = False          # what the client reports after falling back
        return [fake_vec(t) for t in texts]
    monkeypatch.setattr(type(llm_client), "embed", failing)
    assert idx.search("power electronics")["method"] == "keyword"


def test_admin_added_course_joins_the_index_and_reset_drops_it(tmp_path, monkeypatch, live):
    from fastapi.testclient import TestClient
    from app.main import app
    idx = ei.EmbeddingIndex(path=str(build(tmp_path, monkeypatch)))
    monkeypatch.setattr(ei, "embedding_index", idx)
    client = TestClient(app)
    client.post("/api/admin/reset")
    d = client.post("/api/admin/courses", json={"course_id": "EE4L095", "title": "Battery Management Systems", "credits": 3,
                                                 "syllabus": "Battery state of charge estimation, power electronic converters and drives."}).json()
    assert d["embedding"]["added_to_search_index"] is True and ("course", "EE4L095") in idx.vectors
    assert idx.search("Battery Management Systems. Battery state of charge estimation, power electronic converters and drives.",
                      kinds=["course"], k=1)["results"][0]["id"] == "EE4L095"
    client.post("/api/admin/reset")
    assert ("course", "EE4L095") not in idx.vectors
