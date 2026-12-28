---
schema: 1
id: sofa-huqdtnz42juiy3mn
title: Separate Delivery's admission, model-turn, and verification responsibilities
type: chore
created: '2026-12-25T06:40:33Z'
author: sofa
source: null
external_ref: sofa:quality-review:a6efb8fbff58d3e2d024f6178ef1859e
links:
- type: duplicates
  target: sofa-odrflvzxpu6y3ddk
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component delivery · file level
Location: src/sofa/delivery.py:Delivery
Observed: No delegation seam separates the collaborator orchestration from the state machines, so a reader must hold several independent workflows in view at once.
Expected: Delivery becomes a thin orchestrator over narrow collaborators for admission/locking, model-turn settlement and verification/correction policy, with a typed ports object instead of a wide constructor and dual-shape port adapter.
Evidence: Observation lists at least three responsibility clusters in one class: admission/locking, model invocation/ledger settlement, and verification/correction state machine. `__init__` takes `(state, ledger, store, bundles, *, gateway, traces, transport, select_route, allow_crc_skip=False, approval_paths=(), approval_lines=None, output_cap=4096)` and all collaborators are dereferenced directly from Delivery.
Suggested change: Extract collaborators for admission/locking, model-turn invocation/ledger settlement and verification/correction policy; introduce a typed ports/configuration object and make Delivery coordinate those collaborators rather than own each state machine.
Impact: high · Effort: l · Confidence: medium
Check/sensor: Run `python -m unittest tests.sofa.test_delivery tests.sofa.test_delivery_construction_guard tests.sofa.test_delivery_pin_actor tests.sofa.test_delivery_accept_receipts tests.sofa.test_delivery_accept_replay`; inspect Delivery's constructor and method grouping after extraction.
Affected paths: src/sofa/delivery.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Delivery mixes capacity probing and slot locking, route/pin construction, ledger admission and metered completion, correction accounting, human-gate opening, candidate verification and lock helpers. Its constructor already takes 12 collaborators/options, and for_task accepts either a Mapping or attribute-bearing ports object. Changes in one state machine require reading the whole class.
Finding key: delivery-responsibilities
