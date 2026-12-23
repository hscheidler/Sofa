---
schema: 1
id: sofa-pczaofvrxyvilp4n
title: Verify-done reply semantics are interpreted in three places
type: chore
created: '2026-12-21T06:32:10Z'
author: sofa
source: null
external_ref: sofa:quality-review:25167172c51bace31a6af8d86b5b3436
links:
- type: duplicates
  target: sofa-nsbwu2vnupglbjwh
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component delivery · component level
Location: src/sofa/delivery.py:check_verification,criterion_failures,verification_unverifiable
Observed: One reply shape is normalized/validated by three helpers with separate rules.
Expected: One normalizer/validator should produce a canonical verification result, and gate/park helpers should consume that result.
Evidence: Recorded observation: check_verification() validates integrity/criteria/records, criterion_failures() traverses output['criteria'] and integrity again, and verification_unverifiable() scans the same criteria rows for unverifiable verdicts.
Suggested change: Introduce one canonical verification-result parser and have check_verification, criterion_failures, and verification_unverifiable consume its output instead of re-reading the reply.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Table/property test feeding the same reply (missing integrity, empty criteria, pass with nonzero record, unverifiable only) through all three helpers and asserting consistent classification; run the existing tests/sofa/test_delivery_records.py cases after refactoring.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_records.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

check_verification, criterion_failures, and verification_unverifiable each independently walk the verify-done reply's integrity/criteria fields. A change to one interpretation can make the gate and park decision disagree.
Finding key: verify-reply-triplicate
