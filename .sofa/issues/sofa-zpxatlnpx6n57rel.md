---
schema: 1
id: sofa-zpxatlnpx6n57rel
title: Split looped subTest cases in the wedge-sweep suite into one case per scenario
type: chore
created: '2026-12-24T06:28:11Z'
author: sofa
source: null
external_ref: sofa:quality-review:cfb4c90fee876a891c3836c6f462ebe6
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component ledger · component level
Location: tests/sofa/test_ledger_wedge_sweep.py:WedgeSweepTests.test_a_live_run_is_left_alone_whether_the_worker_map_keys_run_id_or_issue_id
Observed: Multiple independent behaviours share a method and a fixture lifecycle, weakening failure localization.
Expected: Each worker-map shape and each actor value is its own test case (or the helper drives them from a table) with assertions carrying messages that name the variant.
Evidence: test_a_live_run_is_left_alone_whether_the_worker_map_keys_run_id_or_issue_id runs three worker-map shapes (run-id, issue-id, family) in a for/subTest over one ledger and run; test_an_unowned_or_foreign_actor_reservation_is_left_for_the_operator_and_named loops over actor values with self.fresh_ledger() inside.
Suggested change: Generate one test method per (worker-map shape) and per (actor value) via a shared helper, each with its own fresh_ledger(), and add assertion messages. Also drop the redundant setUp fresh_ledger() call for cases that build their own fixture, or move the two-reservation pool into the cases that use it.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: python -m unittest tests.sofa.test_ledger_wedge_sweep -v
Affected paths: tests/sofa/test_ledger_wedge_sweep.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Two WedgeSweepTests cases loop over worker-map shapes and actor values inside one test method, calling fresh_ledger() inside the loop, so a failure in one variant masks the others and the shared fixture state is not the state each variant needs.
Finding key: wedge-sweep-looped-subtests
