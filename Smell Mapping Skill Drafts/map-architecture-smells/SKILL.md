---
name: map-architecture-smells
description: Map architecture and module smells in a bounded system, recording evidence and coverage without performing a code review.
---

# Map architecture smells

Inventory symptoms in the assigned scope, not defects or refactoring tasks.
Record revision, boundaries, exclusions, occurrence units, detection methods,
thresholds if used, and inspected coverage before reporting counts.

1. Map module responsibilities, dependency directions, and relevant intended
   boundaries. Inspect **Big Ball of Mud**, **cyclic dependency**, and
   **hub-like modularization**; identify actual edges and cycles.
2. Trace representative responsibilities and change paths for **broken
   modularization**, **scattered functionality**, and **insufficient
   modularization**. Record whether co-change or change-history evidence is
   available; do not infer repeated change from a single hypothetical path.
3. Examine **unstable dependency** and **unclear or layered architecture**
   against evidence of stability and intended boundaries. Record missing
   architecture or history as unknown.
4. Report observations grouped by module and category with locations,
   evidence, confidence, method, and partial counts. For each category state
   whether it was inspected, not applicable, or unexamined.

Use the same units and methods when comparing revisions; identify moves,
coverage differences, and unknown matches. Smells are candidates for a
separate review, not proof of a defect. Do not modify the system.
