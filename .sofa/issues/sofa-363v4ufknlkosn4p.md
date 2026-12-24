---
schema: 1
id: sofa-363v4ufknlkosn4p
title: Pause-clearing rule is implemented three times, once as inline SQL
type: chore
created: '2026-12-24T06:31:42Z'
author: sofa
source: null
external_ref: sofa:quality-review:a484924b25f8c3172878155e50118bc0
links:
- type: duplicates
  target: sofa-6lqlbv23pr6fhqsh
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component ledger · file level
Location: src/diwan/__init__.py:Ledger.clear_unreconciled_pause and Ledger.clear_reconciled_pause
Observed: Two near-identical pause-clearing methods plus a third raw-SQL copy inside retire_local_attempt.
Expected: One pause-clearing method parameterized by the idle/active-run requirement and event message, reused by retirement.
Evidence: Both methods query `paused == 'unreconciled provider request'`, return False when any request is pending, update `pool SET paused=NULL,reset_at=NULL`, and write a `resume` event; the boot variant adds an active-run check and different message.
Suggested change: Collapse clear_reconciled_pause/clear_unreconciled_pause into one `_clear_pause(require_idle_runs, detail)` helper and make retire_local_attempt call it instead of embedding SQL.
Impact: medium · Effort: m · Confidence: high
Check/sensor: grep -n "unreconciled provider request" src/diwan/__init__.py and tests/sofa/test_ledger_wedge_sweep.py
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`clear_unreconciled_pause` and `clear_reconciled_pause` are near-identical routines that differ only in an active-run check and message, and `retire_local_attempt` re-encodes the same 'pause reconciled once nothing is pending' rule as a raw UPDATE predicate. Readers must compare three implementations to know the actual rules. Fold the shared logic into one parameterized method and have `retire_local_attempt` call it.
Finding key: ledger-pause-clear-duplicated
