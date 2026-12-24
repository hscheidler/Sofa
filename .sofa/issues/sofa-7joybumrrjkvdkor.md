---
schema: 1
id: sofa-7joybumrrjkvdkor
title: Make the listed/unlisted cost of a run's period spend one BUDGET_SPEND_SQL
  constant
type: chore
created: '2026-12-24T06:17:37Z'
author: sofa
source: null
external_ref: sofa:quality-review:7e281db79aff4cdd28e4a8f9a83ca818
links:
- type: duplicates
  target: sofa-tnyzy7iqn23zuqcy
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component ledger · component level
Location: src/diwan/__init__.py:Ledger.admit; Ledger.remaining; report
Observed: Period-spend definition duplicated at three call sites in one module.
Expected: One named SQL constant owns 'what counts toward a period's spend'; all three callers reference it.
Evidence: Same SQL fragment repeated in `admit` (budget calculation), `remaining`, and the module-level `report()` pool spend projection; observed in the smell record as a shotgun-surgery site with three owners.
Suggested change: Add a module constant such as PERIOD_SPEND_SQL = 'SELECT COALESCE(SUM(cost),0) FROM requests JOIN runs ON runs.id=run WHERE period=?' and replace the three inline copies with it.
Impact: medium · Effort: s · Confidence: high
Check/sensor: grep -n 'COALESCE(SUM(cost),0) FROM requests' src/diwan/__init__.py (must match once) plus tests/diwan/test_ledger_set_budget.py
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The definition of 'period spend' (`SELECT COALESCE(SUM(cost),0) FROM requests JOIN runs ON runs.id=run WHERE period=?`) is written identically in `admit` (hard/soft check), `remaining` (reported headroom) and `report()` (pool spent). Three copies serving three callers means any change to what counts toward the cap (e.g. excluding interrupted or unsettled requests) must land in three sites in step or the guard and the report disagree. Hoist it to one named SQL constant and reuse it.
Finding key: ledger-period-spend-duplication
