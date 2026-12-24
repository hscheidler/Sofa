---
schema: 1
id: sofa-b43ifo2fyvdn4tpf
title: Centralize the runs column projection and migration list
type: chore
created: '2026-12-24T06:12:37Z'
author: sofa
source: null
external_ref: sofa:quality-review:9f1b428b19c25a94815dbefba939159c
links:
- type: duplicates
  target: sofa-6hai2dwzmqphkdtz
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component ledger · component level
Location: src/diwan/__init__.py:Ledger.create / Ledger.__init__ / report
Observed: The column list and optional-column handling are duplicated between writer and reader.
Expected: One column definition table drives DDL, migrations and compatible read projections.
Evidence: create() defines runs columns inline; __init__ loops `for column, kind in (("error","TEXT"),("error_class","TEXT"),("progress","INTEGER"))` issuing ALTERs; report() builds `columns = {row["name"] for row in db.execute("PRAGMA table_info(runs)")}` and emits `NULL AS` projections for optional error fields.
Suggested change: Define RUNS_COLUMNS = (name, sql_type, nullable/default) once and derive the CREATE TABLE, ALTER migration statements and report's compatibility projection from it.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Test that adding a column to the central definition yields it in create(), migration and report projections; source check that the runs column list is declared once.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The runs table layout is encoded in three places: the CREATE TABLE string in create(), the ALTER migration tuple in __init__, and report()'s PRAGMA-based column projection for error/error_class. Adding a runs column requires coordinated edits in all three, which is fragile for an online-migrated schema.
Finding key: ledger-runs-column-duplication
