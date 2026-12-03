# Persona Specification: btech_upsc

## 1. Archetype Profile
- **Target Goal:** UPSC Civil Services Examination (CSE) (`GOAL_UPSC_CSE`).
- **Student Profile:** Undergraduate engineering students in Electrical Engineering (`BTECH_EE`) or Metallurgical & Materials Engineering (`BTECH_MM`) at the Institute (Semesters 1–8) targeting Indian Administrative Service (IAS), IPS, IFS, and central civil services.
- **Key Competencies:** GS1 (History, Geography, Society), GS2 (Polity, Governance, IR), GS3 (Economy, Science & Tech, Environment, Security), GS4 (Ethics, Case Studies), CSAT Aptitude, Current Affairs Synthesis, Answer Writing Speed, Essay Craft, and Optional Subject Depth.

## 2. Curricular Trade-Offs & Decisions
- **CGPA & Backlog Protection (R2):** Strict safeguard capping weekly UPSC hours (3 hrs/wk in Sem 1-2, 6 hrs/wk in Sem 3+) if CGPA drops below 6.5 or backlogs occur, presenting departmental core fallback (`GOAL_EE_CORE_POWER` or MM core).
- **Workload & Clash Mitigation (R1, R10):** Pauses optional reading and freezes new static topics during placement drives, end-semester exam windows (14 days before exams), and BTP project viva milestones.
- **Optional Alignment (R3):** For EE students, Electrical Engineering provides significant course overlap; for MM students, multidisciplinary humanities/management optionals are evaluated with early lock-in by Sem 5-6.
- **Attempt Horizon (R7, R8):** First realistic attempt is scheduled in Semester 8 or post-graduation based on mock benchmark scores and static syllabus completion metrics.
- **Curriculum Track Resolution:** Resolved from admission year: students admitted in 2025-26 or later follow the NEP curriculum; students admitted prior to 2025-26 follow the 2016-17 (pre-NEP) curriculum.

## 3. Draft Status of Requirements and Mastery Defaults
> [!NOTE] Draft Defaults Notice
> All threshold values, levels, and weights in `requirements.yaml` and `mastery.yaml` are **draft defaults** derived from domain skills (`data/raw/higher_studies/upsc/skills.csv`), milestone targets (`data/raw/higher_studies/upsc/milestones.csv`), and `ee_power_core` conventions pending final subject matter expert (SME) validation.

## 4. Known Gaps and Fallbacks
- Verified cutoffs use official CSE-2025 data; earlier cycle scores remain unconfirmed.
- Degree proof submission timing is subject to CSE-2027 notification verification.
- Placement CGPA cutoff in `facts.csv` (F22) is not confirmed (`verified: FALSE`), outputting 'not confirmed yet'.
- **Upstream Data Issue (`ISSUE_MME_CURR_03`):** Duplicate course codes `ML4L001`–`ML4L003` exist in the upstream the Institute curriculum tables (where Sem VII core courses share identical codes with three Metallurgical electives). In accordance with data governance policies, this is cataloged in `data/seed/kb/data_issue.csv` and left as-is as an upstream institutional data issue pending department clarification.


