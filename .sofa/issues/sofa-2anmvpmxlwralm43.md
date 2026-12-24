---
schema: 1
id: sofa-2anmvpmxlwralm43
title: accept commits git ref, ledger row, and task metadata without a single recovery
  boundary
type: chore
created: '2026-12-21T06:39:26Z'
author: sofa
source: null
external_ref: sofa:quality-review:671b474650199c1f39ffa8ebb02853c9
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component delivery · class level
Location: src/sofa/delivery.py:Delivery.accept
Observed: accept performs a Git ref compare-and-swap, ledger-table access, and store metadata persistence as independent writes; a crash after any one of them has no recorded intent or reconciliation path in the shown code.
Expected: The acceptance path records an in-progress intent or a single authoritative state before the Git ref update, orders the ref update and ledger/store writes idempotently, and has a recovery path that detects a half-committed acceptance and completes or refuses it by name.
Evidence: The recorded observation shows accept mutating the repository ref directly via git(repo, "update-ref", REF, head, base), reading SELECT * FROM deliveries WHERE item=?, and mutating delivery state. tests/sofa/delivery_conformance.py drives accept/merge and asserts ledger/history side effects, and tests/sofa/test_delivery.py:CorrectionBranches asserts persist.call_count and delivery.ledger.calls, confirming the store persistence, ledger accounting and ref update are separate observable operations. No recovery or transaction wrapper spanning them is visible in the supplied slice.
Suggested change: Persist an acceptance intent or receipt keyed by item/head/base inside the delivery/ledger transaction before updating the Git ref, then make update-ref and the final delivery state reconcile from that intent on restart; add crash-point tests for each ordering.
Impact: high · Effort: l · Confidence: medium
Check/sensor: Add a fault-injection test: mock git update-ref or the store persist to raise after the first durable write, reopen the ledger/store and assert accept's recovery either completes the same acceptance or refuses with a specific half-committed-acceptance message; run under tests/sofa/test_delivery.py and tests/sofa/delivery_conformance.py.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery.py, tests/sofa/delivery_conformance.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Delivery.accept advances the experiment ref with git update-ref, reads and updates the ledger's deliveries table, and the delivery state is persisted through the store metadata in a separate write. There is no visible transaction or write-ordering protocol across these three durable stores, so a crash between them leaves either the ref advanced while the delivery record still names the old head, or the delivery/ledger row committed while the ref did not move. The compare-and-swap on update-ref makes a simple retry fail rather than complete recovery.
Finding key: accept-multi-store-crash-window
