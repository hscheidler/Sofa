---
schema: 1
id: sofa-b3guhaq7vbb6em5v
title: Serialize concurrent scans that write components.json, latest.json and heatmap
  history
type: chore
created: '2026-12-23T10:35:54Z'
author: sofa
source: null
external_ref: sofa:quality-review:87054f5be35cd1aecfdc5f534a5cb7a8
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component quality · class level
Location: src/sofa/quality.py:_load_or_discover_map / scan_project
Observed: Two overlapping scans can both read an old component map and write different maps/snapshots/status; the last writer wins, losing the other scan's map/status and potentially leaving components.json inconsistent with latest.json or history naming. Per-file atomic replacement prevents torn reads but not lost updates across the state set.
Expected: One scan per repo holds a lock/lease across the read-modify-write sequence, or writes carry a generation/hash so stale writers fail cleanly; multi-file quality state remains coherent after concurrent attempts.
Evidence: `_load_or_discover_map` loads/validates and can rewrite `components.json`; `scan_project` persists `latest.json`, heatmaps, reports and status through `_atomic_write`. No lock file, lease or compare-and-swap is visible, while the module docstring and smell evidence explicitly note that both the on-demand CLI and scheduled compute worker can write scan state for the same repo.
Suggested change: Add a repo-level lock/lease around `scan_project` that fails or waits cleanly on conflict, and write an explicit scan generation into snapshots/status so stale writers can be detected rather than silently overwriting newer state.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Integration-style test that starts two `scan_project` calls on the same temporary repo behind a barrier and asserts one waits/fails cleanly, components.json parses and matches latest.json, and no losing scan's status remains.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Per-file atomic replacement is not enough for a multi-file scan: components.json, latest.json, heatmap snapshots, reports and status are read-modify-written without a repo-level lock or version check, so overlapping CLI and scheduled scans can lose each other's updates.
Finding key: quality-concurrent-scan-lost-updates
