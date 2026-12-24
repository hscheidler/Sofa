---
schema: 1
id: sofa-lg5ogzuo4qa2b3wd
title: Centralise ledger schema and state vocabulary so writers, migrations and readers
  cannot drift
type: chore
created: '2026-12-24T06:06:26Z'
author: sofa
source: null
external_ref: sofa:quality-review:a142fc437d639378b40be206b1bbbd66
links:
- type: duplicates
  target: sofa-6hai2dwzmqphkdtz
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component ledger · component level
Location: src/diwan/__init__.py:Ledger.create / Ledger.__init__ / CONCURRENCY_INDEXES / report
Observed: Column lists, run/request state literals and the period-spend definition are hard-coded SQL fragments scattered across methods and the module-level report reader.
Expected: One definition each: a column/DDL declaration list used by both create() and __init__ migration and by report projection, named state constants used in every guard, and one period-spend query helper reused by admit/remaining/report.
Evidence: Smells recorded: 'shotgun surgery' — runs layout encoded three times: `CREATE TABLE runs(...)` in create(), migration loop `for column, kind in (("error","TEXT"),("error_class","TEXT"),("progress","INTEGER"))` in __init__, and report()'s `columns = {row["name"] for row in db.execute("PRAGMA table_info(runs)")}` with `detail += [name if name in columns else "NULL AS " + name for name in ("error","error_class")]`; 'repeated switch' — `state NOT IN ('done','failed','cancelled')` appears in CONCURRENCY_INDEXES (two statements), admit, resume and clear_unreconciled_pause, `state='reserved'` guards in cancel/begin_request/defer_local_attempt/retire_local_attempt/complete, `state='publishing'` in complete/published/abandon; 'shotgun surgery' — `SELECT COALESCE(SUM(cost),0) FROM requests JOIN runs ON runs.id=run WHERE period=?` appears identically in admit, remaining and report; `'unreconciled provider request'` is a bare string token compared/written across cancel, clear_unreconciled_pause, clear_reconciled_pause and retire_local_attempt.
Suggested change: Introduce module-level constants for run/request states and pause tokens, a single RUNS_COLUMNS/REQUESTS_COLUMNS declaration from which DDL, migration ALTERs and report column projection are generated, and a `_period_spend(db, period)` helper used by admit, remaining and report.
Impact: high · Effort: m · Confidence: high
Check/sensor: Add/extend a unit test that adds a runs column (as tests/diwan/test_ledger_reported_cost.py:test_open_migrates_an_existing_requests_table does for requests) and asserts report() projects it without editing more than one definition; grep check that the period-spend SQL and 'unreconciled provider request' each appear once.
Affected paths: src/diwan/__init__.py, tests/diwan/test_ledger_reported_cost.py, tests/sofa/test_report_ledger_column_contract.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The runs/requests layout, the terminal-state literal set and the period-spend SQL are each re-encoded in several places inside src/diwan/__init__.py. Adding or renaming a state or column requires lockstep edits in DDL, migration tuple, state guards, concurrency indexes and report projections, and mismatched edits surface as silent wrong reports rather than a failing test.
Finding key: ledger-schema-state-drift
