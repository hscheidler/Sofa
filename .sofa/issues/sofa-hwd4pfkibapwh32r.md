---
schema: 1
id: sofa-hwd4pfkibapwh32r
title: Split Delivery._advance so each workflow step is its own named function
type: chore
created: '2026-12-21T06:50:59Z'
author: sofa
source: null
external_ref: sofa:quality-review:bb9423546934481635099832ce965fe9
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component delivery · file level
Location: src/sofa/delivery.py:Delivery._advance
Observed: One method owns admission checks, prompt/context construction, closures and every step branch; no step can be read or changed in isolation.
Expected: Small methods with a single step each, with _advance reduced to step resolution and dispatch, so a reader can jump straight from a step name to its behaviour.
Evidence: _advance() carries claim verification, version/inputs digest check, context assembly, two nested closures (invoke, check) and the full per-step dispatch (related-tasks, protect-tests, implement, ...) in one body; in the supplied excerpt the method runs from `def _advance(self, iid, open_review)` through the `implement` branch past 300 nonblank lines and the file is truncated mid-method at `d["`, so the true length is larger.
Suggested change: Extract one function per step branch (related-tasks, protect-tests, implement, check-build, verify-done, verify-quality, review-prepare, ...) taking (task, delivery, context, bundle) and dispatching through an explicit step table; keep the current admission/context code in a small preamble helper.
Impact: high · Effort: l · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_delivery_records tests.sofa.test_delivery_records_guards tests.sofa.test_delivery_sources (behavioural records/base-source guards must stay green after the split); then confirm each step branch is a separately named callable
Affected paths: src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

A reader following one delivery step must first walk claim verification, version/inputs digest comparison, context assembly, two nested closures, and then a long step dispatch chain inside a single method body. Locating the behaviour of any single step means scanning the whole method; a change to one step risks touching the others. Each step's branch should become a named method (or a per-step handler entry) so the method reads as 'resolve step -> hand off'.
Finding key: delivery-advance-megamethod
