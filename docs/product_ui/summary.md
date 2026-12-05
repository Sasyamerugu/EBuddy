# Product UI branch: summary of work

Branch: `product_ui` (not merged, not pushed). Author of every commit: shirii8.
Source of truth: the Adobe problem statement (PS). The design brief (`design.md`) asks for a fresh, professional product UI; where it and the PS differ, the PS wins.

This document lists what changed, why, how it maps to the PS evaluation, how it was checked, and what is still open.

---

## 1. Commits on this branch

| Commit | What it does |
|---|---|
| `3f4f4ec` | Softer Mochi companion; personalised welcome page on paper cards |
| `9b2f90b` | One design layer for every app screen: six loop-stage colours, Inter Tight / Inter / JetBrains Mono |
| `a14c903` | Colour-blocked screen headers; degree scrubber, "Ask or jump" palette and the loop dial |
| `b5580ec` | Calmer pass: career deck on the welcome page, centred modals, layered surfaces |
| `1283384` | Landing: one place for each action, calm mode, solid surfaces (no glow), no sidebar flash on refresh |
| `644a8e2` | My plan: rule checks always visible; "If your next quiz goes well, or badly" (two futures) |
| (this commit) | Validator: semester offering, minor eligibility, online (NPTEL / SWAYAM) credit limit, the student's "not together" rule. Planner respects odd / even semesters. MME offering data corrected. 20 new tests |

In total the branch changes about 60 files against `main`.

---

## 2. Design rules applied everywhere

These rules come from design reviews during the work. Each one has a reason.

| Rule | Reason |
|---|---|
| **Colour means a loop stage, nothing else.** Assess saffron `#F5B301`, Personalise cobalt `#2B3BB5`, Learn pink `#F28AA5`, Practise peach `#F7B27A`, Adapt lilac `#C7B3F5`, Mastery mint `#5CC995`. Red `#B4234A` only for a broken rule. | A student learns once what each colour means and can read every screen with it. |
| **Solid, not shiny.** No glow, no blurred shadows, no radial washes. Depth is a hard offset edge (for example `4px 4px 0` in ink or the stage colour). | A blur suggests "this might be special". A hard edge shows exactly where a surface is and that it can be pressed. |
| **Selected = solid fill** with its own text colour (palette rows, switcher, checked options, table rows, quiz answers, mood pills, steps). | A faded highlight is hard to see, especially in dark mode. A solid fill reads at a glance and keeps 4.5:1 contrast. |
| **No tilt or rotation** in any animation; every animation shows a change of state (press, open, fill). Calm mode switches motion off. | Decorative motion felt forced and distracted from the content. |
| **4-point spacing grid**; one loud (colour-blocked) section per screen with room around it. | Screens felt crowded when several sections competed for attention. |
| **Each action lives in one place.** | Repeated buttons made the landing page look unsure of itself. |
| **Dark mode uses warm cream text** (`#F6EEDF`, muted `#DCCFBD`). | Better contrast and a warmer feel than cold greys on near-black. |
| **Modals open in the centre**, sized to the screen, with the page behind blurred. Personalise is the exception: it opens beside Mochi so every change shows on the figure. | The student needs to see what each choice does to the companion. |

All design tokens and overrides live in `web/src/design/loop.css`, loaded last after `style.css`, `theme.css` and `bold.css`.

---

## 3. What changed, by area

### 3.1 Welcome page (`#welcome`, `web/src/screens/landing.js`)

- **Career deck.** The eight career paths are one pinned, stacked deck instead of eight long scroll sections. Scrolling (or the arrow keys, or the index on the left) brings the next card forward; Mochi takes on each path's colours. All the original card content is kept.
- **One place for each action.**
  - Top bar: the logo, **Calm**, and the light / dark toggle.
  - The top bar's **Open my plan** appears only after the hero's own button has scrolled away.
  - **Say hi, Colour, Personalise** sit in a small toolbar docked just under Mochi; it follows the figure, stays above the ticker, and steps aside in the deck.
  - The duplicate "Personalise Mochi" hero button and the decorative sparkle marks are gone.
- **Personalise** opens beside Mochi (a bottom sheet on phones) and blurs the page text, so the student sees each change on the figure.
- **Calm mode** replaces the old "Spin" toggle. It stops Mochi floating and the page animating.
  - It switches on automatically when the student picks the *tired* or *stressed* mood, here or on Home.
  - It is remembered across visits (`localStorage: ebuddy_calm`), and the page applies it before first paint.
  - Code: `web/src/calm.js`.
- **How it works:** the active step is filled in its own loop colour (assess, plan, learn, prove).
- No radial glow behind the stage; ruled paper only. Mochi's own 3D aura is unchanged.

### 3.2 App shell (every app screen)

- **Degree scrubber** in the top bar shows S1 to S8 as done, now (with a "you" marker and how far into the term) and ahead.
- **Ask or jump** (press `/`) jumps to any page or sends the words to the buddy. It also lists *If a quiz goes well or badly*.
- **Loop dial** (bottom right) has the six loop stages, with Mochi as Home. Opening it blurs the page slightly. Its **Adapt** sector now opens the plan's two-futures section (it used to point at Career pathways).
- **Sidebar footer** shows three clear links (New profile, Switch student, Admin) and the data note. There is no reviewers page: once a student is chosen, the app opens on that student's dashboard.
- **No flash on refresh.** The page shows plain paper until the router has picked the screen (with a 4-second failsafe). Before, the router waited up to 1.5 s for skill names, so a refresh showed the empty sidebar and frame first.
- **Dark mode:** amber link colour applies only inside app screens. It had been turning the landing page's "Open my plan" amber on cream.

### 3.3 My plan (`#plan`, `web/src/screens/plan.js`): PS 2.3 and 2.4

- **Rule checks always in view.** Under Overview, every check the plan was validated against is a chip:
  - mint ✓ for passed, saffron ! for a warning, red ✕ for a broken rule;
  - plain names, for example "Prerequisites in order", "Nothing you have mastered repeats", "Semester credit cap", "Offered in that semester", "Kept apart as you asked";
  - tapping a chip opens its full message under Plan details.
  - This replaces the vague "Plan check: All good" card.
- **"If your next quiz goes well, or badly"** answers the PS's *Demonstrating adaptation* section directly.
  - Pick a goal skill and a weak and a strong score. *Today*, *If it goes badly* and *If it goes well* appear side by side.
  - Each change shows **what** (course code and title), **when** (semester) and **because** (first sentence, with the full reason one tap away).
  - Each future also shows the level after the quiz against the goal's target, whether a catch-up block is added, and whether every rule still holds.
  - It is a preview (`POST /api/sim/{id}/compare/quiz`); nothing is saved.
  - **"This happened: update my plan"** asks for confirmation, then records the score as strong evidence and creates a new plan version. Earlier versions are kept.
  - Real example (Ananya, EE, power systems goal): a 28% quiz adds a catch-up block and 2 items; a 92% quiz drops 9 items. Course credits stay at 24 in both, because degree courses never change on one quiz.

### 3.4 Plan engine: PS 2.3 "every plan must satisfy all constraints and be verifiable"

**Validator** (`app/engine/validator.py`) has four new checks. Each reads its rule from the knowledge base:

| Check | What it verifies | Severity |
|---|---|---|
| `semester_offering` | Every course is planned in a semester of the parity it runs in (odd / even, `kb/course_offering.csv`). Courses with no recorded offering are named in the message, not failed. | error |
| `RULE_MINOR_ELIGIBILITY` | Minor courses only from the rule's start semester (V), with CGPA at or above the cut-off (8.00, exact: 7.99 is not eligible) and no active backlog. Applies only when the plan contains a minor course. | warning while the rule is an unsourced baseline; error once it is sourced |
| `RULE_ONLINE_CREDIT_NPTEL` | Credits earned online (online-mode courses, NPTEL / SWAYAM items carrying credit) stay within 12. Open resources used for practice carry no credit and are not counted. | same as above |
| `student_not_together` | Courses the student asked to keep apart are never in the same semester. It reads the same parameter names the planner accepts (`not_together` / `mutually_exclusive`; `courses` / `course_ids` / `pair`). | error (student-stated rules are hard) |

**Planner** (`app/engine/planner.py`): the new check showed that 22 of 75 persona plans put a course in a term it does not run in. The planner now respects terms:
- Electives, breadth, lateral and minor courses are chosen only from those offered that semester.
- A backlog that does not run this term moves to the next semester it runs, and stays labelled as a backlog. In the one-semester view, a note tells the student which semester to clear it in.
- A course whose missing prerequisite does not run this term waits with that prerequisite and is never placed ahead of it.
- Courses moved for this reason say so in their reason text. They no longer claim they were deferred for the credit limit, and the planner no longer fails when no credit limit is set.

**Data fix:** 28 rows in `data/seed/kb/course_offering.csv` (B.Tech MME) disagreed with the verified MME semester table in `programme_requirement.csv`; 20 of them had the wrong odd / even term.
- Cause: `scripts/ingest_mme_curriculum.py` tested `"Sem V" in sem_str`, which also matches Sem VI, VII and VIII, so those courses were filed under Semester V.
- The rows are corrected from the verified curriculum, and the ingest now matches the whole numeral.
- Logged in `data/seed/kb/data_issue.csv` as `ISSUE_OFFERING_MME_SEM` (resolved).
- This matters for the PS Data dimension: "consistent across sources".

---

## 4. PS coverage added by this branch

| PS requirement | Where it now shows |
|---|---|
| 2.3 Plan satisfies every constraint and is verifiable | Rule-check chips on My plan; four new validator checks |
| 2.3 Semester offerings, eligibility rules, "courses not to be taken together" | `semester_offering`, `RULE_MINOR_ELIGIBILITY`, `student_not_together` |
| 2.1 Online credit rules (NPTEL / SWAYAM) | `RULE_ONLINE_CREDIT_NPTEL` |
| 2.4 Adapt to assessment scores; "Demonstrating adaptation": strong vs weak mid-semester quiz | Two-futures section on My plan, reachable from the loop dial and the palette |
| 2.5 Explain why content was recommended and how the plan changed | "Because" on every added or dropped item; full reason on demand; new plan version on apply |
| 2.1 Data consistent across sources and traceable | MME offering rows corrected; issue logged |
| Core loop Assess → Personalise → Learn → Practise → Adapt → Demonstrate mastery | Loop dial and colour-per-stage on every app screen |
| UX: intuitive, engaging, understandable | One action per place, solid states, calm mode, mood-aware pacing, centred dialogs, no sidebar flash |

---

## 5. How it was checked

- **Screenshots** (Playwright, live API data):
  - landing at 1526 × 731 (dark), 1440 × 900 (light) and 390 × 844 (phone): hero, How it works and Personalise;
  - Home, the palette and My plan in dark mode;
  - the rule strip and the two-futures section at 1440 px (light) and 390 px (dark).
- **Persona scan:** all 75 persona plans, in both the one-semester and the full-degree view.
  - Before the planner fix: 22 plans broke the semester-offering rule.
  - After: none. One backlog student's full-degree plan carries a labelled credit-cap warning (Semester 6 at 28 credits once the backlog sits in its proper term).
- **Tests**, run in the app image with the repo mounted (`ebuddy-app:latest`, no network):
  - New: `tests/unit/test_validator_rules.py`, 20 tests (offering in and out of term, unrecorded offering, minor eligibility including the exact cut-off, backlog and early semester, baseline vs sourced severity, online credits including practice resources, not-together in each parameter spelling, inactive rules).
  - `tests/unit`, `tests/conformance`, `tests/test_db_free.py`: **188 passed**. The baseline before this work was 168 passed.
  - Other top-level test files: **179 passed**. 2 fail only for environmental reasons: one needs PostgreSQL, the other runs `git`, which the image does not contain.
  - `tests/unit/test_no_institute_name.py` passes on the host.
- **Two conformance assertions updated** because the behaviour changed on purpose:
  - The backlog student's `EE2L003` (Semester IV, even terms only) is now cleared in Semester VI, the next term it runs, instead of Semester V. In the one-semester view it appears in a note.
  - The goal-pivot check now compares full-degree plans. A Semester IV EE student has no goal-dependent course left that runs in Semester IV: the earlier difference came from an odd-term course placed in an even term.

---

## 6. Known gaps and next steps

1. **Rule data status.** The credit cap, minor eligibility and NPTEL rules are `unsourced_baseline` in `academic_rule.json`, so they report as warnings. Sourcing them from the institute's regulations turns them into hard checks with no code change.
2. **Offerings missing for 4 courses** (`EC6L004`, `ML2L006`, `ML3L011`, `ML3L012`). They are named in the check's message but not checked.
3. **EE Semester IV breadth slot.** No even-term course outside EE has its prerequisites met for an EE student, so the slot stays open. This is a catalogue gap: the institute breadth pool is not listed in the source curriculum.
4. **The Docker image on port 8010 is stale.** It was built before this branch, so it shows old screens. Rebuild it with `docker compose up -d --build app` before a demo.
5. **Home can briefly show content after navigating away** while its data is still loading (pre-existing timing issue, not yet fixed).
6. **Suggested next UI work, in order of PS score impact:**
   - **Check my level:** an evidence list with each fact's source and weight, the gap to the goal, and an interest-vs-evidence card.
   - **My progress:** "completed the course" vs "proved the skill" for every goal skill.
   - **Ask the buddy:** an always-visible bar with goal, constraints, plan version and latest evidence; visible memory; the "not possible, here is the best valid option" reply.
   - **Home:** one clear next task sized to the student's free time.

---

## 7. How to see it

- Fast preview of the frontend from disk: a static server for `web/` that proxies `/api` to the running backend.
- Full system: `docker compose up -d --build`, then open the app.
  - **My plan** shows the rule checks and the two-futures section.
  - The loop dial's **Adapt** sector opens the two-futures section directly.
