---
name: review-protocol-resilience
description: Review retries, idempotency, partial failures, overload, and recovery in an existing or changed distributed interaction.
---

# Review protocol resilience

Review a specified interaction across both participants, transport, and
relevant persisted state. Focus on failures and recovery.
For a change review, compare base and head failure and retry paths, including
affected participants beyond the diff. Distinguish introduced or exposed
defects from pre-existing or unverified issues.

1. Trace successful execution, side effects, response, and persistence. Then
   trace a lost response after success, timeout before completion, duplicate
   request, and crash or lost connection at significant boundaries.
2. Check retry safety and actual idempotency guarantees. Where identifiers
   are used, inspect their scope, retention, conflicting reuse, and
   coordination with mutations; do not assume a timeout means no effect.
3. Examine timeout budgets, retry limits, backoff, jitter, cancellation, and
   load amplification across layers. Check behavior under overload and
   dependency failure.
4. Trace restart and recovery after partial writes or interrupted exchanges.
   Determine whether stuck or ambiguous states are detectable and repairable.
   Compare the claims with tests and available operational evidence.

Prioritize by impact and likelihood; record `unknown` when the evidence is silent. Report each
material finding with failure sequence, expected and observed behavior,
precise evidence, consequence, confidence, and a fix or next investigation.
End with failure sequences checked and evidence gaps. Do not inject failures
into live systems or edit code without authorization.
