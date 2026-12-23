---
name: map-object-hierarchy-smells
description: Map hierarchy, dispatch, and indirection smells in a bounded system without performing a code review.
---

# Map hierarchy and indirection smells

Inventory symptoms in the assigned scope, not defects or refactoring tasks.
Record revision, boundaries, exclusions, occurrence units, detection methods,
thresholds if used, and inspected coverage before reporting counts.

1. Inspect **broken hierarchy**, **cyclic hierarchy**, **unexploited
   polymorphism**, **unfactored hierarchy**, and **parallel inheritance
   hierarchies**. Trace actual contracts, references, repeated dispatch, and
   evidence of coordinated changes rather than assuming inheritance is better.
2. Examine **Middle Man**, **temporary field**, and **message chain** using
   real client paths and object lifecycles; simple delegation is not itself
   a defect.
3. Inspect **repeated switch** and **unnecessary or speculative abstraction**
   (including premature generalization: unused parameters, flags, callbacks,
   single-type templates, and a base class/interface with one implementer
   without dependency-inversion justification) for recurring behavior, actual
   uses, and meaningful distinctions.
4. Report observations grouped by class or component and category with
   locations, evidence, confidence, method, and partial counts. For each
   category state whether it was inspected, not applicable, or unexamined.

Use the same units and methods when comparing revisions; identify moves,
coverage differences, and unknown matches. Smells are candidates for a
separate review, not proof of a defect. Do not modify the system.
