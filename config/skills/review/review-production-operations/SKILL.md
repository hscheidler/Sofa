---
name: review-production-operations
description: Review operational readiness of an existing or changed bounded production component for service objectives, monitoring, capacity, and incident response.
---

# Review production operations

Review the specified production component and its critical dependencies.
Use actual operational configuration and evidence when accessible.
For a change review, compare base and head operational behavior and affected
monitoring and runbooks beyond the diff. Distinguish introduced or exposed
risks from pre-existing or unverified issues.

1. Identify critical user-visible outcomes, service objectives, ownership,
   escalation paths, and stated workload assumptions. Record unknown targets.
2. Trace monitoring and alerts from user-visible failure to operator action.
   Check diagnostic logs and traces across boundaries for usefulness and
   sensitive-data exposure.
3. Examine capacity, overload handling, dependency failure, and degradation
   against expected workload. Check startup, shutdown, and restart behavior.
4. Review runbooks, incident response, backup and restoration evidence, and
   relevant tests. Distinguish documented procedures from verified practice.

Prioritize by user impact and likelihood; record `unknown` when the evidence is silent. Report
each material finding with operational scenario, expected and observed
behavior, precise evidence, consequence, confidence, and a fix or next
investigation. End with services and evidence checked and unavailable
production data or unreviewed failure modes. Do not modify or stress live
systems without explicit authorization.
