---
schema: 1
id: sofa-hjzx7d7q2k3tsmzb
title: Require current head/probes in review callbacks instead of signature probing
type: chore
created: '2026-12-25T06:55:06Z'
author: sofa
source: null
external_ref: sofa:quality-review:bccdc79dc315da7291599b9ecdcbd293
links:
- type: duplicates
  target: sofa-bnmudiiy45kszg5x
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component delivery · component level
Location: src/sofa/promote.py:Promoter._accepts
Observed: The effective callback contract is inferred at runtime from `inspect.signature`. Legacy callbacks are invoked without the current head/probes, and mutable worker attributes supply fallback state, so authorization context can be stale or call-order dependent.
Expected: Security-sensitive review/scope/observation callbacks receive an explicit immutable context containing task, head, and probes. Missing context is refused; no silent legacy call path exists for authorization decisions.
Evidence: Call sites include `self._accepts(select, 'head')`, `self._accepts(scope, 'head')`, and `self._accepts(observe, 'head', 'probes')`; the docstring states a 'subclass or test double written against the historical two-argument or four-argument signature still runs'. `file_followup` reads mutable `self._review_head` and `self._review_probes` as fallback state.
Suggested change: Define a small protocol (or adapter) for perspective selection, scope-by-base, and observation where `head` and `probes` are required arguments. Remove arity probing from the review path; validate that any compatibility adapter binds the current head/probes and records the adapter path. Eliminate mutable `_review_head`/`_review_probes` fallbacks.
Impact: high · Effort: m · Confidence: high
Check/sensor: Add a `Promoter` test with a two-argument `select`/`scope` double and assert it is refused or adapted only by explicitly binding the current head; verify `Promoter.review` passes the same head to perspective selection, scope, and observation. Run `python -m unittest tests.sofa.test_delivery`.
Affected paths: src/sofa/promote.py, tests/sofa/test_delivery.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

`Promoter._accepts` dispatches review/scope/observation callbacks by inspecting arity, and the implementation explicitly keeps historical two- and four-argument callables running. Those older callables receive no current `head` or `probes`, so perspective selection, scope-by-base, or observation filing can run against stale revision state. `file_followup` also falls back to mutable `_review_head`/`_review_probes`. This is an authorization-at-point-of-use problem for the merge gate: a callback that never sees the current head can approve or scope against a different revision. Replace probing with a declared protocol or an adapter that explicitly binds and records the current head/probes.
Finding key: promote-signature-probing-stale-head
