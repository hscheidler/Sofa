---
schema: 1
id: sofa-fdzimwj64ojvxg7x
title: Unify check_verification's records and executions contract
type: chore
created: '2026-12-25T06:19:07Z'
author: sofa
source: null
external_ref: sofa:quality-review:aa98e436cbfc9ae2a4c24416c16d0669
links:
- type: duplicates
  target: sofa-rozy3j763tfflz6q
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component delivery · class level
Location: src/sofa/delivery.py:check_verification
Observed: The same verification verdict and executed-record map can be evaluated under strict or lenient rules depending on which argument form a caller uses.
Expected: One keyword-only criterion-record contract with one validation rule and one failure mode is used by every caller; compatibility, if needed, is implemented at an explicit versioned data boundary rather than by weakening the reader.
Evidence: The signature carries both positional records=None and keyword-only executions=None; the docstring says the positional slot exists so 'an existing three-argument call keeps working' and an older caller 'still sees a contradiction as False instead of a raised refusal'. It also computes a legacy mode from not isinstance(defined, dict), skipping kind checks.
Suggested change: Remove the dual strict/lenient path; make records keyword-only and schema-validated, update all callers to that form, and encode any legacy compatibility as an explicit adapter that normalizes data before the single strict check.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Call check_verification through both legacy and current forms with an executed nonzero-exit record and assert identical refusal/result behavior; run python -m unittest tests.sofa.test_delivery_verify_parser_guard tests.sofa.test_delivery_records
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_verify_parser_guard.py, tests/sofa/test_delivery_records.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Persisted execution evidence is judged through two incompatible APIs: positional records and keyword executions. They differ in whether a contradiction is returned as False or raised as Refused, and a set-shaped defined fallback skips kind checks. A caller using the legacy positional form receives weaker integrity checks for the same stored criterion_records map, so acceptance can vary by call convention rather than by evidence.
Finding key: verify-records-dual-contract
