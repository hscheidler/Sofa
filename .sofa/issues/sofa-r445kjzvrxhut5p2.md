---
schema: 1
id: sofa-r445kjzvrxhut5p2
title: Period-spend SQL and pause-token literals are duplicated across admit, remaining,
  report and pause paths
type: chore
created: '2026-12-24T06:21:50Z'
author: sofa
source: null
external_ref: sofa:quality-review:276b071a023ff5b9af33f65e75e04a3f
links:
- type: duplicates
  target: sofa-zqjmf4n6bugclg6a
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component ledger · component level
Location: src/diwan/__init__.py:Ledger.admit / Ledger.remaining / report / Ledger.clear_unreconciled_pause
Observed: Three copies of the spend definition and three copies of the pause-clearing rule; a semantic change must be repeated verbatim at each.
Expected: One named helper/constant per definition ('period spend', 'unreconciled pause token', 'pause clears when nothing pending'), reused by every consumer path including the promotion.
Evidence: `SELECT COALESCE(SUM(cost),0) FROM requests JOIN runs ON runs.id=run WHERE period=?` appears in `admit`, in `remaining`, and in `report` (pool["spent"]). The literal `'unreconciled provider request'` is written and compared in `cancel`, `clear_unreconciled_pause`, `clear_reconciled_pause` and an inline predicate in `retire_local_attempt`. `clear_unreconciled_pause` and `clear_reconciled_pause` are near-identical bodies differing by one active-run guard.
Suggested change: Extract `_period_spend(db, period)` and `_pause_is_reconciled(...)` plus module constants for the pause token; have `admit`, `remaining`, `report` and `retire_local_attempt` call them, and merge the two `clear_*_pause` variants into one method parameterised by the active-run guard.
Impact: high · Effort: s · Confidence: high
Check/sensor: tests/diwan/test_ledger_set_budget.py and tests/sofa/test_ledger_wedge_sweep.py; add a unit test that changes the spend rule once and asserts admit, remaining and report agree.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The same period-spend definition and the same pause-state token are written out at multiple sites that serve different consumer tasks. Any change to what counts as period spend, or to the pause vocabulary, requires coordinated edits and will silently diverge one consumer's answer from another's.
Finding key: period-spend-and-pause-duplication
