---
schema: 1
id: sofa-jeaoljkzikwy2jba
title: Break the delivery conformance mega-scenario into per-behaviour tests with
  a shared fixture
type: chore
created: '2026-12-21T06:51:48Z'
author: sofa
source: null
external_ref: sofa:quality-review:d4ceff774da4263d542e710864615d59
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component delivery · file level
Location: tests/sofa/delivery_conformance.py:CompiledDelivery.test_real_claim_checks_review_rework_and_idempotent_merge
Observed: Outcome depends on loop counters, many behaviours per test, no assertion messages, and four copies of the fixture setup.
Expected: A named fixture helper (compiled project, ledger, Delivery, planned task, advance-to-step helper) plus small tests each asserting one transition, one gate or one idempotency property with a descriptive message.
Evidence: The single method drives `for n in (1, 2, 3)` with branches on `n` changing edit sets and expected transitions (`implement` vs `parked`) and different history reasons, sequentially advances through related-tasks, protect-tests, implement, check-build, verify-done, verify-quality, review-prepare, adversarial-review, rework, gate, merge and idempotency, and asserts dozens of times without messages; DeliveryGatePersonContract, MergeApprovalRouting and ReviewResumeAfterKill repeat nearly the same setup and advance sequence.
Suggested change: Extract a fixture builder and an `advance_to(step)` helper, replace the `for n in (1,2,3)` loop with explicit rounds, and split the scenario into separate test methods per promise (claim, protection, rework routing, gate, merge, idempotency) with assertion messages.
Impact: high · Effort: l · Confidence: high
Check/sensor: python -m unittest tests.sofa.delivery_conformance -v: after the split, a deliberately broken step or gate must fail exactly one small test that names the behaviour
Affected paths: tests/sofa/delivery_conformance.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The main conformance test drives claiming, related-tasks, protect-tests, implement, checks, verification, quality, review-prepare, adversarial review, rework, human gate, merge, idempotency and a failure loop in one method, looping `for n in (1, 2, 3)` and changing expected transitions by loop counter, with dozens of message-less assertions. A failure only points at a line inside a long narrative, and the same temp-dir/env/git/PROJECT/initialize/serving/ledger/Delivery/plan_task setup and the same advance sequence are repeated in three further classes. A shared fixture builder plus one test per behaviour would make each contract independently readable and localisable.
Finding key: delivery-conformance-megatest
