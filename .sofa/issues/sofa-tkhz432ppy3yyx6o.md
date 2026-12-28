---
schema: 1
id: sofa-tkhz432ppy3yyx6o
title: Move finding-status aggregation out of review_result
type: chore
created: '2026-12-25T06:44:41Z'
author: sofa
source: null
external_ref: sofa:quality-review:aae953b7d34f5c25a400286ce3e06a31
links:
- type: duplicates
  target: sofa-xb2in3rchjnu6t42
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component delivery · file level
Location: src/sofa/delivery.py:review_result
Observed: Understanding review_result requires following an import cycle of responsibility into promote, and changing the finding-status vocabulary requires editing both modules.
Expected: One owner for finding status and aggregation (promote or model_values) exposing a clear result; review_result consumes that result and only orders/report it.
Evidence: Observation records a function-local `from .promote import finding_status` inside review_result, direct reads of each finding's keys to determine open/addressed, and re-derivation of `open_items`/pool selection alongside `sev_rank` ordering. The status vocabulary is also validated/described in promote and model_values.
Suggested change: Move open/addressed classification and finding aggregation into a small API owned by promote or model_values; have review_result call it and rank the returned records by severity.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Run `python -m unittest tests.sofa.test_delivery.ReviewResultSeverityMerge tests.sofa.test_delivery.CauseRestatement`; add a unit test at the owning module for open/addressed aggregation and remove the function-local promote import from review_result.
Affected paths: src/sofa/delivery.py, src/sofa/promote.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

review_result imports finding status logic from promote mid-function, reads finding dictionaries to classify open versus addressed items, and re-derives the aggregation and severity ordering that promote/model_values should own.
Finding key: review-result-status-owner
