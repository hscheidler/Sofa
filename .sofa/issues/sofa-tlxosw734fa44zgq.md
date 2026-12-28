---
schema: 1
id: sofa-tlxosw734fa44zgq
title: Remove lenient legacy verification gate and unify verification policy
type: chore
created: '2026-12-25T06:54:28Z'
author: sofa
source: null
external_ref: sofa:quality-review:cc2c93292d350fb21dc989cfddd9b8bc
links:
- type: duplicates
  target: sofa-rozy3j763tfflz6q
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component delivery · component level
Location: src/sofa/delivery.py:check_verification
Observed: Authorization outcome depends on which call shape is used. Set-shaped `defined` skips kind checks, positional `records` and keyword `executions` have different strictness, and the verification policy is duplicated in `implement.py`.
Expected: One canonical verification API taking a mapping of defined criteria and a record map; accepted and rejected outcomes are identical across callers; contradiction and wrong-kind always fail closed with a refusal.
Evidence: Observed signature `check_verification(output, defined, records=None, *, executions=None)`; the recorded implementation has `legacy = not isinstance(defined, dict)` skipping kind checks, and the docstring states an older positional caller sees a contradiction as `False` instead of a raised refusal. The observation also records `implement.Worker.verification_failures` as keeping the same shape as `criterion_failures`, i.e. a second consumer of the same record contract.
Suggested change: Replace the dual `records`/`executions` and set/dict compatibility paths with one explicit typed contract. Route `Delivery.accept`, `verify-done`, and `implement.Worker.verification_failures` through the same parser and fail-closed verifier; if a legacy adapter is required, place it at the boundary and always normalize to the canonical shape.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Extend `tests/sofa/test_delivery_verify_parser_guard.py` to call `check_verification` with a set-shaped `defined` and with positional versus keyword records for a contradicted pass; both must refuse. Also assert `implement.Worker.verification_failures` uses the same parser. Run `python -m unittest tests.sofa.test_delivery_verify_parser_guard tests.sofa.test_delivery`.
Affected paths: src/sofa/delivery.py, src/sofa/implement.py, tests/sofa/test_delivery_verify_parser_guard.py, tests/sofa/test_delivery.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

The merge authorization gate `check_verification` exposes both strict and lenient shapes for the same reply: keyword `executions` versus positional `records`, plus a set-shaped `defined` fallback that skips kind checks. An alternate caller therefore gets weaker contradiction/kind enforcement for the same verification reply. `implement.py` also has a parallel `Worker.verification_failures` implementation of the same record-shape rules. This creates two authorization policies that can diverge, allowing a contradicted or malformed verification reply to pass on the weaker path. Make one typed parser/gate and require all callers to use it.
Finding key: delivery-verification-legacy-gate
