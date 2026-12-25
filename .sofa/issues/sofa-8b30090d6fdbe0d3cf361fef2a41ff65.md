---
schema: 1
id: sofa-8b30090d6fdbe0d3cf361fef2a41ff65
title: Verify-done parking decision cannot see executed criterion records
type: task
created: '2026-12-25T06:34:12Z'
author: sofa
source: null
external_ref: sofa:task:sofa-8b30090d6fdbe0d3cf361fef2a41ff65
links:
- type: parent-child
  target: sofa-viuqyfopam5v54gj
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component delivery · component level
Location: src/sofa/delivery.py:verification_unverifiable
Observed: verification_unverifiable(output) can only inspect the reply verdict and always treats an 'unverifiable' verdict as park-worthy, even when the stored criterion record says it executed and failed.
Expected: All verify-done consumers should decide from the same parsed reply plus criterion records, so an executed nonzero-exit contradiction routes to correction rather than human parking (or the routing reason is explicitly documented and tested).
Evidence: tests/sofa/test_delivery_verify_one_reader_guard.py asserts that check_verification and criterion_failures parse with the records map while verification_unverifiable parses with None records. tests/sofa/test_delivery_records.py documents that an executed nonzero-exit record contradicts both pass and unverifiable verdicts. VerifyDoneWiring also documents that contradicted verify-done output must route to correct/park and never verify-quality.
Suggested change: Give verification_unverifiable the same optional records parameter and route through parse_verification(output, records); use it in verify-done consistently with check_verification and criterion_failures.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Add a delivery._verify-done routing test where the reply has verdict 'unverifiable' and records has {c1: {status: 'executed', exit: 2}}; assert check_verification is False and the task routes to correct, not human-gate.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_records.py, tests/sofa/test_delivery_verify_one_reader_guard.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

The gate checks a verdict against executed criterion records, but verification_unverifiable() has no records input, so it cannot distinguish a genuinely unverifiable criterion from one contradicted by an executed nonzero-exit record. If the verify-done branch uses it to decide parking, a contradicted unverifiable verdict can park for a person instead of taking the correction path, disagreeing with check_verification().
Finding key: verify-unverifiable-records

Pinned intake evidence: {"expected":"All verify-done consumers should decide from the same parsed reply plus criterion records, so an executed nonzero-exit contradiction routes to correction rather than human parking (or the routing reason is explicitly documented and tested).","location":"src/sofa/delivery.py:verification_unverifiable","observed":"verification_unverifiable(output) can only inspect the reply verdict and always treats an 'unverifiable' verdict as park-worthy, even when the stored criterion record says it executed and failed.","revision":"4cba72c01d72487de21a3fdb58eae37ba5e64285","scenario":"The gate checks a verdict against executed criterion records, but verification_unverifiable() has no records input, so it cannot distinguish a genuinely unverifiable criterion from one contradicted by an executed nonzero-exit record. If the verify-done branch uses it to decide parking, a contradicted unverifiable verdict can park for a person instead of taking the correction path, disagreeing with check_verification().","sensor":"Add a delivery._verify-done routing test where the reply has verdict 'unverifiable' and records has {c1: {status: 'executed', exit: 2}}; assert check_verification is False and the task routes to correct, not human-gate."}
