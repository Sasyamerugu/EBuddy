import collections
import json
import re

qs = json.load(open("data/seed/video_tests/questions.json", encoding="utf-8"))
vt = json.load(open("data/seed/video_tests/video_tests.json", encoding="utf-8"))
by_id = {q["question_id"]: q for q in qs}

# 1. Check all keys across questions.json
all_keys = collections.Counter(k for q in qs for k in q.keys())
vmethods = collections.Counter(q.get("verification_method") for q in qs)
print("Question keys:", dict(all_keys))
print("verification_method:", dict(vmethods))

# 2. Heuristic conceptual vs applied across published steps
applied_kw_re = re.compile(
    r"```|`[^`\n]+`|\b(output|trace|what is printed|what is returned|what does (the|this) (following |code |function |program )|find the output|given the (input|array|tree|graph|matrix|list|string)|consider the following|step-by-step|sequence)\b|"
    r"(def\s+\w+\s*\(|class\s+\w+\s*:|for\s*\([^)]+\)|while\s*\([^)]+\)|int\s+main\s*\(|public\s+static\s+|System\.out\.|print\s*\()",
    re.I,
)

def is_applied(q):
    blob = (q.get("stem") or "") + "\n" + " ".join(o.get("text") or "" for o in q.get("options") or [])
    return bool(applied_kw_re.search(blob))

pub = sorted([t for t in vt if t.get("is_published")], key=lambda t: t.get("step_number") or 0)
print("\n=== STEP CLASSIFICATION TABLE ===")
lt8 = []
for t in pub:
    snum = t["step_number"]
    pool = [by_id[qid] for qid in t["question_ids"] if qid in by_id]
    app_n = sum(1 for q in pool if is_applied(q))
    con_n = len(pool) - app_n
    if app_n < 8:
        lt8.append(f"Step {snum} ({app_n})")
    print(f"Step {snum:2d} | {t['title'][:48]:48s} | total={len(pool):2d} | conceptual={con_n:2d} | applied={app_n:2d}")
print("Steps with < 8 applied:", lt8)

# 3. Item 4: explanations mentioning Option X / (A)/(B)/(C)/(D)
opt_ref_re = re.compile(r"\b(?:option|choice)\s*\(?([A-D])\)?\b|\(([A-D])\)\s+is\b", re.I)
ref_qs = [q["question_id"] for q in qs if opt_ref_re.search(q.get("explanation") or "")]
print(f"\nExplanations referencing option letters: {len(ref_qs)} -> {ref_qs[:15]}")
for qid in ref_qs[:6]:
    print(" ", qid, ":", repr((by_id[qid].get("explanation") or "")[:140]))

# 4. Item 5: code-in-stem newline inspection
code_like_stem_re = re.compile(r"```|class\s+\w+:|def\s+\w+\(|for\s*\(|while\s*\(|#include|public\s+class|print\(|SELECT\s+.*FROM", re.I)
with_nl = 0
collapsed_no_nl = []
for q in qs:
    st = q.get("stem") or ""
    if code_like_stem_re.search(st):
        if "\n" in st:
            with_nl += 1
        else:
            collapsed_no_nl.append((q["question_id"], st[:110]))
print(f"\nCode-like stems: with_newlines={with_nl}, collapsed_single_line_in_data={len(collapsed_no_nl)}")
for qid, s in collapsed_no_nl[:15]:
    print("  collapsed:", qid, "->", repr(s))
