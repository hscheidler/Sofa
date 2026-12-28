---
schema: 1
id: sofa-bvlpdcr64rvxwlrh
title: Split Delivery.accept's acceptance refusal guard into named invariants
type: chore
created: '2026-12-25T06:47:21Z'
author: sofa
source: null
external_ref: sofa:quality-review:42989c53d55c65cf57993ec17c997cd7
links:
- type: duplicates
  target: sofa-udvxilimcjtkyp6n
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component delivery · function level
Location: src/sofa/delivery.py:Delivery.accept
Observed: Distinct acceptance failures collapse into the same opaque refusal.
Expected: Each acceptance invariant has a named check and a refusal identifying the failed fact and relevant head or path so callers and tests can distinguish recovery cases.
Evidence: Review notes record a single `need(...)` asserting seven conjunction clauses: base != head, proofs set equality, LGTM verdict, review/verification/record heads, verified flag, and all protected file blobs.
Suggested change: Extract small validation helpers or separate need(...) calls with specific messages, keeping a final combined predicate only after each branch has been checked with context.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add tests in tests/sofa/test_delivery_accept_receipts.py for missing proof, mismatched review head, mismatched verification head, and protected-file drift, asserting distinct refusal messages.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_accept_receipts.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

accept packs proof, review, verification, and protected-file preconditions into one need(...) conjunction, producing one opaque refusal for any failure. Operators and tests cannot tell which invariant failed, which makes recovery and retry decisions harder. Validate each precondition separately with contextual refusal messages.
Finding key: accept-opaque-refusal-guard
