---
schema: 1
id: sofa-d4c4ohhb7vsr24ne
title: Replace bundle_for_step's composite dict and 8-argument interface with typed
  values
type: chore
created: '2026-12-20T04:18:12Z'
author: sofa
source: null
external_ref: sofa:quality-review:eadcaabc084586542d768761f879c8b9
links:
- type: blocks
  target: sofa-2gpzwymxiqtwut7x
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component runner · component level
Location: src/sofa/runner.py:freeze, bundle_for_step
Observed: One function has multiple reasons to change and returns a primitive dict whose key set is not declared; `p`, `versions`, `version`, and `pinned` are a data clump split across parameters.
Expected: A FrozenProfile value and a typed StepBundle/StepSpec; small builders for prompt, vocabulary, budget, route, and delivery facets; no conditional undocumented keys.
Evidence: `return bundle_for_step(settings, p, versions, version, pinned, process, step, gate_owner)`; `bundle_for_step` builds `prompt`, `vocabulary`, `budget`, `strata`, and returns 25+ keys including `**({...} if delivery else {})`; readers use `bundle['step']`, `bundle['queue']`, `bundle.get('policy', {})`, etc.
Suggested change: Introduce dataclasses FrozenProfile and StepBundle, pass FrozenProfile to bundle_for_step, and split prompt/route/budget construction.
Impact: high · Effort: l · Confidence: high
Check/sensor: `python -m unittest tests.sofa.test_runner tests.sofa.test_planning` preserves behavior during extraction; add a test that constructs one FrozenProfile and asserts bundle fields without positional clumps.
Affected paths: src/sofa/runner.py, src/sofa/profile.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

bundle_for_step combines process validation, graph resolution, skill selection, vocabulary loading, prompt assembly, budget/route construction, and conditional delivery facets. freeze passes a frozen profile split into four positional arguments.
Finding key: runner-bundle-typed
