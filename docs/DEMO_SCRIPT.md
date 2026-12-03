# Demo script (about 5 minutes)

**Setup:** `docker compose up`, open http://localhost:8000/app/#welcome, leave `ADMIN_TOKEN` empty, and press Reset in Admin → System before you record. Switch students with Ctrl+K and type the ID. IDs are from `data/seed/student/student.csv`:
- **A** `SYN_EE_S5_015` (Farhan Sahoo): B.Tech EE, semester 5, CGPA 8.00, SDE goal.
- **B** `SYN_MM_S4_042` (Sahil Mahapatra): B.Tech MME, semester 4, CGPA 8.90, materials research and higher studies goal.
- **C** `SYN_EE_S4_046` (Deepa Behera): B.Tech EE, semester 4, CGPA 7.90, MBA (CAT) goal.

## 0:00-0:20 Opening
- Landing page: eBuddy turns, says hi and changes colour per career path. Say: "One deterministic engine decides every course and verdict; the LLM only explains."

## 0:20-1:40 Student A `SYN_EE_S5_015`, EE, software goal
- **Assess (0:20):** Check my level. Answer three questions, then point out the before/after bars and that one answer alone cannot prove a skill.
- **Personalise (0:45):** My plan. Open the current semester, open "Why?" on one course, then drag the hours slider (What if I had more time?).
- **Learn (1:05):** Learn & practise. Show this semester's resources and the current SDE track phase, then press Mark as done.
- **Practise (1:20):** Answer one graded quick check, which is scored by the server's answer key.

## 1:40-2:40 Student B `SYN_MM_S4_042`, MME, Core to Core research
- **Personalise (1:40):** Core to Core. Pick the Physical metallurgy area. Show its readiness gate and the ranked faculty with the Projects dropdown.
- **Practise (2:00):** Submit a taster task. It shows "waiting for review", and only a mentor's score counts.
- **Demonstrate Mastery (2:20):** My progress. Courses passed and skills proven are listed separately, and each unproven skill shows "To prove it: level 75, now 71".

## 2:40-3:50 Student C `SYN_EE_S4_046`, EE, MBA goal
- **Personalise (2:40):** Core to MBA. Show the route comparison, weeks to the exam and the weekly guidance with CGPA protection in exam weeks. Point at the "unverified" labels.
- **Adapt (3:05):** What if…? Run the strong vs weak quiz side by side, then "Apply this result for real". Show the plan version change and the reason for each item.
- **Ask (3:30):** Ask the buddy "why is this course in my plan?". The answer is grounded in the plan, with an off-topic refusal.

## 3:50-4:50 Admin (60 s)
- **3:50:** Admin → Overview. Show status, counts and "needs attention". Point at the no-token banner.
- **4:00:** Students. Open `SYN_EE_S5_015`, change one score and Save. The banner shows "plan version N → N+1" and what changed.
- **4:15:** Same student, "Try a quiz result (preview)". Compare shows Now, Strong and Weak side by side, and nothing is stored.
- **4:30:** Core reviews. Score the taster task from `SYN_MM_S4_042` (name "Dr. Rao", 80). It leaves the queue and counts for the gate.
- **4:40:** System. Show the log and export CSV, type RESET and reset. The note lists what was undone.

## 4:50-5:00 Close
- Admin → Overview → Open Adminer: the same data is in PostgreSQL, and an edit made there is re-processed within about 2 seconds. "Seed data in `data/seed/`, one command to start, one to reset."

**Notes:** if a step errors, say so and move on. Do not show a live-LLM answer unless `LLM_API_KEY` is set; offline mode uses deterministic text.
