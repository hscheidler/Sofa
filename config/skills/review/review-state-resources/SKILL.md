---
name: review-state-resources
description: Review an existing or changed bounded component or flow for state invariants, resource ownership, lifecycle, concurrency, and limits.
---

# Review state and resources

Review the specified unit and the callers or dependencies needed to establish
its state and resource guarantees.
For a change review, compare base and head state transitions and ownership,
including affected paths beyond the diff; distinguish introduced or exposed
defects from pre-existing or unverified issues.

1. Identify mutable and persisted state, valid states and transitions, and
   invariants. Trace construction, mutation, errors, and exposure to callers.
2. Trace ownership and lifetimes of resources: acquisition, sharing, transfer,
   cleanup, expiration, and use before initialization or after disposal.
3. Examine concurrent operations, cancellation, timeout, restart, and repeated
   execution for races, partial updates, leaks, and broken invariants. Check
   lock ownership, release on all paths, ordering, deadlock, and blocking or
   I/O while holding locks where applicable.
4. Check whether time, memory, queue growth, retries, and external resource
   usage are bounded appropriately for the stated workload. Compare guarantees
   with actual enforcement and relevant tests.

Prioritize by impact and likelihood; record `unknown` when the evidence is silent. Report each
material finding with scenario, expected and observed behavior, precise
evidence, consequence, confidence, and a fix or next investigation. End with
scope, state and resource paths checked, and unreviewed or unavailable
evidence. Do not edit the system unless explicitly requested.
