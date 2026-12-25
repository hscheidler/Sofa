---
schema: 1
id: sofa-mx3awpeqpiccyd2n
title: Record-cross-check tests conditionally assert the pre-change behavior
type: chore
created: '2026-12-25T06:05:44Z'
author: sofa
source: null
external_ref: sofa:quality-review:631e4e915825fb6d17d97152f5c01b0e
links:
- type: duplicates
  target: sofa-cd2dpxepi2szua23
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component delivery · component level
Location: tests/sofa/test_delivery_records.py:VerifyRecords
Observed: If check_verification stops accepting or honoring records, these tests pass by switching to the pre-change assertion instead of failing.
Expected: Regression tests should assert the tightened contract unconditionally; missing API support should be an immediate failure.
Evidence: ACCEPTS_RECORDS = "records" in inspect.signature(check_verification).parameters. Four cases branch on it; test_pass_contradicted_by_nonzero_exit asserts assertTrue(check_verification(out, {"c1"})) in the else branch, i.e. it expects the contradicted pass to be accepted when records are unavailable.
Suggested change: Delete ACCEPTS_RECORDS feature detection and all else branches; make every VerifyRecords case call the current records contract and assert the strict result.
Impact: high · Effort: s · Confidence: high
Check/sensor: Run tests/sofa/test_delivery_records.py:VerifyRecords after removing records handling from check_verification; it should fail, but currently falls into the old-behavior branch.
Affected paths: tests/sofa/test_delivery_records.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

VerifyRecords gates its assertions on runtime signature inspection and, when records support is absent, asserts the old behavior the tests are supposed to replace. The suite therefore stays green on the exact regression it names.
Finding key: records-conditional-tests
