---
name: review-behavior
description: Review an existing or changed bounded feature or component for functional correctness against requirements and observable outcomes.
---

# Review functional behavior

Review the specified unit and focus on what it does, not general code style.
For a change review, compare base and head for affected behavior and trace
relevant paths beyond the diff; distinguish introduced or exposed defects
from pre-existing or unverified issues.

1. Establish its purpose, observable outcomes, applicable requirements,
   entry points, and known constraints. Identify missing or conflicting
   requirements instead of assuming intended behavior.
2. Select representative common, boundary, invalid-input, and failure
   scenarios. Trace each from entry to observable result through relevant
   implementation and tests.
3. Check that results match requirements, including empty input, duplicates,
   null or invalid state, cancellation, limits, and partial completion where
   relevant. Examine boundary calculations, off-by-one errors, signedness,
   overflow, and narrowing where applicable. Check whether failures can be
   distinguished from valid results and callers or users can respond.
4. Compare documentation, implementation, and test evidence, including
   functional differences between build configurations where relevant.
   Record unsupported behavior or inaccessible paths as unknown.

Prioritize by impact and likelihood; record `unknown` when the evidence is silent. Report each
material finding with scenario, expected and observed behavior, precise
evidence, consequence, confidence, and a fix or next investigation. End with
scope, scenarios checked, and unreviewed or unavailable evidence. Do not edit
the system unless explicitly requested.
