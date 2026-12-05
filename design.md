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

**Solid, not shiny.** Solid surfaces, clear borders, generous radius (14–34 px). Type: Inter Tight 900 for display, Inter for body, JetBrains Mono uppercase for labels.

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

---

## 4. Interaction and motion standard

- **3 durations, 2 curves only.** Press 150 ms (scale .95). State 350 ms with spring `cubic-bezier(.2,.9,.2,1.3)`. Enter 600–1200 ms with snap `cubic-bezier(.2,.9,.2,1)` and a 50 ms stagger. Put these in tokens; nothing else is allowed.
- Wrong answer: shake (400 ms). Success: tick pop. Side panels slide; dialogs drop; toasts spring up, include **Undo**, and auto-hide after 4.5 s.
- Every async action shows an optimistic state, then confirms or rolls back with a toast.
- Keyboard: the ⌘K palette, ← → to move a selected course block on the timeline, Enter to submit answers, Esc to close overlays.
- `prefers-reduced-motion`: turn off every loop and transform animation; keep opacity fades.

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
