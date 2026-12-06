"""
Builds data/seed/embeddings/kb_embeddings.jsonl: one vector per course, skill and learning resource.

Run it once (or after the catalogue changes) with the model you evaluate on:

    LLM_API_KEY=... EMBEDDING_MODEL=openai/text-embedding-3-small EMBEDDING_DIMENSIONS=768 python scripts/build_embeddings.py

* Calls go through LiteLLM (app.llm.client), like every other model call.
* --only-changed re-embeds only items whose text changed (others are copied from the existing file).
* Refuses to write deterministic placeholder vectors: without a working embedding model it stops with an error,
  so a shipped file always holds real vectors.

File format: first line is metadata {model, dimensions, built_at, items}; each next line is
{kind, id, hash, vec} where vec is base64 little-endian float32 and hash is the SHA-1 prefix of the embedded text.
"""
import argparse
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv  # noqa: E402
load_dotenv()

from app.services.embedding_index import EMB_FILE, kb_texts, pack, text_hash, unpack  # noqa: E402
from app.llm.client import llm_client  # noqa: E402

BATCH = 96


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--only-changed", action="store_true", help="reuse vectors whose text is unchanged")
    ap.add_argument("--out", default=EMB_FILE)
    args = ap.parse_args()

    model, dims = llm_client.embedding_model, llm_client.embedding_dimensions
    if not model or not llm_client.is_configured():
        print("ERROR: set EMBEDDING_MODEL and LLM_API_KEY (or LLM_API_BASE) first. Nothing was written.")
        return 2

    items = kb_texts()
    reuse = {}
    if args.only_changed and os.path.exists(args.out):
        with open(args.out, encoding="utf-8") as f:
            meta = json.loads(f.readline())
            if meta.get("model") == model and int(meta.get("dimensions") or 0) == dims:
                for line in f:
                    r = json.loads(line)
                    reuse[(r["kind"], r["id"], r["hash"])] = r["vec"]

    todo = [it for it in items if (it["kind"], it["id"], text_hash(it["text"])) not in reuse]
    print(f"{len(items)} items, {len(items) - len(todo)} reused, {len(todo)} to embed with {model} @ {dims}")
    fresh = {}
    for i in range(0, len(todo), BATCH):
        chunk = todo[i:i + BATCH]
        try:
            vecs = llm_client.embed([c["text"] for c in chunk], strict=True)
        except Exception as e:
            print(f"ERROR: the embedding call failed ({str(e)[:200]}). Nothing was written.")
            return 3
        if any(len(v) != dims for v in vecs):
            print(f"ERROR: the model returned {len(vecs[0])} dimensions, expected {dims}. Nothing was written.")
            return 3
        for c, v in zip(chunk, vecs):
            fresh[(c["kind"], c["id"])] = pack(v)
        print(f"  embedded {min(i + BATCH, len(todo))}/{len(todo)}")

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    tmp = args.out + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"model": model, "dimensions": dims, "items": len(items),
                            "built_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                            "generator": "scripts/build_embeddings.py"}) + "\n")
        for it in items:
            h = text_hash(it["text"])
            vec = fresh.get((it["kind"], it["id"])) or reuse[(it["kind"], it["id"], h)]
            assert len(unpack(vec)) == dims
            f.write(json.dumps({"kind": it["kind"], "id": it["id"], "hash": h, "vec": vec}) + "\n")
    os.replace(tmp, args.out)
    print(f"Wrote {args.out} ({os.path.getsize(args.out) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
