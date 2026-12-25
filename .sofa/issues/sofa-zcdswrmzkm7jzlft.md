---
schema: 1
id: sofa-zcdswrmzkm7jzlft
title: Remove ambient current_operation dispatch from delivery checking
type: chore
created: '2026-12-25T06:12:14Z'
author: sofa
source: null
external_ref: sofa:quality-review:0f3c167af73728d37e545d38800e40ac
links:
- type: duplicates
  target: sofa-burvvbwckw7pqxnt
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component delivery · component level
Location: src/sofa/delivery.py:current_operation.get(); src/sofa/candidate_checks.py:run_checks
Observed: Behavior depends on hidden context rather than explicit arguments, and the boundary contract between delivery, candidate checks, and recovery is undocumented and unverifiable by type or construction.
Expected: Pass the operation/check runner explicitly through Delivery and candidate-check entry points, with a declared protocol/dataclass for the check request and result. Tests should be able to substitute an operation without installing global context.
Evidence: `src/sofa/candidate_checks.py:run_checks` performs a function-local `from .recovery import current_operation` and dispatches to `op.check(tree, revision, phase, options)` with untyped ambient state. `src/sofa/delivery.py` reads `current_operation.get()` in `commit_edits`, `model`, and `prove_guards`; the options dictionary keys `timeout`, `allow_crc_skip`, and `confirm_failure` are defined only by call-site usage.
Suggested change: Define an explicit operation/check-runner port and pass it to `run_checks`, `commit_edits`, `model`, and `prove_guards`; remove context-variable branching from the check path.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Add `tests/sofa/test_delivery_operation_injection_guard.py` that runs candidate checking with two explicit operation doubles and no context variable, then run `python -m unittest tests.sofa.test_delivery_operation_injection_guard tests.sofa.test_delivery_pin_actor tests.sofa.test_delivery_records_guards`.
Affected paths: src/sofa/delivery.py, src/sofa/candidate_checks.py, src/sofa/recovery.py, tests/sofa/test_delivery_pin_actor.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Delivery and candidate checking depend on an ambient `current_operation` context variable and an implicitly duck-typed `op.check(...)` contract. Whether checks execute directly or through an ambient operation changes at runtime, so callers and tests cannot see the effective dependency from the function signature. The operation object's required `check(tree, revision, phase, options)` shape and option keys exist only at the call site.
Finding key: delivery-ambient-operation
