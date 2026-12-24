---
schema: 1
id: sofa-oei7dvh6zaq2blgk
title: 'review_result''s malformed-report refusal is ambiguous: the guard accepts
  Refused or KeyError'
type: chore
created: '2026-12-21T06:54:23Z'
author: sofa
source: null
external_ref: sofa:quality-review:0571337298e21b75a0e2f93bc3e149cc
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component delivery · function level
Location: tests/sofa/test_delivery.py:CandidateEvidence.test_failed_criterion_or_prediction_cannot_stand_in_for_review
Observed: For review_result both outcomes are accepted, so a report missing a load-bearing field can raise bare KeyError and the suite stays green; no case asserts the refusal names the missing field.
Expected: review_result refuses a report that lacks load-bearing fields with a single named Refused that identifies the perspective and the missing field, and the guard asserts exactly that type and message.
Evidence: `with self.assertRaises((Refused, KeyError)): review_result({"review-behavior": {"probability": 1.0}}, ["review-behavior"])`, while the sibling cases in the same class require exactly `Refused` from check_verification (`with self.assertRaises(Refused): check_verification(verdict, {"a", "b"})`) and the class `test_missing_verification_fields_are_a_clean_refusal` documents "a reply that dropped a load-bearing field ... is a clear refusal, never a KeyError".
Suggested change: Guard the required-field reads in review_result with `need(field in report, ...)`/explicit message so the failure is a Refused naming perspective+field, then narrow the test to assert that Refused and its text.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Tighten the guard to `assertRaises(Refused)` and add a case per missing required finding field asserting the refusal names it; a mutation that removes one field check must then fail with the named message rather than a KeyError.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

review_result is the entry point for every reviewer report and validates fourteen required finding fields. Its error contract for a malformed report is not pinned: the only guard tolerates a bare KeyError as a valid refusal, which means an unguarded field read inside review_result (or an unrelated KeyError from the caller's fixture) is indistinguishable from the intended refusal, and the merge/review step can die on a KeyError instead of a named, actionable refusal.
Finding key: review-result-refusal-contract
