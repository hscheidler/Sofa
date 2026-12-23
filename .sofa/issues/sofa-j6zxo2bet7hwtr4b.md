---
schema: 1
id: sofa-j6zxo2bet7hwtr4b
title: correction cap is recorded in both ledger and task metadata with no reconciliation
type: chore
created: '2026-12-21T06:39:42Z'
author: sofa
source: null
external_ref: sofa:quality-review:93e8f975b2d9973930e9cfe0d6942037
links:
- type: blocks
  target: sofa-fyt6ngieqkl2gh7w
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component delivery · class level
Location: src/sofa/delivery.py:Delivery.correct
Observed: The correction round and cap outcome are written to task metadata and to the ledger corrections table in separate operations, with fallback logic that can change which store decides, and with no code shown to reconcile counters after a crash between them.
Expected: One store is authoritative for correction accounting, or the two records are written through an idempotent intent with recovery that reconciles by taking the stricter/maximum durable round and recording which store decided.
Evidence: tests/sofa/test_delivery.py defines CountingLedger, OrderingLedger and PermissiveLedger and asserts round, cap_source, park_reason, persist.call_count, and delivery.ledger.calls[-1]. The PermissiveLedger docstring says the durable entry must name delivery as the decider when the ledger allows a past-cap round; the OrderingLedger drives the TypeError fallback. These are two independent durable records of one cap decision.
Suggested change: Make ledger or metadata the single source of truth for the correction round; if both must remain, write an explicit correction intent row first and reconcile with max(ledger_round, metadata_round) on restart, preserving the existing local fallback only for non-persistent test doubles.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Add an integration test with a real diwan Ledger and a store: inject an exception after ledger.correction commits and before persist (and the reverse), reopen both, call Delivery.correct, and assert the cap cannot be reset or bypassed and cap_source names the surviving decision.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery.py, src/diwan/__init__.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Delivery.correct records the correction round/history in task metadata and also calls ledger.correction, with local fallback when the ledger raises TypeError. The same cap decision is therefore durable in two places with different failure modes. A crash after ledger.correction commits but before persist, or the reverse, leaves the two counters disagreeing; the existing tests use permissive and TypeError ledgers to prove that delivery can decide locally, but no reconciliation rule is visible.
Finding key: correction-counter-two-stores
