---
schema: 1
id: sofa-r4hl5cgvqczrflrz
title: Delivery issues raw SQL against ledger tables and owns ledger schema
type: chore
created: '2026-12-21T06:34:31Z'
author: sofa
source: null
external_ref: sofa:quality-review:e39f5f9312e55d29397302d032c3af17
links:
- type: duplicates
  target: sofa-qkknji6lah4vxph3
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component delivery · component level
Location: src/sofa/delivery.py:Delivery.__init__, Delivery.claim, Delivery.accept
Observed: Two components own one persistence schema: the ledger owns the database, delivery owns the deliveries table and run/pool queries.
Expected: Delivery talks to a ledger API (e.g. deliveries(item), pool_paused(), active_run_pin(...), record_delivery(...)) and never embeds SQL or reaches into run-pin internals.
Evidence: Delivery.__init__ runs "CREATE TABLE IF NOT EXISTS deliveries(...)"; claim reads "SELECT paused FROM pool" and "SELECT 1 FROM runs WHERE state NOT IN ('done','failed','cancelled')"; accept reads "SELECT * FROM deliveries WHERE item=?"; accept also mutates the ref directly with git(repo, "update-ref", REF, head, base). Delivery.model() also queries runs via json_extract(pin,'$.delivery_key') and inspects run states.
Suggested change: Move deliveries-table DDL and the pool/run queries behind named Ledger methods, and have Delivery call them; keep ref update in a candidate_checks/repo helper rather than in accept().
Impact: high · Effort: m · Confidence: high
Check/sensor: grep -n 'CREATE TABLE\|FROM deliveries\|FROM pool\|FROM runs' src/sofa/delivery.py; python -m unittest tests.sofa.test_delivery_pin_actor tests.sofa.test_delivery
Affected paths: src/sofa/delivery.py, src/diwan/__init__.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Delivery creates and queries the ledger's deliveries/pool/runs tables directly instead of using a ledger interface, so the storage schema for deliveries, pool pauses and run state spans both components with no contract between them. A schema change in the ledger silently breaks delivery.
Finding key: delivery-ledger-sql-coupling
