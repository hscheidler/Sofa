---
schema: 1
id: sofa-sxucf3t7nzhhye6o
title: Break Delivery.accept's seven-clause acceptance guard into named preconditions
type: chore
created: '2026-12-25T06:41:08Z'
author: sofa
source: null
external_ref: sofa:quality-review:781c8ed70b3ed0272c61280b57a275b2
links:
- type: duplicates
  target: sofa-bvlpdcr64rvxwlrh
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component delivery · file level
Location: src/sofa/delivery.py:Delivery.accept
Observed: Readers must mentally evaluate the whole conjunction and earlier side effects to understand why a candidate is accepted or refused.
Expected: Named validation steps with distinct refusal messages or structured failures, called from a short acceptance pipeline.
Evidence: Observation records a single `need(...)` containing seven conjunction clauses: `base != head`, proofs present, proof criteria matching, review verdict LGTM, review head, verification head, criterion-records head, verified criteria and all file blobs matching. The method also performs defaults, verification and evidence checks before final persistence.
Suggested change: Extract checks such as `_require_candidate_head`, `_require_review_lgtm`, `_require_verification_binding`, `_require_proofs` and `_require_evidence`; have accept call them in order and return specific refusal messages instead of one compound `need`.
Impact: high · Effort: m · Confidence: high
Check/sensor: Run `python -m unittest tests.sofa.test_delivery_accept_receipts tests.sofa.test_delivery_accept_replay`; add focused tests asserting which precondition is reported when each guard fails.
Affected paths: src/sofa/delivery.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Delivery.accept combines done_criteria defaulting, head/blob retrieval, execution-record resolution, a try/except around check_verification, one large acceptance guard, review aggregation, receipt rebinding, evidence verification and persist/promote handling. The key decision is a single opaque conjunction, so a refusal does not say which invariant failed.
Finding key: delivery-accept-preconditions
