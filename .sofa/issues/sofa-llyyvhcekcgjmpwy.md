---
schema: 1
id: sofa-llyyvhcekcgjmpwy
title: Delivery class aggregates unrelated responsibilities
type: chore
created: '2026-12-21T06:34:15Z'
author: sofa
source: null
external_ref: sofa:quality-review:06653fb139c8e1f0a29682c8dcc3e385
links:
- type: duplicates
  target: sofa-odrflvzxpu6y3ddk
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component delivery · component level
Location: src/sofa/delivery.py:Delivery
Observed: At least six independent change reasons inside one class: capacity, admission, model accounting, corrections, gates, acceptance.
Expected: Separate collaborators with narrow interfaces (e.g. CapacityProbe, Admission/ClaimPolicy, ModelRunner, CorrectionPolicy, GateBuilder, Accepter) that Delivery composes.
Evidence: Public surface: capacity(), claim()/_claim(), model(), correct(), gate(), accept(), advance()/_advance(). __init__ creates the deliveries table and runs CAPACITY_PROBE comparisons against bundle host_limits (capacity()), model() admits/resumes/bridges/publishes runs, correct() enforces correction caps, gate() builds human decisions, accept() validates and updates refs and ledger rows.
Suggested change: Split Delivery into focused units with explicit interfaces, keeping Delivery as an orchestrator that delegates capacity, model turns, correction accounting, gate creation and acceptance to their owners.
Impact: high · Effort: xl · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_delivery tests.sofa.test_delivery_pin_actor tests.sofa.delivery_conformance
Affected paths: src/sofa/delivery.py, src/sofa/implement.py, src/sofa/promote.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Delivery presents one API for host capacity probing, claim admission, model routing/transport and ledger accounting, correction caps, human gating, acceptance/merge and workflow branching. Callers must know which unrelated facet they are invoking, and a change to any of those concerns edits the same class.
Finding key: delivery-large-class
