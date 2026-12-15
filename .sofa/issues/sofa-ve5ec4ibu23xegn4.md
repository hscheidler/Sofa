---
schema: 1
id: sofa-ve5ec4ibu23xegn4
title: 'File its own work item (not this PR): record the check — confirm…'
type: chore
created: '2026-12-14T04:25:44Z'
author: sofa
source: null
external_ref: sofa:review-finding:92cddf001fed9561354335772efe9f3961face0b3c81a69ee1760fb681319088
links:
- type: discovered-from
  target: sofa-157e9fd2824f26611808bdcdd55124c4
- type: blocks
  target: sofa-777kdhua5rs25snm
attachments: []
---

Independently found by the review of sofa-157e9fd2824f26611808bdcdd55124c4 (pull request #122) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: config/gateway/strata.yaml deepseek block (~:22-39), pinned by tests/sofa/test_gateway_price_headroom.py CatalogBoundaryGuardTest.test_untouched_blocks_stay_pinned
scenario: A deepseek/deepseek-v4.1-flash-1017 planner request is priced and the provider max_price ceiling is compared against the declared per-token rate: cap 0.05/0.30 per M equals rate×1e6 (5.0e-8/3.0e-7) on both sides — the exact cap==rate state this task's C2 guard text calls wrong ('a reservation can under-cover the settled cost') and just fixed for the glm verifier route.
expected: Same headroom invariant the guard enforces for the verifier route: max_price strictly above the declared rate (and above list price), so routing is capped but not blocked and reservations cover settlement with headroom.
observed: deepseek max_price {prompt: 0.05, completion: 0.30} equals declared rates 5.0e-8/3.0e-7 ×1e6 on both sides; the new guard pins this equality with assertEqual as the documented value, locking the zero-headroom state in.
evidence: Guard pins green on head 749b38ec: input_cost_per_token 5.0e-8, output_cost_per_token 3.0e-7, max_price 0.05/0.30; deepseek block absent from the diff hunk (pre-existing since base e3b1a98); glm comment history and the C2 mutation text define cap==rate as the wrong state (0.08/0.26 == 8.0e-8/2.6e-7 ×1e6 was fixed here).
suggested fix: File its own work item (not this PR): record the check — confirm deepseek-v4.1-flash-1017 list price versus declared rates 5.0e-8/3.0e-7 and whether the strict headroom invariant applies to it; then either raise deepseek max_price strictly above 0.05/0.30 (same shape as the glm fix) or record that cap==rate is accepted for deepseek, updating the CatalogBoundaryGuardTest pins in the change that makes the guard pass.
