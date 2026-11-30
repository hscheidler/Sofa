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
| 1c/1e: define what done means — design, criteria, acceptance tests before code changes | [define-done](define-done/SKILL.md) |
| 1f before implement: find tasks the same change could solve | [related-tasks](related-tasks/SKILL.md) |
| 1f before implement: the current tests must be able to catch a wrong change here (sensor) | [protect-tests](protect-tests/SKILL.md) |
| 1f: implementation in the target code base | [implement-chufu](implement-chufu/SKILL.md) |
| 1f after build: one score per done criterion, sensors checked before the change is judged (sensor) | [verify-done](verify-done/SKILL.md) |
| 1j: classify work whose customer value is indirect | [classify-indirect](classify-indirect/SKILL.md) |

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
- **`verify-quality` predicts the review, it does not repeat it.** Its score is the probability that
  this change passes `adversarial-review`, read off a checklist of the expectations that decide that
  review — the highest-value subset of `Review Skill Drafts` and `Smell Mapping Skill Drafts`, not all
  of them. The Coordinator judges whether that probability is high enough to open the review at all,
  because a loop-back at review level costs more than one in the implement loop. Gap G2 narrows: no
  risk-based score threshold is needed any more.
- **`check-build` is the project's build with every check enabled**: `./c.sh -c -d -s -a` (clang debug
  with the static analyzer and the address-sanitizer options), then `./b.sh -a -u` (unit tests under
  those options). `define-done`'s crash drill runs the reproduction and the normal paths under the
  same flags, so a change that only stops crashing is still unproven. Fuzz and frontend tests are
  added later.
- **An empty `ready-for-implementation` is not an alarm in this build** (Gap G6): it means the offered
  work is done. The wrong state is a feeding queue that still holds work that could fill it, so
  `priority.yaml` carries `starvation: allowed` with `promote_on_age: never` instead of the unresolved
  rule, and the runner's job is to run the feeding graphs and report why an empty queue stayed empty.
- **The anti-cheating rule is written as sensor integrity**, since "a different model verifies the
  change" cannot be enforced by a model alone: `protect-tests` proves a guard is a guard by
  introducing the wrong change in a scratch copy, checking that a test fails, and reverting it, so
  protection is never a claim; `implement-chufu` refuses to pass a check by editing the check and
  names protected tests as untouchable; `verify-done` checks the sensors before it judges the change
  at all, and reports a sensor that changed as a hard failure with the offending line rather than
  running the change under altered tests.

## Still open

- `generate-refactoring` (the §1j producer), `review-prepare` (the §1f preparer), `bisect-blame`,
  `understand-problem`, `design`, `assess-finding`, `group-updates` have no draft. `define-done`,
  `related-tasks`, `classify-indirect`, and the three steps the MVP binds by name with no draft to
  copy (`protect-tests`, `implement-chufu`, `verify-done`) now have one, so Gap G8's second half is
  closed and the MVP's remaining unbound choice is `verify-quality`'s review subset. Gap G8 in the
  process definition.
- `separate-defects` and `scope-check` reuse `classify-work-items` with different outputs; one skill
  with a mode, or two skills, is undecided. Gap G9.
- The `internal-enhancements` queue that §2a writes into belongs to the Sofa-self project: in this
  single-project build the hand-off is an intentional dead end, not a missing consumer.

