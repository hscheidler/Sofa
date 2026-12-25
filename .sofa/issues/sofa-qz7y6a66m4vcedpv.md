---
schema: 1
id: sofa-qz7y6a66m4vcedpv
title: Replace Delivery's mapping-or-object ports construction seam with a typed ports
  contract
type: chore
created: '2026-12-25T06:24:32Z'
author: sofa
source: null
external_ref: sofa:quality-review:503627787e22cbb057c7143cd7adee0f
links:
- type: duplicates
  target: sofa-ncrtzgwqx2fgyk5e
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component delivery · component level
Location: src/sofa/delivery.py:Delivery.__init__ / Delivery.for_task
Observed: Required collaborators can be absent without an immediate error, unknown or misspelled port names are silently accepted as None, and callers must know two shapes.
Expected: One explicit ports type (for example a dataclass or protocol-backed object) that names mandatory and optional collaborators, validates required members at construction, and rejects unknown fields rather than deferring failure to invocation.
Evidence: `Delivery.__init__(self, state, ledger, store, bundles, *, gateway, traces, transport, select_route, allow_crc_skip=False, approval_paths=(), approval_lines=None, output_cap=4096)` has 12 parameters excluding self. `for_task` resolves four port names with `getattr(..., None)` defaults, leaving omitted ports as None, while tests/sofa/test_delivery_construction_guard.py explicitly exercise both Mapping and object ports.
Suggested change: Introduce a DeliveryPorts/ports dataclass with required fields and one factory path; keep __init__ private or accept the typed object, and fail fast on missing required collaborators.
Impact: medium · Effort: m · Confidence: high
Check/sensor: `python -m unittest tests.sofa.test_delivery_construction_guard`; add a test that omitting gateway/traces/transport/select_route raises immediately and that an unknown port name is rejected.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_construction_guard.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Delivery.__init__ takes a large collaborator list, while Delivery.for_task accepts ports as either a Mapping or an attribute object and resolves missing names to None. A caller can therefore construct a partially initialized Delivery whose collaborators fail only later, and there are two different ways to provide the same dependency set.
Finding key: delivery-ports-contract
