import argparse
import collections
import json
import re


def main():
    parser = argparse.ArgumentParser(description="Rule-based question_type audit and seed tagging.")
    parser.add_argument("--write-seed", action="store_true", help="Write question_type into data/seed/video_tests/questions.json.")
    args = parser.parse_args()

    qs = json.load(open("data/seed/video_tests/questions.json", encoding="utf-8"))
    vt = json.load(open("data/seed/video_tests/video_tests.json", encoding="utf-8"))
    by_id = {q["question_id"]: q for q in qs}

    if args.write_seed:
        counts = collections.Counter()
        for q in qs:
            qt = classify_question_type(q)
            q["question_type"] = qt
            counts[qt] += 1
        with open("data/seed/video_tests/questions.json", "w", encoding="utf-8") as f:
            json.dump(qs, f, indent=2, ensure_ascii=False)
        print("Wrote question_type to questions.json:", dict(counts))
        return 0

    all_keys = collections.Counter(k for q in qs for k in q.keys())
    vmethods = collections.Counter(q.get("verification_method") for q in qs)
    print("Question keys:", dict(all_keys))
    print("verification_method:", dict(vmethods))

    pub = sorted([t for t in vt if t.get("is_published")], key=lambda t: t.get("step_number") or 0)
    print("\n=== STEP CLASSIFICATION TABLE ===")
    lt8 = []
    for t in pub:
        snum = t["step_number"]
        pool = [by_id[qid] for qid in t["question_ids"] if qid in by_id]
        app_n = sum(1 for q in pool if classify_question_type(q) == "applied")
        con_n = sum(1 for q in pool if classify_question_type(q) == "conceptual")
        unk_n = len(pool) - app_n - con_n
        if app_n < 8:
            lt8.append(f"Step {snum} ({app_n})")
        print(f"Step {snum:2d} | {t['title'][:48]:48s} | total={len(pool):2d} | conceptual={con_n:2d} | applied={app_n:2d} | unknown={unk_n:2d}")
    print("Steps with < 8 applied:", lt8)
    return 0


applied_kw_re = re.compile(
    r"```|`[^`\n]+`|\b(output|trace|what is printed|what is returned|what does (the|this) (following |code |function |program |query |formula |dax )|find the output|given the (input|array|tree|graph|matrix|list|string|table|dataset|sample|data)|consider the following|step-by-step|sequence|calculate|compute|what is the (mean|median|mode|variance|standard deviation|p-value|lift|conversion|churn|result of))\b|"
    r"(def\s+\w+\s*\(|class\s+\w+\s*:|for\s*\([^)]+\)|while\s*\([^)]+\)|int\s+main\s*\(|public\s+static\s+|System\.out\.|print\s*\(|"
    r"SELECT\s+.+\s+FROM\b|GROUP\s+BY\b|OVER\s*\(|CALCULATE\s*\(|TOTALYTD\s*\(|"
    r"=\s*(?:SUM|SUMIFS|COUNTIF|COUNTIFS|VLOOKUP|XLOOKUP|INDEX|IF)\s*\(|"
    r"\b(?:df|np|pd|sns|plt)\.\w+)",
    re.I,
)


def is_applied(q):
    opts_text = " ".join((o.get("text") if isinstance(o, dict) else str(o)) or "" for o in q.get("options") or [])
    blob = (q.get("stem") or "") + "\n" + opts_text
    return bool(applied_kw_re.search(blob))


conceptual_kw_re = re.compile(
    r"\b(what is|what are|what does|what condition|why\b|which\b|difference between|compared to|contrast|"
    r"advantage|disadvantage|trade-?off|primary (?:purpose|role|advantage|difference|reason|goal|characteristic|precondition|limitation|function)|"
    r"best describes|true about|false about|statement is|statements (?:are|is) true|definition|defined as|stands for|"
    r"purpose of|role of|meaning of|makes use of|in which cases|under what condition|"
    r"time complexity|space complexity|worst[- ]case|average[- ]case|best[- ]case|auxiliary space|"
    r"when (?:is|are|should|would|can)|how (?:does|do|can|is|are|should|many|long)|where (?:does|is|are)|"
    r"in object-oriented|is called|is known as|refers to)\b|"
    r"(?::\s*$|____+)",
    re.I,
)


def classify_question_type(q):
    """Rule-based question_type classifier returning 'applied', 'conceptual', or 'unknown'."""
    if is_applied(q):
        return "applied"
    stem = (q.get("stem") or "").strip()
    if conceptual_kw_re.search(stem):
        return "conceptual"
    return "unknown"


if __name__ == "__main__":
    raise SystemExit(main())
