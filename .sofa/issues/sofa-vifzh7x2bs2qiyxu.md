---
schema: 1
id: sofa-vifzh7x2bs2qiyxu
title: Avoid quadratic per-component ownership inference
type: chore
created: '2026-12-23T10:33:05Z'
author: sofa
source: null
external_ref: sofa:quality-review:fb5620ece8ab5f8c33fb94067c444fef
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component quality · component level
Location: src/sofa/quality.py:_infer_test_owner
Observed: Ownership inference repeatedly runs pattern matching across all files for each component, with no shared index.
Expected: Ownership resolution is computed once per scan (or indexed by basename/stem) so test ownership inference costs O(files + components) rather than re-matching all component/file pairs.
Evidence: Observed implementation evidence: a comprehension `any(_strip_ext(PurePosixPath(p).name).lower() == stem.lower() for p in files if _explicit_owner(p, [c]) is not None)` sits inside the outer component loop, calling full path ownership matching for every (component, file) pair.
Suggested change: Return/invert _owner_map into a path->component index, pre-index file stems once, and infer test owners from those indexes without calling _explicit_owner per component/file pair.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Unit test/mock counting _explicit_owner calls during discover_components with N components and M files, asserting calls do not grow as N*M; or a scaled make_repo benchmark.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_infer_test_owner is called while resolving ownership and nests a full _explicit_owner match for every component against every file. That makes ownership inference O(components x files x patterns) over the whole repository and hides ownership semantics in a generator. Precompute a path-to-component map/index once and infer test ownership from it.
Finding key: quality-quadratic-ownership-inference
