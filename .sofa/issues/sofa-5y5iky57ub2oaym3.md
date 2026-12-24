---
schema: 1
id: sofa-5y5iky57ub2oaym3
title: Give the period-spend definition one owner instead of three copied SQL fragments
type: chore
created: '2026-12-24T06:03:40Z'
author: sofa
source: null
external_ref: sofa:quality-review:ab7757e041acc0c531901900e1dbbfa1
links:
- type: duplicates
  target: sofa-tnyzy7iqn23zuqcy
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component ledger · component level
Location: src/diwan/__init__.py:Ledger.admit / Ledger.remaining / report
Observed: The spend definition is duplicated three times; admission, reporting and remaining-headroom can diverge if one site is edited.
Expected: A single spend query helper consumed by admission, remaining and report, so the accounting rule has one definition.
Evidence: The same aggregate query `SELECT COALESCE(SUM(cost),0) FROM requests JOIN runs ON runs.id=run WHERE period=?` appears in admit, remaining and report(); `tests/diwan/test_ledger_set_budget.py` shows spend accounting is exercised through `requests.cost` sums in `set_budget` too.
Suggested change: Add `def _period_spend(db, period): return db.execute("SELECT COALESCE(SUM(cost),0) FROM requests JOIN runs ON runs.id=run WHERE period=?", (period,)).fetchone()[0]` and replace the three inline copies.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Add a test that inserts an interrupted request and asserts admit/remaining/report agree on the resulting spend; existing tests/diwan/test_ledger_set_budget.py and test_ledger_reported_cost.py cover the cost column semantics.
Affected paths: src/diwan/__init__.py, tests/diwan/test_ledger_set_budget.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`SELECT COALESCE(SUM(cost),0) FROM requests JOIN runs ON runs.id=run WHERE period=?` is written identically in `Ledger.admit` (hard-limit comparison), `Ledger.remaining` (headroom report) and `report()` (pool["spent"]). All three must agree on what counts as period spend, but nothing enforces that: a change such as excluding interrupted requests has to be repeated at three sites that serve different callers. Extract a `_period_spend(db, period)` helper on the ledger and call it from all three.
Finding key: ledger-period-spend-duplication
