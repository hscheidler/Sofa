---
schema: 1
id: sofa-3ghszalzl6jifaxs
title: Untrusted USD/token inputs validated ad hoc in settle and budget methods
type: chore
created: '2026-12-24T06:39:07Z'
author: sofa
source: null
external_ref: sofa:quality-review:510b664261d84004fe05e4801119eab3
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component ledger · function level
Location: src/diwan/__init__.py:Ledger.settle / Ledger.set_budget / units
Observed: Each entry point re-implements validation and error type choices.
Expected: One validated numeric boundary for all public ledger inputs with tests for malformed/oversized values.
Evidence: tests show settle rejects negative/nan/bool reported_cost and set_budget rejects nonnumeric values, while `units` rejects non-finite/out-of-range decimals; validation is spread across methods.
Suggested change: Extract validated normalization helpers for USD, tokens, and iteration counts and call them before any state change.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: tests/diwan/test_ledger_reported_cost.py; tests/diwan/test_ledger_set_budget.py; extend with exhausting boundary values.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

settle validates reported_cost and compares token maxima, set_budget rejects bad amounts, but validation logic is duplicated and relies on exceptions from decimal/units. Ensure every external numeric input is validated consistently and bounded.
Finding key: ledger-input-validation-duplication
