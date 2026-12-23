---
schema: 1
id: sofa-of3lo5omvmayn434
title: Step taxonomy is re-encoded across at least six independent sites in one module
type: chore
created: '2026-12-20T04:16:15Z'
author: sofa
source: null
external_ref: sofa:quality-review:4d31ec1800d26aa1f62feefcc1c47c15
links:
- type: duplicates
  target: sofa-z2srvacy4ffd4lol
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component runner · component level
Location: src/sofa/runner.py:HUMAN_FACING, EDIT_SURFACE, answer_schema.step_keys, result, _delivery_result, validate_step, bundle_for_step
Observed: A step's full contract must be reconstructed from six-plus places across the module.
Expected: One table/descriptor maps each step to its surface, ratings, schema and delivery behaviour; callers read it.
Evidence: `HUMAN_FACING = frozenset({"adversarial-review", "review-prepare"})`, `EDIT_SURFACE = frozenset({"implement", "merge-conflict"})`, `unrated = ("dedupe", "scope-check")`, `step_keys = {...}` dict, `if step == "separate-defects"`, `if bundle.get("delivery")`, `bundle["step"] in EDIT_SURFACE`.
Impact: medium · Effort: m · Confidence: high
Check/sensor: `grep -c '"separate-defects"\|"adversarial-review"\|"implement"' src/sofa/runner.py` before/after a table-driven refactor; add a test asserting every step in the process graph has exactly one descriptor entry.
Affected paths: src/sofa/runner.py, src/sofa/planning.py, src/sofa/delivery.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The properties of a single step (human-facing?, edit surface?, rated?, delivery?, class vocabulary?, schema keys?) are rebuilt from separate literals and branches: `HUMAN_FACING`, `EDIT_SURFACE`, `unrated`, the `answer_schema` `step_keys` dict, `result`'s `step == "separate-defects"`, `_delivery_result`'s `step == "implement"`/`"adversarial-review"`, `validate_step`'s `EDIT_SURFACE` test and `bundle_for_step`'s delivery/`unrated` checks. Adding or renaming a step requires editing six or more disjoint places with no compile-time guard.
Finding key: runner-step-taxonomy-scatter
