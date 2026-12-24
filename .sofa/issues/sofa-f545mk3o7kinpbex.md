---
schema: 1
id: sofa-f545mk3o7kinpbex
title: Document the ledger's public API contract (units, Refused/HardLimit, state
  vocabulary, schema ownership)
type: chore
created: '2026-12-24T06:24:00Z'
author: sofa
source: null
external_ref: sofa:quality-review:bc63bbcf4ddb4d3e412cb7ab62e1a03d
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component ledger · component level
Location: src/diwan/__init__.py:1 (module docstring) and Ledger class
Observed: The ledger's public data model, state machine, units and error contract are undocumented; consumers and tests re-derive them from SQL and prose comments.
Expected: A reader of src/diwan/__init__.py can learn, without reading every method: the tables and columns the ledger owns, the tables it borrows from other components, the run/request state vocabulary, the money unit boundary, and which exceptions each public entry point raises.
Evidence: Module docstring is a single sentence. Tests must reconstruct the contract from prose: tests/diwan/test_ledger_prior_runs.py docstring says a rename of 'the table, a column or a state literal must fail here, never silently stop a session resume in the runner'; tests/sofa/test_report_ledger_column_contract.py hardcodes RUNS_DDL = CREATE TABLE runs (id INTEGER, item TEXT, step TEXT, state TEXT, timestamp TEXT, error TEXT, error_class TEXT) because no shared schema definition is documented or exported; four separate test modules each inline their own runs/requests DDL (test_report_foreign_ledger_gate.py, test_report_ledger_column_contract.py, test_report_ledger_shape.py, test_report_ledger_shape_surface.py).
Suggested change: Write a module-level docstring section 'Ledger contract' (owned tables, borrowed tables, state vocabulary, units, refusals, pause tokens) plus per-method docstrings on the public entries (admit, begin_request, settle, complete, published, cancel, abandon, retire_local_attempt, pause/resume, clear_*_pause, set_budget, prior_runs, report); centralise the runs/requests column lists as module constants and reference them from the docstring and DDL.
Impact: high · Effort: m · Confidence: high
Check/sensor: Add a doctest-style doc check: python -c "import diwan; assert 'units' in (diwan.__doc__ or '') and 'Refused' in diwan.Ledger.__doc__" -- after the contract is written, plus a schema test that asserts Ledger.create(path,1,1) produces exactly the documented column sets via PRAGMA table_info.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

src/diwan/__init__.py is the schema/money/policy owner for the whole product but its only module documentation is one line: 'Chufu's metered step ledger. An uncertain request keeps its reservation.' Consumers outside the package (sofa.report, sofa.decisions, sofa.delivery, sofa.runner, sofa.backup, sofa.improvements) read and write the ledger tables with raw SQL, so the authoritative contract — table/column layout, run and request state vocabularies, pico-dollar units, which exceptions signal which refusal, which tables the ledger does NOT create (recovery_ops, deliveries, check_attempts, raw_copies), and the meaning of the reserved/uncertain/pending rule — exists nowhere a maintainer can read. The project memory note 'schema-diwan' is referenced by architecture/notes but no such note is in the supplied memory set, and the docstrings that do exist (e.g. unsettled_reservations: 'One reader under the older name: reserved_with_pending is the same read-only query') document duplication instead of behavior. Add a module-level contract block (or a schema-diwan note) covering: Ledger.create's tables and CONCURRENCY_INDEXES, the online migrations in __init__ (DROP INDEX slot, error/error_class/progress/reported_cost ALTERs), pool pause tokens ('unreconciled provider request', 'budget-exhausted', 'provider budget-exhausted'), the state literals ('reserved','publishing','done','failed','cancelled','settled','pending'), the 10**12 pico-dollar scale and 2**62 bound in units(), and which exception (Refused / HardLimit / CorrectionLimit / ValueError) each entry point raises.
Finding key: ledger-public-contract-undocumented
