---
schema: 1
id: sofa-cbkbky2gqdltlkhs
title: Name the day/hour cadence literals in provider_budget.interval so the branch
  thresholds cannot drift from MAX_INTERVAL
type: chore
created: '2026-12-22T23:45:48Z'
author: sofa
source: null
external_ref: sofa:quality-review:de3e6930fc3fca3efe1ae6663474893e
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component gateway · file level
Location: src/sofa/provider_budget.py:interval
Observed: The tier thresholds are numeric literals duplicated from named constants in the same module, with no comment linking them.
Expected: Each comparison uses a named constant, and the tier definition (day -> MAX_INTERVAL, hour -> MID_INTERVAL, otherwise MIN_INTERVAL) is visible from the constant names alone.
Evidence: Recorded observation: `interval()` compares against bare literals `if left > 86400: return MAX_INTERVAL` and `if left > 3600: return MID_INTERVAL` while the module already names MAX_INTERVAL=3600, MID_INTERVAL=300 and MIN_INTERVAL=60 … the 3600 threshold is an unnamed literal that duplicates MAX_INTERVAL's value, so changing the constant would silently not change the branch threshold.
Suggested change: Define DAY_SECONDS = 86400 (and reuse MAX_INTERVAL in the hour comparison) or define POLL_THRESHOLDS names; replace the bare 86400/3600 comparisons.
Impact: low · Effort: s · Confidence: high
Check/sensor: `python -m unittest tests.sofa.test_provider_budget` (or whichever test exercises interval) plus `grep -n "86400\|3600" src/sofa/provider_budget.py` showing only constant definitions, no bare comparisons.
Affected paths: src/sofa/provider_budget.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

interval() compares against bare literals 86400 and 3600 while the module already defines MAX_INTERVAL=3600, MID_INTERVAL=300, MIN_INTERVAL=60 for the same cadences. A reader must check whether 3600 is intended to equal MAX_INTERVAL, and changing MAX_INTERVAL would silently not move the branch threshold. Replace the literals with named constants (e.g. DAY_SECONDS and MAX_INTERVAL) and say in one line which constant pair defines each tier.
Finding key: provider-budget-interval-literals
