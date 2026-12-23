---
schema: 1
id: sofa-klrwp3yjxbluhv6j
title: Share the compiled conformance fixture instead of rebuilding git repos, store
  and C++ build per test class
type: chore
created: '2026-12-21T06:57:14Z'
author: sofa
source: null
external_ref: sofa:quality-review:28dcdd0098ee3bbcd16a9fba38abc191
links:
- type: duplicates
  target: sofa-jeaoljkzikwy2jba
attachments: []
---

Work class: refactoring
Quality review: daily · review-performance · component delivery · function level
Location: tests/sofa/delivery_conformance.py:DeliveryGatePersonContract.test_blocked_review_question_opens_exactly_one_person_gate
Observed: Fixture cost is paid once per class, and the compiled C++ build is performed again for each class that needs a green check, so the suite's cost scales with the number of test classes rather than with distinct scenarios.
Expected: One compiled fixture built once and reused by the read-only gate/routing cases; per-case cost proportional to the scenarios actually exercised.
Evidence: Recorded: the temp-dir/env/git/PROJECT/initialize/serving/Ledger/StepResults/Delivery/plan_task setup and the related-tasks→protect-tests→implement→check-build→verify-done→verify-quality→review-prepare advance sequence are repeated nearly verbatim in `DeliveryGatePersonContract`, `MergeApprovalRouting`, `ReviewResumeAfterKill` and `CompiledDelivery`; `CompiledDelivery.test_real_claim_checks_review_rework_and_idempotent_merge` additionally loops `for n in (1, 2, 3)` over full check runs; `stopped_child` forks and SIGSTOPs a child.
Suggested change: Extract a `setUpModule`/class-level fixture that builds the repo, PROJECT files, store and Worker once, returning a small handle with an `advance_to(step)` helper; keep `CompiledDelivery`'s mutating rounds on their own copy.
Impact: medium · Effort: m · Confidence: high
Check/sensor: `time python -m unittest tests.sofa.delivery_conformance` before/after (wall time is currently unmeasured — record it first), plus a counter on the fixture helper asserting one build per module; the suite must stay green.
Affected paths: tests/sofa/delivery_conformance.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Four test classes in the delivery conformance suite repeat the same temp-dir/env/git/PROJECT/store/Worker setup and the same ~8-step advance chain, and each pays a cmake configure+build plus real git commits — while the biggest case runs a multi-round loop that re-runs the checks each round. Suite wall time is therefore roughly (number of classes) × one full delivery, which slows the feedback cycle this component's regressions are caught in. Move the read-only fixture to a module- or class-scoped helper and let only mutating cases build their own repository.
Finding key: conformance-fixture-reuse
