---
schema: 1
id: sofa-uib7r4mghn2goyix
title: Assert req-1 survives the second compaction in the repeated-compaction guard
type: chore
created: '2026-12-22T23:28:10Z'
author: sofa
source: null
external_ref: sofa:quality-review:e0bec4827afb78970f18e2c9326417ad
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component gateway · component level
Location: tests/sofa/test_gateway_context.py:test_repeated_compaction_carries_earlier_rounds_forward
Observed: The stated carry-forward invariant is not fully checked.
Expected: Assert all earlier request ids, including req-1, remain in blurb2.
Evidence: First compaction asserts req-0 and req-1 in the blurb; second compaction asserts only req-0 and req-2 in blurb2. No assertion verifies req-1 survives the second compaction.
Suggested change: Pin req-1 in the second compaction assertions.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Add self.assertIn("req-1", blurb2) and run python -m unittest tests.sofa.test_gateway_context.GatewayContextContractTests.test_repeated_compaction_carries_earlier_rounds_forward.
Affected paths: tests/sofa/test_gateway_context.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The test claims to verify earlier rounds are carried forward across repeated compaction, but after the second compaction it only asserts req-0 and req-2, not req-1, which was present in the first blurb. A regression that drops req-1 would pass.
Finding key: compaction-carryforward-assertion
