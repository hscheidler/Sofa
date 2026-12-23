---
schema: 1
id: sofa-l7jz4q5szsinwljj
title: verify-done reply semantics reimplemented in separate helpers
type: chore
created: '2026-12-21T06:35:42Z'
author: sofa
source: null
external_ref: sofa:quality-review:998486193e426d1ed4dbe27bb963f316
links:
- type: duplicates
  target: sofa-nsbwu2vnupglbjwh
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component delivery · component level
Location: src/sofa/delivery.py:check_verification, criterion_failures, verification_unverifiable
Observed: Three functions interpret the same reply contract with no shared type or parser.
Expected: One parsed verification reply (criteria rows, integrity, verdicts) consumed by the gate, the failure list and the park rule.
Evidence: check_verification validates integrity/criteria/records; criterion_failures traverses output['criteria'] and integrity again; verification_unverifiable rescans the same criteria rows for unverifiable verdicts. test_delivery_records.py's VerificationUnverifiable docstring notes 'a later tightening on one path alone would otherwise drift from the rule the other path applies, invisibly'.
Suggested change: Parse the verify-done reply once into a small record (e.g. Verification with criteria/integrity), then derive failures, unverifiable status and the gate result from it.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: python -m unittest tests.sofa.test_delivery_records tests.sofa.test_delivery
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_records.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

check_verification, criterion_failures and verification_unverifiable each independently parse the same verify-done reply shape (integrity plus criteria rows), so the rule for a bad verdict exists three times. A tightening on one path can drift from the others.
Finding key: verification-reply-duplication
