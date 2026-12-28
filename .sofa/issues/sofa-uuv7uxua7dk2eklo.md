---
schema: 1
id: sofa-uuv7uxua7dk2eklo
title: check_verification exposes two record APIs with different strictness
type: chore
created: '2026-12-25T06:07:29Z'
author: sofa
source: null
external_ref: sofa:quality-review:11d30d3514d9986b287697637cf8dd31
links:
- type: duplicates
  target: sofa-rozy3j763tfflz6q
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component delivery · component level
Location: src/sofa/delivery.py:check_verification
Observed: Two calling conventions encode different acceptance semantics for the same candidate verification, making it easy for a legacy call site to accept or downgrade a verdict that the strict path would refuse.
Expected: One strict, typed verification contract for all callers, with a single named record map; any compatibility adapter should normalize inputs before validation rather than changing strictness.
Evidence: The recorded smell shows signature (output, defined, records=None, *, executions=None) with strict handling when keyword executions is supplied, lenient handling for positional records, and legacy = not isinstance(defined, dict) bypassing kind checks. The docstring says an older positional caller sees a contradiction as False instead of a raised refusal.
Suggested change: Keep one canonical keyword-only records/executions parameter, reject or explicitly convert set-shaped defined, and remove the legacy behavior switch after updating callers.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add a parameterized test running the same contradicted-pass and mismatched-kind cases through both call forms; both must produce the same result and the same refusal behavior.
Affected paths: src/sofa/delivery.py, src/sofa/implement.py, tests/sofa/test_delivery_records.py, tests/sofa/test_delivery_verify_parser_guard.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

check_verification accepts the same execution-record information through positional records and keyword executions, and a set-shaped defined value selects a legacy path that skips kind checks and returns False instead of a strict refusal. A caller can therefore get silently weaker validation depending on call shape.
Finding key: check-verification-dual-api
