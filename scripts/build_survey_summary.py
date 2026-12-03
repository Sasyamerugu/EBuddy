"""Builds data/survey_summary.pdf from the survey instruments and whatever responses exist.

    python scripts/build_survey_summary.py                       # data/raw/higher_studies/survey_responses.csv
    python scripts/build_survey_summary.py --responses my.csv    # another export with the same columns
    python scripts/build_survey_summary.py --html-only out.html  # write the HTML, no PDF (no browser needed)

Inputs
  data/seed/survey/survey_instrument.md        instrument A: 12 questions, ids Q1..Q12
  data/raw/higher_studies/Survey.csv           instrument B: 35 questions (ids 1..35) and 5 interview prompts
  responses CSV: response_id, branch, year, answers_json, submitted_on
    answers_json maps a question id ("Q7" for A, "5" for B) to the answer: a string for a single choice,
    a list for a multi-select or ranking, a number for a 1-5 scale.

Nothing is invented. With no responses the summary says so and lists the instruments, the sampling plan,
the anonymisation rules and the product assumptions each question will test. With responses it reports
counts only: free text is never printed, and any group smaller than MIN_CELL is not broken down.
"""
import argparse
import csv
import html
import json
import os
import re
import statistics
import sys
from collections import Counter, OrderedDict
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTRUMENT_A = os.path.join(ROOT, "data", "seed", "survey", "survey_instrument.md")
INSTRUMENT_B = os.path.join(ROOT, "data", "raw", "higher_studies", "Survey.csv")
RESPONSES = os.path.join(ROOT, "data", "raw", "higher_studies", "survey_responses.csv")
OUT_PDF = os.path.join(ROOT, "data", "survey_summary.pdf")
MIN_CELL = 5          # smallest group that is reported on its own (anonymity)
TARGET_N = 60         # responses the sampling plan aims for
PLANNER_DEFAULT_HOURS = 20.0  # app/engine/planner.py DEFAULT_WEEKLY_HOURS (used when a student states no cap)


# ------------------------------------------------------------------ instruments
def load_instrument_a(path=INSTRUMENT_A):
    """Parses the markdown instrument into {id: {section, text, options}}."""
    qs, section, cur = OrderedDict(), "", None
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip()
            m = re.match(r"^### Section \d+:\s*(.+)$", line)
            if m:
                section = m.group(1).strip()
                continue
            m = re.match(r"^#### (Q\d+)\.\s*(.+)$", line)
            if m:
                cur = m.group(1)
                qs[cur] = {"section": section, "text": m.group(2).strip(), "options": [], "type": "single"}
                continue
            if cur and re.match(r"^- (\[ \] )?", line):
                opt = re.sub(r"^- (\[ \] )?", "", line).replace("**", "").strip()
                qs[cur]["options"].append(opt)
                if "[ ]" in line:
                    qs[cur]["type"] = "multi"
            elif cur and re.search(r"Select all|Rank top|Select top", line):
                qs[cur]["type"] = "multi"
    for q in qs.values():
        if re.search(r"Select all|Rank top|Select top", q["text"]):
            q["type"] = "multi"
    return qs


def load_instrument_b(path=INSTRUMENT_B):
    qs = OrderedDict()
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            qs[str(r["q_no"]).strip()] = {"section": r["section"].strip(), "text": r["question"].strip(),
                                          "type": r["type"].strip(), "options": r["options"].strip(),
                                          "shown_to": r["shown_to"].strip()}
    return qs


SECTION_B = {"A": "About you", "B": "Goal after the degree", "C": "M.Tech / MS / PhD in India (GATE)",
             "D": "MS / PhD abroad", "E": "MBA", "F": "Information, trust and the tool", "Interview": "Interviews with seniors"}


# ------------------------------------------------------------------ responses
def load_responses(path=RESPONSES):
    rows = []
    if not os.path.exists(path):
        return rows
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if not (r.get("response_id") or "").strip():
                continue
            try:
                ans = json.loads(r.get("answers_json") or "{}")
            except json.JSONDecodeError:
                ans = {}
            rows.append({"id": r["response_id"].strip(), "branch": (r.get("branch") or "").strip() or "Not given",
                         "year": (r.get("year") or "").strip() or "Not given", "answers": ans,
                         "submitted_on": (r.get("submitted_on") or "").strip()})
    return rows


def is_free_text(qtype: str) -> bool:
    return "text" in (qtype or "").lower()


def aggregate(rows, qid, qtype=""):
    """Counts for one question. Returns (kind, data, n_answered). Free text is counted, never returned."""
    vals = [r["answers"].get(qid) for r in rows if r["answers"].get(qid) not in (None, "", [])]
    n = len(vals)
    if not n:
        return "none", None, 0
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
        return "scale", Counter(int(round(v)) for v in vals), n
    if is_free_text(qtype) or (all(isinstance(v, str) for v in vals) and max(len(v) for v in vals) > 160):
        return "text", None, n
    c = Counter()
    for v in vals:
        for x in (v if isinstance(v, list) else [v]):
            c[str(x).strip()] += 1
    return ("multi" if any(isinstance(v, list) for v in vals) else "single"), c, n


# ------------------------------------------------------------------ hypotheses (each names the product decision it tests)
HOURS_MID = {"less than 5": 2.5, "0-5": 2.5, "5 – 10": 7.5, "5-10": 7.5, "10 – 15": 12.5, "10-15": 12.5,
             "15 – 20": 17.5, "15-20": 17.5, "15+": 17.5, "more than 20": 22.5}


def _hours_mid(label: str):
    low = label.lower().replace("hours/week", "").strip()
    for k, v in HOURS_MID.items():
        if low.startswith(k):
            return v
    return None


def _respondents_matching(rows, qid, needles):
    hit = 0
    for r in rows:
        v = r["answers"].get(qid)
        if v in (None, "", []):
            continue
        if any(any(s in str(x).lower() for s in needles) for x in (v if isinstance(v, list) else [v])):
            hit += 1
    return hit


HYPOTHESES = [
    {"id": "H1", "questions": ["Q7", "5"],
     "assumption": f"Students who state no weekly-hours cap are planned at {PLANNER_DEFAULT_HOURS:.0f} h/week of self-study.",
     "decision": "Lower the default to the median stated availability if it is below 15 h/week; ask for hours earlier in sign-up."},
    {"id": "H2", "questions": ["Q11"],
     "assumption": "Students want to see why a plan changed and to approve it before it changes (diff view + approval).",
     "decision": "If fewer than a third choose this, apply small changes automatically and keep approval for large ones."},
    {"id": "H3", "questions": ["Q12", "33"],
     "assumption": "Trust comes from rule compliance and cited reasons more than from adaptivity.",
     "decision": "If adaptivity leads, surface what-if and live updates earlier on Home."},
    {"id": "H4", "questions": ["Q6", "30"],
     "assumption": "Electives and higher-studies options are found through seniors and peer groups, not official documents.",
     "decision": "Keep the ranked elective with alternatives; add a seniors' view if peer advice dominates."},
    {"id": "H5", "questions": ["Q10"],
     "assumption": "A short diagnostic (5-8 questions) is preferred over full mocks to start a topic.",
     "decision": "If full mocks lead, offer a longer timed test as an option."},
    {"id": "H6", "questions": ["Q3", "6"],
     "assumption": "Goals are spread across core, software/data, higher studies, exams and startups (the 75 sample profiles: 21 core, 26 software/data/AI, 8 higher studies, 7 MBA, 7 UPSC, 6 startup).",
     "decision": "Re-weight the sample profiles and the goals offered first in sign-up to the observed mix."},
    {"id": "H7", "questions": ["Q9"],
     "assumption": "Video lectures and solved examples are the most used resources.",
     "decision": "Change the default resource order on Learn."},
]


def evaluate(h, rows, qa, qb):
    """Returns (status, finding) for one hypothesis; 'not tested' when no answers exist."""
    for qid in h["questions"]:
        q = qa.get(qid) or qb.get(qid) or {}
        kind, data, n = aggregate(rows, qid, q.get("type", ""))
        if n == 0:
            continue
        if n < MIN_CELL:
            return "too few answers", f"{n} answers to {qid}; at least {MIN_CELL} are needed to report."
        if h["id"] == "H1" and kind in ("single", "multi"):
            mids = []
            for k, v in data.items():
                m = _hours_mid(k)
                if m is not None:
                    mids += [m] * v
            if mids:
                med = statistics.median(mids)
                return ("supported" if med >= 15 else "not supported"), f"median stated availability about {med:.1f} h/week ({qid}, n = {n})"
        if kind == "scale":
            mean = sum(k * v for k, v in data.items()) / n
            return ("supported" if mean >= 3.5 else "mixed" if mean >= 2.5 else "not supported"), f"mean {mean:.1f} on 1-5 ({qid}, n = {n})"
        if kind in ("single", "multi"):
            top = data.most_common(2)
            needles = {"H2": ("why my plan changed", "diff"), "H3": ("compliance", "explanation", "why this"),
                       "H4": ("senior", "whatsapp", "telegram", "peer", "friends"), "H5": ("10-minute", "short"),
                       "H7": ("video", "solved")}.get(h["id"])
            text = "; ".join(f"{k} ({v})" for k, v in top)
            if needles:
                hit = _respondents_matching(rows, qid, needles)  # people, not ticks: a multi-select counts once
                share = hit / n
                return ("supported" if share >= 1 / 3 else "not supported"), f"{share:.0%} chose a matching option; top: {text} ({qid}, n = {n})"
            return "see counts", f"top: {text} ({qid}, n = {n})"
    return "not tested", "no answers yet"


# ------------------------------------------------------------------ HTML
CSS = """
@page { size: A4; margin: 15mm 15mm 16mm 15mm; }
:root { --ink:#1b2430; --muted:#5b6673; --line:#e3e0d8; --wash:#f6f4ef; --brand:#24518a; --brand-soft:#e8eef7;
        --amber:#9a6a12; --amber-soft:#f7efdc; --green:#2f7d5b; --green-soft:#e6f2ec; --red:#a33a3a; --red-soft:#f6e5e5; }
* { box-sizing: border-box; } html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { margin:0; color:var(--ink); background:#fff; font:9.6pt/1.48 "Segoe UI", system-ui, Arial, sans-serif; }
h1,h2,h3 { font-family: Georgia, "Times New Roman", serif; line-height:1.2; }
h1 { font-size:26pt; margin:0 0 6pt; } h2 { font-size:15pt; margin:16pt 0 4pt; break-after:avoid; } h3 { font-size:11pt; margin:9pt 0 3pt; break-after:avoid; }
p { margin:0 0 6pt; } ul,ol { margin:0 0 7pt 15pt; padding:0; } li { margin:0 0 2pt; }
code { font:8.3pt Consolas, monospace; background:var(--wash); padding:0 3px; border-radius:3px; }
.eyebrow { font:700 7.6pt "Segoe UI", sans-serif; letter-spacing:.14em; text-transform:uppercase; color:var(--brand); margin-bottom:3pt; }
.lead { font-size:10.6pt; color:var(--muted); }
.note { border-left:3pt solid var(--amber); background:var(--amber-soft); padding:7pt 10pt; border-radius:0 6pt 6pt 0; margin:6pt 0 10pt; break-inside:avoid; }
.why { border-left:3pt solid var(--brand); background:var(--brand-soft); padding:7pt 10pt; border-radius:0 6pt 6pt 0; margin:6pt 0 10pt; break-inside:avoid; }
.note p:last-child, .why p:last-child { margin:0; }
table { width:100%; border-collapse:collapse; font-size:8.6pt; margin:3pt 0 9pt; }
tr { break-inside:avoid; } tr:first-child { break-after:avoid; }
th { text-align:left; font-weight:650; border-bottom:1.5px solid var(--ink); padding:3pt 5pt; vertical-align:bottom; }
td { border-bottom:1px solid var(--line); padding:2.5pt 5pt; vertical-align:top; }
td.k { font-weight:600; white-space:nowrap; } td.n { text-align:right; white-space:nowrap; font-variant-numeric:tabular-nums; }
.stats { display:grid; grid-template-columns:repeat(4,1fr); gap:7pt; margin:8pt 0 10pt; }
.stat { background:var(--wash); border:1px solid var(--line); border-radius:6pt; padding:6pt 8pt; }
.stat b { display:block; font:700 16pt Georgia, serif; color:var(--brand); } .stat span { font-size:8pt; color:var(--muted); }
.bar { display:grid; grid-template-columns: 46% 1fr 34pt; gap:6pt; align-items:center; font-size:8.6pt; margin:1.5pt 0; }
.bar i { display:block; height:8pt; background:var(--brand); border-radius:2pt; }
.q { break-inside:avoid; margin:0 0 8pt; } .q h4 { margin:0 0 2pt; font:650 9.4pt "Segoe UI", sans-serif; } .q .meta { font-size:8pt; color:var(--muted); }
.tag { display:inline-block; font:650 7.4pt "Segoe UI", sans-serif; padding:0 5pt; border-radius:8pt; white-space:nowrap; }
.t-ok { background:var(--green-soft); color:var(--green); } .t-no { background:var(--red-soft); color:var(--red); } .t-na { background:var(--wash); color:var(--muted); } .t-mid { background:var(--amber-soft); color:var(--amber); }
.pb { break-before:page; }
.opts { color:var(--muted); font-size:8.3pt; }
"""


def e(x):
    return html.escape(str(x))


def bars(counter, n):
    out = []
    for k, v in counter.most_common():
        out.append(f'<div class="bar"><span>{e(k)}</span><i style="width:{100 * v / max(counter.values()):.0f}%"></i>'
                   f'<span style="text-align:right">{v} · {v / n:.0%}</span></div>')
    return "".join(out)


def tag(status):
    cls = {"supported": "t-ok", "not supported": "t-no", "mixed": "t-mid", "see counts": "t-mid"}.get(status, "t-na")
    return f'<span class="tag {cls}">{e(status)}</span>'


def build_html(rows, qa, qb, today=None, source=RESPONSES):
    today = today or date.today().isoformat()
    n = len(rows)
    parts = [f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>Survey summary · Team 0000</title><style>{CSS}</style></head><body>"]
    parts.append('<div class="eyebrow">Inter IIT Tech Meet 15.0 · Adobe · Team 0000 · Data</div>')
    parts.append("<h1>Student survey summary</h1>")
    parts.append(f'<p class="lead">Ebuddy, the personalised learning buddy for B.Tech Electrical Engineering and Metallurgical and Materials Engineering students at the Institute. Built on {e(today)} by <code>scripts/build_survey_summary.py</code> from <code>{e(os.path.relpath(source, ROOT).replace(os.sep, '/'))}</code>.</p>')

    branches = Counter(r["branch"] for r in rows)
    years = Counter(r["year"] for r in rows)
    parts.append('<div class="stats">'
                 f'<div class="stat"><b>{n}</b><span>responses received</span></div>'
                 f'<div class="stat"><b>{TARGET_N}</b><span>responses the sampling plan aims for</span></div>'
                 f'<div class="stat"><b>{len(qa)} + {sum(1 for k in qb if k.isdigit())}</b><span>questions in instruments A and B</span></div>'
                 f'<div class="stat"><b>{sum(1 for k in qb if not k.isdigit())}</b><span>interview prompts for seniors</span></div></div>')

    if n == 0:
        parts.append('<div class="note"><p><b>No responses have been collected yet.</b> Both instruments are written, but the survey had not been run when this summary was built, so this document reports <b>no findings</b>. The personas, defaults and requirements in the end-term report are design hypotheses taken from the problem statement and the two curricula; section 4 below lists each one, the question that tests it, and what the product will change depending on the answer. Re-running the script after responses are added to the CSV fills in sections 5 and 6 automatically.</p></div>')
    elif n < MIN_CELL:
        parts.append(f'<div class="note"><p><b>Only {n} response(s).</b> Fewer than {MIN_CELL} responses cannot be reported without risking that a respondent is recognised, so no per-question results are shown yet.</p></div>')

    # 1 purpose
    parts.append("<h2>1. Why the survey exists</h2>")
    parts.append("<p>The buddy makes several choices on the student's behalf before it knows them: how many hours a week to plan for, which goals to offer first, how much to explain, whether to change a plan on its own, how long the first test should be. The survey checks those choices against what students in the two programmes actually do and want, and the interviews with seniors check the higher-studies timelines and resources the buddy recommends.</p>")

    # 2 instruments
    parts.append("<h2>2. Instruments</h2>")
    parts.append("<h3>Instrument A · planning and learning (12 questions, about 5 minutes)</h3>")
    secs = OrderedDict()
    for qid, q in qa.items():
        secs.setdefault(q["section"], []).append(qid)
    parts.append("<table><tr><th>Section</th><th>Questions</th><th>What it informs in the product</th></tr>")
    informs = {"Demographics & Academic Baseline": "programme and year mix; CGPA bands near the minor and overload cut-offs",
               "Ambitions & Career Trajectory": "which goals are offered first; the goal mix of the sample profiles",
               "Academic Friction & Planning Pain Points": "what the plan screen explains first; elective discovery",
               "Workload, Constraints & Time Budget": "the default weekly-hours cap; backlog handling",
               "Learning Pedagogies & Resource Preferences": "resource order on Learn; length of the diagnostic",
               "AI Mentorship & Personalised Adaptation": "approval before change; what earns trust"}
    for s, ids in secs.items():
        parts.append(f"<tr><td class='k'>{e(s)}</td><td>{e(', '.join(ids))}</td><td>{e(informs.get(s, ''))}</td></tr>")
    parts.append("</table>")
    parts.append("<h3>Instrument B · goals and higher studies (35 questions with branching, plus interviews)</h3>")
    secs_b = OrderedDict()
    for qid, q in qb.items():
        secs_b.setdefault(q["section"], []).append(qid)
    parts.append("<table><tr><th>Section</th><th>Questions</th><th>Shown to</th></tr>")
    for s, ids in secs_b.items():
        shown = qb[ids[0]]["shown_to"].split(";")[0]
        parts.append(f"<tr><td class='k'>{e(SECTION_B.get(s, s))}</td><td>{e(ids[0])}–{e(ids[-1])} ({len(ids)})</td><td>{e(shown)}</td></tr>")
    parts.append("</table>")
    parts.append("<p>Section B routes each respondent to at most one of C, D or E by their answer to question 6, so a student answers about 20 questions. The full question lists are in the appendix.</p>")

    # 3 ethics + sampling
    parts.append("<h2>3. Sampling, consent and anonymity (plan)</h2>")
    parts.append(f"""<ul>
<li><b>Who:</b> undergraduates of B.Tech EE and MME in all four years, to be invited through class groups; seniors who cleared GATE or CAT or received an admit, for the interviews.</li>
<li><b>How many:</b> at least {TARGET_N} responses, with at least 10 per year of study and both branches represented, so that each year can be reported on its own.</li>
<li><b>Consent:</b> the form will open with what the data is for and that taking part is voluntary; no question except the consent box will be required.</li>
<li><b>No identifiers:</b> neither instrument asks for a name, roll number, e-mail or phone; branch and year are the only profile fields, and CGPA is asked as a band, never a number.</li>
<li><b>Reporting:</b> counts only. Free-text answers are never printed in this summary; any group smaller than {MIN_CELL} is not broken down; interview notes are paraphrased and not attributed.</li>
<li><b>Storage:</b> responses will be kept as <code>survey_responses.csv</code> (response id, branch, year, answers as JSON, date); no real student record is linked to them, and the app's 75 student profiles stay synthetic.</li>
</ul>""")

    # 4 hypotheses
    parts.append("<h2>4. What the survey will test</h2>")
    parts.append("<table><tr><th>#</th><th>Current assumption in the product</th><th>Question</th><th>Status</th><th>If not supported</th></tr>")
    for h in HYPOTHESES:
        status, finding = evaluate(h, rows, qa, qb)
        parts.append(f"<tr><td class='k'>{h['id']}</td><td>{e(h['assumption'])}</td><td>{e(' / '.join(h['questions']))}</td>"
                     f"<td>{tag(status)}<div class='opts'>{e(finding)}</div></td><td>{e(h['decision'])}</td></tr>")
    parts.append("</table>")

    # 5 + 6 results
    if n >= MIN_CELL:
        parts.append("<h2 class='pb'>5. Who answered</h2>")
        parts.append("<div class='q'><h4>Branch</h4>" + bars(branches, n) + "</div>")
        parts.append("<div class='q'><h4>Year</h4>" + bars(years, n) + "</div>")
        parts.append("<h2>6. Answers by question</h2>")
        for label, qs in (("Instrument A", qa), ("Instrument B", qb)):
            shown_any = False
            for qid, q in qs.items():
                kind, data, k = aggregate(rows, qid, q.get("type", ""))
                if k == 0:
                    continue
                if not shown_any:
                    parts.append(f"<h3>{label}</h3>")
                    shown_any = True
                head = f"<div class='q'><h4>{e(qid)}. {e(q['text'])}</h4><div class='meta'>{k} answered</div>"
                if k < MIN_CELL:
                    parts.append(head + f"<p class='opts'>Fewer than {MIN_CELL} answers: not broken down.</p></div>")
                elif kind == "text":
                    parts.append(head + "<p class='opts'>Free-text answers are not printed, to keep respondents anonymous; themes are summarised in the end-term report.</p></div>")
                else:
                    parts.append(head + bars(data, k) + "</div>")

    # appendix
    parts.append("<h2 class='pb'>Appendix A · Instrument A questions</h2><table><tr><th>Id</th><th>Question</th><th>Options</th></tr>")
    for qid, q in qa.items():
        parts.append(f"<tr><td class='k'>{e(qid)}</td><td>{e(q['text'])}</td><td class='opts'>{e(' · '.join(q['options']))}</td></tr>")
    parts.append("</table><h2>Appendix B · Instrument B questions and interview prompts</h2><table><tr><th>Id</th><th>Question</th><th>Type</th><th>Options</th></tr>")
    for qid, q in qb.items():
        parts.append(f"<tr><td class='k'>{e(qid)}</td><td>{e(q['text'])}<div class='opts'>{e(q['shown_to'])}</div></td><td class='opts'>{e(q['type'])}</td><td class='opts'>{e(q['options'])}</td></tr>")
    parts.append("</table>")
    parts.append("<p class='opts'>Response file format: one row per response with <code>response_id, branch, year, answers_json, submitted_on</code>; <code>answers_json</code> maps a question id (<code>Q7</code> for instrument A, <code>5</code> for instrument B) to a string, a list (multi-select or ranking) or a number (1–5 scale).</p>")
    parts.append("</body></html>")
    return "".join(parts)


def render_pdf(html_text, out_pdf):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="msedge")
        except Exception:
            b = p.chromium.launch()
        pg = b.new_page()
        pg.set_content(html_text, wait_until="load")
        pg.pdf(path=out_pdf, format="A4", print_background=True, prefer_css_page_size=True,
               display_header_footer=True, header_template="<span></span>",
               footer_template='<div style="width:100%;font:8px Segoe UI,Arial;color:#8a929c;padding:0 15mm;display:flex;justify-content:space-between;">'
                               '<span>Ebuddy · Survey summary · Team 0000</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>')
        b.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--responses", default=RESPONSES)
    ap.add_argument("--out", default=OUT_PDF)
    ap.add_argument("--html-only", metavar="PATH", help="write the HTML to PATH and skip the PDF")
    a = ap.parse_args(argv)
    qa, qb, rows = load_instrument_a(), load_instrument_b(), load_responses(a.responses)
    text = build_html(rows, qa, qb, source=a.responses)
    if a.html_only:
        with open(a.html_only, "w", encoding="utf-8") as f:
            f.write(text)
        print("wrote", a.html_only, f"({len(rows)} responses)")
        return 0
    render_pdf(text, a.out)
    print("wrote", a.out, f"{os.path.getsize(a.out) // 1024} KB", f"({len(rows)} responses)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
