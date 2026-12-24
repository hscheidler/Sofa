---
schema: 1
id: sofa-mdreb243lrxbifbx
title: Records compatibility flag flips assertions instead of pinning the contract
type: chore
created: '2026-12-21T06:49:15Z'
author: sofa
source: null
external_ref: sofa:quality-review:02160f77a91a47de40671d9ddfc8778f
links:
- type: duplicates
  target: sofa-nxk6pittrpc3scpe
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component delivery · component level
Location: tests/sofa/test_delivery_records.py:ACCEPTS_RECORDS
Observed: The same test body asserts opposite polarity depending on the shipped signature, so a red run does not by itself identify which contract was violated.
Expected: The required interface and behavior are pinned directly; pre-change compatibility and post-change contract are represented as separate tests or an explicit skip for the unsupported signature.
Evidence: `ACCEPTS_RECORDS = "records" in inspect.signature(check_verification).parameters` is computed at import, and four `VerifyRecords` cases branch `if ACCEPTS_RECORDS: self.assertFalse(...)` / `else: self.assertTrue(...)`.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Mutation: strip `records` from `check_verification`; the intended guard should fail or be explicitly skipped, not silently invert. Add separate tests for the two-argument call and the `records=` call.
Affected paths: tests/sofa/test_delivery_records.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The records tests compute a module-level capability flag from the shipped signature and then invert expected results. A regression removing `records` support changes the expectation rather than producing an unambiguous failure.
Finding key: records-signature-polarity
