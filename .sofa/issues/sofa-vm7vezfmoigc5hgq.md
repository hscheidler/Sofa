---
schema: 1
id: sofa-vm7vezfmoigc5hgq
title: Narrow overly broad refusal assertions in delivery tests
type: chore
created: '2026-12-25T06:47:58Z'
author: sofa
source: null
external_ref: sofa:quality-review:ad0b26ea5706847be61f467d0b96c152
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component delivery · function level
Location: tests/sofa/test_delivery_accept_receipts.py:accept_log
Observed: Any incidental exception satisfies these tests, and KeyError is explicitly accepted as an intended refusal.
Expected: Refusal tests assert Refused or the exact documented exception and the relevant message, proving the code reached the intended guard.
Evidence: CandidateNeedBinding.test_candidate_need_binds_the_stored_verification_to_this_head uses `with self.assertRaises(Exception): accept_log(verification_head="c"*40)`; ReceiptEqualityWidth.test_receipt_output_differing_from_the_reply_is_refused uses the same broad assertion; tests/sofa/test_delivery.py:CandidateEvidence uses `assertRaises((Refused, KeyError))` for malformed review input.
Suggested change: Replace broad assertRaises with assertRaises(Refused) plus a message substring or attribute assertion, and remove KeyError from the accepted tuple after ensuring the input shape is valid.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Inject an unrelated AttributeError into one guard and run tests/sofa/test_delivery_accept_receipts.py and tests/sofa/test_delivery.py; after the fix those tests must fail rather than treating it as the intended refusal.
Affected paths: tests/sofa/test_delivery_accept_receipts.py, tests/sofa/test_delivery.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Several refusal tests accept any Exception, or Refused plus KeyError, so an AttributeError or KeyError from a broken fixture or downstream bug is reported as the intended refusal. These tests do not protect the error contract and can stay green after the real refusal path regresses. Assert the specific exception type and message or context.
Finding key: delivery-tests-broad-refusal-assertions
