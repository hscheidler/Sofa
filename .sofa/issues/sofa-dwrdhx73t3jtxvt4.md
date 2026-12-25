---
schema: 1
id: sofa-dwrdhx73t3jtxvt4
title: Break the review_result/promote finding-status circular boundary and give finding
  aggregation one owner
type: chore
created: '2026-12-25T06:26:48Z'
author: sofa
source: null
external_ref: sofa:quality-review:38ecbf9f0bb716be825d461c955213bf
links:
- type: duplicates
  target: sofa-qxavjnorzhwn2s7x
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component delivery · component level
Location: src/sofa/delivery.py:review_result
Observed: review_result's behavior depends on a function-local import from a higher-level module that itself imports review_result, and two modules encode the same finding-status selection rule.
Expected: A shared pure finding/status module (or a single owner in model_values/review) exposing finding_status, severity normalization, and open-vs-addressed aggregation; delivery and promote import that module without a circular runtime edge.
Evidence: promote.py imports `from .delivery import review_result` at module load; review_result imports `finding_status` from `.promote` mid-function and re-selects open items/findings by reading finding keys and grouping by status. The observation identifies this as feature envy: the open/addressed rule belongs to the promote module, but the aggregator reimplements the selection alongside its own severity ordering.
Suggested change: Move finding status classification and open/addressed aggregation into a shared pure module and have review_result and promote consume it; remove the function-local promote import and duplicate selection logic.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Add a dependency/contract test that calls `review_result` without importing `sofa.promote`, and run `python -m unittest tests.sofa.test_delivery` plus the delivery conformance review scenarios.
Affected paths: src/sofa/delivery.py, src/sofa/promote.py, tests/sofa/test_delivery.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

delivery.review_result lazily imports finding_status from promote, while promote imports review_result from delivery, and review_result re-derives the open/addressed selection rule. The review aggregation contract therefore spans two modules and duplicates status logic owned elsewhere.
Finding key: review-result-promote-circular-boundary
