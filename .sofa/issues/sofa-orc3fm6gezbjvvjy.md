---
schema: 1
id: sofa-orc3fm6gezbjvvjy
title: Unify path-ownership matching and remove unreachable duplicate branch
type: chore
created: '2026-12-23T10:50:13Z'
author: sofa
source: null
external_ref: sofa:quality-review:55187206b3c79019ce893974cd1b12ab
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component quality · file level
Location: src/sofa/quality.py:_explicit_owner,_validate_partition,_owner_map,_fill_unowned
Observed: Ownership semantics are spread across resolution, validation and residual filling, with an unreachable duplicate branch and a comment describing behavior the code below cannot deliver.
Expected: One ownership matcher shared by resolution, validation and residual filling, with no unreachable branch and comments that match actual behavior.
Evidence: _explicit_owner contains the identical comprehension `matches = [c for c in components if any(_matches(pattern, path) for pattern in c.get("test_paths") or [])]` twice; the trailing block is reachable only when the earlier test_paths match was empty, so `return matches[0]` is never taken. The comment `# A component path prefix may include its mirrored test tree.` sits above that unreachable block. _validate_partition re-implements the same test_paths then paths matching, and _fill_unowned derives ownership again via _owner_map.
Suggested change: Extract one `_owner_for(path, components)` matcher and use it from _explicit_owner, _owner_map, _validate_partition and _fill_unowned; delete the trailing duplicated `if test:` block and update or remove the stale comment.
Impact: high · Effort: m · Confidence: high
Check/sensor: `python -m unittest tests.sofa.test_quality.ComponentDiscoveryTests` plus targeted tests for overlapping test_paths and residual-only paths.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Path ownership is implemented in at least four places with subtly different rules. _explicit_owner contains an unreachable second test_paths matching block and a stale comment, while _validate_partition and _fill_unowned independently re-derive ownership. This makes the ownership contract hard to comprehend and easy to drift.
Finding key: quality-ownership-dup
