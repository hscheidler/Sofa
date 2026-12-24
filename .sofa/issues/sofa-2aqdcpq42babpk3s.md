---
schema: 1
id: sofa-2aqdcpq42babpk3s
title: Consolidate the duplicated ledger fixture and stub stores across report tests
type: chore
created: '2026-12-24T06:27:44Z'
author: sofa
source: null
external_ref: sofa:quality-review:107128c49ad27ba23357401509315c72
links:
- type: duplicates
  target: sofa-knolgbk4sir6gkew
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component ledger · component level
Location: tests/sofa/test_report_foreign_ledger_gate.py:_Store
Observed: Duplicated fixtures and duplicated assertions verify the same contract through several unrelated injection points.
Expected: One shared fixture module provides a runs-only ledger builder and a minimal stub store; each test module asserts only its discriminating condition.
Evidence: _Store defined in test_report_foreign_ledger_gate.py (list/ready) and test_report_ledger_shape_surface.py (list only), plus _FakeStore duplicated verbatim inside two methods of the shape-surface module; the runs DDL is re-inlined in test_report_foreign_ledger_gate.py, test_report_ledger_column_contract.py (RUNS_DDL), test_report_ledger_shape.py (_seed) and test_report_ledger_shape_surface.py:setUp; the empty-shape assertions (cost [], requests 0, spent_pico_usd 0) appear in three modules.
Suggested change: Extract a tests/sofa/_ledger_fixtures.py with runs_only_ledger(), well_formed_ledger() and StubStore, and delete the per-module copies; keep the differing assertions (e.g. report.build caller surface, column guards) distinct.
Impact: medium · Effort: m · Confidence: high
Check/sensor: python -m unittest discover -s tests/sofa -p 'test_report_*ledger*.py'
Affected paths: tests/sofa/test_report_foreign_ledger_gate.py, tests/sofa/test_report_ledger_shape_surface.py, tests/sofa/test_report_ledger_shape.py, tests/sofa/test_report_ledger_column_contract.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Five report-ledger test modules re-implement the same runs/requests DDL, the create-connect-commit close dance and near-identical _Store stubs, so schema changes must be mirrored in five places and the modules assert the same empty-shape quad three times.
Finding key: report-ledger-test-duplication
