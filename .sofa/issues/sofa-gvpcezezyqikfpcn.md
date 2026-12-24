---
schema: 1
id: sofa-gvpcezezyqikfpcn
title: Unify duplicated test ledger fixtures across the report test modules
type: chore
created: '2026-12-24T06:04:43Z'
author: sofa
source: null
external_ref: sofa:quality-review:ec512da8f268402cb1b445f1842a8154
links:
- type: duplicates
  target: sofa-2aqdcpq42babpk3s
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component ledger · component level
Location: tests/sofa/test_report_foreign_ledger_gate.py:_Store; tests/sofa/test_report_ledger_shape_surface.py:_Store; tests/sofa/test_report_ledger_column_contract.py:_runs_only_ledger; tests/sofa/test_report_ledger_shape.py:_seed
Observed: The runs-only ledger fixture and the stub store are copied into four test modules with slight variations (e.g. `list() -> []` vs `list(**kwargs) -> []`).
Expected: One shared test helper module providing the runs-only/well-formed ledger factory and a minimal stub Store, imported by the four report test modules.
Evidence: Four independent runs-table DDL definitions appear across the four files; `_Store` and `_FakeStore` stubs with `list()`/`ready()`/`health()` are declared in test_report_foreign_ledger_gate.py and test_report_ledger_shape_surface.py, and `_FakeStore` is re-declared verbatim inside two methods of the shape-surface file.
Suggested change: Create a shared tests/sofa/ledger_fixtures.py exposing `runs_only_ledger(tmpdir)`, `well_formed_ledger(tmpdir)` and a `StubStore` class (list/ready/health), then have the four report test modules import and reuse them.
Impact: low · Effort: s · Confidence: high
Check/sensor: Refactor then run `python -m unittest discover -s tests/sofa -p 'test_report_*.py'`; assert no duplicate CREATE TABLE runs DDL remains across those files.
Affected paths: tests/sofa/test_report_foreign_ledger_gate.py, tests/sofa/test_report_ledger_shape_surface.py, tests/sofa/test_report_ledger_column_contract.py, tests/sofa/test_report_ledger_shape.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The runs/requests DDL and the create-connect-commit-close fixture dance are re-implemented in four report test modules: `test_report_foreign_ledger_gate.py` inlines `CREATE TABLE runs (id,item,step,state,timestamp,error,error_class)`, `test_report_ledger_column_contract.py` defines RUNS_DDL/RUNS_COLUMNS plus `_ledger_file`/`_runs_only_ledger`, `test_report_ledger_shape.py` defines `_seed(path, statements)` with the same two CREATE TABLE statements, and `test_report_ledger_shape_surface.py` inlines a fourth runs-table DDL in setUp. Each stub `_Store` class is also near-identical across the modules and duplicated verbatim inside two methods. This quadruples maintenance of the fixture contract that the report reader depends on and lets one module's fixture drift from the others while all still claim to test the same ledger shape.
Finding key: report-test-fixture-duplication
