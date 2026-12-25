---
schema: 1
id: sofa-6hai2dwzmqphkdtz
title: Consolidate schema layout and migrations of ledger tables into one owner
type: chore
created: '2026-12-24T06:14:31Z'
author: sofa
source: null
external_ref: sofa:quality-review:b4adb15b46ed6e96c55ccbcdb57211d2
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component ledger · class level
Location: src/diwan/__init__.py:Ledger.create/__init__; src/sofa/report.py:_ledger/recent_runs
Observed: Schema knowledge and migration policy are duplicated in read paths outside the ledger.
Expected: Schema layout, migrations, and read projections have one owner and explicit compatibility contracts.
Evidence: Ledger.create builds runs/requests DDL; Ledger.__init__ probes columns and runs ALTER migrations; Ledger.prior_runs uses PRIOR_RUNS_QUERY state literals. sofa.report._ledger independently checks sqlite_master and PRAGMA table_info. Tests assert both ledger and report shapes (tests/diwan/test_ledger_prior_runs.py, tests/sofa/test_report_ledger_shape.py).
Impact: high · Effort: l · Confidence: high
Check/sensor: Add a schema-change test that renames a runs column or state and verify only the ledger owner and one compatibility layer require changes; run tests/sofa/test_report_ledger_column_contract.py, test_report_ledger_shape.py, test_report_tableless_ledger.py, test_ledger_prior_runs.py.
Affected paths: src/diwan/__init__.py, src/sofa/report.py, tests/sofa/test_report_ledger_column_contract.py, tests/sofa/test_report_ledger_shape.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Schema and migration are scattered across the ledger's own DDL/migration and raw SQL in sofa readers such as report.py. Make one ledger schema owner and expose narrow read contracts so a column/state rename or pin-shape change has a single update point. This is the core unfinished change to centralize schema in src/diwan/__init__.py rather than in sofa.report.
Finding key: ledger-schema-owner
