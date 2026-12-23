---
schema: 1
id: sofa-zsifkncszz3uzviq
title: Assert earlier rounds survive repeated compaction
type: chore
created: '2026-12-22T23:15:37Z'
author: sofa
source: null
external_ref: sofa:quality-review:0b9677ada138c031eacc355e986b5f87
links:
- type: duplicates
  target: sofa-uib7r4mghn2goyix
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component gateway · component level
Location: tests/sofa/test_gateway_context.py:test_repeated_compaction_carries_earlier_rounds_forward
Observed: A regression that drops `req-1` during the second compaction passes the test.
Expected: The second blurb asserts all earlier carried rounds, including `req-1`, remain present with the new round.
Evidence: The first compaction asserts `req-0` and `req-1` are in the blurb. The second compaction asserts only `req-0` and `req-2` in `blurb2`, although `req-1` was present in the first blurb and the test name promises earlier rounds are carried forward.
Suggested change: Extend the second-compaction assertions to cover every round retained by the first compaction.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Add `self.assertIn('req-1', blurb2)` (and the existing `req-0`/`req-2` assertions); the test should go red if the second compaction drops an earlier round.
Affected paths: tests/sofa/test_gateway_context.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The repeated-compaction test does not verify that a round present in the first blurb survives the second compaction, so the stated carry-forward behavior is unguarded.
Finding key: gateway-compaction-missing-carry-assertion
