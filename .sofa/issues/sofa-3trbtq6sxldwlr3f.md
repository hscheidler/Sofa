---
schema: 1
id: sofa-3trbtq6sxldwlr3f
title: Remove unnamed 3600 threshold in provider_budget.interval
type: chore
created: '2026-12-22T23:27:32Z'
author: sofa
source: null
external_ref: sofa:quality-review:a419a625dd11cb2be27697d49f28429a
links:
- type: duplicates
  target: sofa-cbkbky2gqdltlkhs
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component gateway · component level
Location: src/sofa/provider_budget.py:interval
Observed: An unnamed literal duplicates MAX_INTERVAL's value and is independent of it.
Expected: Named DAY_SECONDS/HOUR_SECONDS constants or the existing constants drive both threshold and returned interval.
Evidence: if left > 86400: return MAX_INTERVAL and if left > 3600: return MID_INTERVAL with MAX_INTERVAL = 3600, MID_INTERVAL = 300, MIN_INTERVAL = 60.
Suggested change: Replace 86400 and 3600 with named constants; make MAX_INTERVAL the hour threshold and keep MIN/MID intervals consistent.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Add a unit test monkeypatching MAX_INTERVAL and asserting the branch boundary follows it; run python -m unittest tests.sofa.test_gateway_optimizer plus the new interval test.
Affected paths: src/sofa/provider_budget.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

interval() compares against bare 3600 while MAX_INTERVAL is already named as 3600. Changing MAX_INTERVAL would not change the branch threshold, silently separating the configured cadence from the boundary that selects it.
Finding key: provider-budget-interval-literal
