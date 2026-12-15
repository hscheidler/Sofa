---
schema: 1
id: sofa-m756uv7rulmwqsm5
title: 'File a follow-up item: determine whether the strict cap-above-rate invariant…'
type: chore
created: '2026-12-14T04:25:36Z'
author: sofa
source: null
external_ref: sofa:review-finding:7c4ad2d959cb6b464bf0c28e9f62e6fd5b358009f4eaa7ef6a78ba1b752545fd
links:
- type: discovered-from
  target: sofa-157e9fd2824f26611808bdcdd55124c4
- type: blocks
  target: sofa-q3oyyq6e43z5xyz2
- type: duplicates
  target: sofa-ve5ec4ibu23xegn4
attachments: []
---

Independently found by the review of sofa-157e9fd2824f26611808bdcdd55124c4 (pull request #122) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: config/gateway/strata.yaml deepseek block (verification cites :22-39), untouched by this diff and pinned byte-identical by this change
scenario: The strict cap-above-rate headroom contract this change codifies for the verifier route is later applied catalog-wide, or deepseek's reserve/settle headroom is audited against the same standard this task just set for glm.
expected: Either deepseek satisfies the same headroom invariant, or the catalog documents why the planner route is exempt from it.
observed: deepseek declares input 5.0e-8 / output 3.0e-7 and max_price {prompt: 0.05, completion: 0.30}: the cap exactly equals rate x1e6 on both sides — the identical zero-headroom state this task declares defective for glm (C2: 'the tree is in exactly this wrong state now'). The new guard scopes to the suffix 'glm-5.3-flash', so the sibling's state is invisible to it.
evidence: Values pinned by CatalogBoundaryGuardTest.test_untouched_blocks_stay_pinned in the new module (5.0e-8, 3.0e-7, max_price 0.05/0.30); the deepseek hunk is absent from the supplied diff.
suggested fix: File a follow-up item: determine whether the strict cap-above-rate invariant generalizes beyond the verifier route (check the reserve/settle semantics for the planner route); if yes, raise deepseek's max_price strictly above 0.05/0.30 and extend the headroom guard past the glm suffix; if no, record the exemption in the deepseek block comment and scope the guard contract explicitly.
