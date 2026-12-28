---
schema: 1
id: sofa-7lfbojym6qgdn6vz
title: Narrow refusal assertions in delivery acceptance receipt guards
type: chore
created: '2026-12-25T06:37:46Z'
author: sofa
source: null
external_ref: sofa:quality-review:83acdc3f66cc89e401aa0daf23abe9e5
links:
- type: duplicates
  target: sofa-vm7vezfmoigc5hgq
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component delivery · component level
Location: tests/sofa/test_delivery_accept_receipts.py:CandidateNeedBinding.test_candidate_need_binds_the_stored_verification_to_this_head; ReceiptEqualityWidth.test_receipt_output_differing_from_the_reply_is_refused
Observed: Any earlier fixture error or shape mismatch makes the refusal test pass, so removing or weakening the head-binding or receipt-equality refusal could remain green.
Expected: The test should fail on an unrelated exception and pass only when the specific refusal condition is detected, ideally verifying `Refused` and the documented message or refusal key.
Evidence: The tests use `with self.assertRaises(Exception): accept_log(verification_head="c" * 40)` and `with self.assertRaises(Exception):` for the receipt mismatch case, with no exception type or message assertion; `accept_log` builds `Delivery` via `object.__new__(Delivery)` and hard-coded state paths while stubbing multiple delivery collaborators.
Suggested change: Use `with self.assertRaises(Refused) as caught:` and assert the specific invariant substring or error code. Build the delivery through the documented `Delivery.for_task` seam or a minimal supported fixture so unrelated construction errors are not accepted as the refusal.
Impact: high · Effort: s · Confidence: high
Check/sensor: Run `python -m unittest tests.sofa.test_delivery_accept_receipts` after temporarily disabling the head-binding or receipt-equality check; the tests must fail because no `Refused` with the expected message is raised. Also break a fixture field and confirm the test reports a fixture error rather than passing.
Affected paths: tests/sofa/test_delivery_accept_receipts.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

The receipt guards assert only that some `Exception` escapes. Because the fixtures construct `Delivery` with `object.__new__` and hand-built collaborators, incidental `KeyError` or `AttributeError` failures can satisfy the test even if the intended refusal logic is removed. These tests should assert the expected refusal type and invariant message or state.
Finding key: delivery-receipt-tests-broad-exception
