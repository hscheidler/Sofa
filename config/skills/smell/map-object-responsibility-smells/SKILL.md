---
name: map-object-responsibility-smells
description: Map class responsibility, collaboration, and abstraction smells in a bounded system without performing a code review.
---

# Map object responsibility smells

Inventory symptoms in the assigned scope, not defects or refactoring tasks.
Record revision, boundaries, exclusions, occurrence units, detection methods,
thresholds if used, and inspected coverage before reporting counts.

1. Inspect **large class**, **divergent change**, **shotgun surgery**,
   **multifaceted abstraction**, **lazy element** (an abstraction doing too
   little to justify its existence), and **alternative classes with different
   interfaces** (similar roles behind incompatible APIs) by tracing
   responsibilities and, where available, actual change history. Size alone is
   not sufficient evidence.
2. Inspect **feature envy**, **inappropriate intimacy**, and **deficient
   encapsulation** by tracing collaborators, data access, and client needs.
   Include exposed mutable internals (returned mutable collections, public
   setters, singletons/global caches) and check whether state can be made
   read-only, immutable, or accessible through a constrained view.
3. Examine **data clump**, **data class**, **primitive obsession** (including
   stringly-typed values, weak wrappers, and implicit/unsafe conversions), and
   **duplicate abstraction** using representative call sites and domain
   meanings. Blank-line or whitespace groupings often reveal data clumps. A
   data-only type or primitive is not inherently a problem.
4. Report observations grouped by class or component and category with
   locations, evidence, confidence, method, and partial counts. For each
   category state whether it was inspected, not applicable, or unexamined.

Use the same units and methods when comparing revisions; identify moves,
coverage differences, and unknown matches. Smells are candidates for a
separate review, not proof of a defect. Do not modify the system.
