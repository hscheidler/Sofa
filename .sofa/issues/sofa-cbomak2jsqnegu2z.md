---
schema: 1
id: sofa-cbomak2jsqnegu2z
title: Make model-turn cancellation conditional on the reserved run state
type: chore
created: '2026-12-21T07:04:13Z'
author: sofa
source: null
external_ref: sofa:quality-review:159c75e472a02e7b7c9baa3e3c19919c
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component delivery · class level
Location: src/sofa/delivery.py:Delivery.model
Observed: Cancellation is gated by a separate ledger.get() read, not by an atomic cancel-if-reserved operation.
Expected: ledger.cancel(run, reason) should atomically check state and return whether it cancelled; delivery should not read-then-write.
Evidence: Recorded smell: the metered-turn path nests except Exception as exc: then if self.ledger.get(run)['state'] == 'reserved': then a nested if op and any(...), reaching five to six indent levels in one method.
Suggested change: Use a conditional ledger API such as cancel_if_reserved/expected_state, or wrap get+cancel in one ledger transaction; log a no-op when already settled.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add a fake ledger whose get() returns reserved and whose state changes before cancel(); assert no cancel of a settled run and at most one release.
Affected paths: src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Delivery.model's exception path reads ledger run state and then cancels. The read and cancel are separate operations, so a concurrent settlement or second cancel can race; a run that changed state after the read may be cancelled, or a state change can leave a reservation unreleased.
Finding key: delivery-model-cancel-toctou
