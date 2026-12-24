---
schema: 1
id: sofa-jxb6l5zqnydwg6mz
title: Centralize the ledger's runs-column and schema-migration contract in one declaration
type: chore
created: '2026-12-24T06:02:57Z'
author: sofa
source: null
external_ref: sofa:quality-review:3d3aa9f0fcd0f95ca8de2b0be4bae46e
links:
- type: duplicates
  target: sofa-6hai2dwzmqphkdtz
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component ledger · component level
Location: src/diwan/__init__.py:Ledger.create / Ledger.__init__ / report
Observed: Column names, types and migration steps are repeated across create(), __init__() and report(); the report path re-derives the column set from SQLite metadata on every read.
Expected: One authoritative schema declaration (columns + types + migration additions) that schema creation, online migration and the report projection all consume, so a column change is a single-site edit.
Evidence: `create()` builds runs/requests DDL; `__init__` loops `for column, kind in (("error","TEXT"),("error_class","TEXT"),("progress","INTEGER"))` issuing ALTERs plus `DROP INDEX IF EXISTS slot`; `report()` computes `columns = {row["name"] for row in db.execute("PRAGMA table_info(runs)")}` and projects `detail += [name if name in columns else "NULL AS " + name for name in ("error","error_class")]`. No shared constant lists the runs columns.
Suggested change: Introduce module constants (e.g. RUNS_COLUMNS mapping name->type and MIGRATION_COLUMNS) used by `Ledger.create`, the `__init__` ALTER loop and `report()`'s projection; delete the per-call PRAGMA re-derivation in favour of that declaration.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add a unit test that mutates the single column-list constant and asserts create()/migration/report projection stay consistent; existing tests/diwan/test_ledger_reported_cost.py::test_open_migrates_an_existing_requests_table and tests/sofa/test_report_ledger_column_contract.py cover the two ends.
Affected paths: src/diwan/__init__.py, tests/diwan/test_ledger_reported_cost.py, tests/sofa/test_report_ledger_column_contract.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The `runs` table layout is encoded in three unrelated places in `src/diwan/__init__.py`: the `CREATE TABLE runs(...)` DDL in `Ledger.create`, the `ALTER TABLE ADD COLUMN` migration loop in `Ledger.__init__`, and the column-projection logic in `report()` that re-reads `PRAGMA table_info(runs)` and substitutes `NULL AS <name>` for missing columns. Adding or renaming a single runs column requires coordinated edits at all three sites, and a missed edit silently degrades report output rather than failing a test. `tests/diwan/test_ledger_reported_cost.py:test_open_migrates_an_existing_requests_table` already proves the migration path exists, so the column knowledge has two owners by design. Consolidate the column list, its types, and the migration steps into a single module-level declaration that both `create()`/`__init__` and the reporting reader derive from; the report reader can then build its SELECT projection from that declaration instead of probing `PRAGMA table_info` per call.
Finding key: ledger-runs-column-contract-split
