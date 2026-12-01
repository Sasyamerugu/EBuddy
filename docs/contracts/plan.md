# Plan & Track Dispatch Contract

## Track-Keyed Builder Registry
`PlanService._build_and_save_plan` dispatches roadmap generation based on `kb.goal.track`:

| `kb.goal.track` | Engine Recorded (`plan.plan.engine`) | Builder |
|---|---|---|
| `core_course` | `generic_planner` | Agent 1 / `Planner` (`app/engine/planner.py`) |
| `mba` | `mba_planner` | `MbaPlanBuilder` (`app/engine/mba_plan_builder.py`) |
| `upsc`, `startup`, `mtech`, `sde_data`, `research` | `generic_planner` | Agent 1 / `Planner` (default fallback for now) |

Agent 1 / `PlanService` remains the sole writer to `plan.plan`, `plan.plan_diff`, and `plan.roadmap_version`. Input fingerprinting, per-`(student_id, goal_id)` versioning, and identical-input short-circuiting (`"unchanged": true`) behave identically across all engines.

## `PlanItem` Extensions for Multi-Track Plans
- `week_start: Optional[int]` / `week_end: Optional[int]`: Relative week range within the preparation horizon (no calendar dates in plans).
- `kb_refs: List[str]`: Real database KB identifiers cited by the item (e.g. `mba_template_phase:<id>`, `MBA-TP*`, `MBA_MBA-Q*`, `MBA-R*`, `MBA-M*`).

## MBA Verbal-Gap Mastery Rule
`MbaPlanBuilder.evaluate_verbal_gap(skill_states)` inspects `SKILL_MBA_VARC` from `MasteryService`:
- **No evidence** (`state is None` or `confidence <= 0.0`): `verbal_gap` status is `"unknown"`, and the plan prepends `"Take the MBA diagnostic"` (citing `MBA_*` exercises from `kb.exercise`) as its first item.
- **Evidence present**: `verbal_gap = True` iff `estimated_level < 60.0` and `confidence >= 0.25`, activating the 45% VARC allocation in `MBAPlannerEngine`.
