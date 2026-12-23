---
schema: 1
id: sofa-2suywbdir6tvx6xu
title: Replace interval()'s 86400/3600 literals with the named cadence constants
type: chore
created: '2026-12-22T23:21:55Z'
author: sofa
source: null
external_ref: sofa:quality-review:fba417a40139b1fbb3da2555abb39cba
links:
- type: duplicates
  target: sofa-cbkbky2gqdltlkhs
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component gateway · component level
Location: src/sofa/provider_budget.py:interval
Observed: A change to MAX_INTERVAL changes the returned value but not the 3600 branch threshold; the duplicate is invisible at the call site.
Expected: Thresholds named or derived from the cadence constants so the constant and branch cannot drift.
Evidence: interval() contains `if left > 86400: return MAX_INTERVAL` and `if left > 3600: return MID_INTERVAL`, while MAX_INTERVAL = 3600, MID_INTERVAL = 300, and MIN_INTERVAL = 60 are defined at module level.
Suggested change: Name DAY_SECONDS=86400 and use MAX_INTERVAL as the hour threshold, or derive both thresholds from the cadence constants; add boundary tests.
Impact: medium · Effort: s · Confidence: high
Check/sensor: New unit test interval() at left=3600+epsilon and 86400+epsilon; a mutation test changing MAX_INTERVAL should fail if the branch threshold is not updated.
Affected paths: src/sofa/provider_budget.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

provider_budget.interval compares against bare 86400 and 3600 thresholds while the module already defines MAX_INTERVAL=3600, MID_INTERVAL=300, and MIN_INTERVAL=60 for the same cadences. The 3600 threshold silently duplicates MAX_INTERVAL's value, so changing the constant would not change the branch that selects it.
Finding key: gateway-provider-budget-interval-literals
