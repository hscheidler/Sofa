---
schema: 1
id: sofa-lhh4dlwjftggnpmp
title: Profile YAML is read and every process graph parsed at import time in each
  short-lived worker process
type: chore
created: '2026-12-21T06:57:47Z'
author: sofa
source: null
external_ref: sofa:quality-review:36122b43803007eae8c70f6f1f38e3d9
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-performance · component delivery · function level
Location: src/sofa/implement.py:_IMPLEMENT_STEPS
Observed: Import-time work includes a profile file read plus graph split/validation; repeated in every process because workers are one-step, and it couples import success to a valid deployment profile.
Expected: One profile read and one graph parse per long-lived process/controller run, reused by workers; import of pure helpers does not require a profile on disk.
Evidence: `_IMPLEMENT_STEPS = _graph_steps("implement")`, `ORDER = _IMPLEMENT_STEPS[:-1]`, `CURSORS = _IMPLEMENT_STEPS`, `MODEL = _model_steps("implement")`, `VALIDATE_MODEL = _model_steps("validate-and-merge")`, `VALIDATE_STEPS = frozenset(_graph_steps("validate-and-merge"))` are all module-level calls; `_model_steps` docstring records that a bad profile surfaced as an import failure; `_profile()` itself is `@lru_cache`d only after the first import-time call.
Suggested change: Replace the import-time constants with an explicit `graphs()` accessor that caches its result, resolve the metadata in the controller and pass it into `Worker`, and keep `STEP_KEYS`-style static tables at module scope.
Impact: low · Effort: m · Confidence: medium
Check/sensor: `python -X importtime -c 'import sofa.implement'` before/after, and a test that patches `sofa.profile.load_profile` with a counter while constructing two Workers and asserts a single load.
Affected paths: src/sofa/implement.py, src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`implement.py` resolves `_IMPLEMENT_STEPS`, `ORDER`, `CURSORS`, `MODEL`, `VALIDATE_MODEL` and `VALIDATE_STEPS` at import from the on-disk project profile, and `delivery.py` derives `SEVERITY_RANK` and carries `DELIVERY_CONTRACTS` at import. The module docstring states one worker runs one step, so every step process pays profile read + graph parsing + validation before any work — ~10 times per task. Resolve graph metadata once per controller run and pass it to workers (or make it an explicit loader call with a module-level cache), which also makes the pure helpers importable without a deployment profile.
Finding key: import-time-graph-parse
