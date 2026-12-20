---
schema: 1
id: sofa-z2srvacy4ffd4lol
title: Centralize step taxonomy and per-step behavior in one registry
type: chore
created: '2026-12-20T04:18:01Z'
author: sofa
source: null
external_ref: sofa:quality-review:9c490c37a6a50e628134eae2999b5f9b
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component runner · component level
Location: src/sofa/runner.py:HUMAN_FACING, EDIT_SURFACE, answer_schema, result, _delivery_result, validate_step, bundle_for_step
Observed: Adding or changing one step requires coordinated edits in at least six disjoint places, and the schema, prompt, validation, and result paths can disagree.
Expected: A single StepSpec registry (name, human-facing, edit-surface, delivery mode, schema keys, contract, prompt extras) consumed by schema, bundle, result, and validation.
Evidence: `HUMAN_FACING = frozenset({'adversarial-review', 'review-prepare'})`; `EDIT_SURFACE = frozenset({'implement', 'merge-conflict'})`; `answer_schema` has a `step_keys` dict keyed by many step names; `result` hardcodes `step == 'separate-defects'`; `_delivery_result` hardcodes `implement` and `adversarial-review`; `bundle_for_step` computes `unrated = ('dedupe', 'scope-check')` and delivery mode separately.
Suggested change: Define StepSpec/StepRegistry and replace step-name literals and per-step branches with lookups.
Impact: high · Effort: l · Confidence: high
Check/sensor: Add a table-driven test over the registry asserting answer_schema, bundle_for_step, validate_step, and result agree for every step; run `python -m unittest tests.sofa.test_runner tests.sofa.test_output_contract tests.sofa.test_planning`.
Affected paths: src/sofa/runner.py, src/sofa/planning.py, src/sofa/delivery.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Step names and their properties are spread across HUMAN_FACING, EDIT_SURFACE, answer_schema's step_keys, result's separate-defects branch, _delivery_result's implement/adversarial-review branches, validate_step's edit-surface check, and bundle_for_step's delivery/unrated literals.
Finding key: runner-step-registry
