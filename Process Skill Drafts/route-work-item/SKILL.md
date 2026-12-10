---
name: route-work-item
description: Identify the work class and disposition of one intake item before deduplication.
---

# Route one work item

Decide what kind of work the item describes, not how urgent, risky or expensive
it is. An actionable item can be routed now; the assessment step after
deduplication owns its ratings.

Read the item's actual request, not just the TODO heading or proposed fix.
Inspect relevant source and existing tests at the item's revision when the
runner grants source inspection. Cite concrete paths or symbols for what you
verified, distinguish the reporter's observations from your own, and say what
remains unknown. Reading a test is not running it.

Choose a class from the runner's routable classes:

- `defect`: observed behavior differs from the expected contract.
- `enhancement`: a new capability or a change in behavior is requested.
- `refactoring`: internal structure or quality changes without changing behavior.
- `ktlo`: maintaining compatibility with an external dependency, release or contract.
- `other`: no standalone change in those classes; explain why.

Choose a disposition using the supplied project definitions. If different
interpretations change the route, include the deciding question in the handover.
If a missing check would decide it, identify the check. Return the runner's
category-only result with evidence, retrospective and handover; the item's
severity, risk, cost and priority belong to the assessment step.
