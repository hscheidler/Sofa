---
schema: 1
id: sofa-kl47ppxh663ocy4b
title: Replace Promoter's inspect.signature compatibility probing with declared interfaces
type: chore
created: '2026-12-25T06:43:21Z'
author: sofa
source: null
external_ref: sofa:quality-review:dfca865be06ce0704db4dce584223953
links:
- type: duplicates
  target: sofa-bnmudiiy45kszg5x
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component delivery · file level
Location: src/sofa/promote.py:Promoter._accepts
Observed: Reader cannot tell from a callable's definition which code path will run; stale fallback state and branch proliferation are easy.
Expected: Explicit Protocols or declared callable signatures for perspective selection, scope computation and observation recording, with compatibility shims removed after updating implementations and test doubles.
Evidence: Observation records call sites like `self._accepts(select, 'head')`, `self._accepts(scope, 'head')` and `self._accepts(observe, 'head', 'probes')`, with a docstring saying historical two-argument or four-argument signatures still run. `file_followup` reads `self._review_head` and `self._review_probes` as fallback state.
Suggested change: Define Protocols or explicit function contracts for select/scope/observe, update subclasses and test doubles, pass head/probes as normal arguments, and delete `_accepts` and mutable fallback attributes.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Run the Promoter/review tests and check `grep -n "_accepts" src/sofa/promote.py` no longer shows signature probing in review; add a focused test with one canonical callable signature.
Affected paths: src/sofa/promote.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Promoter uses `inspect.signature` to decide whether injected select/scope/observe callables accept newer keyword arguments, and falls back to mutable `_review_head`/`_review_probes` attributes. The effective contract depends on arity and call order rather than a declared interface.
Finding key: promoter-explicit-interfaces
