---
schema: 1
id: sofa-tk3wyyutx56dlez7
title: Legacy migration and column layout are encoded in three separate places
type: chore
created: '2026-12-24T06:33:22Z'
author: sofa
source: null
external_ref: sofa:quality-review:bec045ca33cbbf57407db272a58e5577
links:
- type: duplicates
  target: sofa-6hai2dwzmqphkdtz
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component ledger · file level
Location: src/diwan/__init__.py:Ledger.create / Ledger.__init__ / report
Observed: Migration, creation and reporting each hard-code their own copy of the runs columns; the `self.local` comment references non-existent `_connection`.
Expected: One declarative column/migration table drives creation, migration and report projection, with accurate comments.
Evidence: The runs table layout is encoded in three separate places: the CREATE TABLE runs(...) string in create(), the migration loop `for column, kind in (("error","TEXT"),("error_class","TEXT"),("progress","INTEGER"))` in __init__, and report()'s `columns = {row["name"] for row in db.execute("PRAGMA table_info(runs)")}` plus `detail += [name if name in columns else "NULL AS " + name for name in ("error","error_class")]`.
Suggested change: Define a single table/column declaration (name, type, migration order) and generate CREATE TABLE, ALTER loops and report's NULL-fill projection from it; fix the stale `_connection` comment.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: tests/diwan/test_ledger_reported_cost.py:test_open_migrates_an_existing_requests_table and tests/sofa/test_runner.py:LedgerMigrationReportTests
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The `runs` column set is defined in `create()`'s CREATE TABLE, again in `__init__`'s migration tuple (`error`, `error_class`, `progress`, plus the `requests.reported_cost` ALTER), and again in `report()`'s `PRAGMA table_info` projection. Adding or renaming a column requires coordinated edits in all three sites, and the migration code carries a stale comment (`see _connection/transaction` when the methods are `connection`/`transaction`). Centralize the column list and its migration steps so schema knowledge has one owner.
Finding key: ledger-column-layout-triplicated
