---
schema: 1
id: sofa-lq52fetuto6qg47i
title: Consolidate duplicated path ownership resolution and remove unreachable _explicit_owner
  branch
type: chore
created: '2026-12-23T10:28:46Z'
author: sofa
source: null
external_ref: sofa:quality-review:5443eb6c6ac870f6d7df6337664f8074
links:
- type: duplicates
  target: sofa-orc3fm6gezbjvvjy
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component quality · component level
Location: src/sofa/quality.py:_explicit_owner,_validate_partition,_infer_test_owner,_owner_map,_fill_unowned
Observed: Multiple ownership matchers with duplicate logic, an unreachable branch, and a comment claiming behavior the dead block cannot deliver.
Expected: One ownership abstraction owns pattern matching, specificity, test-path inference, overlap validation and residual bucketing; all callers use it and dead branches are removed.
Evidence: Smell observation and source: `matches = [c for c in components if any(_matches(pattern, path) for pattern in c.get("test_paths") or [])]` appears twice in the same short function, the second under a trailing `if test:` block that only runs when the first `if test:` found no match; `_validate_partition` contains another test_paths-then-paths loop with a redundant `if _is_owned(path)` guard.
Suggested change: Introduce a single ComponentOwnership/PathMatcher value object (or small module) with methods for match selection, specificity, overlap validation and residual fill; replace the duplicate loops in _explicit_owner/_validate_partition and route _owner_map/_fill_unowned/_infer_test_owner through it.
Impact: high · Effort: m · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_quality.ComponentDiscoveryTests; add property/unit tests where a changed ownership rule must hold identically for _explicit_owner, _owner_map, _fill_unowned and _validate_partition.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Path ownership is implemented by at least five routines with subtly different rules: _explicit_owner selects by max pattern specificity, _infer_test_owner heuristically matches id/stem, _owner_map applies both, _fill_unowned buckets residual files by parent, and _validate_partition re-walks test_paths/paths and raises on overlaps. In _explicit_owner the identical test_paths comprehension is written twice; the trailing block cannot see matches the first block did not, so its return matches[0] is dead and the comment above it is misleading. A change to ownership semantics (e.g., tie-breaking or test-tree mirroring) must be applied in multiple places and can drift silently.
Finding key: ownership-resolution-consolidation
