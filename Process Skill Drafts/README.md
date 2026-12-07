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
| 1b/1h: route one intake item before deduplication | [route-work-item](route-work-item/SKILL.md) |
| Classify, prioritize, estimate after deduplication | [classify-work-items](classify-work-items/SKILL.md) |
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
process runner, not to the skill.

### Full-factory step drafts — not bound in M1

These steps belong to the full factory: the drafts exist so they can be
written, read and argued about, but M1 binds none of them, runs no scheduled
`refactoring` or `ktlo` producer, and runs no Sofa self-improvement graph
(Gap G8). They need the same harness validation on the Chufu target before any
step activates them.

| Step | Draft | Where |
|---|---|---|
| 1e: find the problem behind the request | [understand-problem](understand-problem/SKILL.md) | `understand-problem` |
| 1e: design the best solution | [design](design/SKILL.md) | `design` |
| 1c/1h: which change introduced a reproduced defect (sensor, after `reproduce`) | [bisect-blame](bisect-blame/SKILL.md) | `bisect-blame` |
| 1j: assess a ktlo finding from a toolchain scan | [assess-finding](assess-finding/SKILL.md) | `assess-finding` |
| 1j: group updates into issues and ordered tasks | [group-updates](group-updates/SKILL.md) | `group-updates` |
| 1j: turn statistics into refactoring issues and tasks | [generate-refactoring](generate-refactoring/SKILL.md) | `generate-refactoring` |
| 1f after build: predict the review verdict at lower cost (sensor) | [review-prediction](review-prediction/SKILL.md) | `verify-quality` |
| 2a: a different model's retrospective of a completed step (sensor) | [observer-retrospective](observer-retrospective/SKILL.md) | `retrospective`/self-improvement | The runner also appends the shared
[Common Activity Blurbs](../Common%20Activity%20Blurbs/README.md) selected for the milestone:
retrospective and hand-over in M1, expert-request from M2. A necessary decision in M1
goes to a manual Beads gate; it does not require the future inbox.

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

Decisions are recorded in [Process Definition.md](../Process%20Definition.md).

- **Step order: classify → define-done → plan-tasks** in both 1c and 1e. Task criteria derive from
  the issue's criteria and must not contradict them, and `define-done` is where risk-triggered
  acceptance tests get written before implementation. The dependency is
  stated in the process graphs, not in `plan-and-tasks`.
- **`diagnostic-coverage` runs after `reproduce` in 1c and 1h**, and 1d's second step runs the same
  skill rather than re-deriving the improvements. `reproduce` records `diagnostic_gaps[]`; without
  this step they have no consumer. Resulting Operations tasks enter implementation.
- **Internal enhancements are not a separate graph.** 1h separates and routes; the enhancement
  graph is 1e running on `internal-enhancements`. The internal variant differs in two points only:
  scope conflicts go to the operator and the internal source skips the external adapter.
  Imported Chufu defects, enhancements and refactors all start with classification and deduplication.
- **`verify-quality` predicts the review, it does not repeat it.** Its score is the probability that
  this change passes `adversarial-review`, read off a checklist of the expectations that decide that
  review — the highest-value subset of `Review Skill Drafts` and `Smell Mapping Skill Drafts`, not all
  of them. M1 uses behavior, test evidence, readability and error handling for this prediction.
  The Coordinator decides whether to open the review; all corrections share one risk-based cap.
- **`check-build`** configures the clang debug build with static analysis and address sanitizer,
  builds the Chufu application, and runs all unit tests using the commands in the M1 profile.
  Those checks run for every task at every risk and severity level — the build with every
  check enabled and the full unfiltered unit-test suite must pass with no new diagnostic — so a
  change that only stops crashing is still unproven. Fuzz and frontend tests are added later.
- **An empty `ready-for-implementation` is not itself an alarm** (Gap G6).
  Check upstream work, rework and Operations before reporting healthy idle. If work is blocked,
  name the blocker; alarm if runnable work stalls. M1 does not promote by age.
- **The anti-cheating rule is written as sensor integrity**, since "a different model verifies the
  change" cannot be enforced by a model alone: `protect-tests` proves a guard is a guard by
  introducing the wrong change in a scratch copy, checking that a test fails, and reverting it, so
  protection is never a claim; `implement-chufu` refuses to pass a check by editing the check and
  names protected tests as untouchable; `verify-done` checks the sensors before it judges the change
  at all, and reports a sensor that changed as a hard failure with the offending line rather than
  running the change under altered tests.

## Still open

- The full-factory steps in Gap G8 now have drafts (listed above), but M1 binds none of them:
  it assembles review evidence computationally and runs no scheduled `refactoring` or `ktlo`
  producer or Sofa self-improvement graph. The drafts are unvalidated on the Chufu target —
  the "Evaluate rather than assume" experiments below apply to them before any of those steps
  activates. `verify-quality` stays bound to the review coordinator's four-item checklist in
  M1; `review-prediction` is the full-factory skill behind that step.
- The M1 bindings are drafts: validate their output on the Chufu harness before activating them.

