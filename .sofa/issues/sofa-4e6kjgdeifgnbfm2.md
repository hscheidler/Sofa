---
schema: 1
id: sofa-4e6kjgdeifgnbfm2
title: Make daily review distribution test assert completion unconditionally
type: chore
created: '2026-12-23T10:26:12Z'
author: sofa
source: null
external_ref: sofa:quality-review:b7aa326bd92e2b598dd886386009a9a3
links:
- type: duplicates
  target: sofa-qxczhli3oii6hjzl
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component quality · component level
Location: tests/sofa/test_quality.py:test_daily_review_distributes_lowest_quality_component_first
Observed: A non-completed daily review avoids the component-selection assertion entirely and the test passes.
Expected: The test asserts that the daily review completed, then asserts that the selected component is the expected lowest-quality component.
Evidence: The final distribution check is inside `if done["status"] == "completed": self.assertEqual(done["task"]["component"], "beta")`; when status is anything else the beta assertion is not executed.
Suggested change: Replace the conditional with an unconditional `assertEqual(done["status"], "completed")` followed by the component assertion, or explicitly assert the failure state in a separate branch.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Change the fixture or result to a non-completed status and verify the test fails; run the test in tests/sofa/test_quality.py.
Affected paths: tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The test that verifies the daily review picks the lowest-quality component only checks the chosen component when `done["status"] == "completed"`. If the review does not complete, the selection assertion is skipped and the test can still pass, so a regression in completion or distribution behavior goes undetected.
Finding key: daily-review-conditional-assertion
