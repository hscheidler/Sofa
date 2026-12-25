---
schema: 1
id: sofa-rozy3j763tfflz6q
title: Collapse check_verification's strict and legacy calling modes
type: chore
created: '2026-12-25T09:42:53Z'
author: sofa
source: null
external_ref: sofa:quality-review:928e3e45c77e58b9654857942644cb7f
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component delivery · class level
Location: src/sofa/delivery.py:check_verification
Observed: Two incompatible verification semantics live in one gate; legacy callers receive weaker validation.
Expected: One strict verification contract with explicit record/kind types; normalize legacy caller input at the boundary without weakening checks, and fail loudly on contradictions.
Evidence: Signature check_verification(output, defined, records=None, *, executions=None); recorded evidence notes legacy = not isinstance(defined, dict) skipping kind checks, and the docstring says an older positional caller sees a contradiction as False instead of a raised refusal.
Suggested change: Remove the dual strict/legacy branches from check_verification, convert legacy inputs in one adapter, and make kind and contradiction checks unconditional.
Impact: high · Effort: m · Confidence: high
Check/sensor: Run python -m unittest tests.sofa.test_delivery_verify_parser_guard tests.sofa.test_delivery_records; add cases proving every accepted record/defined form enforces kind checks and contradiction refusal.
Affected paths: src/sofa/delivery.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

check_verification accepts the same run records two ways, positional records and keyword-only executions, and also branches on whether defined is a dict. The legacy paths skip kind checks and give an executed-record contradiction a different outcome, so the strength of the verification gate depends on caller convention rather than on the supplied data.
Finding key: delivery-check-verification-dual-semantics
