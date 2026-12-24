---
schema: 1
id: sofa-spabfqykuyior4xi
title: Ledger.admit and Ledger.retire_local_attempt emit failures but leave partial
  writes with no compensating transaction proof
type: chore
created: '2026-12-24T06:34:17Z'
author: sofa
source: null
external_ref: sofa:quality-review:2be5e32374f05687772e8691d1c27694
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component ledger · function level
Location: src/diwan/__init__.py:Ledger.admit
Observed: No in-scope test asserts the post-failure state after `admit` raises HardLimit (pause persisted, no stale reserved run) or after `retire_local_attempt` is interrupted between its two write transactions.
Expected: Each refusal path leaves a documented, test-pinned state: either nothing written or the pause + queued state intended, so callers can recover without manual repair.
Evidence: Heatmap observation: `admit` raises `HardLimit('budget-exhausted; work remains queued')` after persisting a pause while other methods raise plain `Refused`; `retire_local_attempt` performs 'two separate write transactions, pin/ownership/state validation, ... run update, conditional pool unpause, and event emission.'
Suggested change: Split each multi-transaction path so state changes and their failure behavior are explicit; add failure-injection tests asserting pool, runs, and requests after refusal/interruption.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Run a ledger test that forces HardLimit in admit and asserts pool paused reason and absence of a reserved run; simulate a mid-retire failure and assert run/request/pause state.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`admit` performs pause/recovery checks, insert and event writes, and later raises `HardLimit` after persisting a pause; `retire_local_attempt` combines two write transactions plus an event. The error paths (e.g. HardLimit after pause) need tests proving the pool pause and run state are consistent and retryable, not half-applied.
Finding key: admit-retire-partial-failure-state
