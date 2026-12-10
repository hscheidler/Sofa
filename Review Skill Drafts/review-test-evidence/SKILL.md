---
name: review-test-evidence
description: Review whether tests and other evidence support important behavior and failure guarantees of an existing or changed bounded system area.
---

# Review test evidence

Review the stated unit's important guarantees and the tests or other evidence
that support them. Do not equate test count or coverage with correctness.
For a change review, compare base and head behavior and tests, including
removed or weakened coverage and affected unchanged tests. Distinguish new
gaps from pre-existing or unverified issues.

1. Identify important requirements, invariants, interfaces, and realistic
   failure scenarios; distinguish documented guarantees from assumptions.
2. Map each high-impact scenario to existing tests and available operational
   evidence. Inspect assertions and test setup, including mocks, to determine
   what the evidence actually proves.
3. Check meaningful boundaries, invalid inputs, failures, concurrency,
   recovery, and consumer/provider interactions where applicable. Examine
   whether assertions verify observable results, side effects, and invariants
   sufficiently to catch regressions. Identify unrealistic doubles.
4. Check whether tests are understandable and deterministic, and whether usage
   examples or tests demonstrate important API tasks. Recommend targeted tests
   or experiments for material gaps; consider mutation testing where feasible,
   not as a required coverage score.

Prioritize by impact and likelihood; record `unknown` when the evidence is silent. Report each
material gap with scenario, expected guarantee, precise evidence, consequence,
confidence, and a specific test or next investigation. End with scope,
scenarios checked, and unreviewed or unavailable evidence. Do not change
tests or run potentially state-changing tests without authorization.
