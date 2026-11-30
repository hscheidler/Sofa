# Process step skill drafts

These are drafts, not installed skills. Each directory contains a standalone
`SKILL.md` with agent-skills-style metadata. Install only after checking the
target agent's discovery rules.

These skills drive process steps in [Requirements.md](../Requirements.md):
they classify, reproduce, plan, and route one work item at a time. They
assume a work-item store (see Appendix B: Beads) with link types, priorities,
and a status vocabulary; the project's configuration supplies the vocabulary
and bands.

| Step | Skill |
|---|---|
| 1b/1h: separate defects from enhancements; classify, prioritize, estimate | [classify-work-items](classify-work-items/SKILL.md) |
| 1b/1h: identify duplicates | [identify-duplicates](identify-duplicates/SKILL.md) |
| 1c: reproduce the defect (sensor) | [reproduce-defect](reproduce-defect/SKILL.md) |
| 1c/1e: create an implementation plan and generate tasks (guide) | [plan-and-tasks](plan-and-tasks/SKILL.md) |
| 1d step 2, and 1c/1h after reproduce: turn diagnostic gaps into Operations tasks | [diagnostic-improvements](diagnostic-improvements/SKILL.md) |

All skills are single-item: batching and queue draining belong to the
process runner, not to the skill. The runner also appends the shared
[Common Activity Blurbs](../Common%20Activity%20Blurbs/README.md) to every
inferential step; step skills do not restate retrospective, hand-over, or
expert-request blocks.

## Evaluate rather than assume

Run these skills with the models and stores actually used on representative
items with known answers: clear defects, enhancements that are really fixes
to unspecified problems, refactoring requests, near-duplicates that are not
duplicates, ambiguous items, defects that reproduce on one platform only,
reports whose artifacts are needed to reproduce, and defects that do not
reproduce at all. Record wrong categories, wrong link types, invented
likelihoods, missed duplicates, closed-on-guess decisions, tests written from
the observed symptom instead of the contract, missing-information defects
filed as unreproducible without a question for the reporter, task splits that
overlap the same file without a dependency, and criteria no verifier can
check as defects in the skill. Cost, context size, and wall-clock time belong
to the same experiment. See [2c. A/B Experiments for Skill Changes](../Requirements.md).

## Resolved against the process definition

Decisions are recorded in [Process Definition.md](../Process%20Definition.md); the drafts follow
them, the requirements body is not yet changed.

- **Step order: classify → define-done → plan-tasks** in both 1c and 1e. Task criteria derive from
  the issue's criteria and must not contradict them, and `define-done` is where risk-triggered
  acceptance tests get written before implementation. §1c's list is the copy slip. The dependency is
  stated in the process graphs, not in `plan-and-tasks`.
- **`diagnostic-coverage` runs after `reproduce` in 1c and 1h**, and 1d's second step runs the same
  skill rather than re-deriving the improvements. `reproduce` records `diagnostic_gaps[]`; without
  this step they have no consumer. Proposed change to §1c and §1h in the requirements, not yet
  applied.
- **Internal enhancements are not a separate graph.** 1h separates and routes; the enhancement
  graph is 1e running on `internal-enhancements`. The internal variant differs in two points only:
  out of scope may change scope instead of closing, and internal attachments are already safe.

## Still open

- Three steps have no draft, and the drafts README cannot supply them: `define-done` (issue-level
  criteria plus risk-triggered acceptance tests), `related-tasks` (the §1f guide step), and
  `classify-indirect` plus the §1j generator, which must not be `classify-work-items` because
  refactoring's value is indirect — it keeps development from slowing down and reduces later defect
  rate and change risk. Gap G8 in the process definition.
- `separate-defects` and `scope-check` reuse `classify-work-items` with different outputs; one skill
  with a mode, or two skills, is undecided. Gap G9.
- The `internal-enhancements` queue that §2a writes into belongs to the Sofa-self project: in this
  single-project build the hand-off is an intentional dead end, not a missing consumer.

