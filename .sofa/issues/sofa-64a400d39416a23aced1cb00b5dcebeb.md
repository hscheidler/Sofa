---
schema: 1
id: sofa-64a400d39416a23aced1cb00b5dcebeb
title: Delivery mutates persisted nested task metadata in place instead of committing
  a transition atomically
type: task
created: '2026-12-21T08:26:55Z'
author: sofa
source: null
external_ref: sofa:task:sofa-64a400d39416a23aced1cb00b5dcebeb
links:
- type: parent-child
  target: sofa-7fzbvqlzplcj63lz
- type: blocks
  target: sofa-6ro4xtoomhpnpqpy
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component delivery · component level
Location: src/sofa/delivery.py:apply_scope_expansion, Delivery.correct, Delivery._advance
Observed: Persisted task state is edited by direct key assignment on shared dicts at several call sites, with no copy-and-commit boundary.
Expected: State changes are applied to a working copy and published by a single guarded persist, so the task either holds the old state or the fully applied new one.
Evidence: apply_scope_expansion sets `m['touchpoints'] = touchpoints`, `impl['scope_expansions'] = records` and mutates `d['inputs']`; correct()/scan paths mutate d['history'], d['round'], d['route']; _advance mutates d['review']['findings'] and d['criterion_records'] before persist(). The state itself is a plain nested dict (d = m['delivery'] with version/base/head/round/route/perspectives/cap/reviewers/gate/inputs).
Suggested change: Give delivery state a small object or deep-copied dict per transition and a single commit helper (apply -> need -> persist), replacing the scattered `d[key] = ...` assignments in apply_scope_expansion, correct and _advance.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Inject a store whose persist() raises and assert the task dict is unchanged after Delivery.correct/apply_scope_expansion (mirroring the RecordingStore in tests/sofa/test_delivery.py); a partial mutation surfaces as a diff on the task metadata.
Affected paths: src/sofa/delivery.py, src/sofa/implement.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

apply_scope_expansion writes m['touchpoints'], impl['scope_expansions'] and d['inputs'] on the shared metadata dict, and correct()/_advance() mutate d['history'], d['round'], d['review']['findings'] and d['criterion_records'] the same way before persist(). Because the mutation happens on the live structure rather than a copy committed in one step, any refusal or exception between the first mutation and persist() leaves the in-memory task half-updated; a caller holding the dict (or a retry that re-reads it in the same process) then observes state the store never accepted, and two mutation sites can race on the same nested keys. Expected: each transition computes a new state and commits it through one guarded persist, so a failure changes nothing observable.
Finding key: delivery-in-place-metadata

Pinned intake evidence: {"expected":"State changes are applied to a working copy and published by a single guarded persist, so the task either holds the old state or the fully applied new one.","location":"src/sofa/delivery.py:apply_scope_expansion, Delivery.correct, Delivery._advance","observed":"Persisted task state is edited by direct key assignment on shared dicts at several call sites, with no copy-and-commit boundary.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"apply_scope_expansion writes m['touchpoints'], impl['scope_expansions'] and d['inputs'] on the shared metadata dict, and correct()/_advance() mutate d['history'], d['round'], d['review']['findings'] and d['criterion_records'] the same way before persist(). Because the mutation happens on the live structure rather than a copy committed in one step, any refusal or exception between the first mutation and persist() leaves the in-memory task half-updated; a caller holding the dict (or a retry that re-reads it in the same process) then observes state the store never accepted, and two mutation sites can race on the same nested keys. Expected: each transition computes a new state and commits it through one guarded persist, so a failure changes nothing observable.","sensor":"Inject a store whose persist() raises and assert the task dict is unchanged after Delivery.correct/apply_scope_expansion (mirroring the RecordingStore in tests/sofa/test_delivery.py); a partial mutation surfaces as a diff on the task metadata."}
