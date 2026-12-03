"""scripts/build_survey_summary.py: honest with no responses, anonymous with some, counts with enough."""
import csv
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import build_survey_summary as s  # noqa: E402

QA, QB = s.load_instrument_a(), s.load_instrument_b()


def _write(path, answers):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["response_id", "branch", "year", "answers_json", "submitted_on"])
        for i, a in enumerate(answers):
            w.writerow([f"T{i}", "EE" if i % 2 else "MME", str(1 + i % 4), json.dumps(a), "2026-12-01"])
    return path


def test_instruments_parse():
    assert list(QA) == [f"Q{i}" for i in range(1, 13)]
    assert QA["Q4"]["type"] == QA["Q9"]["type"] == QA["Q12"]["type"] == "multi"
    assert QA["Q7"]["options"][0].startswith("Less than 5")
    assert sum(1 for k in QB if k.isdigit()) == 35 and "I1" in QB


def test_no_responses_reports_no_findings():
    html = s.build_html([], QA, QB)
    assert "No responses have been collected yet" in html and "no findings" in html
    assert "5. Who answered" not in html
    assert html.count("not tested") == len(s.HYPOTHESES)


def test_too_few_responses_are_not_broken_down(tmp_path):
    rows = s.load_responses(_write(tmp_path / "r.csv", [{"Q7": "5 – 10 hours/week"}] * 3))
    html = s.build_html(rows, QA, QB)
    assert "cannot be reported" in html and "5. Who answered" not in html
    assert "too few answers" in html


def test_counts_with_enough_responses_and_free_text_never_printed(tmp_path):
    secret = "my roll number is 21EE01099 and I hate thermodynamics"
    answers = [{"Q7": "5 – 10 hours/week", "Q11": "Show me exactly why my plan changed (\"Diff view\") and ask for my explicit confirmation before rescheduling",
                "Q9": ["Structured video lecture series (NPTEL, MIT OCW, YouTube playlists)"], "34": secret, "33": 4}
               for _ in range(12)]
    rows = s.load_responses(_write(tmp_path / "r.csv", answers))
    html = s.build_html(rows, QA, QB)
    assert "5. Who answered" in html and "12 answered" in html
    assert secret not in html and "21EE01099" not in html
    assert "median stated availability about 7.5 h/week" in html   # H1: below 15 h -> not supported
    assert "100% chose a matching option" in html                  # H2 diff view
    assert "mean 4.0 on 1-5" in html                               # H3 via instrument B question 33


def test_multi_select_share_counts_people_not_ticks(tmp_path):
    both = ["Strict compliance with institute rules (credit caps, prerequisite codes, semester offering)",
            "Transparent \"Why this?\" explanations citing official course codes and career skill requirements"]
    rows = s.load_responses(_write(tmp_path / "r.csv", [{"Q12": both}] * 6))
    status, finding = s.evaluate(next(h for h in s.HYPOTHESES if h["id"] == "H3"), rows, QA, QB)
    assert status == "supported" and finding.startswith("100% chose")
