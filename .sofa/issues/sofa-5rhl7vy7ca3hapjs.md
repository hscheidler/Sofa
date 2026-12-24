---
schema: 1
id: sofa-5rhl7vy7ca3hapjs
title: Break admit and retire_local_attempt into named steps
type: chore
created: '2026-12-24T06:08:26Z'
author: sofa
source: null
external_ref: sofa:quality-review:b5662f690e58065239a0ad34f3832bba
links:
- type: duplicates
  target: sofa-defwd7yivxpn2ec5
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component ledger · component level
Location: src/diwan/__init__.py:Ledger.admit / Ledger.retire_local_attempt
Observed: Admission and retirement are monolithic procedures with implicit intermediate state and deeply nested conditionals, so a defect in one rule (e.g. classifier-slot arbitration, pause reconciliation) can only be caught through the full method.
Expected: Each method is a short orchestration over named private steps (e.g. _validate_candidate, _check_pause_or_recovery, _budget_for, _insert_run; _reconcile_pending, _load_transcript_error, _unpause_if_idle) so rules can be reasoned about and unit-tested individually.
Evidence: Smells recorded: 'long function' on admit — 'Single method handles hold checks, pause/recovery arbitration, active-run conflict checks, classifier-slot validation, token/iteration validation, hard/soft budget calculation, run insertion, recovery progress update, soft-limit event, and exhaustion pause'; 'excessive nesting' — 'Control flow nests transaction -> hold/pause/recovery checks -> candidate loop -> classifier/active-run/budget conditionals -> insert/update within one method'; 'long function' on retire_local_attempt — 'combines transcript discovery, two separate write transactions, pin/ownership/state validation, pending-request reconciliation, error cleaning/classification, run update, conditional pool unpause, and event emission' (six parameters besides self).
Suggested change: Extract the validation, budget calculation, run insertion and pause/recovery arbitration out of admit into private helpers with explicit inputs/return values; split retire_local_attempt into transcript-error resolution, pending-request reconciliation and pause clearing helpers.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Split admit/retire_local_attempt and re-run tests/diwan/test_ledger_max_input_units.py, tests/diwan/test_ledger_set_budget.py and tests/sofa/test_ledger_wedge_sweep.py; add focused unit tests per extracted step.
Affected paths: src/diwan/__init__.py, tests/sofa/test_ledger_wedge_sweep.py, tests/diwan/test_ledger_max_input_units.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Two methods carry many sequential policy decisions with deep nesting and local variables, making the admission and retirement contracts hard to follow and test in isolation; their long bodies are also where the scattered schema/state/policy literals pile up.
Finding key: ledger-long-functions
