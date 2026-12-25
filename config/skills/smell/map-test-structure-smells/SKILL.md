---
name: map-test-structure-smells
description: Map test organization, fixture, diagnostic, and feedback-time smells in a bounded test suite without performing a code review.
---

# Map test structure and maintainability smells

Inventory symptoms in the assigned tests, not defects or refactoring tasks.
Record revision, boundaries, exclusions, occurrence units, detection methods,
thresholds if used, and inspected coverage before reporting counts.

1. Inspect **eager test**, **general fixture**, **mystery guest**, and
   **unclear test name** (a name that omits the behavior under test or its
   purpose) by tracing test setup, operations, external dependencies, names,
   and failure localization. Meaningful test names tell the reader what is
   verified and why.
2. Examine **assertion roulette**, **magic number test**, **lazy test**,
   **duplicate assertion**, and **test-code duplication** using test intent
   and representative failure diagnostics. Similar tests may cover distinct
   cases; do not assume duplication without checking.
3. Identify **slow test** candidates from measured durations and intended
   behavior. If timing evidence is missing, record it as unknown rather than
   estimating runtime.
4. Report observations grouped by test area and category with locations,
   evidence, confidence, method, and partial counts. For each category state
   whether it was inspected, not applicable, or unexamined.

Use the same units and methods when comparing revisions; identify moves,
coverage differences, and unknown matches. Smells are candidates for a
separate review, not proof of a defect. Do not modify the system or run
potentially state-changing tests without authorization.
