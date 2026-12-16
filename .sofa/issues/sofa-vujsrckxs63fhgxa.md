---
schema: 1
id: sofa-vujsrckxs63fhgxa
title: None further; restated addressed
type: chore
created: '2026-12-16T06:12:57Z'
author: sofa
source: null
external_ref: sofa:review-finding:99be614c7ee97f99500b2c332b43cd21db66801b2d9bf8537475516dba351743
links:
- type: discovered-from
  target: sofa-115d64400a5dd9e97c7e6251ea638b3c
attachments: []
---

Independently found by the review of sofa-115d64400a5dd9e97c7e6251ea638b3c (pull request #116) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/promote.py review_convergence, previous_open restoration
scenario: A previous round's report stored open as an empty dict and a major finding reappears open this round; the runner asks review_convergence whether the open set grew.
expected: open:{} present means the previous open set was empty, so every current open finding is a newcomer and a major newcomer escalates immediately, as the old key-presence check did.
observed: What changed: the or-chain is gone. An explicit None-check keeps {} as an empty open set instead of falling back to the findings map, and the newcomer path is pinned by test_an_empty_open_set_does_not_mask_a_newcomer_with_the_findings_map. The demanded unittest exists and the demanded code shape matches.
evidence: Diff hunk at src/sofa/promote.py review_convergence: previous_open = prior.get('open'); if previous_open is None: previous_open = prior.get('findings'); isinstance guard follows; the added ReviewConvergencePriorShapeTests case asserts 'grew from 0 to 1' for open:{}; suite 1190/1190 green.
suggested fix: None further; restated addressed.
