---
schema: 1
id: sofa-flq6hpaulw7vofqv
title: Replace Delivery's long constructor and untyped ports bag with a required ports
  contract
type: chore
created: '2026-12-25T06:29:34Z'
author: sofa
source: null
external_ref: sofa:quality-review:1cbbe7a8fbc359aa036658a2c337a190
links:
- type: duplicates
  target: sofa-ncrtzgwqx2fgyk5e
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component delivery · component level
Location: src/sofa/delivery.py:Delivery.__init__ / Delivery.for_task
Observed: The required collaborator surface is implicit, accepts partial/dual-shape input, and different consumers use different construction seams.
Expected: A typed `DeliveryPorts` or dependency bundle with named required fields and construction-time validation, used by one constructor/factory; missing required ports fail immediately with a useful error.
Evidence: The recorded `__init__(self, state, ledger, store, bundles, *, gateway, traces, transport, select_route, allow_crc_skip=False, approval_paths=(), approval_lines=None, output_cap=4096)` has 12 parameters excluding self, and `for_task` resolves port names with `getattr(..., None)`. `tests/sofa/test_delivery_construction_guard.py` exercises both mapping and `_Ports` object shapes; `tests/sofa/test_delivery_accept_receipts.py` uses `object.__new__(Delivery)`; `tests/sofa/test_delivery_pin_actor.py` supplies only `gateway` and `select_route` in `ports`.
Suggested change: Introduce a frozen ports/config dataclass with required gateway, traces, transport, and route-selection fields; make `Delivery.__init__` or the single `for_task` factory accept that object and reject missing fields instead of defaulting them to None.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Extend `tests/sofa/test_delivery_construction_guard.py` to assert that a missing required port raises at construction naming that port, and assert in-scope consumers use the same factory; run `python -m unittest tests.sofa.test_delivery_construction_guard tests.sofa.test_delivery_pin_actor tests.sofa.test_delivery_accept_receipts`.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_construction_guard.py, tests/sofa/test_delivery_pin_actor.py, tests/sofa/test_delivery_accept_receipts.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Consumers construct Delivery through a 12-parameter constructor and through `Delivery.for_task`, whose `ports` may be either a mapping or an attribute-bearing object and silently leaves missing ports as None. Callers must know an undocumented dependency set and discover omissions only when a later step runs.
Finding key: delivery-ports-contract
