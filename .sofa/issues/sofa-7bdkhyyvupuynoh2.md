---
schema: 1
id: sofa-7bdkhyyvupuynoh2
title: delivery creates and queries ledger SQL tables directly, bypassing ledger migrations
type: chore
created: '2026-12-21T06:39:59Z'
author: sofa
source: null
external_ref: sofa:quality-review:e09b20aa43f0777362cc0855ad5b9383
links:
- type: duplicates
  target: sofa-2w7akzmcnxojl6va
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component delivery · class level
Location: src/sofa/delivery.py:Delivery.__init__
Observed: delivery defines a ledger table and reads/writes ledger-owned tables via inline SQL instead of calling a ledger API; no schema version or migration hook is visible for the deliveries table.
Expected: All ledger tables, indexes and migrations are owned by diwan; delivery uses ledger methods for admission, run state, pool pause and delivery records, so schema evolution is centralized and old databases are migrated or rejected with a named error.
Evidence: The recorded smell evidence for src/sofa/delivery.py:Delivery.__init__, claim and accept lists CREATE TABLE IF NOT EXISTS deliveries(...), SELECT paused FROM pool, SELECT 1 FROM runs WHERE state NOT IN ('done','failed','cancelled'), and SELECT * FROM deliveries WHERE item=?. The module import header shows diwan is the ledger component, yet delivery issues raw SQL against its database.
Suggested change: Move the deliveries table definition and all delivery-related SQL into diwan with a schema-versioned migration; replace delivery's raw execute calls with ledger methods and add a migration test for an existing ledger database.
Impact: high · Effort: l · Confidence: high
Check/sensor: grep -R "CREATE TABLE\|SELECT paused FROM pool\|FROM deliveries" src/sofa src/diwan; add a migration test that opens a ledger database created before the deliveries table and asserts delivery fails cleanly or the ledger migrates it.
Affected paths: src/sofa/delivery.py, src/diwan/__init__.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Delivery.__init__ runs CREATE TABLE IF NOT EXISTS deliveries(...), claim reads pool/runs tables with raw SQL, and accept reads SELECT * FROM deliveries. The delivery component therefore owns schema fragments and migration behavior for the spend ledger. CREATE TABLE IF NOT EXISTS does not add columns to an existing table, so any future schema change in delivery either silently fails on old databases or requires a manual migration that the ledger component does not know about. Runs/pool ownership is also split between delivery and ledger with no interface.
Finding key: delivery-owns-ledger-sql
