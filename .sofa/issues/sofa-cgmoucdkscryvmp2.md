---
schema: 1
id: sofa-cgmoucdkscryvmp2
title: Split _score_snapshot into density, normalization, ranking and snapshot assembly
  steps
type: chore
created: '2026-12-23T10:50:56Z'
author: sofa
source: null
external_ref: sofa:quality-review:d3ae34c97f2126a47e934bc3176ad1b4
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component quality · file level
Location: src/sofa/quality.py:_score_snapshot
Observed: Four distinct concerns are combined, and the inner `family_score` closure captures loop-scoped state, making correctness depend on loop iteration context.
Expected: Pure, separately testable functions for per-family density, cross-component normalization, ranking/status and snapshot envelope assembly, with no loop-scoped closure.
Evidence: The roughly 150-line body builds per-component line counts, accumulates weighted observations, defines a `family_score` closure inside the per-component loop, applies log1p min-max normalization, computes composite scores/status/coverage/ranks and assembles the snapshot document including schema, scoring version, component_map hash, slices/errors/skills.
Suggested change: Extract explicit helpers for family statistics, normalization/ranking and snapshot document construction; move `family_score` to a module-level helper that receives explicit arguments.
Impact: medium · Effort: m · Confidence: high
Check/sensor: `python -m unittest tests.sofa.test_quality.QualityScanTests` and `python -m unittest tests.sofa.test_quality_html`.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_score_snapshot interleaves four unrelated abstractions and creates a family_score closure inside a per-component loop. Readers cannot inspect ranking or normalization independently from snapshot envelope assembly.
Finding key: quality-score-snapshot-split
