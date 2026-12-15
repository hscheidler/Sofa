---
schema: 1
id: sofa-nfpbw7yji5aue5bt
title: 'File its own work item (never part of this pull request): measure deepseek''s…'
type: chore
created: '2026-12-14T04:25:32Z'
author: sofa
source: null
external_ref: sofa:review-finding:29a7e4b4eef8532d9455a45e18fbcf14d9c3b91a034c6544ba07f6d240289ac5
links:
- type: discovered-from
  target: sofa-157e9fd2824f26611808bdcdd55124c4
- type: duplicates
  target: sofa-ve5ec4ibu23xegn4
attachments: []
---

Independently found by the review of sofa-157e9fd2824f26611808bdcdd55124c4 (pull request #122) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: config/gateway/strata.yaml deepseek block (:22-39): input_cost_per_token 5.0e-8, output_cost_per_token 3.0e-7, max_price {prompt: 0.05, completion: 0.30}
scenario: Deepseek/planner route settles at a provider price at or above its declared rate: prompt cap 0.05 == rate 5.0e-8 x1e6 = 0.05 and completion cap 0.30 == rate 3.0e-7 x1e6 = 0.30, so unlike the glm route repaired by this change there is no headroom between declared rate and routing cap; whether OpenRouter's deepseek list price sits at or below 0.05/0.30 is measured nowhere in the repo.
expected: Under the strict-headroom contract this change codifies for the verifier route, either a route's cap sits strictly above its declared rate, or cap==rate is documented as intended for deepseek.
observed: deepseek cap equals its declared rate on both prompt and completion; the values are pinned as-is by tests/sofa/test_gateway_price_headroom.py CatalogBoundaryGuardTest.test_untouched_blocks_stay_pinned and are byte-identical pre/post change (absent from the diff hunk).
evidence: Unchanged deepseek block read in the diff context; identical values asserted by the new boundary guard whose mutation proof (deepseek max_price 0.05 -> 0.06) was killed, confirming the assertions match the live catalog.
suggested fix: File its own work item (never part of this pull request): measure deepseek's OpenRouter list price against the 0.05/0.30 cap, then either raise the cap strictly above the declared rate mirroring the glm rule or document cap==rate as intended for this route.
