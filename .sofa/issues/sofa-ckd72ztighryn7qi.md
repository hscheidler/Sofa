---
schema: 1
id: sofa-ckd72ztighryn7qi
title: Accept-receipt tests pin source text instead of accept behavior
type: chore
created: '2026-12-21T06:31:52Z'
author: sofa
source: null
external_ref: sofa:quality-review:6002f3b1709f257fab6f49d72d253fad
links:
- type: duplicates
  target: sofa-rpkrv3gczixvi4h7
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component delivery · component level
Location: tests/sofa/test_delivery_accept_receipts.py:CandidateNeedBinding, ReceiptEqualityWidth
Observed: Only source text is asserted; stale-head refusal and receipt-equality behavior are not executed.
Expected: Add executable cases: accept with verification.head != head expects Refused; accept with a matching head and expected receipt succeeds; a widened receipt comparison fails.
Evidence: `def accept_text(): return re.sub(r"\s+", " ", inspect.getsource(Delivery.accept))`; tests call `assertIn('d["verification"]["head"] == head', text)` and `assertEqual(accept_text().count(...), 1)`, with no call to Delivery.accept.
Suggested change: Keep the source needles only as secondary sensors and add behavioral accept tests for stale-head refusal and receipt equality.
Impact: high · Effort: m · Confidence: high
Check/sensor: Add Delivery.accept invocation tests with a stub ledger/store; assert Refused on stale head and success on matching head. Mutate the guard condition to a no-op while preserving the source needle and verify the new test fails.
Affected paths: tests/sofa/test_delivery_accept_receipts.py, src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The accept boundary guards only inspect Delivery.accept source and assert needles. They never call accept with a stale head or a matching head, so a behavioral regression can survive if the needle text remains somewhere. The file claims to pin stale-head refusal and receipt equality but exercises neither.
Finding key: accept-receipt-source-only
