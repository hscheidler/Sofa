---
schema: 1
id: sofa-gdiq7bizxw3jvvp5
title: Pass operation identity explicitly instead of reading ambient current_operation
  state in delivery transitions
type: chore
created: '2026-12-25T06:17:10Z'
author: sofa
source: null
external_ref: sofa:quality-review:35af3fc95512dae37082951a014b9bf8
links:
- type: duplicates
  target: sofa-rhvimmkjpms5fupa
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component delivery · component level
Location: src/sofa/delivery.py:Delivery.model, commit_edits, prove_guards
Observed: Delivery behavior and recovery attribution depend on hidden mutable context; callers cannot supply or verify the operation from the method arguments.
Expected: The operation or run identity is an explicit parameter to the delivery transition, with recovery context resolved at the orchestration boundary and no ambient state read inside delivery helpers.
Evidence: Recorded observation: module-global current_operation is imported from .recovery and read inside commit_edits, model, and prove_guards via op = current_operation.get(); candidate_checks.py also branches on the same ambient operation.
Suggested change: Thread an operation/run context object through Delivery.model, commit_edits, and prove_guards, or pass the resolved operation explicitly from the caller. Keep context-variable lookup only in the outer recovery dispatcher and reset/check it on every transition.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: python -m unittest tests.sofa.test_delivery_pin_actor; add a test invoking model/commit_edits with an explicit operation and with current_operation unset or pointing elsewhere, asserting identical delivery behavior and correct recovery attribution.
Affected paths: src/sofa/delivery.py, src/sofa/recovery.py, tests/sofa/test_delivery_pin_actor.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Delivery.model, commit_edits, and prove_guards depend on current_operation.get() from the recovery module, making ledger/recovery behavior depend on ambient context rather than on the operation performing the transition. This obscures ownership of recovery state and allows a missing or stale context to alter replay, cancellation, or proof behavior without appearing in the method signature.
Finding key: delivery-current-operation-ambient
