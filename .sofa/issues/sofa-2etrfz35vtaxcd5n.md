---
schema: 1
id: sofa-2etrfz35vtaxcd5n
title: Extract the duplicated pause-clearing policy into one parameterized ledger
  operation
type: chore
created: '2026-12-24T06:03:19Z'
author: sofa
source: null
external_ref: sofa:quality-review:62d91da87f5f0bcc38d4a210afaa5b3c
links:
- type: duplicates
  target: sofa-2lxlu6ion23ldp4d
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component ledger · component level
Location: src/diwan/__init__.py:Ledger.clear_unreconciled_pause / Ledger.clear_reconciled_pause / Ledger.retire_local_attempt
Observed: Pause-reconciliation logic exists three times (two methods plus inline SQL), with the literal pause token and pending-request predicate repeated.
Expected: One function owns 'is the unreconciled pause clearable and clear it + emit resume', with the boot-only active-run check expressed as a parameter rather than a copied method.
Evidence: Both clear_* methods select `paused`, compare against the literal `'unreconciled provider request'`, guard on pending requests, run `UPDATE pool SET paused=NULL,reset_at=NULL`, and write a `resume` event; `retire_local_attempt` repeats the same pause/reconciliation rule as an inline SQL `UPDATE pool SET paused=NULL WHERE paused='unreconciled provider request' ... NOT EXISTS(SELECT 1 FROM requests q JOIN runs r ... q.state='pending' AND r.report IS NOT NULL)`.
Suggested change: Collapse clear_unreconciled_pause and clear_reconciled_pause into a private `_clear_pause(require_no_active_runs=False, message=...)` that selects paused, checks pending requests (and optionally active runs), clears the pool row and emits the resume event; replace the inline SQL in retire_local_attempt with a call to it.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Run tests/sofa/test_ledger_wedge_sweep.py (C1, C4 cases) plus the set_budget pause tests; add a test asserting retire_local_attempt and clear_reconciled_pause produce identical pool/event state for the same paused ledger.
Affected paths: src/diwan/__init__.py, tests/sofa/test_ledger_wedge_sweep.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`Ledger.clear_unreconciled_pause` and `Ledger.clear_reconciled_pause` implement the same rule sequence: read `pool.paused`, return False unless it equals `'unreconciled provider request'`, refuse while any request is pending, `UPDATE pool SET paused=NULL, reset_at=NULL`, and write a `resume` event. The boot variant only adds an active-run check and a different message. A third copy of the same predicate is inlined as a raw SQL UPDATE inside `retire_local_attempt` (`UPDATE pool SET paused=NULL WHERE paused='unreconciled provider request' AND reset_at IS NULL AND period=(SELECT period FROM runs WHERE id=?) AND NOT EXISTS(...)`). Three encodings of one policy means a change to when a pause counts as reconcilable must be made in three places, and a missed site leaves an inconsistent wedge result. Extract a single internal `_clear_pause(require_idle_runs: bool, message: str)` and have `retire_local_attempt` call it instead of re-encoding the predicate in SQL.
Finding key: ledger-pause-clear-duplication
