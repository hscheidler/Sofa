---
schema: 1
id: sofa-ea4mnwjvdecsxz3a
title: Remove conditional skip of the daily-review distribution assertion
type: chore
created: '2026-12-23T10:31:15Z'
author: sofa
source: null
external_ref: sofa:quality-review:a9fe28f4eca105a9e2ff2eff2c759902
links:
- type: duplicates
  target: sofa-qxczhli3oii6hjzl
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component quality · component level
Location: tests/sofa/test_quality.py:test_daily_review_distributes_lowest_quality_component_first
Observed: The test's key distribution property is conditional on the behavior it is supposed to guarantee; incomplete status bypasses it.
Expected: The test asserts the expected completion status explicitly, then asserts distribution unconditionally; or intentionally tests an incomplete branch with an explicit failure/expected exception.
Evidence: Smell observation: final distribution check is inside `if done['status'] == 'completed': self.assertEqual(done['task']['component'], 'beta')`; no fail assertion in the non-completed branch.
Suggested change: Assert `done['status'] == 'completed'` before the task checks (or split a separate incomplete-status test), then assert `done['task']['component'] == 'beta'` unconditionally.
Impact: medium · Effort: s · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_quality.QualitySchedulingTests.test_daily_review_distributes_lowest_quality_component_first; mutate status to incomplete and confirm the test now fails at the status assertion.
Affected paths: tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

test_daily_review_distributes_lowest_quality_component_first wraps the final distribution assertion in `if done['status'] == 'completed': self.assertEqual(done['task']['component'], 'beta')`. When status is not completed the beta assertion is skipped and the test can still pass, so a regression that leaves daily review incomplete would not fail the test intended to verify lowest-quality-first distribution.
Finding key: daily-review-conditional-assertion
