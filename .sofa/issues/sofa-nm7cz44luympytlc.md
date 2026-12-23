---
schema: 1
id: sofa-nm7cz44luympytlc
title: '`_tree_checked_output` introspects the callee signature at runtime to absorb
  an unpinned interface'
type: chore
created: '2026-12-20T04:16:30Z'
author: sofa
source: null
external_ref: sofa:quality-review:a9180d76c99ae9fcb3bfa2ad5747b310
links:
- type: duplicates
  target: sofa-usvkxqkbfj6en7ny
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component runner · component level
Location: src/sofa/runner.py:_tree_checked_output
Observed: A forwarding shim exists solely to paper over an unverified callee signature; the failure mode is a non-retryable TypeError.
Expected: `planning.checked_output` accepts `tree=` as part of its declared interface, so `validate_step` calls it directly with one shape.
Evidence: `parameters = dict(inspect.signature(checked).parameters)` ... `forwards = "tree" in parameters or any(parameter.kind is inspect.Parameter.VAR_KEYWORD ...)`; docstring: 'planning.checked_output ... whether it declares `tree` is not established here: an undeclared keyword raises TypeError'.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Unit test calling `_tree_checked_output` with a callee that does not declare `tree` and asserting it either fails fast or is never reached; long-term, a signature assertion `inspect.signature(planning.checked_output)` contains `tree`.
Affected paths: src/sofa/runner.py, src/sofa/planning.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Instead of a fixed contract, `_tree_checked_output` inspects `checked_output`'s parameters and forwards `tree=` only if it is declared; its own docstring says the callee's keyword support 'is not established here'. An undeclared keyword raises `TypeError`, which the corrective loop does not re-ask as `ValueError`, so a future signature change turns every research planning step into a hard failure. Pin the interface (or make the call shape explicit) instead of probing it.
Finding key: runner-tree-introspection
