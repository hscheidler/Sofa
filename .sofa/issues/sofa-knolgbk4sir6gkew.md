---
schema: 1
id: sofa-knolgbk4sir6gkew
title: Ledger tests re-implement the same runs/requests DDL and fixture dance in four
  modules
type: chore
created: '2026-12-24T06:33:46Z'
author: sofa
source: null
external_ref: sofa:quality-review:935104179301f50f023e70756e58073f
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component ledger · file level
Location: tests/sofa/test_report_foreign_ledger_gate.py:test_runs_table_without_requests_degrades_to_empty_cost; tests/sofa/test_report_ledger_column_contract.py:_runs_only_ledger; tests/sofa/test_report_ledger_shape.py:test_requests_only_ledger_keeps_the_cost_half; tests/sofa/test_report_ledger_shape_surface.py:setUp
Observed: Four separate DDL/fixture implementations for the same half-formed ledger shapes, with inconsistent column sets and id types.
Expected: One shared test helper builds runs-only, requests-only and malformed ledgers so the shapes are defined once and tests state only their intent.
Evidence: The runs/requests DDL and the create-connect-commit-close fixture dance are re-implemented in four modules: inline `CREATE TABLE runs (id TEXT, item TEXT, step TEXT, state TEXT, timestamp TEXT, error TEXT, error_class TEXT)` plus insert in test_report_foreign_ledger_gate.py, RUNS_DDL/RUNS_COLUMNS constants plus `_ledger_file` in test_report_ledger_column_contract.py, `_seed(path, statements)` with the same two CREATE TABLE statements in test_report_ledger_shape.py, and a fourth inline runs-table DDL in the shape-surface setUp.
Suggested change: Add a shared helper module with builders for runs-only, requests-only, tableless and malformed ledgers, and reuse it across the four report test modules.
Impact: medium · Effort: s · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_report_foreign_ledger_gate tests.sofa.test_report_ledger_column_contract tests.sofa.test_report_ledger_shape tests.sofa.test_report_ledger_shape_surface
Affected paths: tests/sofa/test_report_foreign_ledger_gate.py, tests/sofa/test_report_ledger_column_contract.py, tests/sofa/test_report_ledger_shape.py, tests/sofa/test_report_ledger_shape_surface.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Four report/ledger test modules each hand-write a runs/requests table and connect-commit-close fixture, with slight variations (one has no `state`, one uses INTEGER id, one inserts two rows). Drift between these fixtures makes it hard to tell whether a failure reflects a contract change or a test-fixture difference. Extract a shared ledger fixture helper module for the report/ledger tests.
Finding key: ledger-report-test-fixture-duplication
