---
schema: 1
id: sofa-f5pnw3i7ekuoohlq
title: Replace Promoter's inspect.signature probing and hasattr capability checks
  with declared interfaces
type: chore
created: '2026-12-25T06:26:03Z'
author: sofa
source: null
external_ref: sofa:quality-review:6511df73aa86e9099262ce432127dfdc
links:
- type: duplicates
  target: sofa-kl47ppxh663ocy4b
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component delivery · component level
Location: src/sofa/promote.py:Promoter._accepts / Promoter.record_observation
Observed: Callers/callees can satisfy an unstated set of signatures and capability combinations, compatibility is discovered at runtime, and mutable fallback attributes make stale head/probe state possible.
Expected: Explicit protocols/dataclasses for review perspective selection, scope computation, observation storage, and follow-up filing, with one current signature and any compatibility adapter isolated at the boundary.
Evidence: `_accepts(select, 'head')`, `_accepts(scope, 'head')`, and `_accepts(observe, 'head', 'probes')` inspect signatures and branch so a 'subclass or test double written against the historical two-argument or four-argument signature still runs'. `record_observation` branches on `hasattr(self.store, 'memory_put')` and `hasattr(self.store, 'memory_keys')`, falling back to `file_note`; `file_followup` also reads mutable `_review_head`/`_review_probes` state.
Suggested change: Define explicit collaborator protocols and call them with the current signature; remove `inspect.signature`/`hasattr` dispatch from the core path and pass head/probes explicitly rather than via `_review_head`/`_review_probes`.
Impact: medium · Effort: l · Confidence: high
Check/sensor: Add contract tests that instantiate Promoter with protocol implementations and assert missing required methods fail at construction; run `python -m unittest tests.sofa.delivery_conformance` for the existing workflow wiring.
Affected paths: src/sofa/promote.py, tests/sofa/delivery_conformance.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Promoter detects optional keywords by inspecting callee signatures and selects storage behavior by probing store attributes. The effective contract therefore depends on runtime arity and capability combinations, silently supporting historical signatures and mutable fallback state rather than a declared interface.
Finding key: promoter-runtime-signature-probing
