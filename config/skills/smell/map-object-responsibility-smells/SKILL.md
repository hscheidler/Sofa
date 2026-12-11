---
name: map-object-responsibility-smells
description: Map class responsibility, collaboration, and abstraction smells in a bounded system without performing a code review.
---

# Map object responsibility smells

Inventory symptoms in the assigned scope, not defects or refactoring tasks.
Record revision, boundaries, exclusions, occurrence units, detection methods,
thresholds if used, and inspected coverage before reporting counts.

1. Inspect **large class**, **divergent change**, **shotgun surgery**, and
   **multifaceted abstraction** by tracing responsibilities and, where
   available, actual change history. Size alone is not sufficient evidence.
2. Inspect **feature envy**, **inappropriate intimacy**, and **deficient
   encapsulation** by tracing collaborators, data access, and client needs.
3. Examine **data clump**, **data class**, **primitive obsession**, and
   **duplicate abstraction** using representative call sites and domain
   meanings. A data-only type or primitive is not inherently a problem.
4. Report observations grouped by class or component and category with
   locations, evidence, confidence, method, and partial counts. For each
   category state whether it was inspected, not applicable, or unexamined.

Use the same units and methods when comparing revisions; identify moves,
coverage differences, and unknown matches. Smells are candidates for a
separate review, not proof of a defect. Do not modify the system.
