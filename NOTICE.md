# Third-Party Data & MCQ Attribution Notice

This project uses open-licenced and generated multiple-choice questions for the SDE and Data Analyst (DA) step-wise video tests (`data/seed/video_tests/questions.json`):

1. **Curated Open-Licenced Questions (`MIT`)**
   - Publicly accessible programming, SQL, and CS fundamentals items from open-licenced repositories (e.g., Sanfoundry / GeeksforGeeks / open quiz banks) vetted for schema completeness and licence compatibility.
   - Items carry `source_name`, `source_url`, and `licence: "MIT"`.
   - `CC BY-NC` and LinkedIn Skill Assessment items are strictly excluded.

2. **LLM-Generated & Verified Questions (`CC BY 4.0 (Generated)`)**
   - Gap-filling items generated for step sub-topics and verified deterministically (Python/SQL execution checks where applicable, blind LLM consistency checks, or structured self-checks).
   - Items carry `generated: true`, `generation_model`, `generated_at`, `verification_method`, and `licence: "CC BY 4.0 (Generated)"`.

3. **Legacy Data Analyst Bank Items (`legacy project data (origin not recorded)`)**
   - 28 MCQ items (`MCQ_DA_L_*`) imported from the legacy DA question bank (`da/archive/legacy_roadmap/output/quiz/01_question_bank.csv`) after blind verification.
   - Because the original spreadsheet (`Data_Analyst_Questions.xlsx`) did not record external source URLs or licences, these items are explicitly labelled `source_name: "legacy project data (origin not recorded)"` and `licence: "origin not recorded"`.

Source URLs and licences are stored in the seed/database metadata for auditability and are **not** shown to students during quizzes or review.
