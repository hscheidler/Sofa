---
schema: 1
id: sofa-lhv6iksb66blolkh
title: Use one ownership matcher as the components.json paths/test_paths contract
type: chore
created: '2026-12-23T10:39:27Z'
author: sofa
source: null
external_ref: sofa:quality-review:d6ca15567a7d03c5b66ffa20ba2ca8ef
links:
- type: duplicates
  target: sofa-orc3fm6gezbjvvjy
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component quality · component level
Location: src/sofa/quality.py:_explicit_owner
Observed: The same map can be accepted by validation under one rule and resolved differently by the scanner; the selected ownership rule is obscured by a dead branch and misleading comment; two parallel coercion branches must be kept in sync.
Expected: One exported matcher used by ownership resolution, partition validation and residual fill, with validation raising on any ambiguity the matcher cannot decide, and one normalization path with one error message.
Evidence: The matching comprehension `matches = [c for c in components if any(_matches(pattern, path) for pattern in c.get("test_paths") or [])]` appears twice in _explicit_owner, the second copy only reachable when the first found nothing, so `return matches[0]` there is dead, under the stale comment "# A component path prefix may include its mirrored test tree.". _validate_partition re-implements the same test_paths loop then paths loop with a redundant `if _is_owned(path)` guard; _fill_unowned uses _owner_map; _normalize_component has mirrored `if isinstance(..., str)` coercion blocks for paths and tests.
Suggested change: Extract match_owners(path, components) returning all matching owners with specificity; have _explicit_owner take the unique best, _validate_partition raise when >1, delete the dead trailing block and stale comment, and collapse the two coercion branches in _normalize_component into one helper.
Impact: medium · Effort: m · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_quality.ComponentDiscoveryTests -v, plus a property-style test over overlapping globs asserting _explicit_owner and _validate_partition agree.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The persisted component map is a public artifact read by the scanner, the validator and the residual fill, yet 'which component owns this path' is answered by three independent implementations with different tie-breaking and error rules. _explicit_owner picks max _pattern_specificity over paths then test_paths and contains an unreachable trailing duplicate `if test:` block; _validate_partition re-walks test_paths then paths and raises on overlap; _fill_unowned derives ownership again through _owner_map. _normalize_component also coerces paths and test_paths with two parallel branches and two near-identical error messages.
Finding key: ownership-contract-three-matchers
