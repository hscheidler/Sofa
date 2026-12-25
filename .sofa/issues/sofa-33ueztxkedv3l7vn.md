---
schema: 1
id: sofa-33ueztxkedv3l7vn
title: Declare Promoter callback contracts instead of probing arity at runtime
type: chore
created: '2026-12-25T06:30:06Z'
author: sofa
source: null
external_ref: sofa:quality-review:d517fcc10df0dd53c44efe9b2d7a9952
links:
- type: duplicates
  target: sofa-hjzx7d7q2k3tsmzb
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component delivery · component level
Location: src/sofa/promote.py:Promoter._accepts
Observed: The effective callback contract depends on the callee's arity and hidden review state rather than on a declared interface.
Expected: One explicit callback protocol or context object and a single validation/adapter point; incompatible consumers fail clearly instead of being called with a different argument shape.
Evidence: Recorded call sites include `self._accepts(select,'head')`, `self._accepts(scope,'head')`, and `self._accepts(observe,'head','probes')`; the `_accepts` docstring says a subclass or test double written against the historical two-argument or four-argument signature still runs. `file_followup` also falls back to mutable `self._review_head` and `self._review_probes`.
Suggested change: Define a `ReviewContext` or explicit protocol for selection, scope, and observation callbacks; adapt any remaining legacy callers at one boundary and reject unsupported signatures instead of silently varying arguments.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Add a test using a callback with only the documented context and one with an incompatible signature; the latter must raise a clear error at review start. Remove `inspect.signature` dispatch and run `python -m unittest tests.sofa.test_delivery`.
Affected paths: src/sofa/promote.py, tests/sofa/test_delivery.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Promoter's extension points accept multiple historical signatures selected through `inspect.signature`. Consumers writing a perspective selector, scope function, or test double cannot discover which arguments they will receive and can silently get reduced behavior.
Finding key: promoter-callback-protocol
