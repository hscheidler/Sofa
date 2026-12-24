---
schema: 1
id: sofa-yjahexhmv5otnzd4
title: Define the budget-spend query once and reuse it for admission, remaining, and
  report
type: chore
created: '2026-12-24T06:15:18Z'
author: sofa
source: null
external_ref: sofa:quality-review:fecfde98abb6f6ab86bead37e1bcabab
links:
- type: duplicates
  target: sofa-zqjmf4n6bugclg6a
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component ledger · class level
Location: src/diwan/__init__.py:Ledger.admit / Ledger.remaining / report
Observed: Three independent copies can disagree about what period spend means.
Expected: A single named spend query/predicate is used by every caller.
Evidence: Repeated SQL: `SELECT COALESCE(SUM(cost),0) FROM requests JOIN runs ON runs.id=run WHERE period=?` (recorded in smell observations for admit, remaining, report); relevant tests: tests/diwan/test_ledger_set_budget.py, tests/diwan/test_ledger_reported_cost.py.
Impact: high · Effort: s · Confidence: high
Check/sensor: Add a mutation changing the spend query (for example excluding interrupted requests); verify admit, remaining and report fail together, and run tests/diwan/test_ledger_set_budget.py and test_ledger_reported_cost.py.
Affected paths: src/diwan/__init__.py, tests/diwan/test_ledger_set_budget.py, tests/diwan/test_ledger_reported_cost.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The period-spend definition is duplicated as SQL in three places, and the surrounding per-method queries are also duplicated. Extract one ledger-owned query helper for spend and budget checks so changes to which requests count (for example interrupted or unsettled requests) cannot diverge between admission gate, displayed headroom, and reporting.
Finding key: ledger-spend-query-duplication
