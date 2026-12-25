---
schema: 1
id: sofa-2zaumhj7hcahfd5v
title: Provider-reported cost and receipt replay trust caller-supplied values without
  checking the caller owns the request
type: chore
created: '2026-12-24T06:41:42Z'
author: sofa
source: null
external_ref: sofa:quality-review:61a9f1b041e869f3f5fe9f0d133dbdcb
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component ledger · component level
Location: src/diwan/__init__.py:Ledger.settle
Observed: Any caller that knows a pending request id can settle it with arbitrary token counts within the booked maxima and arbitrary non-negative `reported_cost`; receipt uniqueness is the only cross-run guard and it collides across runs instead of rejecting by owner.
Expected: Settlement should be restricted to the actor/connection that booked the request (carried on the request row), `reported_cost` should be range-checked against the route/period and the booked ceiling, and receipt conflicts should be reported without writing any partial state.
Evidence: `tests/diwan/test_ledger_reported_cost.py:test_settle_refuses_a_conflicting_reported_cost_replay` settles the same request twice with different `reported_cost`; `test_settle_refuses_invalid_reported_cost` lists the only rejected values (`-0.01, nan, True`). Nothing in the signature or tests ties the settle caller to the run/item, and `requests.receipt` is globally `UNIQUE`, not scoped. `settle` reads `SELECT pin FROM runs WHERE id=?` and compares route identity only.
Suggested change: Record the booking actor on the request row and require it at settle; validate `reported_cost` against the run's reserve/soft cap before write; scope receipt uniqueness per run or report a typed conflict without touching the request.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Add unit tests: settle a request owned by actor A from actor B and assert `Refused`; settle with `reported_cost` above `pin['reserve_usd']` and assert `Refused`/`ValueError`; `python -m unittest tests.diwan.test_ledger_reported_cost tests.diwan.test_ledger_max_output_units`.
Affected paths: src/diwan/__init__.py, tests/diwan/test_ledger_reported_cost.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`settle(request, receipt, actual_route, input_tokens, output_tokens, reported_cost=None)` accepts a receipt id, token counts and a provider-reported cost, verifies route identity and booked maxima, and then writes `cost` and `reported_cost` into the request. The request id is a direct object reference across the whole ledger (unscoped by item/actor), and the only idempotence/conflict guard is the unique `receipt` column. There is no check that the caller settling the request is the one that booked it, and `reported_cost` is trusted numerically (only `-0.01, nan, True` are rejected in tests). Because a settled request determines the pool's spent amount and hence remaining budget and pause decisions, a wrong or spoofed settle can either free budget or exhaust it, and the conflict path raises `Refused` after a database read that may have side effects if the transaction is reused. The tests cover negative/NaN/boolean `reported_cost` and the max-input/max-output operands, but not actor ownership or duplicate receipt across different runs.
Finding key: settle-unowned-reported-cost-trust
