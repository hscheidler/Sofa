---
schema: 1
id: sofa-csyy6ncqgnxrc5ry
title: Stop re-implementing ledger DDL and readers in test fixtures; share one ledger-shape
  helper
type: chore
created: '2026-12-24T06:08:50Z'
author: sofa
source: null
external_ref: sofa:quality-review:e4c0dc17e660e23221761c14cb3b5773
links:
- type: duplicates
  target: sofa-knolgbk4sir6gkew
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component ledger · component level
Location: tests/sofa/test_report_foreign_ledger_gate.py / test_report_ledger_column_contract.py / test_report_ledger_shape.py / test_report_ledger_shape_surface.py / tests/sofa/test_ledger_wedge_sweep.py
Observed: Each test module restates the ledger's table layout and store stub; violations of the real ledger schema go undetected and a schema change forces edits across many independent test files.
Expected: A single shared test helper (e.g. tests/ledger_fixtures.py or a diwan test support module) that builds ledger files via the real Ledger.create plus explicit degradation scenarios, and one shared store stub; tests that need to mutate pin JSON go through a public ledger accessor.
Evidence: Smells recorded: 'test-code duplication' — runs/requests DDL and create-connect-commit-close dance re-implemented in four modules (inline `CREATE TABLE runs (id TEXT, item TEXT, step TEXT, state TEXT, timestamp TEXT, error TEXT, error_class TEXT)` in test_report_foreign_ledger_gate.py, RUNS_DDL/RUNS_COLUMNS + `_ledger_file` in test_report_ledger_column_contract.py, `_seed(path, statements)` with the same CREATE TABLE pair in test_report_ledger_shape.py, a fourth inline DDL in test_report_ledger_shape_surface.py:setUp); near-identical `_Store` stubs in test_report_foreign_ledger_gate.py and test_report_ledger_shape_surface.py plus three `_FakeStore` copies; 'test-code duplication' — identical local `class RefusingStore` in two WedgeSweepTests cases; 'mystery guest' — test_a_malformed_pin_member_does_not_crash_or_wedge_the_sweep reaches `with self.ledger.transaction() as db:` and directly updates the `runs.pin` column via SQL.
Suggested change: Add a shared fixture module providing `make_ledger(path, runs=..., requests=..., tables=...)`, `runs_only_ledger(path)`, `corrupt_ledger(path)`, a `StubStore`, and a `write_pin(ledger, run, **fields)` helper implemented over the ledger API; replace the duplicated DDL and stub classes with it.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Grep for duplicate `CREATE TABLE runs`/`CREATE TABLE requests` and `class _Store`/`_FakeStore`/`RefusingStore` definitions under tests/; run the affected report and ledger suites after consolidation.
Affected paths: tests/sofa/test_report_foreign_ledger_gate.py, tests/sofa/test_report_ledger_column_contract.py, tests/sofa/test_report_ledger_shape.py, tests/sofa/test_report_ledger_shape_surface.py, tests/sofa/test_ledger_wedge_sweep.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Seven ledger test modules hand-roll runs/requests DDL, stub stores and pin JSON instead of using a shared helper, and several tests reach into the ledger's private schema. This duplicates the schema contract in tests, so a ledger column or pin change requires editing many test files and the tests pin wrong schemas (e.g. runs with an `issue` column that the ledger never creates).
Finding key: ledger-test-fixture-duplication
