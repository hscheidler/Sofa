---
name: map-test-reliability-smells
description: Map test verification and reliability smells in a bounded test suite without performing a code review.
---

# Map test verification and reliability smells

Inventory symptoms in the assigned tests, not defects or refactoring tasks.
Record revision, boundaries, exclusions, occurrence units, detection methods,
thresholds if used, and inspected coverage before reporting counts.

1. Inspect **missing assertion**, **conditional test logic**, **sensitive
   equality**, and **manual exception handling** in representative tests.
   Determine what is actually asserted and whether the compared details belong
   to the contract.
2. Investigate **flaky test** and **test-order dependence** using available
   results, fixtures, and shared state. Separate observed nondeterminism from
   a suspected risk; do not assert flakiness from one failure.
3. If safe and authorized, use repeat or order-varying runs as evidence;
   otherwise record that runtime behavior was not verified. Do not run
   potentially state-changing tests without authorization.
4. Report observations grouped by test area and category with locations,
   evidence, confidence, method, and partial counts. For each category state
   whether it was inspected, not applicable, or unexamined.

Use the same units and methods when comparing revisions; identify moves,
coverage differences, and unknown matches. Smells are candidates for a
separate review, not proof of a defect. Do not modify the system.
