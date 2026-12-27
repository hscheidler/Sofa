---
schema: 1
id: sofa-qxavjnorzhwn2s7x
title: Move finding-status aggregation out of the delivery/promote import cycle
type: chore
created: '2026-12-25T06:31:46Z'
author: sofa
source: null
external_ref: sofa:quality-review:d4ff6377de6eca2a2986ee445bde7803
links:
- type: duplicates
  target: sofa-xb2in3rchjnu6t42
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component delivery · component level
Location: src/sofa/delivery.py:review_result; src/sofa/promote.py:top-level import of review_result
Observed: A delivery→promote→delivery runtime dependency and duplicated finding-status policy at two aggregation sites.
Expected: One shared finding-status/aggregation helper in a neutral module, consumed by both `review_result` and Promoter, with no delivery/promote import cycle.
Evidence: The recorded implementation imports `finding_status` from `.promote` inside `review_result` and re-derives `open_items`/`pool` selection alongside `sev_rank`; visible `src/sofa/promote.py` has top-level `from .delivery import review_result`. `tests/sofa/test_delivery.py` also duplicates cause-restatement/review-result scenarios across test classes.
Suggested change: Extract finding status and open/addressed aggregation into a shared review/model helper, make `review_result` call it without importing promote, and have Promoter reuse the same helper.
Impact: medium · Effort: l · Confidence: medium
Check/sensor: Add a test feeding the same finding set to `review_result` and Promoter aggregation and asserting identical open/addressed classification; verify `review_result` no longer imports `.promote`; run `python -m unittest tests.sofa.test_delivery`.
Affected paths: src/sofa/delivery.py, src/sofa/promote.py, tests/sofa/test_delivery.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

`delivery.review_result` imports `promote.finding_status` mid-function and re-derives open/addressed selection, while `promote` imports `review_result` at module load. Consumers can see different open-finding classification depending on which path aggregates, and API ownership is split across delivery and promote.
Finding key: finding-status-owner
