---
schema: 1
id: sofa-lxsqltkoadycak6w
title: None further; restated addressed
type: chore
created: '2026-12-16T06:10:08Z'
author: sofa
source: null
external_ref: sofa:review-finding:04c2c3234abfcf8b41295cb771813654780ed2a190c1bf131842b99ca2cf56e1
links:
- type: discovered-from
  target: sofa-115d64400a5dd9e97c7e6251ea638b3c
- type: duplicates
  target: sofa-vujsrckxs63fhgxa
attachments: []
---

Independently found by the review of sofa-115d64400a5dd9e97c7e6251ea638b3c (pull request #116) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/promote.py review_convergence previous_open resolution (:200-206)
scenario: A rework round's prior record carries 'open': None, a non-dict open, or an explicit empty open alongside a non-empty findings map, and a major finding is open this round.
expected: The hardened previous_open resolution pinned by executed cases: open None and non-dict degrade without raising, open:{} keeps newcomer escalation.
observed: What changed: ReviewConvergencePriorShapeTests now executes all three shapes. open:None falls back to findings and reports 'worsened' (restatement, open count stayed 1); non-dict open degrades to an empty set; explicit open:{} keeps the newcomer path and asserts 'grew from 0 to 1' with a new major finding. The code moved from the or-chain to an explicit None-check so {} is no longer conflated with absent, which is exactly the semantics the case pins. No source change is still demanded.
evidence: Head inventory contains tests.sofa.test_promote.ReviewConvergencePriorShapeTests.test_a_none_open_falls_back_to_the_findings_map_instead_of_raising, test_a_non_dict_open_degrades_to_an_empty_set_instead_of_raising, test_an_empty_open_set_does_not_mask_a_newcomer_with_the_findings_map; suite 1190/1190 green at head 0b3ba115; diff hunks show the three-case class added in tests/sofa/test_promote.py.
suggested fix: None further; restated addressed.
