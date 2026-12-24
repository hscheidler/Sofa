---
schema: 1
id: sofa-t435ymc2mtoodqhs
title: Replace the duplicated worker-map loop in wedge-sweep tests with parameterized
  cases
type: chore
created: '2026-12-24T06:05:04Z'
author: sofa
source: null
external_ref: sofa:quality-review:80ef97724866a3489ee7e7e2b6ace0c4
links:
- type: duplicates
  target: sofa-zpxatlnpx6n57rel
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component ledger · component level
Location: tests/sofa/test_ledger_wedge_sweep.py:WedgeSweepTests
Observed: Multiple independent scenarios are folded into single test methods with shared ledger state and per-subTest fixture recreation, weakening per-variant diagnosis.
Expected: Each worker-map/actor/claim variant is its own test case (or explicitly isolated subTest with its own ledger and assertions) so failures name the failing variant.
Evidence: `test_a_live_run_is_left_alone_whether_the_worker_map_keys_run_id_or_issue_id` executes three worker-map shapes in a for/subTest loop over the same ledger and run; `test_an_unowned_or_foreign_actor_reservation_is_left_for_the_operator_and_named` loops over actor values (None, 'some-other-actor') calling `self.fresh_ledger()` inside the loop; `test_the_claim_release_leaves_foreign_and_released_items_untouched` loops over `(assignee, status, item)` tuples similarly; setUp always calls fresh_ledger().
Suggested change: Replace the three multi-variant loop tests with separate test methods (or helper-driven subTests that build a fresh ledger and assert per-variant), and make fresh_ledger an explicit per-case helper rather than an unconditional setUp fixture.
Impact: low · Effort: s · Confidence: medium
Check/sensor: Run `python -m unittest tests.sofa.test_ledger_wedge_sweep` and inspect that each variant reports as an individual test method/subTest name.
Affected paths: tests/sofa/test_ledger_wedge_sweep.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`test_a_live_run_is_left_alone_whether_the_worker_map_keys_run_id_or_issue_id` runs three worker-map shapes in a for/subTest loop over one ledger and one run, and two other cases (`test_an_unowned_or_foreign_actor_reservation_is_left_for_the_operator_and_named`, `test_the_claim_release_leaves_foreign_and_released_items_untouched`) loop over actor/claim tuples calling `self.fresh_ledger()` inside the loop, so all variants share one test method and its cleanup state. `setUp` also unconditionally calls `fresh_ledger()` even though several cases immediately re-create a ledger inside a subTest. Each variant is a distinct scenario with its own ledger and its own pass/fail signal; bundling them means a regression in one variant reports as a failure of the shared method and can mask earlier variants' state. Split each variant into its own test (or a loop that constructs a fresh ledger per subTest with clearly named subTests) and move the per-variant ledger construction out of the shared setUp.
Finding key: wedge-sweep-conditional-test-logic
