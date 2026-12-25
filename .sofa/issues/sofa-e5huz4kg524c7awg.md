---
schema: 1
id: sofa-e5huz4kg524c7awg
title: Split the monolithic delivery conformance scenario and share its fixture
type: chore
created: '2026-12-25T06:14:01Z'
author: sofa
source: null
external_ref: sofa:quality-review:58c4c9e87db312daab0ef1a315210aa5
links:
- type: duplicates
  target: sofa-jeaoljkzikwy2jba
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component delivery · component level
Location: tests/sofa/delivery_conformance.py:CompiledDelivery.test_real_claim_checks_review_rework_and_idempotent_merge
Observed: A failure in one stage is embedded in a long stateful scenario with many assertions and shared setup; side-effect artifacts are produced without verification, and duplicated fixtures must be edited in lockstep.
Expected: Focused tests per behavior with a shared temporary-workspace and repository fixture factory; any persisted evidence artifact or refusal should have its own asserted contract.
Evidence: The test is 200+ lines and covers claim, related-tasks, protect-tests, implement, check-build, verify-done, verify-quality, review-prepare, adversarial review rejection, rework rounds, outage handling, gate rejection, tampered-head refusal, successful merge, and a second task exhausting its limit. It reads `fixture.json` from the current working directory, writes `delivery-evidence.json` and `review-evidence.json` without asserting their contents, and three test classes repeat a ~55-line fixture setup block.
Suggested change: Extract shared fixture builders, split the long scenario into behavior-focused tests (claim/checks, review rework, outage, human gate, merge refusal, merge success, correction limit), and assert or remove the CWD evidence artifacts.
Impact: medium · Effort: l · Confidence: high
Check/sensor: After splitting, run `python -m unittest tests.sofa.delivery_conformance` and verify each new focused test fails only for its own behavior; add explicit assertions for the evidence files written by the flow.
Affected paths: tests/sofa/delivery_conformance.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

The main conformance test runs a very long multi-behavior scenario with 40+ assertions, repeated fixture construction, CWD fixture reads, and unasserted evidence artifacts. Failure localization is poor and changes to one phase require editing a scenario that also covers unrelated phases.
Finding key: delivery-monolithic-conformance
