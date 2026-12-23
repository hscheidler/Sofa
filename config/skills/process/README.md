# Process step skill drafts

These are drafts, not installed skills. Each directory contains a standalone
`SKILL.md` with agent-skills-style metadata. Install only after checking the
target agent's discovery rules.

These skills drive process steps in [Requirements.md](../Requirements.md):
they classify, reproduce, plan, and route one work item at a time. They
assume a work-item store (see the tracker design) with link types, priorities,
and a status vocabulary; the project's configuration supplies the vocabulary
and bands.

| Step | Skill |
|---|---|
| 1b/1h: route one intake item before deduplication | [route-work-item](route-work-item/SKILL.md) |
| Classify, prioritize, estimate after deduplication | [classify-work-items](classify-work-items/SKILL.md) |
| 1e: is the problem within project scope | [scope-check](scope-check/SKILL.md) |
| 1b/1h: identify duplicates | [identify-duplicates](identify-duplicates/SKILL.md) |
| 1c: reproduce the defect (sensor) | [reproduce-defect](reproduce-defect/SKILL.md) |
| 1c/1e: create an implementation plan and generate tasks (guide) | [plan-and-tasks](plan-and-tasks/SKILL.md) |
| 1d step 2, and 1c/1h after reproduce: turn diagnostic gaps into Operations tasks | [diagnostic-improvements](diagnostic-improvements/SKILL.md) |
| operations planning: group open operations tasks by touched code area | [group-operations](group-operations/SKILL.md) |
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
| 1j: turn quality-review evidence into refactoring issues and tasks | [generate-refactoring](generate-refactoring/SKILL.md) | `file-quality-issue` |
| 1f after build: predict the review verdict at lower cost (sensor) | [review-prediction](review-prediction/SKILL.md) | `verify-quality` |
| 2a: legacy observer-retrospective draft (the active 2a pipeline is `scan-retrospectives` + `review-retrospectives`) | [observer-retrospective](observer-retrospective/SKILL.md) | legacy/unused | The runner also appends the shared
[Common Activity Blurbs](../Common%20Activity%20Blurbs/README.md) selected for the milestone:
retrospective and hand-over in M1, expert-request from M2. A necessary decision in M1
goes to a manual gate; it does not require the future inbox.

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

## Clarity of prompts, blurbs and skills

Every step skill, contract and blurb tells the model three things plainly:

1. **What to produce**: the required result, evidence and scope of the step.
2. **What is allowed**: the actions, files, inputs and tools available, and how
   to declare an exception such as `scope_expansion`.
3. **What is forbidden**: only where a safety, integrity or ownership boundary
   needs stating, or where the model has a demonstrated tendency toward the act;
   pair each with the positive alternative. Elsewhere state the product instead
   of its absence.

Treat line numbers and line ranges in metadata, criteria, descriptions and
prior findings as hints, not durable identifiers: parallel tasks change the
same files. State that current sources, the supplied diff and runner-executed
results are authoritative, and tell the model to locate code by path, symbol or
quoted content instead of re-deriving or rejecting moved lines.

## Negative direction

A skill should state the behaviour to produce, not the behaviour to avoid. An
instruction that names a behaviour — "do not X" — introduces X into the model's
context, and the activation is often stronger than the suppression: the model
attends to the forbidden concept more than to the negation. This is the
**attentional white bear** or **ironic rebound**, the transformer analogue of
Wegner's ironic process. It spends capacity on X and can make X more likely, so a
prohibition with no default behind it buys nothing and costs attention.

Negatives are not always wrong. A prohibition earns its place when the model
already tends toward the act — a trained or agentic default — or when the act is
a safety or ownership boundary the model cannot infer. There it does real work.
The failure mode is the bare negative: one with no default behind it, or one that
gives no positive alternative. A negative that only restates a positive already
stated is dead weight.

The evidence:

- Wegner, Schneider, Carter & White (1987), [*Paradoxical effects of thought
  suppression*](https://doi.org/10.1037/0022-3514.53.1.5) — the original
  ironic-process result, in people.
- [*Don't Think of the White Bear: Ironic Negation in Transformer Models Under
  Cognitive Load*](https://arxiv.org/abs/2511.12381) (arXiv 2511.12381).
- [*The Attentional White Bear Effect in Transformer Language
  Models*](https://arxiv.org/abs/2605.28639) (arXiv 2605.28639).
- Mann et al., *semantic gravity well* (ACL MWE 2026,
  [2026.mwe-1.25](https://aclanthology.org/2026.mwe-1.25.pdf)) — violation
  probability rises with the model's prior for the concept, so a negative is
  weakest exactly when the model has no default and strongest when it does.
- Practical syntheses agree a negative needs a positive alternative and
  specificity, or it loses to the rest of the prompt.

The guidelines:

1. **State the product, not its absence.** "The product is the design; the code
   change belongs to implementation" beats "Do not implement".
2. **Keep a prohibition only where the model has a default toward the act** —
   reward hacking, fabrication, over-reach — **or where it is a safety or
   ownership boundary** the model cannot infer. Otherwise drop it.
3. **Pair every retained prohibition with the positive alternative**, in the same
   sentence or the next. Keep test integrity by naming what to do: "change the
   test only where the plan says it must, and record every edit", beside "never
   edit a test to make a check pass".
4. **Name ownership for a boundary**, not just refusal: "delivery belongs to the
   merge step" rather than "do not push or open a pull request".
5. **Drop the tail that restates a positive already stated.** "…is unverifiable:
   report it as such" needs no "never as passed".
6. **Flip negated-copula aphorisms** to the affirmative: "no level switches it
   off" → "every level keeps it on"; "unverified is not verified" → "verification
   requires an executed check".
7. **Prefer the positive fallback over a prohibition on a value**: "record
   `unknown` when the evidence is silent" instead of "never invent likelihood".
8. **Keep prohibitions out of the output contract.** The contract names only what
   to produce.
9. **Keep the load-bearing anti-cheat prohibitions** — test integrity,
   diagnostics, sandbox, secrets. The model's default is exactly to weaken them,
   and the concrete enumeration is what makes them stick; keep the positive
   alternative visible within the same item.

This is a judgment, not a measurable threshold, and it is evaluated like any
other skill change: see [Evaluate rather than assume](#evaluate-rather-than-assume)
above.

## Resolved against the process definition

Decisions are recorded in [Process Definition.md](../Process%20Definition.md).

- **Step order: classify → define-done → plan-tasks** in both 1c and 1e. Task criteria derive from
  the issue's criteria and must not contradict them, and `define-done` is where risk-triggered
  acceptance tests get written before implementation. The dependency is
  stated in the process graphs, not in `plan-and-tasks`.
- **`diagnostic-coverage` runs after `reproduce` in 1c and 1h**, and 1d's second step runs the same
  skill rather than re-deriving the improvements. `reproduce` records `diagnostic_gaps[]`; without
  this step they have no consumer. Resulting Operations tasks enter `operations-planning`
  (dedupe, group, classify, define-done) before `ready-for-implementation`.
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
- **An empty `ready-for-implementation` is not itself an alarm.**
  Check upstream work, rework and Operations before reporting healthy idle. If work is blocked,
  name the blocker; alarm if runnable work stalls. Priority does not age: low-priority work stays
  low, high-priority work is not held behind it, and age only breaks ties within one priority band.
- **The anti-cheating rule is written as sensor integrity**, since "a different model verifies the
  change" cannot be enforced by a model alone: `protect-tests` proves a guard is a guard by
  introducing the wrong change in a scratch copy, checking that a test fails, and reverting it, so
  protection is never a claim; `implement-chufu` and `implement-sofa` refuse to pass a check by
  weakening or deleting assertions, and protected tests/pins may only be updated under a documented
  `scope_expansion` with a reason; `verify-done` checks the sensors before it judges the change at
  all, accepts documented expansions as enlarged scope, and reports an undeclared or weakened sensor
  change as a hard failure with the offending line rather than running the change under altered tests.

## Still open

- The full-factory steps in Gap G8 now have drafts (listed above), but M1 binds none of them:
  it assembles review evidence computationally and runs no scheduled `refactoring` or `ktlo`
  producer or Sofa self-improvement graph. The drafts are unvalidated on the Chufu target —
  the "Evaluate rather than assume" experiments below apply to them before any of those steps
  activates. `verify-quality` stays bound to the review coordinator's four-item checklist in
  M1; `review-prediction` is the full-factory skill behind that step.
- The M1 bindings are drafts: validate their output on the Chufu harness before activating them.

