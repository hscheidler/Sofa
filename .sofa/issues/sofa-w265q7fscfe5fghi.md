---
schema: 1
id: sofa-w265q7fscfe5fghi
title: Unify check_verification's positional and keyword record channels
type: chore
created: '2026-12-25T06:28:56Z'
author: sofa
source: null
external_ref: sofa:quality-review:cfaf5b555b9aab41256993766aa3f158
links:
- type: duplicates
  target: sofa-rozy3j763tfflz6q
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component delivery · component level
Location: src/sofa/delivery.py:check_verification
Observed: Two record entry shapes with mode-dependent strictness, plus consumers that probe the function signature to discover which contract is active.
Expected: One documented record-map argument with one refusal contract; every caller gets the same strict contradiction check, and unsupported call shapes fail clearly at the boundary.
Evidence: The recorded signature is `check_verification(output, defined, records=None, *, executions=None)`, with a docstring stating the positional slot keeps an older caller seeing a contradiction as False instead of a raised refusal. `tests/sofa/test_delivery_verify_parser_guard.py` calls `check_verification(output, DEFINED, records)` and expects False, while `tests/sofa/test_delivery_records.py` branches on `ACCEPTS_RECORDS = "records" in inspect.signature(check_verification).parameters`.
Suggested change: Collapse the legacy positional and keyword record paths into one keyword-only `records` argument, raise the same `Refused` for contradictions in all cases, and update callers/tests to use that single contract.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Add a focused test that sends the same executed nonzero-exit record through every public call form and asserts identical outcome (same Refused or False); run `python -m unittest tests.sofa.test_delivery_verify_parser_guard tests.sofa.test_delivery_records`.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_verify_parser_guard.py, tests/sofa/test_delivery_records.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Consumers can pass executed criterion records through two channels with different refusal behavior, so the same verification payload is enforced strictly or leniently depending on call shape. Implement/verify-done callers cannot tell from the API whether a contradictory pass will raise or merely return False.
Finding key: unify-verification-record-channel
