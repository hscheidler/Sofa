---
schema: 1
id: sofa-xryzhxfw4mtkmjmc
title: Ledger.settle refuses invalid usage but does not preserve pending request on
  ValueError from reported_cost validation
type: chore
created: '2026-12-24T06:34:46Z'
author: sofa
source: null
external_ref: sofa:quality-review:124f630055b087fd163ef57b0f64827b
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component ledger · function level
Location: src/diwan/__init__.py:Ledger.settle
Observed: settle raises bare ValueError from define `units` for bad reported_cost alongside Refused for policy conflicts, and tests do not assert whether the pending request/subsequent state is left intact after the ValueError.
Expected: All settlement-input refusals surface through one declared error contract (or documented subclass), the pending request keeps its reservation after any refusal, and the refusal path is asserted for state consistency.
Evidence: tests/diwan/test_ledger_reported_cost.py:test_settle_refuses_invalid_reported_cost asserts `with self.assertRaises(ValueError)` while the adjacent conflicting-replay case asserts `Refused`; the same method raises plain `Refused` for state conflicts and `ValueError` for malformed operands.
Suggested change: Route reported_cost validation through a typed Refused (or a dedicated InvalidUsage(Refused)) and add a test that after each refusal the request is still pending and can be settled with valid operands.
Impact: medium · Effort: s · Confidence: high
Check/sensor: tests/diwan/test_ledger_reported_cost.py::ReportedCostTests.test_settle_refuses_invalid_reported_cost plus a new assertion that the request row remains state='pending' after ValueError.
Affected paths: src/diwan/__init__.py, tests/diwan/test_ledger_reported_cost.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The ledger is supposed to keep an uncertain request's reservation when settlement fails. `settle` validates `reported_cost` with `units()`, which raises `ValueError` for negative/NaN/True. Tests treat ValueError as expected. But callers see an undifferentiated ValueError instead of a `Refused` contract, and the pending reservation state is not documented/verified; a caller cannot distinguish bad input from a transient failure. Standardize the failure contract and verify the request stays pending.
Finding key: settle-invalid-operand-error-contract
