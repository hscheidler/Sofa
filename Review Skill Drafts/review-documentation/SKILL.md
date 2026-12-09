---
name: review-documentation
description: Review the accuracy, usefulness, and coverage of documentation for an existing or changed bounded API, component, or workflow.
---

# Review documentation

Review documentation for the specified area against its implementation,
consumer usage, tests, and stated requirements.
For a change review, compare base and head behavior and documentation,
including unchanged documents affected by the change; distinguish new
inaccuracies from pre-existing or unverified issues.

1. Identify its audience and important tasks. Check that public interfaces
   explain purpose, inputs, outputs, side effects, errors, ownership, and
   constraints where needed for correct use.
2. Compare examples and documented guarantees with actual behavior and
   representative consumers. Check that examples can plausibly be used and
   that versioning, deprecation, and breaking changes are communicated.
3. Check operational or maintenance instructions relevant to the scope,
   including setup, failure recovery, and known limitations where applicable.
   Distinguish missing information from inaccurate claims.
4. Examine comments and unresolved TODOs for misleading, stale, or material
   unaddressed information. Prefer explaining intent or non-obvious rationale
   over repeating code; do not demand comments for self-explanatory code.

Prioritize by user or maintainer impact; record `unknown` when the evidence is silent. Report each
material finding with task, documented claim or gap, precise evidence,
consequence, confidence, and a correction or next investigation. End with
documents and behavior checked and evidence gaps. Do not edit the system
unless explicitly requested.
