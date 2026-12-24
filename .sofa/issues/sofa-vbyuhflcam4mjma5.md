---
schema: 1
id: sofa-vbyuhflcam4mjma5
title: Split Ledger.admit into validation, budget calculation and persistence helpers
type: chore
created: '2026-12-24T06:04:22Z'
author: sofa
source: null
external_ref: sofa:quality-review:652e3a6990b1038b02bd0e80d87ce000
links:
- type: duplicates
  target: sofa-defwd7yivxpn2ec5
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component ledger · component level
Location: src/diwan/__init__.py:Ledger.admit
Observed: One method owns all admission policy and persistence, making its branches hard to exercise individually and easy to regress when any one rule changes.
Expected: Admission is a short orchestrator calling named validation/budget/persistence helpers, each unit-testable, with the transaction scoped to persistence.
Evidence: A single method handles hold checks, pause/recovery arbitration, active-run conflict checks, classifier-slot validation, token/iteration validation, hard/soft budget calculation, run insertion, recovery progress update, soft-limit event, and exhaustion pause, with control flow nesting transaction -> checks -> candidate loop -> conditionals -> insert/update.
Suggested change: Split admit into private helpers: `_validate_candidate`, `_compute_budget`, `_insert_run`, `_apply_recovery_progress`, `_emit_soft_limit`; have admit thread a single transaction through them.
Impact: medium · Effort: l · Confidence: high
Check/sensor: Coverage report over Ledger.admit showing branch coverage of the nested conditionals; add unit tests for the extracted validation/budget helpers directly instead of only through admit.
Affected paths: src/diwan/__init__.py, tests/diwan/test_ledger_max_input_units.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`Ledger.admit` is one long, deeply nested method that performs hold checks, pause/recovery arbitration, active-run conflict checks, classifier-slot validation, token/iteration validation, hard/soft budget calculation, run insertion, recovery-progress update, soft-limit event emission and exhaustion pause, nested inside a single transaction. Because all of it lives in one body, the individual invariants (e.g. reservation bound, budget ceiling, classifier slot uniqueness) cannot be tested or reasoned about in isolation, and tests/diwan/test_ledger_max_input_units.py has to drive the whole path to reach the bound. Extract small helpers (`_validate_candidate`, `_budget_for`, `_insert_run`, `_note_soft_limit`) with the transaction opened only around the persistence step.
Finding key: ledger-admit-long-function
