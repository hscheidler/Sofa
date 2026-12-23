---
schema: 1
id: sofa-iyazfzbio5iuwmzd
title: Delivery reads the pool pause flag and in-flight runs with its own SQL, so
  the operator stop control is checked non-atomically
type: chore
created: '2026-12-21T07:01:21Z'
author: sofa
source: null
external_ref: sofa:quality-review:078fe2593057359b8e4122cc4e2260b0
links:
- type: duplicates
  target: sofa-eqefqhu7wnbfg27r
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component delivery · component level
Location: src/sofa/delivery.py:Delivery.claim
Observed: The pause control and the exclusive-admission control are evaluated outside the ledger transaction that admits the run, so both can be bypassed by a concurrent pause or claim; storage for runs/pool has two owners with no interface.
Expected: Pause and in-flight checks are evaluated inside the ledger's own transaction (or by a ledger API call that refuses the admit), so no run can be admitted while the pool is paused or another run is in flight; delivery holds no SQL against the ledger schema.
Evidence: Recorded high-confidence broken-modularization evidence: Delivery.__init__ runs "CREATE TABLE IF NOT EXISTS deliveries(...)"; claim reads "SELECT paused FROM pool" and "SELECT 1 FROM runs WHERE state NOT IN ('done','failed','cancelled')"; accept reads "SELECT * FROM deliveries WHERE item=?"; accept also mutates the repository ref directly via git(repo, "update-ref", REF, head, base).
Suggested change: Add ledger entry points that (a) report pause and in-flight state inside the admit transaction and (b) own the deliveries row, then replace delivery's raw SQL with those calls; keep the ref update behind the same guard, re-asserting the pause state immediately before the CAS update-ref.
Impact: high · Effort: m · Confidence: medium
Check/sensor: A test that pauses the pool between Delivery.claim's capacity/paused read and ledger.admit (monkeypatched read) and asserts no run is admitted, plus a source guard asserting src/sofa/delivery.py contains no 'SELECT'/'CREATE TABLE'/'INSERT' over ledger tables (python -m unittest tests.sofa.test_delivery -v).
Affected paths: src/sofa/delivery.py, src/diwan/__init__.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Delivery creates and queries ledger tables directly (CREATE TABLE deliveries, SELECT paused FROM pool, SELECT 1 FROM runs WHERE state NOT IN (...), SELECT * FROM deliveries WHERE item=?) and then admits the run through ledger.admit as a separate step. The pause flag and the single-in-flight-run rule are therefore advisory: a human pausing the pool, or a second delivery claiming the same slot, between the read and the admit is not observed, and the admission proceeds. The same queries also drift from the ledger's own schema and invariants, so an authorization-relevant state (paused, run state) is read without the owner's transaction.
Finding key: delivery-ledger-sql-pause-toctou
