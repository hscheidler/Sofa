---
schema: 1
id: sofa-bgk7pcj632vv2sm7
title: Split the compiled delivery conformance scenario into independent, named cases
type: chore
created: '2026-12-21T06:49:31Z'
author: sofa
source: null
external_ref: sofa:quality-review:ad037a9eee1529179bdab24d6360d4cb
links:
- type: duplicates
  target: sofa-jeaoljkzikwy2jba
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component delivery · component level
Location: tests/sofa/delivery_conformance.py:CompiledDelivery.test_real_claim_checks_review_rework_and_idempotent_merge
Observed: Independent round, rework, gate, merge, idempotency and failure behaviors are coupled in one long scenario; a failure identifies only an assertion line, and exact diff text is sensitive to git version, configuration and path quoting.
Expected: Separate test methods per scenario and round with named fixtures and assertion messages, and diff assertions on required content or normalized diff output.
Evidence: The single method drives `for n in (1, 2, 3)` with branches on `n`, changing edit sets and asserting different transitions (`implement` vs `parked`) and history reasons; it also performs dozens of assertions without messages and exact full-git-diff equality.
Impact: medium · Effort: l · Confidence: high
Check/sensor: Mutation: break one round's expected transition; a named test should fail with a message naming that round. Run the diff assertion under a different `git config` diff setting; equivalent content should still pass.
Affected paths: tests/sofa/delivery_conformance.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The main compiled delivery test couples rounds, rework, gates, merge, idempotency and failure behavior in one loop-varied method with many unnamed assertions. Failures are hard to localize, and exact full-diff assertions add environment sensitivity.
Finding key: conformance-mega-test
