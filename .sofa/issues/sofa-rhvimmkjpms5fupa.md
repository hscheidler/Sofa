---
schema: 1
id: sofa-rhvimmkjpms5fupa
title: Pass recovery operation context explicitly into Delivery
type: chore
created: '2026-12-25T06:30:55Z'
author: sofa
source: null
external_ref: sofa:quality-review:6f1594c29e5771c25052c1f3a97d08a3
links:
- type: duplicates
  target: sofa-qawd6jgf6jav3fdz
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component delivery · component level
Location: src/sofa/delivery.py:Delivery.model / Delivery.commit_edits / Delivery.prove_guards
Observed: Public delivery behavior changes with hidden ambient context that is absent from parameters and constructor collaborators.
Expected: Operation context is explicit—either a method argument or an injected collaborator at the recovery boundary—with a documented no-operation default when absent.
Evidence: The recorded implementation reads `op = current_operation.get()` in `commit_edits`, `model`, and `prove_guards`. `tests/sofa/test_delivery_pin_actor.py` patches `sofa.recovery.current_operation` before calling `instance.model(...)` and then asserts the admission shape.
Suggested change: Introduce an explicit operation context parameter or injected provider; have the recovery driver supply it and make delivery methods document or reject calls when no context is present rather than consulting a global.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add a test calling the delivery path with an explicit operation context and with none, assert both documented behaviors, remove the `mock.patch("sofa.recovery.current_operation")` dependency from `tests/sofa/test_delivery_pin_actor.py`, and run `python -m unittest tests.sofa.test_delivery_pin_actor`.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_pin_actor.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Delivery methods branch on the ambient `current_operation` context variable from `sofa.recovery`. Callers outside the recovery driver, or nested operations, cannot see from the API that results depend on ambient state, and tests must patch the global to make behavior deterministic.
Finding key: explicit-recovery-context
