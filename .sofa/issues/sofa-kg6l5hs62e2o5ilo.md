---
schema: 1
id: sofa-kg6l5hs62e2o5ilo
title: Replay lookup scans the runs table via json_extract and Delivery issues its
  own DDL per instance
type: chore
created: '2026-12-21T06:56:40Z'
author: sofa
source: null
external_ref: sofa:quality-review:3f3623f51429e209987c86244082a2e3
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-performance · component delivery · function level
Location: src/sofa/delivery.py:Delivery.model
Observed: The replay match cannot use an index, so its cost is linear in the number of admitted runs (i.e. total metered turns) on every step; DDL and ad-hoc SELECTs run through the delivery instance rather than the ledger API, so construction performs a write statement that serialises against concurrent claimers.
Expected: Replay lookup is a point lookup on an indexed column; schema creation happens once in the ledger's own migration; delivery reads run state and pool state only through ledger methods, so no DDL or unindexed scan occurs on the hot admission path.
Evidence: Recorded observations of the file: `Delivery.__init__` runs `"CREATE TABLE IF NOT EXISTS deliveries(...)"`; `Delivery.model` queries `runs` by `json_extract(pin,'$.delivery_key')` and inspects run states; `claim` runs `SELECT paused FROM pool` / `SELECT 1 FROM runs WHERE state NOT IN (...)`; `accept` runs `SELECT * FROM deliveries WHERE item=?`. No index or expression index on the JSON path is created anywhere in the module.
Suggested change: Add a `delivery_key` column (populated at admit) with an index, have the ledger expose `run_by_delivery_key()` and own `deliveries` table creation, and switch `Delivery.__init__`/`model`/`accept` to those methods.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Test with a fake ledger DB seeded with 5k runs asserting `EXPLAIN QUERY PLAN` for the replay lookup reports an index search, and a construction test that records `db.execute` calls (extend tests/sofa/test_delivery_pin_actor.py's `_DB` recorder) asserting no `CREATE TABLE` is issued by `Delivery(...)`.
Affected paths: src/sofa/delivery.py, src/diwan/__init__.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The optimistic-resume lookup for a delivery turn filters `runs` by a JSON path with no expression index, so each metered model turn scans a table that grows by one row per turn, and the class creates its `deliveries` table on every construction. Workload: one admission per model step per task round; ledger rows accumulate for the project's whole history. Store `delivery_key` in a real column (or add an index on `json_extract(pin,'$.delivery_key')`), move `CREATE TABLE` into the ledger's schema/`Ledger.create` path, and run the lookup outside the admission write transaction.
Finding key: json-extract-run-scan
