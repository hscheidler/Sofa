---
name: map-implementation-smells
description: Map function, implementation, and API-usage smells in a bounded system without performing a code review.
---

# Map implementation smells

Inventory symptoms in the assigned scope, not defects or refactoring tasks.
Record revision, boundaries, exclusions, occurrence units, detection methods,
thresholds if used, and inspected coverage before reporting counts.

1. Inspect **duplicated code**, **long function**, **long parameter list**,
   **callback hell**, and **excessive nesting** in representative paths.
   Describe the evidence rather than treating length as proof of harm.
2. Examine **dead or unreachable code** using available callers and execution
   mechanisms. Record dynamic, generated, external, and reflection-based use
   as unknown when it cannot be ruled out; do not claim code is safe to remove.
3. Inspect **magic number or literal**, **global or mutable shared state**,
   **misleading or stale comment**, and **mysterious name** in context.
4. Examine **misuse-prone API** using real callers and **improper
   localization of literals** against actual localization requirements.
5. Report observations grouped by module and category with locations,
   evidence, confidence, method, and partial counts. For each category state
   whether it was inspected, not applicable, or unexamined.

Use the same units and methods when comparing revisions; identify moves,
coverage differences, and unknown matches. Smells are candidates for a
separate review, not proof of a defect. Do not modify the system.
