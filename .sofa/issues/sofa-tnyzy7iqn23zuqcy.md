---
schema: 1
id: sofa-tnyzy7iqn23zuqcy
title: Period-spend SQL is duplicated verbatim in admit, remaining and report
type: chore
created: '2026-12-24T06:31:15Z'
author: sofa
source: null
external_ref: sofa:quality-review:a10abca659057c8d527a40db509a37bd
links:
- type: duplicates
  target: sofa-zqjmf4n6bugclg6a
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component ledger · file level
Location: src/diwan/__init__.py:Ledger.admit; Ledger.remaining; report
Observed: Three identical copies of one SQL aggregate define spend for admission, headroom and reporting.
Expected: One named spend query function used by all three callers so the definition has a single owner.
Evidence: The same period-spend SQL fragment `SELECT COALESCE(SUM(cost),0) FROM requests JOIN runs ON runs.id=run WHERE period=?` is repeated in admit, remaining, and report.
Suggested change: Add a module-level or Ledger-level `_period_spend(db, period)` helper and call it from admit, remaining and report.
Impact: medium · Effort: s · Confidence: high
Check/sensor: grep -n "COALESCE(SUM(cost)" src/diwan/__init__.py should return one site after extraction
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The same period-spend definition `SELECT COALESCE(SUM(cost),0) FROM requests JOIN runs ON runs.id=run WHERE period=?` appears in three places serving different callers (hard-limit comparison, reported headroom, and report pool spend). Any change to what counts as period spend must be repeated at all three sites and can drift. Extract it into a single query helper.
Finding key: ledger-period-spend-duplicated
