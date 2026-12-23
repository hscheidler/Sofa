---
schema: 1
id: sofa-yvqmyl24sovhoeb6
title: Decompose _scan_slices and name observation truncation limits
type: chore
created: '2026-12-23T10:50:34Z'
author: sofa
source: null
external_ref: sofa:quality-review:41762269603ef5e3194847691e1af23f
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component quality · file level
Location: src/sofa/quality.py:_scan_slices
Observed: Control flow is difficult to follow and changes to field limits or coverage rules are buried in an overly broad function.
Expected: Small named helpers for slice construction, observation normalization and coverage finalization, with named constants for field limits and shallow guard-clause control flow.
Evidence: The function spans slice partitioning (`add_slices` closure), prompt assembly over FAMILY_ORDER, coverage setup, sequential model calls, observation normalization/truncation and final coverage status computation. The observation loop nests `if not isinstance(...)`, component-id filtering and confidence checks to 6-7 indentation levels. Inline widths include `str(item.get("category") ...)[:200]`, `location` `[:500]`, `evidence` `[:2000]`, `occurrence_unit` `[:120]`, `method` `[:300]`, and `str(exc)[:160]`.
Suggested change: Extract `_normalize_observation(item, ...)` and `_finalize_coverage(...)`, introduce named constants for each truncation width, and flatten the observation loop with early-continue guards.
Impact: high · Effort: m · Confidence: high
Check/sensor: `python -m unittest tests.sofa.test_quality.QualityScanTests` and a complexity check such as `ruff check --select C901 src/sofa/quality.py`.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_scan_slices is a long, deeply nested function mixing slice construction, prompt assembly, model invocation, coverage accounting and observation sanitization. Field truncation widths are inline literals, obscuring the data contract and making the function hard to audit.
Finding key: quality-scan-slices-complex
