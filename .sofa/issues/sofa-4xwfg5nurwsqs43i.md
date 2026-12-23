---
schema: 1
id: sofa-4xwfg5nurwsqs43i
title: Split eager multi-behavior and assertion-roulette tests in runner test modules
type: chore
created: '2026-12-20T05:42:10Z'
author: sofa
source: null
external_ref: sofa:quality-review:74d017995d4a2261aa7cfd6e196600a0
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component runner · component level
Location: tests/sofa/test_runner.py:AccountingTests; tests/sofa/test_runner_stall_seconds.py:BundleStallSecondsTest
Observed: AccountingTests mixes many unrelated behaviors in single methods (shared-pool pause/reset, concurrency/non-pool admission, structured-output normalization); BundleStallSecondsTest checks absent/None/90s timeout cases in one method with bare assertions; magic budget/pacing literals appear inline.
Expected: One behavior per test or subtests with assertion messages; named constants explain scenario timeouts, budget and pacing values.
Evidence: test-structure observations: eager test and assertion roulette at AccountingTests.test_shared_pool_selection_warning_pause_and_reset, AccountingTests.test_pool_admission_excludes_same_model_same_issue_and_non_pool_runs, AccountingTests.test_structured_output_required, and BundleStallSecondsTest.test_bundle_ships_no_stall_window_for_null_or_absent_timeout; magic number test observations in AccountingTests and BundleStallSecondsTest fixture.
Suggested change: Split multi-behavior methods into focused tests or subtests with msg= context, and name timeout/budget literals in fixtures.
Impact: medium · Effort: m · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_runner tests.sofa.test_runner_stall_seconds
Affected paths: tests/sofa/test_runner.py, tests/sofa/test_runner_stall_seconds.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Several runner tests pack multiple behaviors and many bare assertions into one method, so failures do not name the scenario and regressions are hard to localize.
Finding key: runner-test-eager-assertion-roulette
