"""
Precomputed embeddings for courses, skills and learning resources.

* Built in advance by scripts/build_embeddings.py through LiteLLM (EMBEDDING_MODEL, default
  openai/text-embedding-3-small at 768 dimensions) and shipped as data/seed/embeddings/kb_embeddings.jsonl.
  Nothing is rebuilt at startup.
* Each item stores a hash of the exact text that was embedded. An item whose text has changed since the build is
  treated as stale and is not used.
* If no matching file is shipped but a live embedding model is configured, the items are embedded in memory on
  first use (ensure_ready); nothing is written to disk.
* The file is used only when its model and dimensions match the configured EMBEDDING_MODEL /
  EMBEDDING_DIMENSIONS and a live model is available to embed the query; vectors from different models live in
  different spaces and must never be compared. Otherwise search falls back to keyword overlap and says so.
* Courses added through the admin page are embedded on their own and appended in memory (see course_intake_service).
"""
import base64
import csv
import hashlib
import json
import logging
import math
import os
import re
import struct
import threading
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("ebuddy.embeddings")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SEED_KB = os.path.join(ROOT, "data", "seed", "kb")
EMB_FILE = os.path.join(ROOT, "data", "seed", "embeddings", "kb_embeddings.jsonl")
_STOP = {"and", "the", "for", "with", "from", "into", "using", "based", "via", "its", "of", "in", "on", "to", "a", "an",
         "how", "what", "which", "is", "are", "do", "i", "me", "my", "about", "course", "courses", "learn", "want"}


# ----------------------------------------------------------------------------- texts that get embedded
def _rows(name: str) -> List[Dict[str, str]]:
    path = os.path.join(SEED_KB, name)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def kb_texts() -> List[Dict[str, str]]:
    """Every item to embed: {'kind', 'id', 'label', 'text'}. Deterministic order, so builds are reproducible."""
    skills = {r["skill_id"]: r for r in _rows("skill.csv")}
    course_skills: Dict[str, List[str]] = {}
    for r in _rows("course_skill.csv"):
        course_skills.setdefault(r["course_id"], []).append(skills.get(r["skill_id"], {}).get("name", r["skill_id"]))
    modules: Dict[str, List[str]] = {}
    for r in _rows("module.csv"):
        modules.setdefault(r["course_id"], []).append(f"{r['title']}: {r.get('objectives', '')}".strip(": "))
    out: List[Dict[str, str]] = []
    for r in _rows("course.csv"):
        parts = [r["title"], r.get("syllabus_text", ""), r.get("learning_objectives", ""), "; ".join(modules.get(r["course_id"], [])),
                 ("Skills: " + ", ".join(course_skills[r["course_id"]])) if r["course_id"] in course_skills else ""]
        out.append({"kind": "course", "id": r["course_id"], "label": f"{r['display_code'] or r['course_id']} {r['title']}",
                    "text": ". ".join(p for p in parts if p and p.strip())})
    for sid, r in skills.items():
        out.append({"kind": "skill", "id": sid, "label": r["name"],
                    "text": f"{r['name']} ({r.get('domain', '')}). {r.get('description', '')}".strip()})
    for r in _rows("resource.csv"):
        out.append({"kind": "resource", "id": r["resource_id"], "label": r["title"],
                    "text": f"{r['title']} ({r.get('provider', '')}, {r.get('resource_type', '')})"})
    return out


def text_hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def pack(vec: List[float]) -> str:
    return base64.b64encode(struct.pack(f"<{len(vec)}f", *vec)).decode("ascii")


def unpack(s: str) -> List[float]:
    raw = base64.b64decode(s)
    return list(struct.unpack(f"<{len(raw) // 4}f", raw))


def cosine(a: List[float], b: List[float]) -> float:
    num = sum(x * y for x, y in zip(a, b))
    den = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return num / den if den else 0.0


def _tokens(text: str) -> set:
    return {w for w in re.findall(r"[a-z]{3,}", (text or "").lower()) if w not in _STOP}


def _norm_model(m: str) -> str:
    return (m or "").strip().lower().split("/")[-1]


# ----------------------------------------------------------------------------- index
class EmbeddingIndex:
    def __init__(self, path: str = EMB_FILE):
        self.path = path
        self._lock = threading.RLock()
        self.meta: Dict[str, Any] = {}
        self.vectors: Dict[Tuple[str, str], List[float]] = {}
        self.items: Dict[Tuple[str, str], Dict[str, str]] = {}
        self.stale: List[Tuple[str, str]] = []
        self.missing: List[Tuple[str, str]] = []
        self.load_error: Optional[str] = None
        self.load()

    def load(self):
        with self._lock:
            self.meta, self.vectors, self.items = {}, {}, {}
            self.stale, self.missing, self.load_error = [], [], None
            current = {(t["kind"], t["id"]): t for t in kb_texts()}
            self.items = dict(current)
            if not os.path.exists(self.path):
                self.missing = list(current)
                return
            try:
                with open(self.path, encoding="utf-8") as f:
                    self.meta = json.loads(f.readline())
                    for line in f:
                        if not line.strip():
                            continue
                        r = json.loads(line)
                        key = (r["kind"], r["id"])
                        if key not in current:
                            continue
                        if r["hash"] != text_hash(current[key]["text"]):
                            self.stale.append(key)
                            continue
                        self.vectors[key] = unpack(r["vec"])
            except Exception as e:  # a broken file must not stop the app; search falls back to keywords
                self.load_error = str(e)[:200]
                self.vectors = {}
                logger.warning("Embedding file could not be read (%s); keyword search is used.", self.load_error)
            self.missing = [k for k in current if k not in self.vectors and k not in self.stale]

    # -- compatibility with the configured model
    def ensure_ready(self) -> None:
        """Safety net: when a live embedding model is configured but the shipped file is missing, from another model,
        or has stale/missing items, embed what is needed in memory on first use (one batched pass, a few seconds).
        Nothing is written to disk; a failure falls back to keyword search and is retried after a cool-down."""
        import time
        from app.llm.client import llm_client
        if not llm_client.is_live() or not llm_client.embedding_model or time.time() < getattr(self, "_retry_after", 0):
            return
        with self._lock:
            want_model, want_dim = llm_client.embedding_model, llm_client.embedding_dimensions
            same = (_norm_model(self.meta.get("model", "")) == _norm_model(want_model)
                    and int(self.meta.get("dimensions") or 0) == want_dim and bool(self.vectors))
            todo = [k for k in self.items if k not in self.vectors] if same else list(self.items)
            if not todo:
                return
            try:
                fresh: Dict[Tuple[str, str], List[float]] = {}
                for i in range(0, len(todo), 96):
                    chunk = todo[i:i + 96]
                    vecs = llm_client.embed([self.items[k]["text"] for k in chunk], strict=True)
                    if any(len(v) != want_dim for v in vecs):
                        raise RuntimeError(f"model returned {len(vecs[0])} dimensions, expected {want_dim}")
                    fresh.update(zip(chunk, vecs))
            except Exception as e:
                self._retry_after = time.time() + 600
                self.load_error = None
                logger.warning("In-memory embedding build failed (%s); keyword search is used.", str(e)[:160])
                return
            if not same:
                self.vectors = {}
                self.meta = {"model": want_model, "dimensions": want_dim, "built_at": None,
                             "generator": "built in memory at first use (no matching shipped file)"}
            self.vectors.update(fresh)
            self.stale, self.missing = [], []
            logger.info("Embedded %d item(s) in memory with %s @ %d.", len(fresh), want_model, want_dim)

    def compatible(self) -> Tuple[bool, str]:
        from app.llm.client import llm_client
        if not self.vectors:
            return False, "no precomputed embeddings shipped" if not self.load_error else f"embedding file unreadable: {self.load_error}"
        want_model, want_dim = _norm_model(llm_client.embedding_model), llm_client.embedding_dimensions
        have_model, have_dim = _norm_model(self.meta.get("model", "")), int(self.meta.get("dimensions") or 0)
        if not want_model:
            return False, "EMBEDDING_MODEL is not set"
        if have_model != want_model or have_dim != want_dim:
            return False, (f"shipped vectors are {self.meta.get('model')} @ {have_dim}, configured model is "
                           f"{llm_client.embedding_model} @ {want_dim}; vectors from different models cannot be compared")
        if not llm_client.is_live():
            return False, "no live embedding model to embed the query (offline mode)"
        return True, "ok"

    def status(self) -> Dict[str, Any]:
        ok, why = self.compatible()
        return {"file": os.path.relpath(self.path, ROOT).replace(os.sep, "/"), "model": self.meta.get("model"), "dimensions": self.meta.get("dimensions"),
                "source": self.meta.get("generator", "shipped file" if self.meta else None),
                "built_at": self.meta.get("built_at"), "vectors": len(self.vectors), "items": len(self.items),
                "stale": len(self.stale), "missing": len(self.missing), "in_use": ok, "reason": why}

    def add(self, kind: str, item_id: str, label: str, text: str, vec: Optional[List[float]]):
        """Adds one item at runtime (e.g. a course added by an admin). Only kept as a vector if the index is usable."""
        with self._lock:
            self.items[(kind, item_id)] = {"kind": kind, "id": item_id, "label": label, "text": text}
            if vec is not None and self.compatible()[0]:
                self.vectors[(kind, item_id)] = vec

    def remove_runtime_items(self):
        self.load()

    # -- search
    def search(self, query: str, kinds: Optional[List[str]] = None, k: int = 8) -> Dict[str, Any]:
        """Semantic search when the shipped vectors can be used; keyword overlap otherwise (the response says which)."""
        kinds = kinds or ["course", "skill", "resource"]
        self.ensure_ready()
        ok, why = self.compatible()
        if ok:
            from app.llm.client import llm_client
            q = llm_client.embed([query])[0]
            if getattr(llm_client, "last_embed_live", False) and len(q) == int(self.meta.get("dimensions") or 0):
                scored = [(cosine(q, v), key) for key, v in self.vectors.items() if key[0] in kinds]
                scored.sort(key=lambda x: (-x[0], x[1]))
                return {"method": "embedding", "model": self.meta.get("model"),
                        "results": [{**self._public(key), "score": round(s, 3)} for s, key in scored[:k]]}
            why = "query embedding failed; keyword search used"
        qt = _tokens(query)
        scored = []
        for key, it in self.items.items():
            if key[0] not in kinds:
                continue
            hit = qt & _tokens(it["text"])
            if hit:
                scored.append((len(hit) / (len(qt) or 1), key, sorted(hit)))
        scored.sort(key=lambda x: (-x[0], x[1]))
        return {"method": "keyword", "note": why,
                "results": [{**self._public(key), "score": round(s, 3), "matched_words": hit} for s, key, hit in scored[:k]]}

    def similar_skills(self, vec: List[float], k: int = 4, min_score: float = 0.5) -> List[Tuple[str, float]]:
        """Skills closest to a real (live) embedding. Callers pass only vectors produced by the live model."""
        self.ensure_ready()
        if not self.compatible()[0] or not vec or len(vec) != int(self.meta.get("dimensions") or 0):
            return []
        scored = [(key[1], cosine(vec, v)) for key, v in self.vectors.items() if key[0] == "skill"]
        scored.sort(key=lambda x: -x[1])
        return [(sid, round(s, 3)) for sid, s in scored[:k] if s >= min_score]

    def _public(self, key: Tuple[str, str]) -> Dict[str, Any]:
        it = self.items[key]
        return {"kind": it["kind"], "id": it["id"], "label": it["label"]}


embedding_index = EmbeddingIndex()
