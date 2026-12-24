---
schema: 1
id: sofa-23mxzdtcvzx5ffzu
title: Collapse clear_unreconciled_pause and clear_reconciled_pause into one parameterised
  routine
type: chore
created: '2026-12-24T06:18:45Z'
author: sofa
source: null
external_ref: sofa:quality-review:1dd9c43d84c7283aab60148356e12337
links:
- type: duplicates
  target: sofa-6lqlbv23pr6fhqsh
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component ledger · component level
Location: src/diwan/__init__.py:Ledger.clear_unreconciled_pause; Ledger.clear_reconciled_pause; Ledger.retire_local_attempt
Observed: Two near-identical pause-clearing methods plus a third inline copy of the same rule.
Expected: One pause-clearing method with an explicit `require_idle`/scope parameter (and the retire path calling it) so the reconciliation rule has a single definition.
Evidence: Both methods query `paused`, guard on `'unreconciled provider request'`, return False when a pending request exists, run the same `pool SET paused=NULL,reset_at=NULL` update, and insert a `resume` event; the docstrings argue the difference is whether the pool must be idle. `retire_local_attempt` repeats the predicate inline: `UPDATE pool SET paused=NULL WHERE paused='unreconciled provider request' AND reset_at IS NULL AND period=(...) AND NOT EXISTS(SELECT 1 FROM requests q JOIN runs r ON r.id=q.run WHERE q.state='pending' AND r.report IS NOT NULL)`.
Suggested change: Implement `_clear_unreconciled_pause(db, *, require_no_active_runs, message)` and have both public methods and the retire path call it with their respective flags.
Impact: medium · Effort: s · Confidence: high
Check/sensor: tests/sofa/test_ledger_wedge_sweep.py C1/C4 cases assert pause-clearing and single ledger.recovered event
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`clear_unreconciled_pause` and `clear_reconciled_pause` repeat the same body: select `paused`, return False unless it equals 'unreconciled provider request', return False when any request is pending, `UPDATE pool SET paused=NULL, reset_at=NULL`, write a `resume` event. The reconciled variant only adds an active-run refusal and a different message — a parameter, not a separate abstraction — and `retire_local_attempt` re-encodes the same rule a third time as inline SQL. Three copies of one policy is a contract hazard: a fix to the pause-clearing rule can land in only two of them.
Finding key: ledger-pause-clear-duplication
