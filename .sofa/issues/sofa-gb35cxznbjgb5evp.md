---
schema: 1
id: sofa-gb35cxznbjgb5evp
title: Break up _scan_slices into slice planning, model invocation, observation normalization
  and coverage accounting
type: chore
created: '2026-12-23T10:29:08Z'
author: sofa
source: null
external_ref: sofa:quality-review:509026f4137ead8d8c42deaa537a4ff8
links:
- type: duplicates
  target: sofa-yvqmyl24sovhoeb6
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component quality · component level
Location: src/sofa/quality.py:_scan_slices
Observed: One function owns too many phases and mutates coverage dicts with literal keys that _score_snapshot re-declares; tests must exercise the whole scan to reach individual behaviors.
Expected: Separate helpers/objects for slice planning, prompt construction, model-call execution, observation normalization and coverage accumulation, with a typed coverage cell exchanged with scoring.
Evidence: Function spans slice partitioning, prompt assembly per family, coverage setup, sequential model-call loop, observation normalization/sanitization, truncation handling and final coverage status computation; contains nested helper closure `add_slices`; observation loop has several sequential if/isinstance/component_id checks and inline truncations `[:200]`, `[:500]`, `[:2000]`, `[:120]`, `[:300]`.
Suggested change: Extract `_plan_slices`, `_build_family_prompt`, `_run_slice_model`, `_normalize_observation` and `_CoverageAccumulator` (or equivalent dataclass), and have _scan_slices compose them.
Impact: high · Effort: m · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_quality.QualityScanTests; add focused unit tests for slice planning, observation normalization and coverage accumulation.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_scan_slices is a >150-line orchestrator mixing skill loading/hashing, slice construction and truncation, per-family prompt assembly, sequential model calls, per-slice exception handling, coverage bookkeeping, observation field sanitization/clamping and progress reporting. The observation normalization loop nests 6-7 levels under `for item in raw_observations`, using continue as the only escape. A prompt-shaping, coverage or truncation change all edit this one function, and the in-place coverage cells are then consumed by _score_snapshot, coupling the two.
Finding key: scan-slices-decomposition
