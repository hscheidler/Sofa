---
schema: 1
id: sofa-yxssa57nt7axqomw
title: Remove profile-derived conditionals from planning-order expectation
type: chore
created: '2026-12-23T10:48:35Z'
author: sofa
source: null
external_ref: sofa:quality-review:804b8f03defba41ea20d95b52237fee0
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component quality · component level
Location: tests/sofa/test_quality_schedule.py:test_planning_order_still_equals_the_served_reversal
Observed: The expected planning sequence is derived from the same profile inputs under test, so branch conditions can mask a changed served order.
Expected: The test compares `profile["scheduling"]["planning_order"]` against a fixed expected sequence, or against explicitly pinned fixture inputs that cannot adapt to the profile change being tested.
Evidence: Expected order is built with `if process_name == "internal-defect" and step == "reproduce": continue` and `if process_name == "self-improvement" and profile["steps"][step].get("mechanism") != "compute": continue`, using the loaded profile data.
Suggested change: Replace profile-derived conditionals with a literal expected order or an independent fixture profile, and add separate assertions for each exclusion rule.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Change a self-improvement step mechanism or the planning order in a copied profile; the current test may rebuild the expected list and still pass. Run `python -m unittest tests.sofa.test_quality_schedule`.
Affected paths: tests/sofa/test_quality_schedule.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The planning-order test reconstructs its expected value using conditionals that read the same loaded profile rules it is intended to verify. If a profile mechanism or exclusion rule changes, the expected list changes with it, so the test can stop detecting a bad served order or scheduling reversal.
Finding key: planning-order-derived-expected
