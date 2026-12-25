---
schema: 1
id: sofa-burvvbwckw7pqxnt
title: Pass recovery operations explicitly instead of reading current_operation ambient
  state in Delivery
type: chore
created: '2026-12-25T06:25:15Z'
author: sofa
source: null
external_ref: sofa:quality-review:0ae853ad0de6a219846b7c694684c0a2
links:
- type: duplicates
  target: sofa-qawd6jgf6jav3fdz
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component delivery · component level
Location: src/sofa/delivery.py:commit_edits, Delivery.model, prove_guards
Observed: Whether Delivery records or delegates a recovery operation depends on global context not present in the public method signature.
Expected: An explicit operation/recovery port or method argument, with None documented as 'no active operation'; delivery internals should not perform ambient context lookup.
Evidence: `op = current_operation.get()` is read in `commit_edits`, `model`, and `prove_guards`; tests/sofa/test_delivery_pin_actor.py patches `sofa.recovery.current_operation` with a mock returning None before calling `Delivery.model`.
Suggested change: Inject the active operation or a recovery adapter into Delivery/model/commit_edits/prove_guards, and remove `current_operation.get()` reads from delivery code.
Impact: medium · Effort: m · Confidence: high
Check/sensor: `python -m unittest tests.sofa.test_delivery_pin_actor`; add a unit test that calls the same Delivery method with different current_operation values and asserts the explicitly passed operation controls behavior.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_pin_actor.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

commit_edits, Delivery.model, and prove_guards read `current_operation.get()` and change behavior based on hidden context rather than their arguments. The same explicit inputs can behave differently depending on an ambient context variable, and consumers/tests must patch recovery state to control Delivery.
Finding key: delivery-ambient-operation
