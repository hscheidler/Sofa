---
schema: 1
id: sofa-o4mute7ak2s775xy
title: Separate scoring/normalization from snapshot assembly in _score_snapshot
type: chore
created: '2026-12-23T10:29:31Z'
author: sofa
source: null
external_ref: sofa:quality-review:b4658b3b089b8392df57db0492799385
links:
- type: duplicates
  target: sofa-cgmoucdkscryvmp2
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component quality · component level
Location: src/sofa/quality.py:_score_snapshot
Observed: Scoring, normalization, ranking and document assembly are a single function; coverage structure is duplicated between producer and consumer.
Expected: Density/normalization/ranking computation and snapshot envelope assembly are separate, with one shared coverage representation and no loop-scoped closure over mutable captures.
Evidence: Function builds per-component line counts, accumulates weighted observations, defines a per-component `family_score` closure with a default dict literal for missing coverage, applies log-normalized cross-component ranking, computes composite scores/status/coverage, ranks components and assembles the snapshot in one body.
Suggested change: Extract `_compute_family_densities`, `_normalize_and_rank`, and `_assemble_snapshot`; replace the coverage dict literal with a dataclass/constant shared with _scan_slices.
Impact: high · Effort: m · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_quality.QualityScanTests; add a scoring-focused test that passes a minimal coverage/observation fixture and asserts ranks/scores without snapshot document fields.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_score_snapshot serves four unrelated abstractions in roughly 150 lines: per-(component,family) density from coverage+observations, cross-component log1p min-max normalization, composite/rank/status decision, and snapshot document assembly (schema, scoring version, component map hash, scan slices/errors/skills). It also re-declares the coverage cell default dict literal consumed from _scan_slices and creates a `family_score` closure inside the per-component loop. A scoring change and a snapshot-schema change are therefore coupled, and callers wanting ranking cannot get it without the envelope.
Finding key: score-snapshot-decomposition
