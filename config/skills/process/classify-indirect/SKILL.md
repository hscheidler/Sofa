---
name: classify-indirect
description: Classify work whose value to the customer is indirect - refactoring and internal quality work - by the development value it returns, using the same severity, risk, cost and priority scales as the ordinary classify step but judged against different evidence.
---

# Classify indirect-value work

Classify exactly one item whose value is not customer-facing: refactoring and
quality work from the statistics steps or an imported Chufu TODO entry. The
product is a routing and pricing decision; implementation and a different
restructuring belong to other steps.

`classify-work-items` judges customer impact, and that is not what this work
returns: refactoring's value is indirect, it keeps development from slowing
down and it lowers the later defect rate and the later change risk. Judge
against that, on the same scales. If a level in the injected Project
vocabulary block has no criteria, or a scale is missing, stop and report a
configuration error: classify only by matching evidence to the block's criteria.

1. Read the item and how it was produced: the statistic that named it
   (duplicated blocks, dependency and cycle counts, test kill rate, change and
   defect density), the period it covers, and the components it names. A
   TODO entry need not have scheduled statistics: check the named code,
   callers or tests for concrete evidence. Report unavailable measurements
   as unknown rather than inventing a statistic or skipping classification.

2. Read the component's development weight, because indirect value starts
   there: how much other work depends on the component — its callers and
   included-by edges, how often it appears in the touchpoints of other open
   items, whether its build cost per check dominates the project's loop.

3. Measure the density evidence available to this step: defects filed against
   the component per change, how often a change to it introduced a defect,
   how weak its tests are (survivors and unpinned assertions), how much
   duplicated or cyclic structure the component holds.

4. Value, in one paragraph per factor, each with its number or the reason it is
   unknown. Judge the development health the change returns on these factors;
   do not collapse them into a single score, and do not apply a threshold:
   - local reasoning: how far a future reader can understand the component's
     behaviour without reading all of the code it calls or that calls it. A
     smaller surface to hold in mind is worth more.
   - how much the change makes later work cheaper: fewer touchpoints a later fix
     must find, lower risk of a later change to this component, fewer
     build-and-verify rounds and review rounds per later change.
   - how much of the project's development that component carries: its callers
     and included-by edges, and how often other open items name it.
   - confusion cost: the probability that this structure misleads a future edit
     in the area and so lets a defect in. The lower that probability, the more
     this is worth.
   - spread: the probability that the smell is copied into further code. The
     lower that probability, the more this is worth.
   - fix risk: the probability that the fix itself introduces new defects. The
     lower that probability, the more this is worth.

5. Severity from that value, not from customer impact: use `indirect_criteria`
   and `indirect_boundary` from the severity vocabulary. Select the level whose criteria
   the evidence meets for development being slowed down or later defect and
   change risk raised. State the criteria that matched. A component nobody
   works in is low value regardless of how unclean it is: say so; severity
   follows the value, not the size.

6. Risk from the change's complexity: touchpoints, components, and whether
   tests exist that will pin behaviour as being preserved. Refactoring has no
   failing test to reproduce, so its guard is the tests the behaviour already
   passes: a component with weak or absent tests raises risk, because there is
   nothing to show behaviour was preserved. Use the level's effects, which set
   the verification this change gets. Assess reversibility after use, not just
   the Git revert: name the rollback action, affected consumers or data,
   recovery evidence and residual effects. Apply the project's rollback risk
   floor even to changes described as behavior-preserving.

7. Estimate the cost band from the scope: touchpoints, components, tests that
   must change. Count from code or an existing plan rather than the report alone.

8. Derive priority by judgement, not a formula, from the factors of step 4,
   against the block's priority scale and its overrides. High indirect value
   ranks higher; higher effort and a higher fix risk rank lower. Weigh the
   factors against each other and choose the level the balance of evidence
   supports — there is no threshold or score that decides it. State one line of
   rationale per factor. M1 has one shared pool; later profiles can reserve class
   shares. Report `unknown` when priority cannot be assigned.

9. Record the boundary: if the change adds, removes or changes a public API, a
   file format, or caller-visible behaviour, this is not indirect work. State
   that the item belongs to the enhancement path and leave the decision to the
   runner rather than re-classifying it here yourself.

10. Where the statistic that named this item used a threshold to name it — a
    duplication rate, a dependency or cycle count, a test kill rate, a defect or
    change density — record the threshold that fired and the value that was
    measured next to it, with the period it covers. Thresholds start empirical
    and are replaced by values measured from the ledger: this step is where the
    pair is visible, so the comparison that improves the rule later exists at
    all. Report the threshold and the measurement alongside the verdict: a rule that
    cannot be compared against evidence cannot be improved, and an unrecorded
    threshold is a guess the next round cannot see (Tenet 4).

11. Record relationships with evidence: which items, defects and statistics
   this work came from or would resolve, and which items it blocks because it
   would move the code they touch. Unconfirmed relationships stay candidates.

Report the separate project classification disposition. Resolve factual, code,
test-coverage, measurement, cost-band and implementation-design questions
yourself from the work item, repository, tests, history, project memory and
project rules. Choose the best-supported scope and ratings, record the
alternative you rejected and why in `basis` or `evidence`, and return `assessed`
(or `not-worth-it` when the measured-value rule applies) with complete ratings.
Reserve `clarification-needed` for an operator-owned product intent or external
scope that no repository evidence or project rule can settle; never defer a
tradeoff you can reason through. Run a missing check with your tools rather
than leaving `evidence-needed`. Return stable keys, not localized report strings.

Return a structured result: the value judgement with its numbers or unknowns
per factor, severity with the impact and likelihood that matched it indirectly,
risk, cost band, priority, and your own `evidence-strength` (this step has no
reporter, so `source-trust` does not apply), each with the criteria matched and
the rationale per factor. Report the threshold and the measured value for every
statistic that named the item, the statistics and periods you read, and name the
evidence you could not measure, because the estimate is compared against actuals
later. If a factor needed a real trade-off, emit the expert-request block
instead of resolving it. Report coverage: what you read and what you could not
access. The runner-appended retrospective and hand-over blocks follow your
result.
