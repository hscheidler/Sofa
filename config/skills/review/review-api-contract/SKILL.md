---
name: review-api-contract
description: Review an existing or changed API and its consumers for clear contracts, misuse resistance, implementation leakage, and compatibility.
---

# Review API contract

Review a specified API, its implementation, documentation, and representative
consumers. Focus on guarantees and the ease of using them correctly.
For a change review, compare base and head contracts and trace affected
consumers beyond the diff; distinguish introduced or exposed incompatibilities
from pre-existing or unverified issues.

1. Establish intended inputs, outputs, side effects, errors, legal call
   sequences, and preconditions. Compare documented guarantees with
   implementation and consumer assumptions.
2. Check names and types for ambiguous or interchangeable parameters,
   units, time zones, encoding, nullability, ownership, lifetime, and
   mutation. Check safe defaults, explicit destructive actions, and whether
   errors can be handled without parsing text or internal details.
3. Look for implementation details exposed unnecessarily and invalid states
   or unsafe buffer/length combinations that callers can easily construct.
   Consider whether stronger types, named parameters, or bounded interfaces
   would help without imposing disproportionate complexity.
4. Examine compatibility of behavior, timing, ordering, errors, and side
   effects; review version coexistence, deprecation, migration, and existing
   consumer contract tests. Avoid assuming unseen consumers do not exist.

Prioritize by impact and likelihood; record `unknown` when the evidence is silent. Report each
material finding with usage scenario, expected and observed behavior, precise
provider and consumer evidence where available, consequence, confidence, and
a fix or next investigation. End with scope and evidence gaps. Do not edit the
system unless explicitly requested.
