---
schema: 1
id: sofa-wq7iso4ybogwhb72
title: Linearize Delivery.model and inject the current operation explicitly
type: chore
created: '2026-12-25T06:39:48Z'
author: sofa
source: null
external_ref: sofa:quality-review:217689046045b4ec709e6a84cbfee314
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component delivery · file level
Location: src/sofa/delivery.py:Delivery.model
Observed: A reader must trace deeply nested control flow and hidden context state to know when a run is admitted, cancelled, published or retried.
Expected: A short orchestration method over named phases with explicit operation input, so each phase's inputs and side effects are visible at call sites.
Evidence: The method spans roughly 70 body lines and nests `with bridge(...)`, `try/except`, `if ledger.get(run)`, and `if op and any(...)` to about four levels; observation records replay lookup, two SQL queries, home/session selection, DNS-free health check, prompt assembly, bridge transport, exception handling and publication sequencing in one body. `current_operation.get()` is read as ambient state inside model, commit_edits and prove_guards.
Suggested change: Extract named helpers such as replay lookup, admission/pin build, model invocation, failure classification and publication; pass the current operation explicitly instead of reading `current_operation` inside the methods.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Run `python -m unittest tests.sofa.test_delivery_pin_actor tests.sofa.test_delivery_construction_guard`; after refactoring inspect that `Delivery.model` is a short pipeline and that `current_operation.get()` is confined to the boundary adapter.
Affected paths: src/sofa/delivery.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Delivery.model is a ~70-line method with nested bridge/transaction/exception branches that combines replay resolution, SQL lookups, route/session selection, health checking, prompt assembly, transport, failure classification and publication. It also reads ambient `current_operation.get()`, as do commit_edits and prove_guards. This makes side-effect ordering and cleanup hard to follow.
Finding key: delivery-model-phases
