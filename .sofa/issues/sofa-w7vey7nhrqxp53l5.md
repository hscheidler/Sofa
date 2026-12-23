---
schema: 1
id: sofa-w7vey7nhrqxp53l5
title: Conformance tests duplicate full workflow setup and bundle many behaviours
  per test
type: chore
created: '2026-12-21T06:35:26Z'
author: sofa
source: null
external_ref: sofa:quality-review:14b44fa007f39ebebcef350b675ff383
links:
- type: duplicates
  target: sofa-jeaoljkzikwy2jba
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component delivery · component level
Location: tests/sofa/delivery_conformance.py:CompiledDelivery, DeliveryGatePersonContract, MergeApprovalRouting, ReviewResumeAfterKill
Observed: Setup and advance sequence are copy-pasted; each test exercises many behaviours and multiple workflows, so a change to the fixture must be replicated and failures are unattributed.
Expected: A shared fixture builder/factory plus small tests that isolate one delivery contract each, with named assertions.
Evidence: DeliveryGatePersonContract.test_blocked_review_question_opens_exactly_one_person_gate, MergeApprovalRouting.test_merge_approval_gate_stays_direct_and_records_approval_gate and ReviewResumeAfterKill.test_killed_review_child_replays_only_unsettled_perspectives each rebuild the project fixture and advance through related-tasks, protect-tests, implement, check-build, verify-done, verify-quality, review-prepare. CompiledDelivery.test_real_claim_checks_review_rework_and_idempotent_merge additionally loops `for n in (1, 2, 3)` with branches on n and dozens of assertions without messages.
Suggested change: Extract a fixture helper (project repo + store + ledger + Delivery + plan/advance helpers), then split each class's scenario into focused cases and add assertion messages for the multi-round transitions.
Impact: medium · Effort: m · Confidence: high
Check/sensor: python -m unittest tests.sofa.delivery_conformance
Affected paths: tests/sofa/delivery_conformance.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Four test classes in delivery_conformance.py repeat the same temp-dir/env/git/PROJECT/initialize/serving/Ledger/StepResults/Delivery/plan_task setup and the same related-tasks..review-prepare advance sequence, and several run the whole workflow before making a single assertion. Fixture drift is copied everywhere, and a failure gives no localised signal.
Finding key: conformance-duplication-eager
