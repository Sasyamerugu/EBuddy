"""Writes the MBA fact tables (exams, dates, sections, institutes, programmes, cut-offs, links).

Every value below was read from an official exam or institute website or PDF on RETRIEVED. Nothing is marked
verified: a person still has to check each row against its source_url. Blank means "not read on the official
source", never a guess. Run from the repository root: python scripts/generate_mba_seeds.py
"""
import csv
import os

OUT = os.path.join("data", "seed", "mba")
RETRIEVED = "2026-12-03"
CHECK = {"source_type": "official", "retrieved_on": RETRIEVED, "verified": "FALSE", "verified_by": ""}

CAT_SITE = "https://iimcat.ac.in"
CAT_BULLETIN = "https://cdn.digialm.com/per/g06/pub/32842/EForms/image/CAT2026/CAT2026InformationBulletin_26-07-2026_V2.pdf"
CAT_RELEASE = "https://cdn.digialm.com/per/g06/pub/32842/EForms/image/CAT2026/CAT_2026_Media_Release_30-Nov-2026.pdf"
XAT_SITE = "https://xatonline.in"
XAT_BULLETIN = "https://xatonline.in/assets/pdf/xat-bulletin-2027.pdf"
SNAP_SITE = "https://www.snaptest.org"
IIMA = "https://www.iima.ac.in/sites/default/files/2026-09/AdmissionProcedure_PGP_1109_2026.pdf"
IIMC = "https://www.iimcal.ac.in/programs/pgp/admission/admission-policy/admission-procedure-for-domestic-candidates"
IIMI = "https://iimidr.ac.in/wp-content/uploads/2026/11/Admissions-Procedure-PGP-2027-29-Batch.pdf"
IIMI_FEES = "https://iimidr.ac.in/programmes/academic-programmes/post-graduate-programme-in-management-pgp/pgp-indore-admissions-details/"
IIML = "https://www.iiml.ac.in/master-business-administration"
XLRI = "https://www.xlri.ac.in/academic-programmes/admission-procedure/overview/xat"
FMS = "https://fms.edu/static/programmes/MBA_2027.pdf"
ISB = "https://www.isb.edu/programmes/post-graduate-programmes/pgp-in-management/application-deadlines"


def write(name, header, rows):
    with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8") as fp:
        w = csv.DictWriter(fp, fieldnames=header.split(","), restval="", lineterminator="\n")
        w.writeheader()
        for row in rows:
            w.writerow({k: v for k, v in row.items() if k in w.fieldnames})


def exams():
    rows = [
        dict(id="MBA-EX-CAT", name="CAT", conducting_body="IIMs", route_ids="MBA-RT1;MBA-RT2",
             pattern="3 sections: VARC, DILR, QA; 40 minutes each", total_questions="68", total_minutes=120,
             score_scale="Percentile; CAT 2026 score valid till 31 December 2027",
             eligibility="Bachelor's degree with at least 50% or equivalent CGPA (45% SC/ST/PwBD); final-year students may apply",
             official_url=CAT_SITE, source_url=CAT_BULLETIN),
        dict(id="MBA-EX-XAT", name="XAT", conducting_body="XLRI", route_ids="MBA-RT1;MBA-RT2",
             pattern="Verbal and Logical Reasoning, Decision Making, Quant and Data Interpretation, General Knowledge; no sectional time limits",
             total_questions="95", total_minutes=180,
             marking_scheme="+1 correct, -0.25 wrong, -0.10 per skipped question beyond 8 (the official page also says 12: check the bulletin); no negative marking in GK",
             official_url=XAT_SITE, source_url=XAT_SITE),
        dict(id="MBA-EX-SNAP", name="SNAP", conducting_body="Symbiosis International (Deemed University)", route_ids="MBA-RT1;MBA-RT2",
             pattern="General English, Analytical and Logical Reasoning, Quant/DI/Data Sufficiency, Ethics/Morality/Values",
             total_questions="60", total_minutes=60, marking_scheme="+1 correct; 25% negative marking for a wrong answer",
             score_scale="Valid for selected SIU programmes, 2027-28 session", attempts_rule="Up to 3 tests; the highest score counts",
             eligibility="Graduate with at least 50% (45% SC/ST)", official_url=SNAP_SITE, source_url=SNAP_SITE + "/snap-exam-syllabus"),
        # mba.com returned an empty page, so no GMAT facts are recorded; the row only names the exam (ISB accepts it)
        dict(id="MBA-EX-GMAT", name="GMAT", conducting_body="GMAC", route_ids="MBA-RT1;MBA-RT3;MBA-RT4",
             official_url="https://www.mba.com", source_url="https://www.mba.com"),
    ]
    write("mba_exams.csv", "id,name,conducting_body,route_ids,pattern,total_questions,total_minutes,marking_scheme,score_scale,"
          "attempts_rule,eligibility,official_url,source_url,source_type,retrieved_on,verified,verified_by",
          [{**r, **CHECK} for r in rows])


def cycles():
    rows = [
        dict(exam_id="MBA-EX-CAT", cycle="2026", organiser="IIMs", reg_open="2026-08-03", reg_close="2026-09-22",
             exam_dates="2026-11-29", admit_card_date="2026-11-06", result_date="January 2027",
             fee="Rs 2700 (Rs 1350 SC/ST/PwBD)", notes="Results likely in the first week of January 2027. The bulletin first gave 15 September as the closing date",
             source_url=CAT_SITE),
        dict(exam_id="MBA-EX-XAT", cycle="2027", organiser="XLRI", reg_open="2026-07-15", reg_close="2026-12-06",
             exam_dates="2027-01-03 (2:00 pm to 5:00 pm)", admit_card_date="2026-12-20 (tentative)", result_date="January 2027",
             fee="Rs 2300, plus Rs 200 per XLRI programme", notes="Results in the last week of January 2027", source_url=XAT_BULLETIN),
        dict(exam_id="MBA-EX-SNAP", cycle="2026", organiser="Symbiosis International (Deemed University)", reg_close="2026-11-25",
             exam_dates="2026-12-13; 2026-12-19; 2026-12-26", admit_card_date="2026-12-07", result_date="2027-01-12",
             fee="Rs 2550 per attempt, plus Rs 1000 per programme, plus taxes", source_url=SNAP_SITE),
    ]
    write("mba_exam_cycles.csv", "exam_id,cycle,organiser,reg_open,reg_close,exam_dates,admit_card_date,result_date,fee,notes,"
          "source_url,source_type,retrieved_on,verified,verified_by", [{**r, **CHECK} for r in rows])


def sections():
    cat = [("Verbal Ability and Reading Comprehension (VARC)", "24", 40), ("Data Interpretation and Logical Reasoning (DILR)", "22", 40),
           ("Quantitative Aptitude (QA)", "22", 40)]
    xat = [("Verbal Ability and Logical Reasoning", "26"), ("Decision Making", "21"), ("Quantitative Aptitude and Data Interpretation", "28"),
           ("General Knowledge", "20")]
    snap = [("General English", "10"), ("Analytical and Logical Reasoning", "20"),
            ("Quantitative, Data Interpretation and Data Sufficiency", "20"), ("Ethics, Morality and Values", "10")]
    rows = [dict(exam_id="MBA-EX-CAT", section=s, questions=q, minutes=m, source_url=CAT_RELEASE) for s, q, m in cat]
    rows += [dict(exam_id="MBA-EX-XAT", section=s, questions=q, source_url=XAT_SITE) for s, q in xat]
    rows += [dict(exam_id="MBA-EX-SNAP", section=s, questions=q, source_url=SNAP_SITE + "/snap-exam-syllabus") for s, q in snap]
    write("mba_exam_sections.csv", "exam_id,section,questions,minutes,notes,source_url,source_type,retrieved_on,verified,verified_by",
          [{**r, **CHECK} for r in rows])


INSTITUTES = [("IIMA", "Indian Institute of Management Ahmedabad", "IIM", "Ahmedabad", "https://www.iima.ac.in", IIMA),
              ("IIMC", "Indian Institute of Management Calcutta", "IIM", "Kolkata", "https://www.iimcal.ac.in", IIMC),
              ("IIMI", "Indian Institute of Management Indore", "IIM", "Indore", "https://www.iimidr.ac.in", IIMI),
              ("IIML", "Indian Institute of Management Lucknow", "IIM", "Lucknow", "https://www.iiml.ac.in", IIML),
              ("XLRI", "XLRI Xavier School of Management", "B-school", "Jamshedpur", "https://www.xlri.ac.in", XLRI),
              ("FMS", "Faculty of Management Studies, University of Delhi", "University department", "New Delhi", "https://fms.edu", FMS),
              ("ISB", "Indian School of Business", "B-school", "Hyderabad and Mohali", "https://www.isb.edu", ISB)]


def institutes():
    write("mba_institutions.csv", "id,name,type,city,official_url,source_url,source_type,retrieved_on,verified,verified_by",
          [{"id": f"MBA-IN-{k}", "name": n, "type": t, "city": c, "official_url": u, "source_url": s, **CHECK}
           for k, n, t, c, u, s in INSTITUTES])


def programmes():
    def p(key, name, degree, months, exam, work, selection, deadline, fees, url, source):
        return {"id": f"MBA-PG-{key}", "institution_id": f"MBA-IN-{key}", "programme_name": name, "degree": degree,
                "duration_months": months, "exams_accepted": exam, "work_ex_policy": work, "selection_process": selection,
                "application_deadline": deadline, "fees": fees, "official_url": url, "source_url": source, **CHECK}
    rows = [
        p("IIMA", "Post Graduate Programme (PGP) 2027-29", "MBA", 24, "MBA-EX-CAT", "Not required; 12 to 36 months earns rating points",
          "CAT cut-offs and composite score (65% CAT, 35% academics, work and diversity), then writing test and interview",
          "2026-09-22", "", "https://www.iima.ac.in", IIMA),
        p("IIMC", "MBA 2027-29", "MBA", 24, "MBA-EX-CAT", "Not required; earns up to 8 of 100 final points",
          "CAT minimums, shortlist on CAT and Class 10/12, then writing test and interview", "", "", "https://www.iimcal.ac.in", IIMC),
        p("IIMI", "Post Graduate Programme (PGP) 2027-29", "MBA", 24, "MBA-EX-CAT", "Not required; earns up to 3 composite points",
          "CAT minimums, composite score shortlist, then personal interview", "2026-09-22",
          "Rs 24,11,800 for two years (resident Indians)", "https://www.iimidr.ac.in", IIMI_FEES),
        p("IIML", "Post Graduate Programme (PGP)", "MBA", 24, "MBA-EX-CAT", "Not required; relevant work experience is considered",
          "CAT shortlist, then writing test and interview (the page read still describes the 2026-28 batch)", "", "",
          "https://www.iiml.ac.in", IIML),
        p("XLRI", "PGDM (Business Management / HRM)", "PGDM", 24, "MBA-EX-XAT", "",
          "XAT, shortlist by third week of January 2027, interviews February to March 2027", "2026-12-06",
          "About Rs 15.25 lakh a year, hostel and mess extra (confirm per programme)", "https://www.xlri.ac.in", XLRI),
        p("FMS", "MBA Full Time 2027-29", "MBA", 24, "MBA-EX-CAT", "",
          "Weighted CAT 50%, Class 10 and 12 20%, purpose discussion 10%, extempore 5%, interview 15%", "",
          "About Rs 65,075 per semester; application fee Rs 1000", "https://fms.edu", FMS),
        p("ISB", "Post Graduate Programme in Management (PGP), class of 2028", "PGP", 12, "MBA-EX-GMAT", "At least 24 months of full-time work",
          "GMAT or GRE, application, interview. Rounds: 20 Sep 2026, 6 Dec 2026, 17 Jan 2027", "2027-01-17",
          "Rs 34,48,000 plus GST (2027-28, indicative)", "https://www.isb.edu", ISB),
    ]
    write("mba_programmes.csv", "id,institution_id,programme_name,degree,duration_months,exams_accepted,work_ex_policy,"
          "selection_process,application_deadline,fees,official_url,source_url,source_type,retrieved_on,verified,verified_by", rows)


# programme -> category -> (overall, VARC, DILR, QA): minimum CAT 2026 percentiles to be considered, as published
CUTOFFS = {
    "IIMA": (IIMA, {"GEN": (95, 85, 85, 85), "EWS": (95, 85, 85, 85), "NC-OBC": (90, 80, 80, 80), "SC": (85, 75, 75, 75), "ST": (75, 65, 65, 65)}),
    "IIMC": (IIMC, {"GEN": (85, 80, 80, 75), "EWS": (75, 70, 65, 65), "NC-OBC": (75, 70, 65, 65), "SC": (70, 65, 60, 60), "ST": (65, 55, 55, 55)}),
    "IIMI": (IIMI, {"GEN": (90, 80, 80, 80), "EWS": (90, 80, 80, 80), "NC-OBC": (80, 70, 70, 70), "SC": (60, 55, 55, 55), "ST": (45, 40, 40, 40)}),
}


def cutoffs():
    rows = []
    for key, (source, by_category) in CUTOFFS.items():
        for category, values in by_category.items():
            for kind, value in zip(("percentile", "percentile_VARC", "percentile_DILR", "percentile_QA"), values):
                rows.append({"programme_id": f"MBA-PG-{key}", "year": 2026, "category": category, "stage": "minimum_to_be_considered",
                             "cutoff_value": float(value), "cutoff_type": kind, "source_url": source, **CHECK})
    write("mba_admission_stats.csv", "programme_id,year,category,stage,cutoff_value,cutoff_type,source_url,source_type,retrieved_on,verified,verified_by", rows)


def resources():
    rows = [
        # Official exam portals & bulletins
        ("CAT official website", CAT_SITE, "IIMs", "Official site", "MBA-EX-CAT"),
        ("CAT 2026 information bulletin", CAT_BULLETIN, "IIMs", "Official bulletin", "MBA-EX-CAT"),
        ("XAT official website", XAT_SITE, "XLRI", "Official site", "MBA-EX-XAT"),
        ("XAT 2027 bulletin (has links to past papers)", XAT_BULLETIN, "XLRI", "Official bulletin", "MBA-EX-XAT"),
        ("SNAP official website", SNAP_SITE, "Symbiosis", "Official site", "MBA-EX-SNAP"),
        ("Statistics and Probability", "https://www.khanacademy.org/math/statistics-probability", "Khan Academy", "Video course", "MBA-EX-CAT;MBA-EX-GMAT"),
        ("CAT 2026 official media release (pattern and candidates)", CAT_RELEASE, "IIMs", "Official release", "MBA-EX-CAT"),
        ("SNAP official exam syllabus", SNAP_SITE + "/snap-exam-syllabus", "Symbiosis", "Official syllabus", "MBA-EX-SNAP"),
        ("GMAT official website", "https://www.mba.com", "GMAC", "Official site", "MBA-EX-GMAT"),
        ("GMAT Focus score scale", "https://www.mba.com/exams-and-exam-prep/gmat-exam/gmat-focus-evolving-score-scale/amp", "GMAC", "Official guide", "MBA-EX-GMAT"),
        # Quantitative Aptitude (QA) & Data Interpretation / Logical Reasoning (DILR)
        ("NCERT Mathematics textbooks, Classes 6-10 (Arithmetic & Geometry base)", "https://ncert.nic.in/textbook.php", "NCERT", "QA · Textbook", "MBA-EX-CAT;MBA-EX-XAT;MBA-EX-SNAP"),
        ("Arithmetic (percentages, ratios, rates and number properties)", "https://www.khanacademy.org/math/arithmetic", "Khan Academy", "QA · Video course", "MBA-EX-CAT;MBA-EX-XAT;MBA-EX-SNAP;MBA-EX-GMAT"),
        ("Algebra (equations, inequalities, functions and progressions)", "https://www.khanacademy.org/math/algebra", "Khan Academy", "QA · Video course", "MBA-EX-CAT;MBA-EX-XAT;MBA-EX-SNAP;MBA-EX-GMAT"),
        ("Geometry and mensuration (triangles, circles and coordinate geometry)", "https://www.khanacademy.org/math/geometry", "Khan Academy", "QA · Video course", "MBA-EX-CAT;MBA-EX-XAT;MBA-EX-SNAP"),
        ("Counting, permutations, combinations and sets (Precalculus)", "https://www.khanacademy.org/math/precalculus", "Khan Academy", "QA · Video course", "MBA-EX-CAT;MBA-EX-XAT;MBA-EX-GMAT"),
        ("OpenIntro Statistics (distributions, charts and inference)", "https://www.openintro.org/book/os/", "OpenIntro", "DILR · Textbook", "MBA-EX-CAT;MBA-EX-XAT;MBA-EX-GMAT"),
        ("Probability and Statistics – Prof. S. Kumar, IIT Kharagpur", "https://www.youtube.com/playlist?list=PLbMVogVj5nJQrzbAweTVvnH6-vG5A4aN5", "NPTEL", "QA & DILR · Lectures", "MBA-EX-CAT;MBA-EX-GMAT"),
        # Verbal Ability & Reading Comprehension (VARC)
        ("Grammar and usage foundations (sentence correction & syntax)", "https://www.khanacademy.org/humanities/grammar", "Khan Academy", "VARC · Video course", "MBA-EX-CAT;MBA-EX-XAT;MBA-EX-SNAP;MBA-EX-GMAT"),
        ("Aeon Essays (daily long-form reading comprehension practice)", "https://aeon.co/essays", "Aeon", "VARC · Reading", "MBA-EX-CAT;MBA-EX-XAT;MBA-EX-GMAT"),
        ("Stanford Encyclopedia of Philosophy (dense argument & inference reading)", "https://plato.stanford.edu/", "Stanford University", "VARC · Reading", "MBA-EX-CAT;MBA-EX-XAT;MBA-EX-GMAT"),
        # Decision Making, Ethics & General Knowledge (XAT / SNAP / WAT-PI)
        ("Moral Thinking: An Introduction to Values and Ethics – IIT Kanpur", "https://onlinecourses.nptel.ac.in/noc23_hs89/preview", "NPTEL / IIT Kanpur", "Decision Making · Course", "MBA-EX-XAT;MBA-EX-SNAP"),
        ("Economic Survey and Union Budget documents (economy & policy GK)", "https://www.indiabudget.gov.in/", "Ministry of Finance", "GK & WAT · Portal", "MBA-EX-XAT;MBA-EX-CAT"),
        ("PRS Legislative Research bill and policy summaries", "https://prsindia.org/", "PRS Legislative Research", "GK & WAT · Portal", "MBA-EX-XAT;MBA-EX-CAT"),
        ("Press Information Bureau policy releases", "https://pib.gov.in/", "Government of India", "GK & WAT · Portal", "MBA-EX-XAT"),
        # Written Ability Test (WAT) & Personal Interview (PI)
        ("Business Fundamentals for Entrepreneurs (Operations) – IIT Bombay", "https://onlinecourses.nptel.ac.in/noc24_mg67/preview", "NPTEL / IIT Bombay", "WAT & PI · Course", "MBA-EX-CAT;MBA-EX-XAT"),
        ("Indian Economy: Some Contemporary Perspectives – IIT Kanpur", "https://onlinecourses.nptel.ac.in/noc25_ec04/preview", "NPTEL / IIT Kanpur", "WAT & PI · Course", "MBA-EX-CAT;MBA-EX-XAT"),
        ("Case Study Library & Business Teardowns", "https://www.theproductfolks.com/product-management-case-studies", "The Product Folks", "WAT & PI · Case studies", "MBA-EX-CAT;MBA-EX-XAT"),
        ("Y Combinator Startup Library (unit economics, GTM and business metrics)", "https://www.ycombinator.com/library", "Y Combinator", "WAT & PI · Reading", "MBA-EX-CAT;MBA-EX-XAT;MBA-EX-GMAT"),
    ]
    write("mba_resources.csv", "id,title,url,provider,type,exam_ids,free",
          [{"id": f"MBA-R{i:02d}", "title": t, "url": u, "provider": p, "type": k, "exam_ids": e, "free": "TRUE"}
           for i, (t, u, p, k, e) in enumerate(rows, 1)])


if __name__ == "__main__":
    for step in (exams, cycles, sections, institutes, programmes, cutoffs, resources):
        step()
    print("MBA fact tables written to", OUT)
