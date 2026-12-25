---
schema: 1
id: sofa-rkhlujsq6gyncqg6
title: Make verification-record contract tests unconditional
type: chore
created: '2026-12-25T06:48:43Z'
author: sofa
source: null
external_ref: sofa:quality-review:fa5c71f36bccf9d28be309da2a489e9d
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component delivery · function level
Location: tests/sofa/test_delivery_records.py:VerifyRecords
Observed: If check_verification loses the records parameter, these error-path tests switch to asserting old behavior and still pass.
Expected: Tests fail when the executed-record contradiction contract is removed; compatibility checks belong in a separate explicit test.
Evidence: Module constant `ACCEPTS_RECORDS = "records" in inspect.signature(check_verification).parameters`; the four VerifyRecords cases branch `if ACCEPTS_RECORDS` and in the else branch assert the old True/pass behavior.
Suggested change: Delete ACCEPTS_RECORDS branching from VerifyRecords and call the documented API unconditionally; keep any pre-change compatibility assertion in a separate legacy test if still required.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Temporarily remove the `records` parameter from check_verification and run tests/sofa/test_delivery_records.py; VerifyRecords should fail rather than follow the else branch.
Affected paths: tests/sofa/test_delivery_records.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

VerifyRecords computes ACCEPTS_RECORDS from inspect.signature and, when `records` is absent, asserts the pre-change behavior. The test therefore cannot fail on the very regression it exists to prevent: removal of the executed-record contradiction path. The documented contract must be asserted unconditionally.
Finding key: verify-records-conditional-self-disable
