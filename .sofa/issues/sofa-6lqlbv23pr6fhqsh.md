---
schema: 1
id: sofa-6lqlbv23pr6fhqsh
title: Coalesce the two pause-clearing routines and the inline SQL copy in retire_local_attempt
type: chore
created: '2026-12-24T06:36:48Z'
author: sofa
source: null
external_ref: sofa:quality-review:b9af6da0351a270387fe81289253dca8
links:
- type: duplicates
  target: sofa-ulaet3oozyswwvai
attachments: []
---

Work class: refactoring
Quality review: daily · review-performance · component ledger · function level
Location: src/diwan/__init__.py:Ledger.clear_unreconciled_pause / clear_reconciled_pause / retire_local_attempt
Observed: Pause-clear policy is written three times, once as inline SQL inside a run-retirement method.
Expected: One pause-clear helper parameterised by the boot-vs-now difference (active-run check), reused by pause reconciliation and run retirement.
Evidence: Duplicated-code and duplicate-abstraction observations (high confidence) plus the third copy as an inline raw-SQL predicate inside retire_local_attempt: `UPDATE pool SET paused=NULL WHERE paused='unreconciled provider request' AND reset_at IS NULL AND period=(...) AND NOT EXISTS(...)`.
Impact: medium · Effort: s · Confidence: high
Check/sensor: `python -m unittest tests.sofa.test_ledger_wedge_sweep` and `grep -n "unreconciled provider request" src/diwan/__init__.py` — the literal should appear in one place plus a named constant.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

clear_unreconciled_pause, clear_reconciled_pause and an inline predicate inside retire_local_attempt each re-encode the same policy: read pool.paused, refuse if equal to the literal 'unreconciled provider request', refuse if any request is still pending, then clear pause/reset_at and write a resume event. The triple encoding means a policy change (e.g. what counts as pending) must be edited in three places and a missed edit silently diverges. Extract one internal `_clear_pause(require_idle_runs=False, ...)` used by all three call sites.
Finding key: pause-clear-policy-encoded-three-times
