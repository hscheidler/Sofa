---
schema: 1
id: sofa-rwm34zwuek236dfm
title: Delivery._advance is one giant state machine body
type: chore
created: '2026-12-21T06:33:58Z'
author: sofa
source: null
external_ref: sofa:quality-review:8a2b3526f24a103a9b76442d6bf1ced8
links:
- type: duplicates
  target: sofa-hwd4pfkibapwh32r
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component delivery · component level
Location: src/sofa/delivery.py:Delivery._advance
Observed: One function owns context assembly plus every step's branch; adding, removing or changing a step edits the same 300+ line body.
Expected: A thin _advance that verifies the claim, assembles the shared context and dispatches to one small handler per step (or a step-dispatch table), each handler independently readable and testable.
Evidence: The method runs from `def _advance(self, iid, open_review)` through a chain of `if step == "closed-successful"`, `if step == "related-tasks"`, `elif step == "protect-tests"`, `elif step == "implement"`, ... and the supplied file is truncated mid-`implement` branch past 300 nonblank lines. It also repeats the `labelled()` normalization on d["open_findings"], d["review"]["findings"] and context["findings"], and rebuilds the `git cat-file blob` context["sources"] comprehension and the `head_lines` closure inline.
Suggested change: Extract one method per step (related_tasks, protect_tests, implement, check_build, verify_done, verify_quality, review_prepare, ...) plus shared helpers for labelled findings and source context; keep _advance as verify+context+dispatch, and replace the source-slice tests with handler-level behaviour tests.
Impact: high · Effort: l · Confidence: high
Check/sensor: python -m unittest tests.sofa.delivery_conformance tests.sofa.test_delivery tests.sofa.test_delivery_records
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_records.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_advance mixes claim verification, version/inputs digest checking, prompt-context assembly, two nested closures (invoke, check) and the whole per-step dispatch for every workflow step in a single method. Per-step behaviour cannot be changed or tested in isolation, and the source-text tests that inspect `_advance` blocks exist only because the branches are not separable units.
Finding key: advance-long-function
