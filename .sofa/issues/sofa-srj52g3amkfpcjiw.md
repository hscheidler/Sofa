---
schema: 1
id: sofa-srj52g3amkfpcjiw
title: Unify check_verification refusal semantics across compatibility paths
type: chore
created: '2026-12-25T06:46:48Z'
author: sofa
source: null
external_ref: sofa:quality-review:22889f1e6a42a0cf0d049fc3938ee8b3
links:
- type: duplicates
  target: sofa-rozy3j763tfflz6q
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component delivery · function level
Location: src/sofa/delivery.py:check_verification
Observed: Contradiction handling depends on call shape; some callers get a boolean failure, others an exception, and set-shaped definitions bypass kind validation.
Expected: One documented failure contract, with all callers receiving the same Refused or boolean outcome for the same contradiction and legacy adaptation isolated outside the gate.
Evidence: Review notes describe two record-map entry shapes, positional `records` and keyword `executions`, with different semantics; the docstring states an older positional caller sees a contradiction as `False` instead of a raised refusal, and `legacy = not isinstance(defined, dict)` skips kind checks.
Suggested change: Add one normalization helper that converts legacy inputs to a strict record map, then remove the second behavior branch from check_verification so the strict path is the only one.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add a regression in tests/sofa/test_delivery_verify_parser_guard.py calling both entry shapes with a pass verdict contradicted by an executed nonzero-exit record and asserting identical refusal or boolean behavior.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_verify_parser_guard.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

The same verification contradiction can return False on the positional legacy path or raise Refused on the strict path, and a set-shaped `defined` skips kind checks. This creates caller-dependent failure handling and makes strict validation silently weaker for older call sites. Normalize inputs at the boundary and use one strict decision path.
Finding key: check-verification-dual-error-contract
