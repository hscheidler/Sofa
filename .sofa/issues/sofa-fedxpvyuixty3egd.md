---
schema: 1
id: sofa-fedxpvyuixty3egd
title: Enforce one strict verification schema instead of lenient compatibility paths
type: chore
created: '2026-12-25T06:51:54Z'
author: sofa
source: null
external_ref: sofa:quality-review:e36d0a740a61cffe3d7231ff200e2596
links:
- type: duplicates
  target: sofa-rozy3j763tfflz6q
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component delivery · function level
Location: src/sofa/delivery.py:check_verification/parse_verification
Observed: A malformed or differently shaped verification input can be governed by weaker validation, and malformed criterion entries are ignored rather than rejected.
Expected: One canonical parser/schema validates the verifier reply and run records the same way for every caller: malformed rows are refused, criterion kinds are always checked, and executed-record contradictions are enforced uniformly.
Evidence: Smell observations cite `check_verification(output, defined, records=None, *, executions=None)`, `legacy = not isinstance(defined, dict)` skipping kind checks, and `parse_verification` doing `if not isinstance(row, dict): continue`. Existing parser guards in `tests/sofa/test_delivery_verify_parser_guard.py` exercise only well-formed dict rows.
Suggested change: Remove the dual-shape acceptance and legacy kind-skipping branch, reject malformed criterion rows with a controlled refusal, and require every caller to pass the same normalized verification/record structure.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add cases to `tests/sofa/test_delivery_verify_parser_guard.py` with a non-dict criterion row and set-shaped `defined`; assert refusal or failure under every call shape. Run `python -m unittest tests.sofa.test_delivery_verify_parser_guard`.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_verify_parser_guard.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

The merge verification gate has two input contracts with different enforcement levels: a strict keyword execution-record path and a lenient positional/legacy path, plus a set-shaped `defined` fallback that skips criterion kind checks. Malformed criterion rows are also skipped instead of refused. This makes the effective merge-gate validation depend on caller shape rather than on the untrusted model reply.
Finding key: delivery-verification-lenient-contract
