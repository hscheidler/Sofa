---
schema: 1
id: sofa-xqme4pgzdl56k4gw
title: Accept receipt guards may pass on incidental exceptions from heavily mocked
  wiring
type: chore
created: '2026-12-25T06:06:18Z'
author: sofa
source: null
external_ref: sofa:quality-review:d2b8c2b9c942819632a625041aa44519
links:
- type: duplicates
  target: sofa-its6i2xxeevr4z5x
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component delivery · component level
Location: tests/sofa/test_delivery_accept_receipts.py:accept_log
Observed: The refusal tests cannot distinguish a real Refused head-binding check from an accidental fixture exception, so the promised acceptance invariant can regress while the tests stay green.
Expected: Tests should exercise the supported Delivery construction seam with only boundary collaborators stubbed and assert the specific Refused type/message for each invariant.
Evidence: accept_log patches clean, files_at, criteria, inventory, checks_pass, and git, constructs a Delivery via object.__new__ with hard-coded state, and tests use with self.assertRaises(Exception): accept_log(verification_head="c"*40). No exception type or refusal message is asserted.
Suggested change: Assert Refused and the expected message/substring, reduce patched collaborators, and construct Delivery through Delivery.for_task or another documented seam instead of object.__new__.
Impact: high · Effort: m · Confidence: high
Check/sensor: Temporarily remove the verification-head equality check in Delivery.accept; CandidateNeedBinding.test_candidate_need_binds_the_stored_verification_to_this_head should fail explicitly on a missing refusal, not pass through an unrelated exception.
Affected paths: tests/sofa/test_delivery_accept_receipts.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

The accept receipt tests build Delivery through object.__new__, patch most collaborators to constants, and assert only that some Exception is raised for bad verification heads or receipts. An AttributeError or KeyError from the hand-built fixture can satisfy the guard even if the intended refusal is gone.
Finding key: accept-receipt-generic-exception
