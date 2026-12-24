---
schema: 1
id: sofa-gietzd3brsorpdah
title: Consolidate model-hold and model-exhaustion event readers
type: chore
created: '2026-12-24T06:12:59Z'
author: sofa
source: null
external_ref: sofa:quality-review:5010a8bc833ea99fb857713ca0e82120
links:
- type: duplicates
  target: sofa-ulaet3oozyswwvai
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component ledger · component level
Location: src/diwan/__init__.py:Ledger.exhaust_model / exhausted_until / hold_model / held_models
Observed: Two copies of the same latest-unexpired model-event abstraction with a repeated retention literal.
Expected: One event-record helper parameterized by kind and reset field, with the retention window as a named constant.
Evidence: Both pairs write one encoded event kind ('model-budget-exhausted' / 'model-held'), read with `at >= datetime(?, 'unixepoch', '-2 days') ORDER BY rowid DESC`, and reduce to the newest unexpired record per model.
Suggested change: Introduce MODEL_EVENT_RETENTION = '-2 days' and a _latest_model_events(db, kind, until_key) helper used by exhausted_until and held_models; have both writers call one _record_model_event.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Unit tests for both holders against one shared helper, plus a search check that '-2 days' appears once in the module.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

exhaust_model/exhausted_until and hold_model/held_models are two parallel record pairs with the same event shape and the same '-2 days' read window, differing only in event kind and the reset/until field. Repeating the window literal and the newest-unexpired reduction makes expiry policy inconsistent to change. Factor one event helper and named retention window.
Finding key: ledger-model-events-duplication
