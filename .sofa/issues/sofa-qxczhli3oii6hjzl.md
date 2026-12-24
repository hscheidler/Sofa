---
schema: 1
id: sofa-qxczhli3oii6hjzl
title: Make daily-review component selection assertion unconditional
type: chore
created: '2026-12-23T10:47:56Z'
author: sofa
source: null
external_ref: sofa:quality-review:be7f389199867f6395fd42985f759887
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component quality · component level
Location: tests/sofa/test_quality.py:test_daily_review_distributes_lowest_quality_component_first
Observed: The guarantee that daily review selects the lowest-quality component is conditionally asserted and can be silently skipped.
Expected: Every execution path of the test asserts the selected component, independently of whether the review completed successfully.
Evidence: The final check is `if done["status"] == "completed": self.assertEqual(done["task"]["component"], "beta")`. When the status is not `completed`, the beta assertion is not executed and the test still passes.
Suggested change: Move `self.assertEqual(done["task"]["component"], "beta")` outside the status conditional, or assert status and routing as two separate unconditional checks.
Impact: high · Effort: s · Confidence: high
Check/sensor: Run `python -m unittest tests.sofa.test_quality`; verify a mutation that changes daily selection from beta to alpha still fails when the completion status is not completed.
Affected paths: tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The daily-review test only checks that the lowest-quality component was selected inside an `if done["status"] == "completed"` branch. If the review returns another status, the routing assertion is skipped and the test can pass even if the wrong component was served. Split completion-status checking from routing checking so the selected component is always asserted.
Finding key: daily-review-conditional-component-assert
