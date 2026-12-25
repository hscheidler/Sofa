---
schema: 1
id: sofa-dxuazeszwpxcgtfh
title: ACCEPTS_RECORDS conditional makes the same test assert opposite outcomes
type: chore
created: '2026-12-21T06:32:59Z'
author: sofa
source: null
external_ref: sofa:quality-review:7f0ac6d34bb9afc095a254dbd596b186
links:
- type: duplicates
  target: sofa-nxk6pittrpc3scpe
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component delivery · component level
Location: tests/sofa/test_delivery_records.py:ACCEPTS_RECORDS and VerifyRecords cases
Observed: The same test body asserts opposite expected results based on the implementation signature, so it can pass while the wrong contract ships.
Expected: Test the current documented contract unconditionally, or split pre/post-change tests and fail if the records parameter is absent where required.
Evidence: `ACCEPTS_RECORDS = "records" in inspect.signature(check_verification).parameters`; then `if ACCEPTS_RECORDS: self.assertFalse(check_verification(..., records=records))` / `else: self.assertTrue(check_verification(out, {"c1"}))`.
Suggested change: Make the records cases unconditional for the current contract and keep any version compatibility in a separate, explicitly skipped test.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Remove records from check_verification's signature in a scratch copy and run the file; the case should fail or be explicitly skipped, not flip to assertTrue.
Affected paths: tests/sofa/test_delivery_records.py, src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

tests/sofa/test_delivery_records.py computes ACCEPTS_RECORDS at import and branches each records case so expected polarity flips with the shipped signature. A missing records parameter makes the test assert True where it asserts False when present; a red run does not identify which contract is violated.
Finding key: accepts-records-conditional
