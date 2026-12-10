---
name: review-journey-correctness
description: Review an existing or changed user command end to end for intent, identity, authorization, validation, and consistent business rules.
---

# Review user journey correctness

Trace one specified user command from entry point to observable outcome,
including relevant background work. Focus on preservation of intent and rules.
For a change review, compare base and head for affected journeys across all
relevant boundaries, not only changed lines. Distinguish introduced or exposed
defects from pre-existing or unverified issues.

1. State the user's intent, entry points, expected outcome, identities, and
   relevant requirements. Trace the UI or client, services, persistence,
   external calls, and response as applicable.
2. Check propagation of identity, authorization, and context at each boundary.
   Inspect alternate entry points such as jobs, imports, and administrative
   paths for bypasses.
3. Compare validation and business rules across the path and its alternate
   entry points. Check important invalid and boundary cases and whether the
   resulting behavior matches the user's intent.
4. Check available end-to-end and lower-level evidence for critical outcomes.
   Record inaccessible services, unspecified requirements, and untraced paths.

Prioritize by user impact and likelihood; record `unknown` when the evidence is silent. Report
each material finding with user scenario, expected and observed behavior,
precise evidence across boundaries, consequence, confidence, and a fix or next
investigation. End with the path checked and evidence gaps. Do not edit the
system unless explicitly requested.
