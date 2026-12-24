---
schema: 1
id: sofa-dhynymvehitbmdrc
title: Research-carry write replaces whole issue metadata and can clobber concurrent
  updates
type: chore
created: '2026-12-20T04:20:14Z'
author: sofa
source: null
external_ref: sofa:quality-review:dd4e5a64026a43aea2b861a921631556
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component runner · component level
Location: src/sofa/runner.py:_remember_research
Observed: A read-modify-write of the whole issue metadata with no concurrency control. Between `store.issue` and `store.update`, another writer's metadata change is lost; exceptions from `store.update` are swallowed, so the loss is invisible.
Expected: Updating a run-scoped research-carry field must not rewrite unrelated metadata. Either the store exposes an atomic field update, or the runner performs an explicit read/merge/compare-and-swap and retries on conflict.
Evidence: `item = store.issue(item_id)` then `sofa = item["metadata"].setdefault("sofa", {})`, `sofa["research_carry"] = digest`, `store.update(item_id, metadata=item["metadata"])`. The whole metadata dict is passed back with no field-scoped update, version check or compare-and-swap.
Suggested change: Introduce a store API such as `update_sofa_field(item_id, key, value)` or `merge_metadata(item_id, patch, expected_revision)`, and have `_remember_research` use it instead of reading and rewriting the full metadata object.
Impact: high · Effort: s · Confidence: high
Check/sensor: Add a test in tests/sofa/test_runner.py with a fake store whose metadata gains a concurrent key between `issue()` and `update()`; assert the concurrent key survives. Also grep for whole-metadata `store.update(..., metadata=...)` writes in runner.
Affected paths: src/sofa/runner.py, tests/sofa/test_runner.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`_remember_research` reads the issue, mutates `metadata.sofa.research_carry`, then writes the entire metadata object back. Any concurrent writer (controller appending `step_runs`, operator answer, impl branch/task state) that updated the record between the read and write is silently overwritten. This is a lost-update on persisted state, and it can drop the very `step_runs` records that recovery and `read_issue` rely on.
Finding key: runner-research-carry-lost-update
