---
schema: 1
id: sofa-nexezlhdk75wqi7f
title: Runner queries the ledger's private `runs` table with raw SQL
type: chore
created: '2026-12-20T04:15:39Z'
author: sofa
source: null
external_ref: sofa:quality-review:3f1b9439c9ed6f2a4761bab25dfe2eb0
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component runner · component level
Location: src/sofa/runner.py:_prior_model_session
Observed: Runner owns knowledge of the `runs` table, its columns, its `failed`/`cancelled` state literals, its `rowid` ordering, and its pin serialization format; a lookup fault `return None` makes the defect invisible.
Expected: The ledger exposes one narrow query (e.g. `ledger.prior_runs(item, step, run)`) returning already-decoded records; runner never names tables or columns.
Evidence: `with ledger.transaction() as db: rows = db.execute("SELECT id,pin,error_class FROM runs WHERE item=? AND step=? AND id<>? AND state IN ('failed','cancelled') ORDER BY rowid DESC LIMIT 8", (pin.get("item"), pin.get("step"), run)).fetchall()` followed by `json.loads(row["pin"])`.
Impact: high · Effort: m · Confidence: high
Check/sensor: `grep -n 'FROM runs' src/sofa/runner.py` returns nothing, plus a unit test that `_prior_model_session` calls the new Ledger method and resumes a session for a prior failed run.
Affected paths: src/sofa/runner.py, src/diwan/__init__.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`_prior_model_session` opens `ledger.transaction()` and hand-writes SQL against the ledger's schema (table name, columns, state literals, rowid ordering) then JSON-decodes the pin itself. This couples the coordinator to persistence details; a schema or state-vocabulary change in the ledger cannot be caught by any test and the surrounding `except Exception` swallows the failure, so session resume silently stops working. Move the query behind a ledger method.
Finding key: runner-ledger-raw-sql
