---
schema: 1
id: sofa-pkqbd34nlvqoij2d
title: Make the period-spend query single-owned
type: chore
created: '2026-12-24T06:11:27Z'
author: sofa
source: null
external_ref: sofa:quality-review:aa0be01570e433e7820e9e182bd1a53a
links:
- type: duplicates
  target: sofa-tnyzy7iqn23zuqcy
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component ledger · component level
Location: src/diwan/__init__.py:Ledger.admit, Ledger.remaining, report
Observed: Three independent copies of the spend definition can diverge, causing admission and reporting to disagree about the same pool.
Expected: A single named spend reader is the only definition of period spend and all admissions, remaining calculations and report output use it.
Evidence: `SELECT COALESCE(SUM(cost),0) FROM requests JOIN runs ON runs.id=run WHERE period=?` is repeated in admit (hard-limit comparison), remaining (reported headroom) and report (pool["spent"]).
Suggested change: Add a private _period_spend(db, period) helper returning integer pico-dollars and replace the three inline queries.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Unit test that monkeypatches or spies on the single spend helper and verifies admit, remaining and report all call it, plus a search check for the duplicated SQL fragment.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The period-spend SQL fragment is written identically in admit, remaining and report. A change to what counts as period spend must be repeated at three call sites serving different callers. Extract one query function or method and call it from all three.
Finding key: ledger-period-spend-dup
