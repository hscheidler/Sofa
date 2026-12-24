---
schema: 1
id: sofa-nplxiniqf6igzeae
title: Do not inject _snapshot_path into loaded snapshot documents
type: chore
created: '2026-12-23T10:33:25Z'
author: sofa
source: null
external_ref: sofa:quality-review:7acc35a388a4afebeb1073dc3b7056ea
links:
- type: duplicates
  target: sofa-rabfciijpttqvdtk
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component quality · component level
Location: src/sofa/quality.py:_load_history
Observed: Loaded snapshot objects contain synthetic private metadata, so any consumer that forgets _strip_private can observe or persist it and the in-memory document no longer equals the on-disk JSON.
Expected: History loading returns an immutable pairing/wrapper carrying the source path separately; domain snapshot dicts are never mutated with transport metadata.
Evidence: Observed smell evidence: _load_history mutates each snapshot dict loaded from disk by injecting `snapshot['_snapshot_path'] = path.name`, and `_strip_private` exists solely to remove keys starting with `_` later.
Suggested change: Introduce a small HistoryEntry(path, snapshot) named tuple/dataclass, return it from _load_history, remove the _snapshot_path injection and _strip_private, and have consumers use entry.path/entry.snapshot.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Unit test that _load_history returns entries whose snapshot equals the file JSON and whose source path is exposed separately; assert no key starting with '_' appears in snapshots passed to render/statistics.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_load_history mutates each snapshot dict loaded from disk by adding a private `_snapshot_path` key, and `_strip_private` exists solely to remove injected keys later. This breaks the invariant that a loaded snapshot matches persisted history and mixes transport metadata with domain data. Return the source path alongside the snapshot instead of mutating the snapshot.
Finding key: quality-history-private-path-key
