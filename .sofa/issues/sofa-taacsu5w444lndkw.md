---
schema: 1
id: sofa-taacsu5w444lndkw
title: 'Own work item, never part of this pull request: re-declare C3''s check to…'
type: chore
created: '2026-12-18T01:39:43Z'
author: sofa
source: null
external_ref: sofa:review-finding:c3-check-prose-describes-unrelated-surface
links:
- type: discovered-from
  target: sofa-7e903cd9ce21e65da1075271696b44bb
attachments: []
---

Independently found by the review of sofa-7e903cd9ce21e65da1075271696b44bb (pull request #305) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: Task done criterion C3 check text ("delivery path: list subparser with no args yields exit!=0 execution and verify-done refuses; add_parser('list') with args yield exit 0")
scenario: Any executor or reviewer trying to run or score C3 as written.
expected: C3's check describes this change's verify-done run-and-store wiring.
observed: The check prose describes a list-subparser exit code that maps to no symbol or path in the supplied sources; scoring rests on the bound differential guard case instead. The verify-done step recorded the same unmappable fragment.
evidence: Criterion text in the supplied criteria view; no matching content in the supplied sources; the verify-done step's own caveat.
suggested fix: Own work item, never part of this pull request: re-declare C3's check to describe the verify-done wiring, or give the criteria runnable command checks so the executor can record real runs for them.
base revision: d5609de3ca714202127f32430040c0d5f4623e87
base probe: unprobed
