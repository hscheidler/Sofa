---
schema: 1
id: sofa-defwd7yivxpn2ec5
title: Ledger.admit is a long nested method mixing validation, budget math and state
  writes
type: chore
created: '2026-12-24T06:30:42Z'
author: sofa
source: null
external_ref: sofa:quality-review:d5dd309dca3e6990ac25be4a03a78c87
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component ledger · file level
Location: src/diwan/__init__.py:Ledger.admit
Observed: One method nests a transaction, hold/pause/recovery checks, a candidate loop, classifier/active-run/budget conditionals and the insert/update in a single body.
Expected: Admission is a short orchestrator calling named helpers for validation, budget evaluation, conflict checking and exhaustion recording.
Evidence: Single method handles hold checks, pause/recovery arbitration, active-run conflict checks, classifier-slot validation, token/iteration validation, hard/soft budget calculation, run insertion, recovery progress update, soft-limit event, and exhaustion pause.
Suggested change: Split admit into private helpers such as _validate_pin, _period_spend, _check_active_conflicts, _record_exhaustion, leaving admit as a linear sequence of calls.
Impact: high · Effort: m · Confidence: high
Check/sensor: Refactor then run tests/diwan and tests/sofa/test_ledger_wedge_sweep.py; measure method length via python -c with inspect.getsource
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`Ledger.admit` combines hold checks, pause/recovery arbitration, active-run conflict checks, classifier-slot validation, token/iteration validation, hard/soft budget calculation, run insertion, recovery progress update, soft-limit event and exhaustion pause, with transaction -> checks -> loop -> conditionals nested in one body. A reader cannot follow the admission rule without holding all branches at once. Extract named helpers (validate pin, compute budget/period spend, check conflicts, record exhaustion) so the top-level flow reads as ordered steps.
Finding key: ledger-admit-long-nested
