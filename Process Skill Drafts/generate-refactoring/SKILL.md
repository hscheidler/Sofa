---
name: generate-refactoring
description: Turn code-quality statistics - duplication, dead or unused code, weak tests, coupling - into refactoring issues and tasks worth the cost, each with a checkable criterion; the work a statistics scan raises but no change yet makes.
---

# Generate refactoring

Turn statistics over the code base (jscpd duplication, dependency-cruiser coupling,
Stryker mutation score, dead-code counts from `gather-statistics`) into refactoring
issues and tasks worth doing. The customer value is indirect: this is maintenance work,
classified against the block's `indirect_criteria`. Do not perform the refactor here:
the change belongs to implementation.

The runner injects the statistics and the Project vocabulary block (cost bands, and the
severity and risk `indirect_criteria`). Do not classify a level whose criteria carry no
rule.

1. Judge the statistics against cost, not just presence. A duplication or dead-code
   finding is a refactoring only when changing it removes a maintenance cost you can
   name — the duplication that must change in N places, the test you cannot delete
   because the code is entangled. Record the statistic, the window it was measured
   over, and the cost it implies, so a measured threshold later replaces the default
   against the same measurement.
2. For each real refactoring, write the issue and its tasks with work description and a
   criterion a verifier can check: what the code must look like and what must still pass
   — the behaviour the refactor promises to keep, and the existing tests that stay green.
   Mark it `refactoring` so `classify-indirect` judges it against indirect criteria.
3. Rank and cap: order the refactorings by cost removed against the budget classes, and
   stop at the cap. Filing every statistic as an issue is how maintenance work crowds the
   queue; the ones you leave are leads, recorded not filed.
4. Do not file a refactoring that only restates an existing open issue or a defect already
   filed: link it instead, so it is not counted twice.

Report a structured result: each refactoring as issue plus tasks with work description,
criterion and check, its cost band and the cost-removed the decision rested on with the
measurement window, the statistics you left as leads, and coverage — what you measured
and what you did not. This is work toward `refactoring` items; nothing here is done. The
runner-appended retrospective and hand-over blocks follow.
