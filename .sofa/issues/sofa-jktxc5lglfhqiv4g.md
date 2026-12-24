---
schema: 1
id: sofa-jktxc5lglfhqiv4g
title: Test modules duplicate the runs/requests DDL instead of documenting or sharing
  one fixture contract
type: chore
created: '2026-12-24T06:25:19Z'
author: sofa
source: null
external_ref: sofa:quality-review:d8545478cc4b8ed1b31a60cde54bbc99
links:
- type: duplicates
  target: sofa-knolgbk4sir6gkew
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component ledger · component level
Location: tests/sofa/test_report_foreign_ledger_gate.py, tests/sofa/test_report_ledger_column_contract.py, tests/sofa/test_report_ledger_shape.py, tests/sofa/test_report_ledger_shape_surface.py
Observed: Four competing inline schema definitions with no shared source or comment tying them to the ledger's documented column contract.
Expected: One documented fixture helper (or constants exported from diwan) defines the runs/requests shapes the report reader is contracted to accept, and each test says which documented contract it samples (full ledger, runs-only, requests-only, column-degraded).
Evidence: Smell record test-code duplication (high confidence): 'The runs/requests DDL and the create-connect-commit-close fixture dance are re-implemented in four modules' with the listed column lists, including runs(id TEXT, issue TEXT, ...) in the shape-surface setUp vs runs(id, item, step, state, timestamp, error, error_class) elsewhere.
Suggested change: Introduce one shared test helper module (or constants) documenting the canonical runs/requests column shapes and the degraded variants, replace the four inline DDL blocks, and align the `issue` vs `item` column to the real schema with a comment pointing at the ledger contract.
Impact: medium · Effort: m · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_report_foreign_ledger_gate tests.sofa.test_report_ledger_column_contract tests.sofa.test_report_ledger_shape tests.sofa.test_report_ledger_shape_surface -- after extracting a shared fixture, grep for 'CREATE TABLE runs' should find it in one place.
Affected paths: tests/sofa/test_report_foreign_ledger_gate.py, tests/sofa/test_report_ledger_column_contract.py, tests/sofa/test_report_ledger_shape.py, tests/sofa/test_report_ledger_shape_surface.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Four test modules each hand-write LEDGER-shaped SQLite DDL with different and sometimes stale columns, so the tests document conflicting pictures of the ledger schema: test_report_foreign_ledger_gate.py creates runs(id, item, step, state, timestamp, error, error_class); test_report_ledger_column_contract.py declares RUNS_DDL with id INTEGER and RUNS_COLUMNS; test_report_ledger_shape.py creates requests(route, input, output, cost); test_report_ledger_shape_surface.py creates a different runs(id, issue, state, error_class) (column `issue`, not `item`). None of them reference the real Ledger.create schema, so a reader cannot tell which shape is authoritative and the fixtures drift silently.
Finding key: ledger-report-ddl-duplication-docs
