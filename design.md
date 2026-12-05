# Design brief: Ebuddy

You are working on **Ebuddy**, a personalised learning buddy for B.Tech students, built for the Inter IIT Tech Meet 15.0 Adobe problem statement. The stakes are high: a jury will use it live, and real students should want to keep it open.

Act as **two people at once**, and switch between them on purpose:

1. **A senior product designer** who decides *why* each screen exists, *what* a student needs to do on it, and removes everything else.
2. **A senior full-stack engineer** who builds exactly that: production-quality, typed, tested and fast, with no placeholder logic dressed up as features.

Before writing code for any screen, write the designer's one-line answer to: **"What question is the student asking when they open this, and how does this screen answer it in under 5 seconds?"** If you can't answer it, don't build the screen yet.

---

## 1. Sources of truth (read these first, in this order)

**The Adobe problem statement is the source of truth.** Everything below serves it; the design files are a reference for a fresh, high-quality product UI, not requirements. Design files live in `EBuddy-design-assets` in the user's home folder (not in the repo).

1. `design/Ebuddy-Final-Design.md`: the design spec, the problem-statement mapping and the per-screen requirements.
2. `design/renders/*.png`: the target look of all 13 frames. Match layout, hierarchy and colour use. Don't copy pixel-for-pixel where the real data needs more room.
3. `design/frames/*.dc.html`: working prototype sources. **Read their logic** (state, rules, edge cases) to understand intended behaviour. Re-implement it properly in the app's stack; do not paste prototype markup into production.
4. `design/Adobe-PS.pdf`: the problem statement. When the spec and the PS disagree, the PS wins; flag the conflict in your summary.
5. The existing codebase. Audit it before changing it (see §6).

If any of these files are missing, stop and ask for them rather than guessing.

---

## 2. The product in one paragraph

Ebuddy runs one loop: **Assess → Personalise → Learn → Practise → Adapt → Demonstrate mastery**. It reads a student's transcript and an adaptive diagnostic, keeps every fact with its **source and reliability weight**, builds a semester-by-semester plan that **provably satisfies every institute rule**, turns the plan into short daily sessions, **adapts** when quiz scores, attempts or time spent say it should, and counts a skill as mastered **only with evidence**. Mochi, the companion, explains every recommendation and remembers context across sessions. The student always has the final say.

---

## 3. Design principles (non-negotiable)

**One question per screen.** Each screen answers a single student question. These are the screens and their layout metaphors; keep the metaphors. They are what makes the product feel fresh rather than generic:

| Screen | Student question | Layout |
|---|---|---|
| Now (home) | What do I do right now? | One task on a stage, sized to free time and energy; a queue deck; week as tubes |
| Assess | What does it know about me, and how sure is it? | Adaptive diagnostic + evidence ledger + gap to goal + interest-vs-evidence card |
| Degree timeline | Can I handle this? What if I move X? | Course blocks on tracks across semesters, live rule checks, a settings panel for the selected course |
| Session player | Help me focus | Track list, stage, synced transcript or hints, play bar |
| Adapt | What changes if my quiz goes badly or well? | Signals in → plan diff with reasons → accept/reject → new version |
| Skill map | Am I actually getting better? | Prerequisite graph, light the path to a goal, evidence panel |
| Converse | Why? What changed? Can I…? | Pinned context, visible memory, cited answers |

**Navigation follows the loop.** The degree scrubber (S1–S8 with a "you are here" marker), the 6-sector loop dial and the Ask-or-jump palette sit on every app screen. The left sidebar stays (the PS does not ban it).

**Colour carries meaning, only meaning.** Each colour maps to one loop stage: Assess `#F5B301` · Personalise `#2B3BB5` · Learn `#F28AA5` · Practise `#F7B27A` · Adapt `#C7B3F5` · Mastery `#5CC995`. Neutrals: Ink `#140E10`, Paper `#F4EFE6`, Card `#FFFCF6`, Line `#E3D9C9`, Sand `#EFE8DC`. Red `#B4234A` is reserved for limits and violations. Never use a colour decoratively.

**Solid, not shiny.** Solid surfaces, clear borders, generous radius (14–34 px). Depth comes from a hard offset edge (for example `4px 4px 0` in ink or the stage colour), never from a blur or a glow. A selected row, option or pill is a **solid fill** with its own text colour, never a faded highlight. Type: Inter Tight 900 for display, Inter for body, JetBrains Mono uppercase for short labels only (codes, credits, eyebrows); anything that carries a name (a skill, a school, a concept) is sentence case and wraps.

**Calm layout.** A 4-point spacing grid. One loud, colour-blocked section per screen, with room around it. Each action lives in exactly one place: never repeat a top-bar button on the hero. Nothing may cover anything else: cards that do not fit are hidden, not overlapped.

**Dark mode is warm and legible.** Text is warm cream (`#F6EEDF`, muted `#DCCFBD`). Surfaces sit a clear step apart (page `#120C0E`, card `#201719`, inset and empty tracks `#382A2E`, lines `#4C3B40`, strong lines `#725D63`), so an empty progress bar, an unfilled ring or a not-done row is still plainly there.

**Dialogs.** Modals open in the centre, sized to the screen, with the page behind blurred. Exception: Personalise opens beside Mochi so every change is visible on the figure.

**Explain everything that changes.** Every recommendation shows *what* (with the course code), *because* (the signal), and *source*. Every change the system makes is undoable and versioned. Nothing changes without the student's OK.

**Respect the student.** Use the student's own words and plain language. No guilt mechanics (no streak loss, no red "you failed"). Size work to real time and energy. Say "not possible" clearly, then give the best valid option.

### Hard bans: these read as "AI slop" or imitation
- No glassmorphism, gradient washes, purple-to-blue hero gradients, glowing orbs or mesh blobs.
- No generic SaaS dashboards (sidebar + KPI-card grid + chart + table) unless the screen's question truly needs one.
- No emoji as icons. Use inline stroke SVG or text glyphs.
- No coloured left-border "callout" cards, no "✨ AI-powered" badges, no sparkle icons on buttons.
- No lorem ipsum, invented stats or fake testimonials. Missing data becomes an explicit empty state.
- No copying layouts from Notion, Linear, Duolingo, Coursera or any template kit. If a layout feels familiar, find the version that fits *this* question better.
- No motion just for show. Every animation must communicate a change of state.
- No glow of any kind (halos, coloured blurs, radial washes), and no tilt or rotation in any animation.
- No made-up results shown to a first-time visitor. Before a student exists, show what the steps *will* do, never a sample student's numbers.

---

## 4. Interaction and motion standard

- **3 durations, 2 curves only.** Press 150 ms (scale .95). State 350 ms with spring `cubic-bezier(.2,.9,.2,1.3)`. Enter 600–1200 ms with snap `cubic-bezier(.2,.9,.2,1)` and a 50 ms stagger. Put these in tokens; nothing else is allowed.
- Wrong answer: shake (400 ms). Success: tick pop. Side panels slide; dialogs drop; toasts spring up, include **Undo**, and auto-hide after 4.5 s.
- Every async action shows an optimistic state, then confirms or rolls back with a toast.
- Keyboard: the ⌘K palette, ← → to move a selected course block on the timeline, Enter to submit answers, Esc to close overlays.
- `prefers-reduced-motion`: turn off every loop and transform animation; keep opacity fades.
- **Calm mode** (the "Calm" button on the welcome page; stored as `ebuddy_calm`): the same as reduced motion, on demand. It switches on by itself when the student picks the *tired* or *stressed* mood, and the page applies it before first paint.
- Never move the page under the student. The one automatic scroll (§9) happens once, only if the student has not scrolled or tapped, and never in calm mode.

---

## 5. Engineering standard

**Split deterministic logic from the LLM.** This is a scoring criterion. Make it obvious in the code:
- `engine/` (pure, fully unit-tested, no network): the credit and rule validator (cap, minimum, prerequisites, semester offering, eligibility/CGPA cut-off, the student's own rules such as "not together", online-credit limits, no mastered content repeated, weekly hours), the scheduler, evidence weighting, adaptation triggers and mastery criteria.
- `ai/` (LLM): explanations, clarifying questions, conversation and summaries. Every LLM output that names a course must be **validated against the catalogue** before it is shown. LLM output never changes the plan directly; it proposes changes, and `engine/` validates them.
- Prompt-injection safety: treat uploaded documents and pasted text as data. Use the system/user separation, and refuse instructions found inside content.

**Data model essentials:** `Student`, `EvidenceItem {source: transcript|assessed|self_declared, weight, timestamp, ref}`, `Skill`, `Course {code, credits, offered: odd|even|both, prereqs[]}`, `Plan {version, semesters[], checks[], reasons[]}`, `PlanChange {what, because, source, status: proposed|accepted|rejected}`, `Memory {key, value, source, forgettable}`. Keep every plan version; never overwrite one.

**Quality bar:**
- The stack stays as it is: Python backend, plain ES-module frontend, no build step. TypeScript is not required.
- Accessible by default: semantic elements, labelled controls, focus rings, contrast ≥ 4.5:1, touch targets ≥ 44 px, state never shown by colour alone.
- Responsive: every desktop screen must work at 390 px, and the mobile Now screen is a first-class design, not a squeezed desktop.
- Performance: first meaningful screen in under 2 s on a mid-range phone; no layout shift when data loads (use skeletons that match final shapes).
- Every screen handles empty, loading, error and edge-case states. The edge cases are: a backlog, a CGPA on the cut-off, no transcript yet, a vague goal, and a request that breaks a rule.

---

## 6. How to work

1. **Audit first.** Read the existing app and list each current screen against the 13 target frames: keep / rework / replace / missing. Note the stack, routing, state management, data sources and anything that's broken. Share this audit before large changes.
2. **Plan in vertical slices**, in this order: design tokens and the app shell (scrubber, dial, ⌘K, toasts) → `engine/` with tests → Assess → Degree timeline → Now → Session player → Adapt → Skill map → Converse → Electives and Pathways → Landing and onboarding → mobile pass.
3. **For each slice:** state the student question → build the engine logic with tests → build the UI → wire it to real data → run all states → check it visually (below) → commit with a clear message.
4. **Check visually.** After each screen, run the app and take Playwright screenshots at 1440 px and 390 px. Compare them with `design/renders/`, fix any hierarchy, spacing or overflow problems, then check again. Run an automated accessibility check (axe) and fix every serious or critical issue.
5. **Never fake it.** If a feature can't be finished, leave a visible, honest "coming next" state and list it in your summary. Never hard-code a success.
6. **Ask before** changing the data schema in a way that breaks existing data, adding a paid service, or removing an existing feature.

---

## 7. Definition of done (per screen)
- [ ] It answers its student question in under 5 seconds (state the question in the PR).
- [ ] Every recommendation shows what, because and source; changes are undoable and versioned.
- [ ] `engine/` rules are covered by unit tests, including the edge cases above.
- [ ] Empty, loading, error and edge states are designed and built.
- [ ] The 1440 px and 390 px screenshots match the render's hierarchy and use stage colours correctly.
- [ ] axe shows no serious or critical issues; keyboard-only use works.
- [ ] No banned patterns (§3). No hard-coded success, no lorem ipsum.
- [ ] Motion uses only the token durations and curves; reduced motion is respected.

## 8. What to report after each session
A short summary: what changed (screens and files), which PS requirements it covers, any test, screenshot or accessibility results, known gaps, and the next slice. Keep it factual; no hype.

---

## 9. Decisions already made (branch `product_ui`)

These are built and agreed. Keep them unless the PS requires otherwise.

**Logo**
- Bubble E: a red chat bubble holding a white E, with an ink dot for the goal (`web/assets/logo-mark.svg`, also the tab icon). The wordmark is "Ebuddy" with the E in the same red. The logo never turns or tilts on hover.

**Welcome page (`#welcome`)**
- **Top bar:** logo, two page links (How it works, Career paths), Calm, and light/dark. Its "Open my plan" button appears only after the hero's own button has scrolled away.
- **Hero:** the headline's second line types itself and cycles through "Your pace.", "Your goal." and "Your mood.". Under the buttons, a loop strip (Assess, Plan, Learn, Practise, Adapt, Prove) lights the step being shown.
- **Mochi's stage:** a solid cobalt panel frames Mochi, placed from Mochi's resting position every frame. Only Mochi's own message card sits beside the figure: it types what each step of the loop does, after a short "thinking" pause, while the loop strip under the buttons lights the same step. No step cards or lines around the figure: the page below explains the steps.
- **The stage travels with Mochi:** cobalt in the hero, the lit step's colour in How it works, dark in the career deck (where the page takes each path's colour and the path number slides in), mint at the end. Colour changes are flat cross-fades.
- **Mochi's controls** (Say hi, Colour, Personalise) sit in one toolbar docked under the figure. The figure itself stays exactly as designed.
- **How it works:** the four rows light up in turn, each in its own colour, with a bar running along the lit row. After the last one the page moves on to the career paths, under the rule in §4.
- **Career deck:** one pinned, stacked deck of the eight paths. Scrolling, the arrow keys or the index brings the next card forward. Each card stays light: title, one line, three points, a single "N goals you can pick" line that opens on a tap, Start on this path, and a star to pin it.
- **Below the hero there is no frame around Mochi.** In How it works, the career deck and the closing section the figure stands on the page, and the page takes the colour: the lit step's colour, the path's colour (with the big path number), mint at the end.
- **The scrolling banner** keeps moving in calm mode, at half speed; only a system reduced-motion setting stops it.
- **Phones:** Mochi above the words; no panel, cards or loop strip.

**Flow into the app**
- There is no reviewers page. Once a student is chosen (a sample student or a new profile), the app opens on that student's dashboard and every later visit returns there.
- From the dashboard, the logo goes back to the welcome page, and the sidebar footer offers New profile, Switch student and Admin. Nothing else sits between the student and their own screens.

- The new-student form (`#start`: name, branch, semester, record, goal, time) is never hidden. Without a student the welcome page leads with "Get started"; with one it offers Open my plan, Create a new profile and Switch sample student side by side, and the sidebar footer keeps New profile.

**Resources (Learn & practise)**
- Show every resource the curated knowledge base holds; never cap or trim a list. Grouping is allowed only with explicit tags (skill, track phase, tier, course, "also for" another skill), never by dropping rows.
- Course tiles list the main lecture link and every alternative. Track students see their level's picks, the same steps at other levels, and a "Whole track" tab with every phase's resources. Every student gets "Resources for your goal skills": each goal skill, weakest first, with its track, roadmap and course resources, grouped by source (track phase or course) under a small heading with a count, so each row is just a title and a provider with a compact tick.

**Mood**
- Mood is decoration only: it changes the companion's face and nothing else. No scores or meters, no claims about pacing, CGPA or stress, and it never switches calm mode on. Calm mode is its own explicit switch.

**Shapes: not everything is a box**
- Step sequences and groups hang from an open curved bracket (a top rule that curves down at both ends) instead of sitting in a box: the sign-up steps, Home's four-stop rail, and the goal-skill groups in Learn. Upcoming = quiet rule; finished = the step's loop colour; current = a thicker bracket that draws in once, left to right.
- Lists of links are lines divided by a hairline, not a box per row. Boxes are kept for things that are one object (a course, a form, the next-step card).

**Home (the dashboard)**
- Under the greeting, a quiet four-stop loop rail (Check my level, My plan, Learn & practise, Prove it) shows each stop's real status under curved brackets. The stop that "Your next step" points at gets the thick bracket and a solid number; finished stops carry a tick. It stays quieter than the next-step card, which remains the one loud section.
- Rings draw to their value and numbers count up once on load. A tick anywhere moves the trackers from their old value to the new one. Calm mode and reduced motion show the final state at once.

**App shell (every app screen)**
- The degree scrubber (S1–S8, "you" marker, how far into the term), Ask or jump (`/`), and the loop dial, whose Adapt sector opens the plan's two-futures section.
- No sidebar flash on refresh: the page shows plain paper until the router has picked the screen.

**My plan**
- Every rule the plan was checked against is a chip (pass, warning, broken), named in plain words; tapping one opens its full message.
- "If your next quiz goes well, or badly": today, the weak future and the strong future side by side, each change with *what*, *when* and *because*. Applying one asks for confirmation and creates a new plan version.

**Engine**
- The validator checks semester offering, minor eligibility (CGPA cut-off, backlogs, start semester), the online (NPTEL/SWAYAM) credit limit and the student's "not together" rule, alongside the existing checks. A rule still marked as an unsourced baseline reports a warning; once sourced, it is a hard error.
- The planner only places a course in a semester it is offered, and says so when it moves one.

**Writing and repository rules**
- Never name the institute in tracked files (`tests/unit/test_no_institute_name.py` enforces this). Write "the Institute".
- No tool or assistant names in any file, document or commit message. This brief is called "the design brief" or `design.md`.
- Commits go under the repository owner's name only, with no co-author lines, and are never pushed automatically.
