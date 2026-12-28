---
schema: 1
id: sofa-ylufrocrrnglgyn6
title: Collapse check_verification's dual legacy/strict calling conventions
type: chore
created: '2026-12-25T06:23:10Z'
author: sofa
source: null
external_ref: sofa:quality-review:5b6384daa92872655825ff6acc86ded8
links:
- type: duplicates
  target: sofa-rozy3j763tfflz6q
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component delivery · component level
Location: src/sofa/delivery.py:check_verification
Observed: Two parallel record parameters and a set-shaped `defined` fallback produce different acceptance/refusal behavior for the same verification payload.
Expected: One documented, typed records/executions parameter with one strict validation semantics. Any compatibility support should be an explicit adapter or deprecation wrapper outside the core validator, not a second branch whose failure behavior differs.
Evidence: The observation records a strict path when keyword `executions` is supplied and a lenient legacy path when positional `records` is used; the docstring states the positional slot exists so 'an existing three-argument call keeps working' and 'an older positional caller still sees a contradiction as False instead of a raised refusal'. The implementation also has `legacy = not isinstance(defined, dict)` to skip kind checks. Existing tests call `check_verification(output, DEFINED, records)` in tests/sofa/test_delivery_verify_parser_guard.py, exercising the weaker positional channel.
Suggested change: Replace `records`/`executions` with one keyword-only records parameter and a single strict implementation; migrate callers and, if needed, keep a clearly named deprecated wrapper for the old signature.
Impact: high · Effort: m · Confidence: high
Check/sensor: `python -m unittest tests.sofa.test_delivery_verify_parser_guard tests.sofa.test_delivery_records`; add a contract test that rejects positional `records` (or asserts identical behavior for both channels) and rejects non-dict `defined`.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_verify_parser_guard.py, tests/sofa/test_delivery_records.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

check_verification accepts the same execution data through both positional `records` and keyword `executions`, and treats a non-dict `defined` argument as a legacy mode that skips kind checks. The same verdict can therefore be validated under different rules depending on how a caller supplies records, so the public contract is not inferable from the signature and older callers silently receive weaker validation.
Finding key: check-verification-dual-channel
