---
schema: 1
id: sofa-fpst3nbd6g4b3whm
title: Replace broad exception expectations in delivery tests with specific refusals
type: chore
created: '2026-12-21T06:50:04Z'
author: sofa
source: null
external_ref: sofa:quality-review:54aac151bb9243f6dc50fcd9e9b7221d
links:
- type: duplicates
  target: sofa-its6i2xxeevr4z5x
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component delivery · component level
Location: tests/sofa/test_delivery_records.py:AcceptBehaviour.test_contradicted_pass_is_refused_at_accept
Observed: Unexpected `AttributeError` or `TypeError` from the hand-built fixture, or a `KeyError` from malformed review data, can be indistinguishable from the intended refusal.
Expected: Negative-path tests assert the specific `Refused` type and message; unexpected exceptions fail the test.
Evidence: `with self.assertRaises(Exception) as caught:` accepts any exception whose text contains "missing independent verification"; `tests/sofa/test_delivery.py:CandidateEvidence.test_failed_criterion_or_prediction_cannot_stand_in_for_review` uses `with self.assertRaises((Refused, KeyError)):`, treating an unexpected `KeyError` as a valid outcome.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Mutation: make the fixture raise `TypeError` or feed a review payload missing a required key. The test should fail with the unexpected exception, not pass as a refusal.
Affected paths: tests/sofa/test_delivery_records.py, tests/sofa/test_delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Acceptance and review negative-path tests currently accept broad exception classes, so fixture errors or malformed review payloads can be misread as the intended refusal. This weakens the evidence for safety refusals.
Finding key: broad-exception-tests
