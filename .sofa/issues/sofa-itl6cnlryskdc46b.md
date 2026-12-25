---
schema: 1
id: sofa-itl6cnlryskdc46b
title: Execute stale-head acceptance and verification refusals instead of pinning
  source text
type: chore
created: '2026-12-21T06:48:58Z'
author: sofa
source: null
external_ref: sofa:quality-review:48f9658e5cf2990f33ed92a098fc34c5
links:
- type: duplicates
  target: sofa-rpkrv3gczixvi4h7
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component delivery · component level
Location: tests/sofa/test_delivery_accept_receipts.py:CandidateNeedBinding.test_candidate_need_binds_the_stored_verification_to_this_head
Observed: No executed case gives accept a stored verification or record head different from `head` and asserts the refusal; the count proxy is satisfied by any two corrective calls, including unrelated ones.
Expected: Behavioral tests build a candidate with a mismatched stored head and assert the specific `Refused` message; a verify-done case supplies a stale record and asserts correction or park with the stale head named.
Evidence: This case asserts `d["verification"]["head"] == head` and a `check_verification(...)` needle from `inspect.getsource(Delivery.accept)`; `AcceptWiring.test_mismatched_record_head_refuses` also asserts `records.get("head") == head` source text; `WorkerRecordsWiring.test_verify_done_forwards_stored_records_and_refuses_stale_head` uses `self.assertGreaterEqual(block.count("self.correct("), 2)` rather than observing a refusal.
Impact: high · Effort: m · Confidence: high
Check/sensor: Mutation: remove the stale-head guard while leaving another `self.correct(` call in the verify-done block; current source/count guards still pass. Add a behavioral test that fails on that mutant.
Affected paths: tests/sofa/test_delivery_accept_receipts.py, tests/sofa/test_delivery_records.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Stale evidence is a core safety refusal: accept must reject a verify-done reply made against another head, and verify-done must route a stale or mismatched record to correction or park. Current guards inspect source text or count corrective calls, so the refusal can regress while the proxy remains.
Finding key: stale-head-source-only
