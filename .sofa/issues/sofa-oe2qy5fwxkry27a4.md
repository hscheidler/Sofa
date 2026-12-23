---
schema: 1
id: sofa-oe2qy5fwxkry27a4
title: Delivery cannot be constructed by a consumer without hand-wiring its collaborators,
  so tests bootstrap it with __new__
type: chore
created: '2026-12-21T06:44:32Z'
author: sofa
source: null
external_ref: sofa:quality-review:0c8500e5b4cc0c1bdda9bb763f617ab3
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component delivery · component level
Location: src/sofa/delivery.py:Delivery.__init__
Observed: Consumers either pass the same object three times through keyword slots or skip __init__ and set five attributes themselves; there is no documented way to construct a delivery for a single call.
Expected: A consumer can build a Delivery for one task through a small documented entry point (constructor with a defaults object, or a factory taking state/ledger/store/bundles plus an optional ports bundle), and unit-level consumers never need __new__ or attribute poking.
Evidence: Signature: (state, ledger, store, bundles, *, gateway, traces, transport, select_route, allow_crc_skip=False, approval_paths=(), approval_lines=None, output_cap=4096). tests/sofa/delivery_conformance.py: worker = Delivery(state, ledger, store, bundles, gateway=model, traces=model, transport=model, select_route=route, approval_paths=["value.h"]). tests/sofa/test_delivery.py:CorrectionBranches._delivery: instance = Delivery.__new__(Delivery); instance.state/actor/store/ledger set by hand. tests/sofa/test_delivery_pin_actor.py:DeliveryPinAdmission sets instance.version, gateway, select_route, bundles, ledger on Delivery.__new__(Delivery) before calling instance.model(...).
Suggested change: Group the keyword-only collaborators into a ports/defaults object (gateway, traces, transport, select_route, output_cap, approval paths) with sensible defaults, and have Delivery.__init__ accept that object alongside (state, ledger, store, bundles). Provide a small factory the tests can call, then convert the two __new__ bootstraps to it.
Impact: high · Effort: m · Confidence: high
Check/sensor: grep -rn "Delivery.__new__" tests/sofa (currently tests/sofa/test_delivery.py and tests/sofa/test_delivery_pin_actor.py); after the change a new test constructs a Delivery via the documented factory and drives one transition without touching attributes.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery.py, tests/sofa/test_delivery_pin_actor.py, tests/sofa/delivery_conformance.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Delivery.__init__ takes ten parameters, and four of them (gateway, traces, transport, select_route) are collaborators a consumer must assemble before it can exercise any transition. Consumers that only need one behaviour cannot construct a valid instance cheaply, so they bypass the constructor entirely and mutate attributes on an object created by __new__, duplicating knowledge of which fields each method reads. A consumer-facing factory/default seam would let a caller build a delivery for one task without recreating the whole runtime. The conformance consumer also shows the bundling is artificial: it passes the same StepResults object as gateway, traces and transport, i.e. three parameters for one collaborator.
Finding key: delivery-ctor-ports
