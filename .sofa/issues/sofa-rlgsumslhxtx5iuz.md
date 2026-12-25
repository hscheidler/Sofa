---
schema: 1
id: sofa-rlgsumslhxtx5iuz
title: Stop re-deriving the whole step context on every advance
type: chore
created: '2026-12-21T06:56:57Z'
author: sofa
source: null
external_ref: sofa:quality-review:9a5705d47f7f872a901e7e89606a9826
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-performance · component delivery · function level
Location: src/sofa/delivery.py:Delivery._advance
Observed: Invariant inputs and finding state are recomputed from scratch per transition, and the per-step dispatch lives in one long body, so both the repeated work and any optimisation of it are buried in a single function.
Expected: One build of the step context per advance (digest computed once, findings labelled once, packet bodies read once), with each step's handling in its own unit that receives that context; later steps reuse the carried values.
Evidence: Static observations: `digest([m['done_criteria'], m['assessment'], m['parent'], m['touchpoints']])` recurs in `_claim`, `apply_scope_expansion` and `_advance`; `labelled()` is applied to `d["open_findings"]`, to `d["review"]["findings"]` in two consecutive guarded blocks, and again to `context["findings"]` in the implement branch; `context["sources"]` / `context["base_sources"]` are rebuilt each advance from `source_bodies`; the method itself runs past 300 nonblank lines with a string-equality dispatch chain.
Suggested change: Introduce a `StepContext` built once at the top of `_advance` (inputs digest, labelled findings, sources/base_sources) and split the `if step == ...` ladder into one handler per step taking that context; delete the duplicated `labelled()` passes and the second digest of the same clump.
Impact: medium · Effort: l · Confidence: high
Check/sensor: Drive the existing CompiledDelivery workflow with `mock.patch` counting `digest` and `source_bodies` calls and assert one call per advance (rather than per step) while tests/sofa/delivery_conformance.py stays green.
Affected paths: src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`_advance` runs once per workflow step (~10 per task) and each call re-computes work that is invariant across the transition: the input-clump digest, the normalisation of the same finding rows (three times), and the head/base blob bodies for the whole packet. On a medium diff this is repeated hashing, repeated dict re-shaping and repeated I/O per step, not per round. Extract per-step handlers so invariant context is built once per advance (or per delivery round and stored) and handed to the handler.
Finding key: advance-recontextualize
