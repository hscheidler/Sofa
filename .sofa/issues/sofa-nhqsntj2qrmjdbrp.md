---
schema: 1
id: sofa-nhqsntj2qrmjdbrp
title: Add regression tests for Ledger admission refusal paths that lack coverage
type: chore
created: '2026-12-24T06:26:26Z'
author: sofa
source: null
external_ref: sofa:quality-review:c6920f4abbb3a5a30f0ab9e07cd995c7
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component ledger · component level
Location: src/diwan/__init__.py:Ledger.admit
Observed: admit's failure branches (HardLimit, pause write, 'model-budget-exhausted' event, recovery_ops progress update) are unexercised by any in-scope test; only happy-path admission is asserted.
Expected: Each high-impact refusal in admit has a test asserting the raised exception type and the observable side effects (no run row, pool.paused value, events rows, unique-index rejection of a second active run for the same item/classifier slot).
Evidence: The in-scope diwan tests only call admit successfully (tests/diwan/test_ledger_max_input_units.py:reserve, test_ledger_max_output_units.py:booked_request, test_ledger_prior_runs.py, test_ledger_set_budget.py, test_ledger_reported_cost.py). No test asserts HardLimit('budget-exhausted; work remains queued'), the classifier-slot single-active check, or the CONCURRENCY_INDEXES active_item/active_model unique-index violations.
Suggested change: Add a test module that, for one active run per item and per classifier slot, asserts the second admit raises and that pool.paused/events record the exhaustion; include a budget-bound test (hard limit exceeded) asserting HardLimit and the persisted pause.
Impact: high · Effort: m · Confidence: high
Check/sensor: unittest tests/diwan/test_ledger_admit_refusals.py.
Affected paths: src/diwan/__init__.py, tests/diwan/
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Ledger.admit is the single most consequential method in the component (hold checks, pause/recovery arbitration, active-run conflict, classifier-slot validation, hard/soft budget, exhaustion pause), yet no test in scope exercises its refusal paths or pause/event side effects except indirectly through WedgeSweep. Without assertions on the side effects (row not inserted, pause written, event emitted), a mutation in admit's guard chain would pass the whole ledger suite.
Finding key: ledger-admit-refusal-evidence-gap
