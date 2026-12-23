---
schema: 1
id: sofa-nsbwu2vnupglbjwh
title: Give the verify-done reply one parser instead of three independent interpreters
type: chore
created: '2026-12-21T06:52:21Z'
author: sofa
source: null
external_ref: sofa:quality-review:2bd28e20e868c87e6dd7ae693aa97deb
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component delivery · file level
Location: src/sofa/delivery.py:check_verification, criterion_failures, verification_unverifiable
Observed: The same reply structure is decoded three times with separately maintained rules.
Expected: A single parse of the reply into (integrity, criterion rows) that the gate, the failure lister and the unverifiable check all consume.
Evidence: check_verification() validates integrity/criteria/records, criterion_failures() traverses output['criteria'] and integrity again (with its own `[:400]`/`[:200]` evidence truncation), and verification_unverifiable() scans the same criteria rows for unverifiable verdicts; the three are called on the same reply within the verify-done branch.
Suggested change: Introduce `parse_verification(output, records)` returning integrity + normalized criterion rows, and implement check_verification, criterion_failures and verification_unverifiable on top of it.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: python -m unittest tests.sofa.test_delivery_records tests.sofa.test_delivery_records_guards tests.sofa.test_delivery (criterion/records/unverifiable contracts)
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_records.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

check_verification, criterion_failures and verification_unverifiable each re-interpret the same verify-done reply shape (integrity plus output['criteria']). A reader who wants to know how a criterion row is understood must reconcile three traversals, and a rule change (for example the new records cross-check) has to be applied in each. One parse producing criterion rows, consumed by all three, keeps the semantics in one place.
Finding key: delivery-verify-reply-triplicated
