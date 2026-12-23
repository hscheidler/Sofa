---
schema: 1
id: sofa-2w7akzmcnxojl6va
title: Delivery reaches into the ledger's schema and the experiment ref instead of
  a declared storage interface
type: chore
created: '2026-12-21T06:41:33Z'
author: sofa
source: null
external_ref: sofa:quality-review:9aa8f40a85516109118164272564e29e
links:
- type: duplicates
  target: sofa-qkknji6lah4vxph3
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component delivery · component level
Location: src/sofa/delivery.py:Delivery.__init__, Delivery._claim, Delivery.accept
Observed: Delivery owns deliveries-table DDL and reads runs/pool rows by raw SQL, and it rewrites the experiment ref with a bare git call, so the persisted contract exists in two places with no interface between them.
Expected: One component owns each table and each ref; delivery consumes a declared, testable operation and never embeds column names or ref plumbing.
Evidence: Delivery.__init__ executes "CREATE TABLE IF NOT EXISTS deliveries(...)"; _claim runs "SELECT paused FROM pool" and "SELECT 1 FROM runs WHERE state NOT IN ('done','failed','cancelled')"; accept runs "SELECT * FROM deliveries WHERE item=?" and then git(repo, "update-ref", REF, head, base). diwan is imported only for CorrectionLimit, PROJECT_ACTOR, Refused, encode; no table or ref API is used.
Suggested change: Move the deliveries table definition and runs/pool reads into diwan methods (ensure_delivery, delivery_row, unsettled_run_exists, set_ref) and have Delivery call them; delete the inline SQL and the direct update-ref from delivery.py.
Impact: high · Effort: l · Confidence: high
Check/sensor: grep -n 'CREATE TABLE\|SELECT .* FROM \|update-ref' src/sofa/delivery.py must return no hits after the change; add a test that constructs Delivery against a ledger double that exposes only the declared API and asserts claim/accept work without sqlite rows (python -m unittest tests.sofa.test_delivery_pin_actor).
Affected paths: src/sofa/delivery.py, src/diwan/__init__.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Delivery issues raw SQL against tables it does not own and mutates the repository's experiment ref directly. A caller (or the ledger) cannot change the deliveries/runs/pool schema or the ref update discipline without knowing about delivery's inline copies, and two components silently share one storage contract. Expected: schema and ref mutation owned by diwan / candidate_checks behind named operations (e.g. ledger.delivery_row(item), ledger.admit_turn(...), a ref-update helper with documented preconditions).
Finding key: delivery-owns-ledger-schema
